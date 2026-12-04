"""Tracking diagnostics on aligned, class-scoped human box annotations."""

from collections import Counter, defaultdict
from importlib import import_module

from hodos.detection_types import Box
from hodos.independent_eval import area, intersection, iou


def assignment(overlaps):
    np = import_module("numpy")
    optimize = import_module("scipy.optimize")
    # Reward cardinality before IoU while keeping disallowed links at zero.
    scores = np.where(overlaps >= 0.5, 1 + overlaps / (overlaps.size + 1), 0)
    return [
        (i, j)
        for i, j in zip(*optimize.linear_sum_assignment(scores, maximize=True), strict=True)
        if scores[i, j] > 0
    ]


def identity_metrics(frames, source_labels, classes):
    np = import_module("numpy")
    optimize = import_module("scipy.optimize")
    annotated, tracked, hits = Counter(), Counter(), Counter()
    last, gaps, stats = {}, {}, Counter()
    cases = defaultdict(list)
    by_class = {category: Counter() for category in classes}

    def case(kind, row):
        if len(cases[kind]) < 12:
            cases[kind].append(row)

    for frame, detections, assigned in frames:
        targets, ignored = source_labels.get(frame, ([], []))
        stats["frames"] += 1
        targets = [
            (category, identity, Box.model_validate(box), visible)
            for category, identity, box, visible in targets
        ]
        regions = [Box.model_validate(item) for item in ignored]
        proposals = []
        for index, track in assigned.items():
            det = detections[index]
            if any(
                c == det.canonical_id and iou(box, det.box) >= 0.5 for c, _, box, _ in targets
            ) or not any(
                intersection(region, det.box) / area(det.box) >= 0.5 for region in regions
            ):
                proposals.append((det.canonical_id, track, det.box))
        overlaps = np.zeros((len(targets), len(proposals)))
        for i, (category, truth, box, _) in enumerate(targets):
            annotated[category, truth] += 1
            for j, (predicted_category, track, predicted_box) in enumerate(proposals):
                if category == predicted_category:
                    overlap = iou(box, predicted_box)
                    overlaps[i, j] = overlap
                    if overlap >= 0.5:
                        hits[(category, truth), (category, track)] += 1
        tracked.update((category, track) for category, track, _ in proposals)
        matched = dict(assignment(overlaps))
        for index, (category, identity, box, visibility) in enumerate(targets):
            group = by_class[category]
            group["annotated_boxes"] += 1
            overlap_predictions = sum(c == category and iou(box, b) >= 0.5 for c, _, b in proposals)
            if overlap_predictions > 1:
                group["duplicate_track_candidates"] += overlap_predictions - 1
                case(
                    "duplicate_overlap",
                    {"frame": frame, "truth_id": identity, "tracks": overlap_predictions},
                )
            key = category, identity
            detail = {
                "frame": frame,
                "truth_id": identity,
                "class": category,
                "visibility": visibility,
            }
            available = any(
                d.canonical_id == category and iou(box, d.box) >= 0.5 for d in detections
            )
            if index not in matched:
                label = "assignment_misses" if available else "detector_misses"
                group[label] += 1
                if visibility is not None and visibility < 0.75:
                    group["lower_visibility_misses"] += 1
                case(label, detail)
                if key in last:
                    gaps.setdefault(key, frame)
                continue
            track = proposals[matched[index]][1]
            group["matched_boxes"] += 1
            if key in last and last[key] != track:
                group["id_switches"] += 1
                case("id_switch", detail | {"previous_track": last[key], "track": track})
            if key in gaps:
                group["fragmentations"] += 1
                case("reappearance", detail | {"gap_started_frame": gaps.pop(key), "track": track})
            last[key] = track
    for category, counters in by_class.items():
        truth_keys = [key for key in annotated if key[0] == category]
        pred_keys = [key for key in tracked if key[0] == category]
        cooccurrence = np.array([[hits[t, p] for p in pred_keys] for t in truth_keys], dtype=int)
        cooccurrence = cooccurrence.reshape(len(truth_keys), len(pred_keys))
        idtp = int(cooccurrence[optimize.linear_sum_assignment(cooccurrence, maximize=True)].sum())
        counters.update(
            idtp=idtp,
            idfp=sum(tracked[key] for key in pred_keys) - idtp,
            idfn=sum(annotated[key] for key in truth_keys) - idtp,
            truth_tracks=len(truth_keys),
            predicted_tracks=len(pred_keys),
        )
        stats.update(counters)
    return {
        "counts": dict(stats),
        "per_class": {key: id_scores(counts) for key, counts in by_class.items()},
        "overall": id_scores(stats),
        "examples": dict(cases),
    }


def id_scores(counts):
    tp, fp, fn = (counts.get(key, 0) for key in ("idtp", "idfp", "idfn"))
    return dict(counts) | {
        "idf1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        "id_precision": tp / (tp + fp) if tp + fp else None,
        "id_recall": tp / (tp + fn) if tp + fn else None,
        "matched_box_recall": counts.get("matched_boxes", 0) / counts["annotated_boxes"]
        if counts.get("annotated_boxes")
        else None,
    }
