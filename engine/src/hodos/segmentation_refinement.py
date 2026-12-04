"""Run the frozen v0.10.2 YOLO11 instance experiments and evidence comparisons."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

import cv2
import numpy as np

from hodos.analytics import calculate
from hodos.detection import analyze, image_inputs, inference_runtime, resolve_model
from hodos.detection_types import AnalysisResult, DetectionConfig, InstanceRaster
from hodos.gpu_lock import gpu_lease
from hodos.instance_data import mask_polygon
from hodos.instance_masks import decode_raster, mask_contours
from hodos.mask_quality import (
    box_from_mask,
    compare_samples,
    originals,
    polygon_mask,
    rendered,
    source_mask,
    topology,
)
from hodos.public_data import coco_fingerprints
from hodos.research import (
    DatasetRecord,
    ModelRecord,
    Registry,
    now,
    sha256,
    verify_hash,
    workspace,
    write_json,
)
from hodos.training import TrainingConfig, evaluate, offline_runtime

DATASET = "coco2017-road-mask-main"
INCUMBENT = "coco2017-yolo11n-seg-main"
CANDIDATE = "coco2017-yolo11n-seg-v0102-640"
REFERENCE = "yolo11n-seg-upstream"
ARMS = {
    REFERENCE: "v0102-reference-512",
    INCUMBENT: "v0102-incumbent-512",
    CANDIDATE: "v0102-candidate-512",
}
EVIDENCE = Path("artifacts/refinement/v0.10.2")
KITTI_CLASSES = {24: "person", 26: "car", 27: "truck", 28: "bus", 32: "motorcycle", 33: "bicycle"}
KITTI_VOID = [0, 1, 2, 3, 4, 5, 6, 9, 10, 14, 15, 16, 18, 29, 30, 255]


def read(path: Path):
    return json.loads(path.read_bytes())


def run(root: Path):
    config = TrainingConfig.model_validate_json(
        (root / "configs/yolo11n-seg-eval.json").read_bytes()
    )
    for model, arm in ARMS.items():
        if (root / "artifacts/experiments" / arm / "evaluation.json").is_file():
            continue
        result = evaluate(
            root,
            config.model_copy(update={"id": arm}),
            model,
            save_detections=True,
            record_model=model == CANDIDATE,
        )
        print(result.id, result.metrics, flush=True)


def original_samples(rows, annotations, audit: Counter | None = None, *, legacy=False):
    for row in rows:
        key = row["image_id"]
        shape = tuple(row["shape"])
        height, width = shape
        truth = []
        for category, entry in annotations[key]:
            mask = source_mask(entry["segmentation"], shape)
            x, y, w, h = entry["bbox"]
            box = [max(0, x), max(0, y), min(width, x + w), min(height, y + h)]
            crowd = bool(entry["iscrowd"])
            truth.append((category, box, mask, crowd))
            if audit is not None:
                audit["crowd_instances_ignored"] += crowd
                if not crowd:
                    polygon = mask_polygon(entry["segmentation"], width, height, Counter())
                    if polygon is None:
                        audit["invalid_polygons_omitted"] += 1
                        continue
                    historical = polygon_mask([polygon], shape, scale=(width, height))
                    omitted = int(np.count_nonzero(mask & (1 - historical)))
                    audit["source_instances"] += 1
                    audit["source_pixels"] += int(np.count_nonzero(mask))
                    audit["omitted_pixels"] += omitted
                    audit["instances_with_omitted_pixels"] += omitted > 0
                    audit["multipart_source_instances"] += len(entry["segmentation"]) > 1
                    if len(entry["segmentation"]) > 1:
                        original_parts, original_holes = topology(mask)
                        historical_parts, historical_holes = topology(historical)
                        audit["disconnected_source_instances"] += original_parts > 1
                        audit["instances_with_fewer_components"] += (
                            historical_parts < original_parts
                        )
                        audit["instances_with_fewer_holes"] += historical_holes < original_holes
        predicted = []
        for prediction, raw in zip(row["predictions"], row["predicted_masks"], strict=True):
            category, score, *box = prediction
            prediction_grid = decode_raster(InstanceRaster.model_validate(raw))
            if legacy:
                mask = polygon_mask(mask_contours(prediction_grid, width, height), shape)
            else:
                mask = cv2.resize(
                    prediction_grid, (width, height), interpolation=cv2.INTER_NEAREST_EXACT
                )
            predicted.append((category, score, box, mask, prediction_grid))
        yield key, truth, predicted


def selection(before, after):
    changes = {}
    for name in before["classes"]:
        a, b = before["classes"][name], after["classes"][name]
        changes[name] = {
            "targets": a["sizes"]["all"]["targets"],
            "mask_AP50_95": b["sizes"]["all"]["AP50_95"] - a["sizes"]["all"]["AP50_95"],
            "mask_recall": b["sizes"]["all"]["recall"] - a["sizes"]["all"]["recall"],
            "box_recall": b["box_sizes"]["all"]["recall"] - a["box_sizes"]["all"]["recall"],
        }
    person_gain = changes["person"]["mask_AP50_95"] > 0
    minority = [
        name
        for name in ("bicycle", "motorcycle", "traffic_light")
        if changes[name]["targets"] >= 20 and changes[name]["mask_AP50_95"] > 0
    ]
    protected = ("person", "bicycle", "motorcycle", "car", "bus", "truck", "traffic_light")
    regressions = [
        name
        for name in protected
        if min(changes[name]["mask_recall"], changes[name]["box_recall"]) < -0.02
    ]
    return {
        "changes": changes,
        "person_mask_ap_gain": person_gain,
        "minority_mask_ap_gains": minority,
        "recall_guardrail_failures": regressions,
        "development_eligible": person_gain and bool(minority) and not regressions,
    }


def compare(root: Path):
    output = root / EVIDENCE
    destination = output / "development.json"
    if destination.exists():
        raise FileExistsError(destination)
    offline_runtime(root)
    registry = Registry(root)
    ds = registry.read("datasets", DATASET, DatasetRecord)
    original = root / "data/coco2017/annotations/instances_val2017.json"
    original_sha = verify_hash(original, ds.checksums["source_val"])
    classes = [entry.name for entry in ds.classes]
    verified, evidence = None, {}
    annotations = {}
    audit: Counter = Counter()
    for model, arm in ARMS.items():
        run_dir = root / "artifacts/experiments" / arm
        path = run_dir / "detections.json"
        payload = read(path)
        identity = {
            "manifest_sha256": payload["manifest_sha256"],
            "protocol": payload["protocol"],
            "classes": payload["class_order"],
            "samples": {
                r["image_id"]: (r["image_sha256"], r["shape"], r["targets"])
                for r in payload["images"]
            },
        }
        checkpoint = registry.read("models", model, ModelRecord)
        if (
            payload["checkpoint_sha256"] != checkpoint.weight_sha256
            or payload["model_id"] != model
            or classes != payload["class_order"]
            or payload["manifest_sha256"] != ds.checksums["manifest"]
        ):
            raise ValueError("Capture does not match the registered protocol")
        if verified is None:
            verified = identity
            annotations = originals(
                original,
                set(identity["samples"]),
                {
                    entry.source_id: entry.model_id
                    for entry in ds.classes
                    if entry.source_id is not None
                },
            )
        if identity != verified:
            raise ValueError("Frozen validation images or prepared labels differ")
        stats = compare_samples(
            original_samples(payload["images"], annotations, audit if model == INCUMBENT else None),
            classes,
            audit_legacy=model == INCUMBENT,
        )
        evidence[model] = {
            "checkpoint_sha256": checkpoint.weight_sha256,
            "prediction_sha256": sha256(path),
            "vendor": read(run_dir / "evaluation.json"),
            "original_annotations": stats,
        }
        print(model, stats["macro_mask_ap50_95_by_size"], flush=True)
    write_json(
        destination,
        {
            "image_size": 512,
            "original_labels_sha256": original_sha,
            "manifest_sha256": ds.checksums["manifest"],
            "representation_audit": dict(audit),
            "results": evidence,
            "selection": selection(
                evidence[INCUMBENT]["original_annotations"],
                evidence[CANDIDATE]["original_annotations"],
            ),
        },
    )


def geometry(root: Path):
    output = root / EVIDENCE
    destination = output / "representation.json"
    if destination.exists():
        raise FileExistsError(destination)
    offline_runtime(root)
    development_path = output / "development.json"
    incumbent = read(development_path)["results"][INCUMBENT]
    ds = Registry(root).read("datasets", DATASET, DatasetRecord)
    capture = root / "artifacts/experiments" / ARMS[INCUMBENT] / "detections.json"
    verify_hash(capture, incumbent["prediction_sha256"])
    rows = read(capture)["images"]
    original = root / "data/coco2017/annotations/instances_val2017.json"
    original_sha = verify_hash(original, ds.checksums["source_val"])
    annotations = originals(
        original,
        {row["image_id"] for row in rows},
        {entry.source_id: entry.model_id for entry in ds.classes if entry.source_id is not None},
    )
    stats = compare_samples(
        original_samples(rows, annotations, legacy=True), [entry.name for entry in ds.classes]
    )
    write_json(
        destination,
        {
            "development_sha256": sha256(development_path),
            "original_labels_sha256": original_sha,
            "checkpoint_sha256": incumbent["checkpoint_sha256"],
            "predictions_sha256": sha256(capture),
            "legacy": stats,
            "raster": incumbent["original_annotations"],
        },
    )


def kitti_samples(archive, panel, predictions, classes):
    for member in panel:
        key = member["id"]
        png = archive.read(f"training/instance/{key}.png")
        labels = cv2.imdecode(np.frombuffer(png, dtype="uint8"), cv2.IMREAD_UNCHANGED)
        shape = (member["height"], member["width"])
        if labels is None or labels.dtype != np.uint16 or labels.shape != shape:
            raise ValueError(f"Invalid KITTI instance annotation for {key}")
        raw_categories, instance_indices = np.divmod(labels, np.uint16(256))
        semantic_png = archive.read(f"training/semantic/{key}.png")
        semantic = cv2.imdecode(np.frombuffer(semantic_png, dtype="uint8"), cv2.IMREAD_UNCHANGED)
        if semantic is None or not np.array_equal(raw_categories, semantic):
            raise ValueError(
                f"KITTI instance category plane disagrees with semantic labels for {key}"
            )
        void = np.isin(raw_categories, KITTI_VOID)
        truth = []
        for raw, name in KITTI_CLASSES.items():
            category = classes.index(name)
            ignore = ((raw_categories == raw) & (instance_indices == 0)) | void
            if ignore.any():
                mask = ignore.astype("uint8")
                truth.append((category, box_from_mask(mask), mask, True))
        for instance in np.unique(labels[instance_indices > 0]):
            raw = int(instance) >> 8
            if raw in KITTI_CLASSES:
                category = classes.index(KITTI_CLASSES[raw])
                mask = (labels == instance).astype("uint8")
                truth.append((category, box_from_mask(mask), mask, False))
        predicted = [
            (p["category"], p["confidence"], p["box"], rendered(p["raster"], shape))
            for p in predictions[key]
        ]
        yield key, truth, predicted


def independent(root: Path):
    directory = root / EVIDENCE
    destination = directory / "independent.json"
    if destination.exists():
        raise FileExistsError(destination)
    development_path = directory / "development.json"
    development = read(development_path)
    registry = Registry(root)
    dataset = registry.read("datasets", "kitti-semantic-roads", DatasetRecord)
    panel_path = root / dataset.local_paths["manifest"]
    archive_path = root / "data/kitti-v04/data_semantics.zip"
    panel_hash = verify_hash(panel_path, dataset.checksums["manifest"])
    archive_hash = verify_hash(archive_path, dataset.provenance["archive_sha256"])
    panel = [row for row in read(panel_path) if row["split"] == "test"]
    if len(panel) != 20:
        raise ValueError("Expected the frozen 20 KITTI test members")
    exact, perceptual, overlap_source = coco_fingerprints(root, root / "data/kitti-independent")
    for row in panel:
        if row["image_sha256"] in exact or any(
            (row["dhash"] ^ value).bit_count() <= 5 for value in perceptual
        ):
            raise ValueError(f"Potential COCO training overlap for {row['id']}")
        verify_hash(root / row["image"], row["image_sha256"])
    checkpoints = {
        key: development["results"][key]["checkpoint_sha256"] for key in (INCUMBENT, CANDIDATE)
    }
    plan = {
        "development_sha256": sha256(development_path),
        "provider_archive_sha256": archive_hash,
        "panel_sha256": panel_hash,
        "panel_ids": [row["id"] for row in panel],
        "checkpoint_sha256": checkpoints,
        "COCO_overlap_screen": overlap_source,
        "overlap_dhash_max_distance": 5,
        "source_class_map": KITTI_CLASSES,
        "ignore_codes": KITTI_VOID,
        "image_size": 512,
        "confidence": 0.25,
        "score_floor": 0.001,
        "nms_iou": 0.7,
        "match_iou": 0.5,
    }
    frozen = directory / "independent-lock.json"
    if frozen.exists():
        if read(frozen)["plan"] != json.loads(json.dumps(plan)):
            raise ValueError("The independent protocol was already sealed")
    else:
        write_json(frozen, {"frozen_at": now(), "plan": plan})
    classes = list(KITTI_CLASSES.values())
    results = {}
    for key, digest in checkpoints.items():
        config = DetectionConfig(
            model_id=key,
            kind="image",
            extension="png",
            confidence=0.001,
            image_size=512,
            task="instance",
            allow_experimental=True,
        )
        model, weights, taxonomy = resolve_model(root, config)
        if model.weight_sha256 != digest:
            raise ValueError("The locked checkpoint changed")
        predictions_file = directory / f"independent-{key}-predictions.json"
        if predictions_file.exists():
            saved = read(predictions_file)
            if saved["lock_sha256"] != sha256(frozen) or saved["model_sha256"] != digest:
                raise ValueError("Existing predictions do not match the protocol")
            predictions, timings = saved["predictions"], saved["seconds"]
        else:
            predictions, timings = {}, []
            with gpu_lease(root, 0):
                predict, runtime = inference_runtime(root, config, weights, taxonomy)
                for row in panel:
                    image, _ = image_inputs(root / row["image"], row["image_sha256"])
                    started = perf_counter()
                    detections = predict(image, row["width"], row["height"])
                    timings.append(perf_counter() - started)
                    predictions[row["id"]] = [
                        {
                            "category": classes.index(p.label),
                            "confidence": p.confidence,
                            "box": list(p.box.model_dump().values()),
                            "raster": p.mask_raster.model_dump(),
                        }
                        for p in detections
                        if p.label in classes and p.mask_raster is not None
                    ]
            write_json(
                predictions_file,
                {
                    "lock_sha256": sha256(frozen),
                    "model_sha256": digest,
                    "runtime": runtime,
                    "predictions": predictions,
                    "seconds": timings,
                },
            )
        with ZipFile(archive_path) as archive:
            stats = compare_samples(kitti_samples(archive, panel, predictions, classes), classes)
        if stats["macro_mask_ap50_95_by_size"]["all"] is None:
            raise ValueError("The KITTI decoder did not yield any supported instances")
        results[key] = {
            "predictions_sha256": sha256(predictions_file),
            "median_seconds_after_warmup": float(np.median(timings[1:])),
            "statistics": stats,
        }
        print(key, stats["macro_mask_ap50_95_by_size"], flush=True)
    write_json(
        destination,
        {
            "lock_sha256": sha256(frozen),
            "models": results,
            "panel_images": len(panel),
            "annotation_decoder": "KITTI high-byte class checked against semantic PNG, low-byte ID",
            "devkit_sha256": sha256(root / "data/kitti-v04/devkit_semantics.zip"),
        },
    )


def downstream(root: Path):
    output = root / EVIDENCE
    destination = output / "downstream.json"
    if destination.exists():
        raise FileExistsError(destination)
    media = read(root / "data/public-demo/provenance.json")["assets"]
    asset = next(row["derivative"] for row in media if row["id"] == "shibuya-stationary")
    path = root / asset["path"]
    digest = verify_hash(path, asset["sha256"])
    metrics = {}
    for model in (INCUMBENT, CANDIDATE):
        config = DetectionConfig.model_validate(
            {
                "model_id": model,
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
                    "semantic_model_id": "kitti-segformer-b0-main",
                    "detector_model_id": "coco2017-yolo11n-main",
                },
                "tracking": {
                    "regions": [
                        {
                            "id": "demo-region",
                            "points": [[0.08, 0.76], [0.92, 0.76], [0.92, 0.998], [0.08, 0.998]],
                        }
                    ]
                },
            }
        )
        started = perf_counter()
        with gpu_lease(root, 0):
            result = analyze(
                root, f"v0102-scene-{model}", path, config, lambda *_: True, digest=digest
            )
        elapsed = perf_counter() - started
        result_path = output / f"scene-{model}.json"
        write_json(result_path, result)
        restored = AnalysisResult.model_validate_json(result_path.read_bytes())
        if restored.model_dump(mode="json") != result.model_dump(mode="json"):
            raise ValueError("Scene export round trip changed analysis evidence")
        if (
            result.status != "completed"
            or not result.scene
            or not result.tracking
            or not result.source
            or result.runtime["device"] != "cuda"
            or result.source.sha256 != digest
        ):
            raise ValueError("CUDA scene pipeline did not complete")
        frames = [frame.scene for frame in result.frames if frame.scene is not None]
        if (
            result.scene.stage_counts["instance"]["ok"] != len(result.frames)
            or result.scene.stage_counts["semantic"]["ok"] < 1
        ):
            raise ValueError("A required scene stage did not execute")
        report = calculate(result)
        write_json(output / f"analytics-{model}.json", report)
        metrics[model] = {
            "source_sha256": digest,
            "result_sha256": sha256(result_path),
            "seconds": elapsed,
            "frames": len(frames),
            "models": {r: m.model_dump() for r, m in result.scene.models.items()},
            "stages": result.scene.stage_counts,
            "raster_count": sum(
                obj.mask_raster is not None for f in result.frames for obj in f.detections
            ),
            "associations": dict(Counter(o.association for f in frames for o in f.objects)),
            "observations": dict(
                Counter(f"{o.kind}:{o.state}" for f in frames for o in f.observations)
            ),
            "tracks": len(result.tracking.tracks),
            "track_states": dict(
                Counter(s.state for t in result.tracking.tracks for s in t.lifecycle)
            ),
            "track_points": sum(len(t.trajectory) for t in result.tracking.tracks),
            "continuous_points": sum(
                o.continuous for t in result.tracking.tracks for o in t.trajectory
            ),
            "indicators": {
                i.id: i.model_dump()
                for i in report.indicators
                if i.id in {"mean_occupancy", "pedestrian_vehicle_cohabitation"}
            },
        }
        print(model, len(frames), result.scene.stage_counts, flush=True)
    write_json(destination, metrics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    operations = {
        "run": run,
        "compare": compare,
        "geometry": geometry,
        "independent": independent,
        "downstream": downstream,
    }
    parser.add_argument("operation", choices=operations)
    cv2.setNumThreads(2)
    operation = parser.parse_args().operation
    operations[operation](workspace())


if __name__ == "__main__":
    main()
