"""Run licensed media through the actual local scene pipeline."""

import argparse
import json
from collections import Counter
from contextlib import nullcontext
from time import perf_counter

from hodos.detection import analyze
from hodos.detection_types import DetectionConfig
from hodos.gpu_lock import gpu_lease
from hodos.research import verify_hash, workspace, write_json

parser = argparse.ArgumentParser()
parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
parser.add_argument("--detector", default="coco2017-yolo11n-main")
args = parser.parse_args()
root = workspace()
media_root = root / "data/public-demo"
media = json.loads((media_root / "provenance.json").read_bytes())["assets"]
paths = {row["id"]: row for row in media}
output = root / "artifacts/analysis/verification"
results = {}

with gpu_lease(root, 0) if args.device == "cuda" else nullcontext():
    for key, asset, camera, detector in (
        ("image-single", "paris-rain", "unknown", None),
        ("image-dual", "paris-rain", "unknown", args.detector),
        ("fixed-dual", "shibuya-stationary", "stationary", args.detector),
        ("mobile-single", "urban-moving", "mobile", None),
    ):
        source = paths[asset]
        video = "derivative" in source
        original = source["derivative"] if video else source
        path = root / original["path"]
        digest = verify_hash(path, original["sha256"])
        config = DetectionConfig.model_validate(
            {
                "model_id": "coco2017-yolo11n-seg-main",
                "task": "scene",
                "kind": "video" if video else "image",
                "extension": path.suffix[1:],
                "allow_experimental": True,
                "device": args.device,
                "camera_mode": camera,
                "confidence": 0.15,
                "sample_hz": 5,
                "image_size": 512,
                "scene": {
                    "semantic_model_id": "kitti-segformer-b0-main",
                    "detector_model_id": detector,
                    "semantic_interval_seconds": 1,
                    "semantic_max_age_seconds": 1,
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
                    if camera == "stationary"
                    else [],
                },
            }
        )
        start = perf_counter()
        run = f"v05-scene-{args.device}-{key}"
        result = analyze(root, run, path, config, lambda *_: True, digest=digest)
        elapsed = perf_counter() - start
        write_json(output / f"{run}.json", result)
        assert result.status == "completed" and result.scene
        assert result.source and result.source.sha256 == digest
        assert result.schema_version == 3 and result.frames
        scene_frames = [
            frame.scene for frame in result.frames if frame.scene is not None
        ]
        assert len(scene_frames) == len(result.frames)
        assert all(frame.identity.source_sha256 == digest for frame in scene_frames)
        assert result.scene.stage_counts["instance"]["ok"] == len(scene_frames)
        assert result.scene.stage_counts["semantic"]["ok"] >= 1
        if camera != "stationary":
            assert all(frame.semantic.status != "aged" for frame in scene_frames)
            assert result.scene.capabilities["stationary_vehicle"] == "not_applicable"
        else:
            assert any(frame.semantic.status == "aged" for frame in scene_frames)
            assert result.tracking and result.tracking.tracks
        assert result.scene.capabilities["crosswalk"] == "unsupported"
        summary = {
            "models": {role: model.id for role, model in result.scene.models.items()},
            "decoded": result.decoded_frames,
            "analyzed": len(result.frames),
            "stages": result.scene.stage_counts,
            "object_masks": sum(
                bool(obj.mask) for frame in result.frames for obj in frame.detections
            ),
            "associations": dict(
                Counter(
                    obj.association for frame in scene_frames for obj in frame.objects
                )
            ),
            "states": dict(
                Counter(
                    obs.state for frame in scene_frames for obs in frame.observations
                )
            ),
            "observations": dict(
                Counter(
                    obs.kind
                    for frame in scene_frames
                    for obs in frame.observations
                    if obs.state in {"observed", "uncertain"}
                )
            ),
            "events": len(result.scene.events),
            "tracks": len(result.tracking.tracks) if result.tracking else 0,
            "seconds": elapsed,
            "source_sha256": digest,
        }
        results[key] = summary
        print(key, json.dumps(summary), flush=True)
write_json(output / f"v05-scene-{args.device}-summary.json", results)
