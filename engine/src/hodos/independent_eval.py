"""Evaluate registered checkpoints on the frozen public KITTI road panel."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter

from hodos.detection import image_inputs, inference_runtime, resolve_model
from hodos.detection_types import Box, DetectionConfig
from hodos.gpu_lock import gpu_lease
from hodos.public_data import verify_kitti
from hodos.research import Registry, identifier, now, within, workspace, write_json

CLASSES = {4: "car", 6: "truck"}


def intersection(a: Box, b: Box) -> float:
    return max(0, min(a.x2, b.x2) - max(a.x1, b.x1)) * max(0, min(a.y2, b.y2) - max(a.y1, b.y1))


def area(box: Box) -> float:
    return (box.x2 - box.x1) * (box.y2 - box.y1)


def iou(a: Box, b: Box) -> float:
    overlap = intersection(a, b)
    return overlap / (area(a) + area(b) - overlap)


def score(
    rows: list[dict], category: int, threshold: float, operating_point: float = 0.25
) -> tuple[list[float], list[float], int, int, int]:
    annotations = {
        row["id"]: [
            Box.model_validate(value["box"])
            for value in row["boxes"]
            if value["canonical_id"] == category
        ]
        for row in rows
    }
    ignored = {
        row["id"]: [Box.model_validate(value["box"]) for value in row["ignore_regions"]]
        for row in rows
    }
    detections = [
        (value.confidence, row["id"], value.box)
        for row in rows
        for value in row["predictions"]
        if value.canonical_id == category
    ]
    detections.sort(key=lambda item: -item[0])
    labels = sum(len(items) for items in annotations.values())
    claims: set[tuple[str, int]] = set()
    results = []
    for confidence, key, box in detections:
        overlapping = sorted(
            (
                (iou(box, target), index)
                for index, target in enumerate(annotations[key])
                if (key, index) not in claims
            ),
            reverse=True,
        )
        if overlapping and overlapping[0][0] >= threshold:
            claims.add((key, overlapping[0][1]))
            results.append((confidence, True))
        elif not any(intersection(box, region) / area(box) >= 0.5 for region in ignored[key]):
            results.append((confidence, False))
    precisions, recalls = [], []
    hits = 0
    for attempt, (_, matched) in enumerate(results, start=1):
        hits += int(matched)
        precisions.append(hits / attempt)
        recalls.append(hits / labels if labels else 0.0)
    at_operating_point = [(conf, matched) for conf, matched in results if conf >= operating_point]
    true = sum(matched for _, matched in at_operating_point)
    return precisions, recalls, labels, true, len(at_operating_point) - true


def interpolated_ap(precision: list[float], recall: list[float]) -> float:
    if not precision:
        return 0.0
    envelope = list(precision)
    for index in range(len(envelope) - 2, -1, -1):
        envelope[index] = max(envelope[index], envelope[index + 1])
    total = cursor = 0
    for level in range(101):
        while cursor < len(recall) and recall[cursor] < level / 100:
            cursor += 1
        if cursor < len(envelope):
            total += envelope[cursor]
    return total / 101


def metrics(rows: list[dict], operating_point: float = 0.25) -> dict:
    if not 0.001 <= operating_point <= 1:
        raise ValueError("Operating point is outside the captured score range")
    per_class = {}
    for category, label in CLASSES.items():
        scores = [score(rows, category, k / 100, operating_point) for k in range(50, 100, 5)]
        precision, recall, target_count, true, false = scores[0]
        p = true / (true + false) if true + false else 0.0
        r = true / target_count if target_count else 0.0
        curve = [interpolated_ap(points[0], points[1]) for points in scores]
        per_class[label] = {
            "targets": target_count,
            "precision": p,
            "recall": r,
            "f1": 2 * p * r / (p + r) if p + r else 0.0,
            "AP50": curve[0],
            "AP50_95": sum(curve) / len(curve),
            (
                "confusion_at_iou_50_conf_25"
                if operating_point == 0.25
                else "confusion_at_operating_point"
            ): {
                "true_positives": true,
                "false_positives": false,
                "false_negatives": target_count - true,
            },
            "pr_curve_at_iou_50": {"precision": precision, "recall": recall},
        }
    aggregate = {
        key: sum(row[key] for row in per_class.values()) / len(per_class)
        for key in ("precision", "recall", "f1", "AP50", "AP50_95")
    }
    return {"macro": aggregate, "per_class": per_class}


def evaluate_public(
    root: Path,
    model_id: str,
    device: str = "cpu",
    *,
    operating_point: float = 0.25,
    output_id: str | None = None,
    record_model: bool = True,
) -> dict:
    identity = identifier(output_id or f"kitti-independent-{model_id}")
    directory = within(root, Path("artifacts/experiments", identity))
    if directory.exists():
        raise FileExistsError(directory)
    verification = verify_kitti(root)
    path = root / "data/kitti-independent/test-manifest.json"
    dataset = json.loads(path.read_bytes())
    config = DetectionConfig.model_validate(
        {
            "model_id": model_id,
            "kind": "image",
            "extension": "png",
            "classes": list(CLASSES),
            "allow_experimental": True,
            "confidence": 0.001,
            "device": device,
        }
    )
    model, weight, classes = resolve_model(root, config)
    with gpu_lease(root, 0) if device == "cuda" else nullcontext():
        predict, runtime = inference_runtime(root, config, weight, classes)
        rows = []
        began = perf_counter()
        for row in dataset["assets"]:
            image, info = image_inputs(within(root, Path(row["path"])), row["sha256"])
            rows.append(row | {"predictions": predict(image, info.width, info.height)})
        duration = perf_counter() - began
    report = {
        "id": identity,
        "created_at": now(),
        "model": model.id,
        "checkpoint_sha256": model.weight_sha256,
        "checkpoint_bytes": weight.stat().st_size,
        "lifecycle": model.status,
        "manifest_sha256": verification["manifest_sha256"],
        "test_images": len(rows),
        "runtime": runtime,
        "elapsed_seconds": duration,
        "images_per_second_end_to_end": len(rows) / duration,
        "config": config.model_dump(),
        "operating_confidence": operating_point,
        "limits": [
            "Two-class Hodos public test panel. Uses published KITTI boxes.",
            "Class-wise IoU matching with DontCare, Van, Tram and Misc ignore zones. "
            "Includes all box sizes. Scores are separate from the KITTI leaderboard.",
        ],
        **metrics(rows, operating_point),
    }
    directory.mkdir(parents=True, exist_ok=False)
    write_json(directory / "evaluation.json", report)
    write_json(
        directory / "predictions.json",
        [
            {"id": row["id"], "predictions": [det.model_dump() for det in row["predictions"]]}
            for row in rows
        ],
    )
    if record_model and model.status == "trained":
        model.status = "evaluated"
        model.evaluation_status = "evaluated"
        Registry(root).put("models", model)
    return {key: value for key, value in report.items() if key != "per_class"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    args = parser.parse_args()
    print(json.dumps(evaluate_public(workspace(), args.model, args.device), indent=2))
