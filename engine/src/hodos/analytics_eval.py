"""Score preserved analytics against independently reviewed passage annotations."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from hodos.analytics import Analytics
from hodos.research import sha256, write_json
from hodos.tracking_types import CountEvent, Line


class HumanPassage(BaseModel):
    line: str
    direction: Literal["negative_to_positive", "positive_to_negative"]
    canonical_id: int = Field(ge=0)
    seconds: float = Field(ge=0, allow_inf_nan=False)


class AnnotationPanel(BaseModel):
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_url: str = Field(min_length=1)
    license: str = Field(min_length=1)
    annotation_source: str = Field(min_length=1)
    reviewer: str = Field(min_length=1)
    reviewed_on: str = Field(min_length=1)
    lines: list[Line] = Field(min_length=1)
    duration_seconds: float = Field(gt=0, allow_inf_nan=False)
    events: list[HumanPassage]


def score(report: Analytics, panel: AnnotationPanel, tolerance: float) -> dict:
    if (
        report.source is None
        or report.source.sha256 != panel.source_sha256
        or report.camera_mode != "stationary"
        or panel.lines != report.geometry.lines
        or not 0 < tolerance <= 5
        or any(
            e.seconds > panel.duration_seconds or e.line not in {line.id for line in panel.lines}
            for e in panel.events
        )
    ):
        raise ValueError("Annotation panel and evaluated scene disagree")
    return score_passages(report.passages, panel, report.eligibility["passages"], tolerance) | {
        "source_analysis_id": report.source_analysis_id,
        "limitations": ["small_panel", "duplicates_are_proximity_candidates", *report.limitations],
    }


def score_passages(
    passages: list[CountEvent],
    panel: AnnotationPanel,
    spans: list[tuple[float, float]],
    tolerance: float,
) -> dict:
    groups = defaultdict(lambda: ([], []))
    for event in panel.events:
        groups[event.line, event.direction, event.canonical_id][0].append(event.seconds)
    for event in passages:
        if event.kind == "crossing" and event.seconds <= panel.duration_seconds:
            groups[event.geometry_id, event.direction, event.canonical_id][1].append(event.seconds)
    rows = []
    for (line, direction, label), (actual, predicted) in sorted(groups.items()):
        actual.sort()
        predicted.sort()
        i = j = matched = 0
        unmatched_predictions = []
        matched_times = []
        while i < len(actual) and j < len(predicted):
            delta = predicted[j] - actual[i]
            if abs(delta) <= tolerance:
                matched_times.append(actual[i])
                i += 1
                j += 1
                matched += 1
            elif delta < 0:
                unmatched_predictions.append(predicted[j])
                j += 1
            else:
                i += 1
        unmatched_predictions.extend(predicted[j:])
        duplicates = sum(
            any(abs(p - t) <= tolerance for t in matched_times) for p in unmatched_predictions
        )
        eligible_truth = sum(any(a < t <= b for a, b in spans) for t in actual)
        error = abs(len(actual) - len(predicted))
        rows.append(
            {
                "line": line,
                "direction": direction,
                "canonical_id": label,
                "human_count": len(actual),
                "human_count_in_eligible_time": eligible_truth,
                "predicted_count": len(predicted),
                "matched": matched,
                "missed": len(actual) - matched,
                "unmatched_predictions": len(predicted) - matched,
                "possible_duplicate_predictions": duplicates,
                "absolute_count_error": error,
                "relative_count_error": error / len(actual) if actual else None,
            }
        )
    eligible_seconds = sum(max(0, min(b, panel.duration_seconds) - a) for a, b in spans)
    return {
        "method": "hodos-human-passages-v1",
        "tolerance_seconds": tolerance,
        "ground_truth": panel.model_dump(mode="json"),
        "eligible_seconds": eligible_seconds,
        "coverage": eligible_seconds / panel.duration_seconds,
        "rows": rows,
        "human_count": len(panel.events),
        "predicted_count": sum(row["predicted_count"] for row in rows),
        "missed": sum(row["missed"] for row in rows),
        "unmatched_predictions": sum(row["unmatched_predictions"] for row in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analytics", type=Path)
    parser.add_argument("annotations", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tolerance", type=float, default=1.0)
    args = parser.parse_args()
    report = Analytics.model_validate_json(args.analytics.read_bytes())
    panel = AnnotationPanel.model_validate_json(args.annotations.read_bytes())
    result = score(report, panel, args.tolerance)
    result["analytics_sha256"] = sha256(args.analytics)
    result["annotations_sha256"] = sha256(args.annotations)
    if args.output.exists():
        raise FileExistsError(args.output)
    write_json(args.output, result)
    print(
        json.dumps(
            {key: result[key] for key in ("human_count", "predicted_count", "missed", "coverage")}
        )
    )


if __name__ == "__main__":
    main()
