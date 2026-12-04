"""Replay frozen COCO detections at explicit operating points and box sizes."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from hodos.independent_eval import interpolated_ap
from hodos.research import now, sha256, workspace, write_json
from hodos.training import TrainingConfig, evaluate

INCUMBENT = "coco2017-yolo11n-v05-lower-lr"
CANDIDATE = "coco2017-yolo11n-v0101-enriched"
REFERENCE = "yolo11n-upstream"
RUNS = {
    REFERENCE: "v0101-reference-dev",
    INCUMBENT: "v0101-incumbent-dev",
    CANDIDATE: "v0101-candidate-dev",
}
THRESHOLDS = (0.10, 0.15, 0.20, 0.25, 0.35, 0.50)
IOU_GRID = tuple(n / 100 for n in range(50, 100, 5))
AREA = {"all": (0, np.inf), "small": (0, 32**2), "medium": (32**2, 96**2), "large": (96**2, np.inf)}
MIN_TARGETS = 50
MINORITY = {"bicycle", "motorcycle", "traffic_light"}


@dataclass(frozen=True)
class Match:
    score: float
    target: int | None
    ignored: bool
    prediction: int


def box_area(boxes):
    return np.prod(np.maximum(0, boxes[:, 2:] - boxes[:, :2]), axis=1)


def overlap(a, b):
    origin = np.maximum(a[:, None, :2], b[None, :, :2])
    extent = np.minimum(a[:, None, 2:], b[None, :, 2:])
    intersection = np.prod(np.maximum(0, extent - origin), axis=2)
    union = box_area(a)[:, None] + box_area(b)[None, :] - intersection
    return np.divide(intersection, union, out=np.zeros_like(intersection), where=union > 0)


class ImageClass:
    def __init__(self, targets: list[list[float]], predictions: list[list[float]]):
        self.targets = np.asarray(targets, dtype=float).reshape(-1, 4)
        self.predictions = np.asarray(
            sorted(predictions, key=lambda row: -row[0]), dtype=float
        ).reshape(-1, 5)
        self.iou = overlap(self.predictions[:, 1:], self.targets)
        self.pred_area = box_area(self.predictions[:, 1:])
        self.true_area = box_area(self.targets)

    def match(self, lower: float, upper: float, threshold: float):
        eligible = (self.true_area >= lower) & (self.true_area < upper)
        claimed = np.zeros(len(self.targets), dtype=bool)
        matches = []
        for index, score in enumerate(self.predictions[:, 0]):
            overlaps = self.iou[index]
            valid = (overlaps >= threshold) & ~claimed
            preferred = valid & eligible
            choices = np.flatnonzero(preferred if preferred.any() else valid)
            if len(choices):
                target = int(choices[np.argmax(overlaps[choices])])
                claimed[target] = True
                matches.append(Match(float(score), target, not eligible[target], index))
            else:
                matches.append(
                    Match(float(score), None, not lower <= self.pred_area[index] < upper, index)
                )
        return int(eligible.sum()), matches


def tally(matches, count: int, confidence: float) -> dict:
    selected = [row for row in matches if not row.ignored and row.score >= confidence]
    hits = sum(row.target is not None for row in selected)
    false = len(selected) - hits
    precision = hits / len(selected) if selected else None
    recall = hits / count if count else None
    return {
        "targets": count,
        "tp": hits,
        "fp": false,
        "fn": count - hits,
        "precision": precision,
        "recall": recall,
        "f1": 2 * hits / (2 * hits + false + count - hits) if count or false else None,
    }


def average_precision(matches, count: int) -> float | None:
    if not count:
        return None
    positive = np.asarray(
        [
            row.target is not None
            for row in sorted(matches, key=lambda row: -row.score)
            if not row.ignored
        ]
    )
    cumulative = np.cumsum(positive)
    return interpolated_ap(
        (cumulative / np.arange(1, len(cumulative) + 1)).tolist(), (cumulative / count).tolist()
    )


def cases(images, category: int, grouped):
    failures = []
    for image in images:
        key = image["image_id"]
        sample = grouped[key]
        _, matches = sample.match(0, np.inf, 0.50)
        paired = {item.target for item in matches if item.score >= 0.25 and not item.ignored}
        other = np.asarray(
            [row[2:] for row in image["predictions"] if row[0] != category and row[1] >= 0.25],
            dtype=float,
        ).reshape(-1, 4)
        others = overlap(other, sample.targets)
        for index, box in enumerate(sample.targets):
            if index in paired:
                continue
            matches_at_score = sample.iou[sample.predictions[:, 0] >= 0.25, index]
            best = float(matches_at_score.max(initial=0))
            low = float(sample.iou[:, index].max(initial=0))
            wrong = float(others[:, index].max(initial=0))
            reason = (
                "competing_same_class_match"
                if best >= 0.50
                else "score_below_operating_point"
                if low >= 0.50
                else "overlapping_wrong_class"
                if wrong >= 0.50
                else "limited_localization_overlap"
                if low >= 0.25
                else "no_same_class_box_at_iou_25"
            )
            failures.append(
                {
                    "image_id": key,
                    "xyxy": box.tolist(),
                    "reason": reason,
                    "best_retained_iou": best,
                    "best_low_threshold_iou": low,
                    "best_wrong_class_iou": wrong,
                }
            )
    return failures


def analysis(payload: dict):
    images = sorted(payload["images"], key=lambda row: row["image_id"])
    by_class = {}
    all_failures = {}
    for category, name in enumerate(payload["class_order"]):
        grouped = {
            image["image_id"]: ImageClass(
                [row[1:] for row in image["targets"] if row[0] == category],
                [row[1:] for row in image["predictions"] if row[0] == category],
            )
            for image in images
        }
        sizes = {}
        for size, (lo, hi) in AREA.items():
            operating = {}
            aps = []
            per_image = {}
            for iou in IOU_GRID:
                result = {key: sample.match(lo, hi, iou) for key, sample in grouped.items()}
                count = sum(value[0] for value in result.values())
                matches = [row for _, rows in result.values() for row in rows]
                aps.append(average_precision(matches, count))
                if iou == 0.50:
                    for threshold in THRESHOLDS:
                        operating[str(threshold)] = tally(matches, count, threshold)
                    if size == "all":
                        per_image = {
                            key: [tally(rows, n, threshold) for threshold in THRESHOLDS]
                            for key, (n, rows) in result.items()
                        }
            measured = [ap for ap in aps if ap is not None]
            sizes[size] = {
                "AP50": aps[0],
                "AP50_95": sum(measured) / len(measured) if measured else None,
                "operating_points": operating,
                **({"per_image": per_image} if size == "all" else {}),
            }
        by_class[name] = sizes
        if name in {"person", *MINORITY}:
            all_failures[name] = cases(images, category, grouped)
    macro_size = {}
    for size in AREA:
        macro_size[size] = {
            key: float(np.mean(values))
            if (
                values := [
                    row[size][key] for row in by_class.values() if row[size][key] is not None
                ]
            )
            else None
            for key in ("AP50", "AP50_95")
        }
    return {
        "by_class": by_class,
        "macro_by_size": macro_size,
        "misses_at_conf_25_iou_50": {key: value for key, value in all_failures.items()},
    }


def paired_interval(a, b, before: float, after: float):
    keys = sorted(a["per_image"])
    if keys != sorted(b["per_image"]):
        raise ValueError("Independent samples cannot be used for paired intervals")
    first, second = THRESHOLDS.index(before), THRESHOLDS.index(after)
    arr = np.asarray(
        [
            [
                a["per_image"][k][first]["tp"],
                b["per_image"][k][second]["tp"],
                a["per_image"][k][first]["targets"],
            ]
            for k in keys
        ]
    )
    if not np.array_equal(arr[:, 2], [b["per_image"][k][second]["targets"] for k in keys]):
        raise ValueError("Paired target denominators changed")
    groups = np.random.default_rng(42).integers(len(keys), size=(2000, len(keys)))
    resampled = arr[groups].sum(axis=1)
    supported = resampled[:, 2] > 0
    delta = (resampled[supported, 1] - resampled[supported, 0]) / resampled[supported, 2]
    return np.quantile(delta, [0.025, 0.975]).tolist() if len(delta) else None


def acceptable(row: dict, recall_margin: float = -0.02):
    return (
        row["precision_delta"] is not None
        and row["precision_delta"] >= -0.02
        and row["recall_delta"] is not None
        and row["recall_delta"] >= recall_margin
    )


def selection(baseline: dict, other: dict):
    result = []
    for point in THRESHOLDS:
        changes = {}
        for name, sizes in baseline["by_class"].items():
            old = sizes["all"]["operating_points"]["0.25"]
            new = other["by_class"][name]["all"]["operating_points"][str(point)]
            if old["targets"] != new["targets"]:
                raise ValueError(f"Frozen development support changed for {name}")
            changes[name] = {
                "targets": old["targets"],
                "precision_delta": new["precision"] - old["precision"]
                if old["precision"] is not None and new["precision"] is not None
                else None,
                "recall_delta": new["recall"] - old["recall"]
                if old["recall"] is not None and new["recall"] is not None
                else None,
            }

        minorities = sorted(
            key
            for key in MINORITY
            if changes[key]["targets"] >= MIN_TARGETS and acceptable(changes[key], 0.03)
        )
        guards = [
            key
            for key, row in changes.items()
            if row["targets"] >= MIN_TARGETS and not acceptable(row)
        ]
        passes = acceptable(changes["person"], 0.03) and bool(minorities) and not guards
        intervals = (
            {
                key: paired_interval(
                    baseline["by_class"][key]["all"], other["by_class"][key]["all"], 0.25, point
                )
                for key in ["person", *minorities]
            }
            if passes
            else {}
        )
        confirmed = (
            passes
            and intervals["person"] is not None
            and intervals["person"][0] > 0
            and any(
                interval is not None and interval[0] > 0
                for key in minorities
                if (interval := intervals[key])
            )
        )
        result.append(
            {
                "confidence": point,
                "changes": changes,
                "minorities": minorities,
                "guardrail_failures": guards,
                "point_criteria_met": passes,
                "paired_recall_intervals": intervals,
                "development_eligible": confirmed,
            }
        )
    return result


def run(root: Path, model: str):
    key = RUNS[model]
    config = TrainingConfig.model_validate_json(
        (root / "configs/yolo11n-v05-lower-lr-eval.json").read_bytes()
    )
    record = evaluate(
        root,
        config.model_copy(update={"id": key}),
        model,
        save_detections=True,
        record_model=model == CANDIDATE,
    )
    print(json.dumps({"id": record.id, "metrics": record.metrics}))


def compare(root: Path, models: list[str]):
    directory = root / "artifacts/refinement/v0.10.1"
    output = directory / (
        "development-final.json" if CANDIDATE in models else "development-baseline.json"
    )
    if output.exists():
        raise FileExistsError(output)
    evaluated, evidence = {}, {}
    canonical = None
    for model in models:
        run_dir = root / "artifacts/experiments" / RUNS[model]
        path = run_dir / "detections.json"
        payload = json.loads(path.read_bytes())
        identity = {
            "manifest": payload["manifest_sha256"],
            "classes": payload["class_order"],
            "protocol": payload["protocol"],
            "samples": {
                row["image_id"]: (row["image_sha256"], row["targets"]) for row in payload["images"]
            },
        }
        if canonical is not None and canonical != identity:
            raise ValueError("Capture provenance differs across validation runs")
        canonical = identity
        evaluated[model] = analysis(payload)
        evidence[model] = {
            "detections_sha256": sha256(path),
            "checkpoint_sha256": payload["checkpoint_sha256"],
            "vendor": json.loads((run_dir / "evaluation.json").read_bytes()),
        }
    decisions = {
        model: selection(evaluated[INCUMBENT], evaluated[model])
        for model in models
        if model != REFERENCE
    }
    candidate = [row for row in decisions.get(CANDIDATE, []) if row["development_eligible"]]
    choice = max(
        candidate,
        key=lambda row: (row["changes"]["person"]["recall_delta"], -abs(row["confidence"] - 0.25)),
        default=None,
    )
    write_json(
        output,
        {
            "created_at": now(),
            "development_only": True,
            "protocol": "greedy-per-class-101-point-original-box-area-v1",
            "operating_iou": 0.50,
            "incumbent_confidence": 0.25,
            "minimum_claimed_targets": MIN_TARGETS,
            "models": evidence,
            "diagnostics": evaluated,
            "comparisons": decisions,
            "candidate_nominated": choice is not None,
            "candidate_confirmation_confidence": choice["confidence"] if choice else 0.25,
            "confirmation_reason": "eligible_candidate"
            if choice
            else "locked_descriptive_negative_control",
        },
    )
    print(json.dumps({"path": str(output), "candidate_nominated": choice is not None}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["run", "baseline", "compare"])
    parser.add_argument("--model", choices=RUNS)
    args = parser.parse_args()
    if args.operation == "run":
        if not args.model:
            parser.error("--model is required for run")
        run(workspace(), args.model)
    else:
        models = [REFERENCE, INCUMBENT]
        if args.operation == "compare":
            models.append(CANDIDATE)
        compare(workspace(), models)
