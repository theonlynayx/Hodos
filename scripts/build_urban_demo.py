"""Import rights-reviewed assets and run resumable CUDA scene analysis in a local project."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from statistics import median
from time import monotonic, sleep

import torch

from hodos.analysis_jobs import TERMINAL, AnalysisJobs
from hodos.detection_types import AnalysisResult, DetectionConfig
from hodos.geo_store import GeographyStore
from hodos.gpu_lock import gpu_lease
from hodos.project_archive import restore_archive, write_archive
from hodos.projects import Metadata, Project
from hodos.research import sha256, write_json

TITLE = "Hodos — Urban Road Safety Demonstration"
SCENE_MODELS = {
    "model_id": "coco2017-yolo11n-seg-main",
    "scene": {
        "semantic_model_id": "kitti-segformer-b0-main",
        "detector_model_id": "coco2017-yolo11n-main",
    },
}


def require_storage(path: Path) -> None:
    if shutil.disk_usage(path).free < 41 * 1024**3:
        raise SystemExit(
            "Less than 41 GiB free. Paused to preserve the 40 GiB reserve."
        )


def configuration(item: dict, extension: str, geometry: dict) -> DetectionConfig:
    camera = item["camera_mode"]
    # Preserve operational tracking thresholds. Capture-level sampling and geometry are explicit.
    return DetectionConfig.model_validate(
        SCENE_MODELS
        | {
            "kind": item["kind"],
            "extension": extension,
            "task": "scene",
            "camera_mode": camera,
            "sample_hz": 5 if camera == "stationary" else 2,
            "allow_experimental": True,
            "tracking": {
                name: geometry[name]
                for name in ("lines", "regions")
                if name in geometry
            },
        }
    )


def prepare_runtime(root: Path, workspace: Path) -> None:
    registry = Path("artifacts/registry")
    for model in (SCENE_MODELS["model_id"], *SCENE_MODELS["scene"].values()):
        record_path = registry / "models" / f"{model}.json"
        record = json.loads((root / record_path).read_text(encoding="utf-8"))
        for path in (
            record_path,
            registry / "experiments" / f"{record['experiment_id']}.json",
            Path(record["weight_path"]),
        ):
            target = workspace / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(root / path, target)
        assert sha256(workspace / record["weight_path"]) == record["weight_sha256"]


def analyze(worker: AnalysisJobs, item: dict, media, geometry: dict) -> dict:
    config = configuration(item, media.extension, geometry)
    descriptor = config.model_dump_json().encode()
    batch_id = hashlib.sha256(media.id.encode() + descriptor).hexdigest()[:32]
    start = monotonic()
    (job,) = worker.submit_batch(batch_id, [media.id], config, True)
    reused = job.status in TERMINAL
    while job.status not in TERMINAL and monotonic() - start < 900:
        sleep(0.65)
        job = worker.get(job.id)
    report = {
        "analysis_id": job.id,
        "status": job.status,
        "downstream": job.downstream,
        "error": job.error,
        "run_seconds": None if reused else round(monotonic() - start, 2),
        "camera_mode": config.camera_mode,
        "sample_hz": config.sample_hz,
        "image_size": config.image_size,
        "geometry": geometry,
    }
    if job.status == "completed":
        result = AnalysisResult.model_validate_json(worker.result(job.id).read_bytes())
        assert result.source and result.source.sha256 == media.sha256
        report.update(
            {
                "runtime": result.runtime,
                "frames": len(result.frames),
                "object_detections": sum(
                    len(frame.detections) for frame in result.frames
                ),
                "semantic_frames": sum(
                    frame.semantic is not None for frame in result.frames
                ),
                "tracking": result.tracking is not None,
                "tracks": len(result.tracking.tracks) if result.tracking else 0,
                "crossings": sum(e.kind == "crossing" for e in result.tracking.events)
                if result.tracking
                else None,
            }
        )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--archive", action="store_true")
    parser.add_argument("--import-only", action="store_true")
    args = parser.parse_args()
    base = args.directory.resolve()
    root = Path.cwd()
    require_storage(base)
    path = base / "Urban-Road-Safety-Demonstration"
    project = (
        Project.open(path)
        if path.exists()
        else Project.create(
            path,
            Metadata(
                name=TITLE,
                description="Public road scenes for qualitative Hodos demonstration. "
                "Camera-specific image-plane geometry and experimental assessments. "
                "This project is separate from the Jinju geographic study.",
            ),
            "benchmark",
        )
    )
    manifests = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in (base / "assets").glob("*.json")
    ]
    geometry_path = base / "geometry.json"
    geometry = (
        json.loads(geometry_path.read_text(encoding="utf-8"))
        if geometry_path.exists()
        else {}
    )
    items = []
    checksums = set()
    for item in sorted(manifests, key=lambda row: (row["kind"] != "image", row["id"])):
        require_storage(base)
        source = Path(item["path"])
        assert sha256(source) == item["sha256"], source
        if item["sha256"] in checksums:
            continue
        checksums.add(item["sha256"])
        reference = " | ".join(
            item[key]
            for key in (
                "title",
                "author",
                "source_url",
                "license",
                "geography",
                "redistribution",
                "changes",
            )
        )
        media, _ = project.import_media(source, True, reference)
        items.append((item, media))
    print(f"Imported and verified {len(items)} manifest entries", flush=True)
    write_json(
        base / "media-inventory.json",
        [item | {"project_media_id": media.id} for item, media in items],
    )
    reports = []
    if not args.import_only:
        if not torch.cuda.is_available():
            raise SystemExit(
                "CUDA is unavailable. Imported media remain available for resumption."
            )
        print(torch.cuda.get_device_name(), flush=True)
        runtime = base / "model-runtime"
        prepare_runtime(root, runtime)
        worker = AnalysisJobs(runtime, project)
        report_dir = base / "results"
        report_dir.mkdir(exist_ok=True)
        with gpu_lease(root, 0):
            worker.start()
            try:
                for item, media in items:
                    require_storage(base)
                    account = report_dir / (item["id"] + ".json")
                    result = analyze(worker, item, media, geometry.get(item["id"], {}))
                    if result["run_seconds"] is None and account.exists():
                        previous = json.loads(account.read_text(encoding="utf-8"))
                        if previous["analysis_id"] == result["analysis_id"]:
                            result["run_seconds"] = previous["run_seconds"]
                    write_json(account, result)
                    reports.append(
                        result | {"media_id": item["id"], "kind": item["kind"]}
                    )
                    print(
                        item["id"],
                        result["status"],
                        result["downstream"],
                        result["run_seconds"],
                        flush=True,
                    )
                    if result["status"] not in TERMINAL:
                        raise SystemExit(
                            "Analysis deadline exceeded. Project artifacts preserved."
                        )
            finally:
                worker.close()
    project.verify()
    if args.archive:
        require_storage(base)
        archive = write_archive(project, include_embedded=True)
        restored = restore_archive(archive, base / "offline-restore")
        restored.verify()
        assert all(
            restored.media_state(media) == "verified" for media in restored.media()
        )
        assert not GeographyStore(root, restored.db).sites()
        proof = {
            "project": str(path / "project.hodos"),
            "archive": str(archive),
            "archive_sha256": sha256(archive),
            "restored": str(restored.path / "project.hodos"),
            "media": len(restored.media()),
            "jobs": len(AnalysisJobs(root, restored).listing()),
            "images": sum(item["kind"] == "image" for item, _ in items),
            "stationary_videos": sum(
                item["camera_mode"] == "stationary" for item, _ in items
            ),
            "mobile_videos": sum(item["camera_mode"] == "mobile" for item, _ in items),
            "unknown_camera_videos": sum(
                item["kind"] == "video" and item["camera_mode"] == "unknown"
                for item, _ in items
            ),
        }
        if reports:
            completed = [
                row
                for row in reports
                if row["status"] == "completed" and row["downstream"] == "ready"
            ]
            timings = [
                row["run_seconds"]
                for row in completed
                if row["run_seconds"] is not None
            ]
            proof.update(
                {
                    "completed_images": sum(
                        row["kind"] == "image" for row in completed
                    ),
                    "completed_videos": sum(
                        row["kind"] == "video" for row in completed
                    ),
                    "tracking_results": sum(row["tracking"] for row in completed),
                    "lines": sum(
                        bool(row["geometry"].get("lines")) for row in completed
                    ),
                    "zones": sum(
                        bool(row["geometry"].get("regions")) for row in completed
                    ),
                    "recorded_elapsed_seconds": round(sum(timings), 2),
                    "median_elapsed_seconds": round(median(timings), 2)
                    if timings
                    else None,
                }
            )
        write_json(base / "verification.json", proof)
        print(json.dumps(proof, indent=2), flush=True)


if __name__ == "__main__":
    main()
