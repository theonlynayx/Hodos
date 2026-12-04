"""Verify the retained and exploratory ByteTrack settings in the CUDA scene pipeline."""

from collections import Counter
from time import perf_counter

from hodos.analytics import as_csv, calculate
from hodos.assessment import AssessmentConfig, assess
from hodos.detection import analyze
from hodos.detection_types import AnalysisResult, DetectionConfig
from hodos.gpu_lock import gpu_lease
from hodos.research import sha256, verify_hash, workspace, write_json
from hodos.tracking_refinement import CONFIG, OUT, read, tracking_config

root = workspace()
out = root / OUT
lock = read(out / "confirmation-lock.json")["plan"]
protocol = read(root / CONFIG)
evidence = read(root / "data/public-demo/provenance.json")
media = next(
    row["derivative"] for row in evidence["assets"] if row["id"] == "shibuya-stationary"
)
path = root / media["path"]
digest = verify_hash(path, media["sha256"])
models = protocol["perception"]
summary = {}

for key, changes in lock["arms"].items():
    if "floor" in changes:
        # A research floor filter is distinct from the runtime's tracker-window coupling.
        summary[key] = {
            "status": "isolated_replay_only",
            "reason": "explicit_research_detector_floor",
        }
        continue
    control = protocol["baseline"]
    tracking = tracking_config(control, changes, None).model_dump()
    tracking.update(
        lines=[{"id": "demo-line", "start": [0.5, 0.7], "end": [0.5, 0.998]}],
        regions=[
            {
                "id": "demo-region",
                "points": [[0.08, 0.76], [0.92, 0.76], [0.92, 0.998], [0.08, 0.998]],
            }
        ],
    )
    cfg = DetectionConfig.model_validate(
        {
            "model_id": models["instance"],
            "kind": "video",
            "extension": "mp4",
            "task": "scene",
            "allow_experimental": True,
            "device": "cuda",
            "camera_mode": "stationary",
            "image_size": models["image_size"],
            "iou": models["nms_iou"],
            "confidence": 0.15,
            "sample_hz": changes.get("sample_hz", control["sample_hz"]),
            "tracking": tracking,
            "scene": {
                "semantic_model_id": models["semantic"],
                "detector_model_id": models["detector"],
            },
        }
    )
    timestamp = perf_counter()
    with gpu_lease(root, 0):
        result = analyze(
            root, f"v0104-scene-{key}", path, cfg, lambda *_: True, digest=digest
        )
    elapsed = perf_counter() - timestamp
    assert result.status == "completed" and result.scene and result.tracking
    observed = {
        model.id: model.checkpoint_sha256 for model in result.scene.models.values()
    }
    assert observed == lock["checkpoints"] and result.runtime["device"] == "cuda"
    assert result.scene.stage_counts["tracking"]["ok"] == len(result.frames)
    proof = out / f"scene-{key}.json"
    write_json(proof, result)
    assert AnalysisResult.model_validate_json(proof.read_bytes()).model_dump(
        mode="json"
    ) == result.model_dump(mode="json")
    measured = calculate(result)
    assessment = assess(measured, AssessmentConfig())
    write_json(out / f"analytics-{key}.json", measured)
    (out / f"analytics-{key}.csv").write_text(
        as_csv(measured), encoding="utf-8", newline=""
    )
    write_json(out / f"assessment-{key}.json", assessment)
    events = Counter(e.kind for e in result.tracking.events)
    summary[key] = {
        "status": "completed",
        "source_sha256": digest,
        "scene_sha256": sha256(proof),
        "seconds": elapsed,
        "tracking_configuration": tracking,
        "sample_hz": cfg.sample_hz,
        "frames": len(result.frames),
        "tracks": len(result.tracking.tracks),
        "track_classes": result.tracking.unique_tracks,
        "track_points": sum(len(t.trajectory) for t in result.tracking.tracks),
        "continuous_points": sum(
            o.continuous for t in result.tracking.tracks for o in t.trajectory
        ),
        "stages": result.scene.stage_counts,
        "events": dict(events),
        "passage_counts": result.tracking.passage_counts,
        "observed_dwell_seconds": sum(
            sum(t.dwell_seconds.values()) for t in result.tracking.tracks
        ),
        "coverage": measured.coverage,
        "spatial": dict(
            Counter(
                f"{o.kind}:{o.state}"
                for f in result.frames
                if f.scene
                for o in f.scene.observations
                if o.kind in ("person_on_sidewalk", "person_on_road")
            )
        ),
        "indicators": {
            i.id: i.model_dump()
            for i in measured.indicators
            if i.id.startswith(("directional.", "passages.", "sidewalk", "region."))
            or i.id
            in {
                "road_surface",
                "mean_occupancy",
                "road_user_composition",
                "heavy_share",
            }
        },
        "srri": assessment.srri.model_dump(),
        "dqi": assessment.dqi.model_dump(),
        "dimensions": {k: v.model_dump() for k, v in assessment.dimensions.items()},
        "quality_components": {
            key: component.model_dump() for key, component in assessment.quality.items()
        },
    }
    print(
        key, len(result.frames), len(result.tracking.tracks), dict(events), flush=True
    )
write_json(out / "downstream.json", summary)
