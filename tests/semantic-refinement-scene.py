"""Compare the frozen semantic models with identical CUDA scene and assessment settings."""

from collections import Counter
from time import perf_counter

from hodos.analytics import calculate
from hodos.assessment import AssessmentConfig, assess
from hodos.detection import analyze
from hodos.detection_types import AnalysisResult, DetectionConfig
from hodos.gpu_lock import gpu_lease
from hodos.research import sha256, verify_hash, workspace, write_json
from hodos.semantic_refinement import INCUMBENT, OUTPUT, read

root = workspace()
output = root / OUTPUT
plan = read(output / "confirmation-lock.json")["protocol"]
models = plan["checkpoint_sha256"]
assets = read(root / "data/public-demo/provenance.json")["assets"]
asset = next(row["derivative"] for row in assets if row["id"] == "shibuya-stationary")
path = root / asset["path"]
digest = verify_hash(path, asset["sha256"])
summary = {}

for semantic in models:
    config = DetectionConfig.model_validate(
        {
            "model_id": "coco2017-yolo11n-seg-main",
            "kind": "video",
            "extension": path.suffix[1:],
            "task": "scene",
            "confidence": 0.15,
            "sample_hz": 5,
            "image_size": 640,
            "device": "cuda",
            "allow_experimental": True,
            "camera_mode": "stationary",
            "scene": {
                "semantic_model_id": semantic,
                "detector_model_id": "coco2017-yolo11n-main",
            },
            "tracking": {
                "regions": [
                    {
                        "id": "demo-region",
                        "points": [
                            [0.08, 0.76],
                            [0.92, 0.76],
                            [0.92, 0.998],
                            [0.08, 0.998],
                        ],
                    }
                ]
            },
        }
    )
    started = perf_counter()
    with gpu_lease(root, 0):
        result = analyze(
            root,
            f"semantic-v0103-{semantic}",
            path,
            config,
            lambda *_: True,
            digest=digest,
        )
    elapsed = perf_counter() - started
    assert result.status == "completed" and result.scene and result.tracking
    assert result.scene.models["semantic"].checkpoint_sha256 == models[semantic]
    assert (
        result.runtime["device"] == "cuda"
        and result.scene.stage_counts["semantic"]["ok"] > 0
    )
    result_path = output / f"scene-{semantic}.json"
    write_json(result_path, result)
    assert AnalysisResult.model_validate_json(result_path.read_bytes()).model_dump(
        mode="json"
    ) == (result.model_dump(mode="json"))
    analytics = calculate(result)
    risk = assess(analytics, AssessmentConfig())
    write_json(output / f"analytics-{semantic}.json", analytics)
    write_json(output / f"assessment-{semantic}.json", risk)
    keys = {
        "road_surface",
        "sidewalk_surface",
        "sidewalk_presence",
        "sidewalk_continuity",
        "person_on_sidewalk",
        "person_on_road",
        "possible_path_obstruction",
        "crosswalk",
        "curb",
        "barrier",
    }
    summary[semantic] = {
        "source_sha256": digest,
        "result_sha256": sha256(result_path),
        "seconds": elapsed,
        "frames": len(result.frames),
        "stages": result.scene.stage_counts,
        "tracks": len(result.tracking.tracks),
        "capabilities": result.scene.capabilities,
        "observations": dict(
            Counter(
                f"{o.kind}:{o.state}"
                for f in result.frames
                if f.scene
                for o in f.scene.observations
            )
        ),
        "indicators": {
            i.id: i.model_dump() for i in analytics.indicators if i.id in keys
        },
        "srri": risk.srri.model_dump(),
        "dqi": risk.dqi.model_dump(),
        "dimensions": {name: risk.dimensions[name].model_dump() for name in ("I", "C")},
    }
    print(semantic, len(result.frames), result.scene.stage_counts, flush=True)

assert (
    summary[INCUMBENT]["frames"]
    == summary[next(key for key in models if key != INCUMBENT)]["frames"]
)
write_json(output / "downstream.json", summary)
