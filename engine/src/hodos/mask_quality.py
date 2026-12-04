"""Deterministic original-grid diagnostics for instance masks."""

import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

from hodos.detection_refinement_eval import AREA, IOU_GRID, ImageClass, average_precision, tally
from hodos.detection_types import InstanceRaster
from hodos.instance_masks import decode_raster, mask_contours, mask_raster


def topology(mask):
    parts = cv2.connectedComponents(mask, connectivity=8)[0] - 1
    background = np.pad(1 - mask, 1, constant_values=1)
    holes = cv2.connectedComponents(background, connectivity=4)[0] - 2
    return parts, holes


def boundary_f1(prediction, truth, tolerance: int = 2):
    kernel = np.ones((3, 3), dtype=np.uint8)
    edges = [
        mask ^ cv2.erode(mask, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        for mask in (prediction, truth)
    ]
    if not edges[0].any() or not edges[1].any():
        return None
    hits = []
    for a, b in (edges, edges[::-1]):
        distance = cv2.distanceTransform(1 - b, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        hits.append(float(np.mean(distance[a > 0] <= tolerance)))
    return 2 * hits[0] * hits[1] / sum(hits) if sum(hits) else 0.0


def cocoruns(counts):
    """Decode the publisher's signed, delta-coded run lengths."""
    if isinstance(counts, list):
        return counts
    decoded = []
    index = 0
    while index < len(counts):
        value = shift = 0
        while True:
            code = ord(counts[index]) - 48
            index += 1
            value |= (code & 31) << shift
            shift += 5
            if not code & 32:
                if code & 16:
                    value -= 1 << shift
                break
        if len(decoded) > 2:
            value += decoded[-2]
        decoded.append(value)
    return decoded


def polygon_mask(polygons, shape: tuple[int, int], scale=None):
    mask = np.zeros(shape, dtype="uint8")
    for polygon in polygons:
        points = np.asarray(polygon, dtype=float).reshape(-1, 2)
        if scale is not None:
            points *= scale
        if len(points) >= 3:
            # Pixel centers define the research raster. Union each same-instance polygon.
            coordinates = np.rint((points - 0.5) * 256).astype("int32")
            cv2.fillPoly(mask, [coordinates], 1, shift=8)
    return mask


def source_mask(segmentation, shape: tuple[int, int]):
    if isinstance(segmentation, list):
        return polygon_mask(segmentation, shape)
    counts = cocoruns(segmentation["counts"])
    if tuple(segmentation["size"]) != shape or sum(counts) != np.prod(shape) or min(counts) < 0:
        raise ValueError("Invalid COCO mask RLE")
    return np.repeat(np.arange(len(counts)) % 2, counts).reshape(shape, order="F").astype("uint8")


def rendered(raw, shape: tuple[int, int]):
    grid = decode_raster(InstanceRaster.model_validate(raw))
    return cv2.resize(grid, (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST_EXACT)


def box_from_mask(mask):
    x, y, w, h = cv2.boundingRect(mask)
    return [x, y, x + w, y + h]


def region_overlap(a, b, left_box, right_box) -> int:
    x0, y0 = max(left_box[0], right_box[0]), max(left_box[1], right_box[1])
    x1, y1 = min(left_box[2], right_box[2]), min(left_box[3], right_box[3])
    if x1 <= x0 or y1 <= y0:
        return 0
    return int(np.count_nonzero(a[y0:y1, x0:x1] & b[y0:y1, x0:x1]))


def compare_samples(samples, classes: list[str], *, audit_legacy: bool = False):
    """Score box and mask matches on one closed set with class-scoped ignore regions."""
    entries = {}
    examples = {}
    geometry = Counter()
    for key, truth, predicted in samples:
        for category, name in enumerate(classes):
            annotations = [row for row in truth if row[0] == category and not row[3]]
            ignores = [row for row in truth if row[0] == category and row[3]]
            output = sorted([row for row in predicted if row[0] == category], key=lambda r: -r[1])
            target_masks = [row[2] for row in annotations]
            masks = [row[3] for row in output]
            mask_regions = [box_from_mask(mask) for mask in masks]
            truth_regions = [box_from_mask(mask) for mask in target_masks]
            ignore_regions = [box_from_mask(row[2]) for row in ignores]
            masks_pixel = [int(np.count_nonzero(mask)) for mask in masks]
            truth_pixel = [int(np.count_nonzero(mask)) for mask in target_masks]
            overlap_scores = np.zeros((len(output), len(annotations)), dtype=float)
            under_ignore = np.zeros(len(output), dtype=bool)
            for i, mask in enumerate(masks):
                if masks_pixel[i]:
                    under_ignore[i] = any(
                        region_overlap(mask, row[2], mask_regions[i], box) * 2 >= masks_pixel[i]
                        for row, box in zip(ignores, ignore_regions, strict=True)
                    )
                    for j, gt in enumerate(target_masks):
                        common = region_overlap(mask, gt, mask_regions[i], truth_regions[j])
                        if common:
                            overlap_scores[i, j] = common / (
                                masks_pixel[i] + truth_pixel[j] - common
                            )
                if audit_legacy and output[i][1] >= 0.25:
                    h, w = mask.shape
                    kernel = output[i][4] if len(output[i]) > 4 else mask
                    old = polygon_mask(mask_contours(kernel, w, h), (h, w))
                    # The historical vertices use display coordinates in the same reference grid.
                    geometry["instances"] += 1
                    if not np.array_equal(old, mask):
                        geometry["legacy_pixel_changes"] += 1
                    exact_parts, exact_holes = topology(mask)
                    old_parts, old_holes = topology(old)
                    geometry["multipart"] += exact_parts > 1
                    geometry["with_holes"] += exact_holes > 0
                    geometry["legacy_different_components"] += old_parts != exact_parts
                    geometry["legacy_different_holes"] += old_holes != exact_holes
                    exact = decode_raster(mask_raster(kernel, kernel.shape[1], kernel.shape[0]))
                    geometry["rle_roundtrip_exact"] += np.array_equal(kernel, exact)
            sample = ImageClass(
                [row[1] for row in annotations], [[row[1], *row[2]] for row in output]
            )
            box_scores = sample.iou
            box_matches = sample.match(0, np.inf, 0.50)[1]
            boxes = {
                match.target
                for match in box_matches
                if match.target is not None and match.score >= 0.25
            }
            sample.iou = overlap_scores
            mask_matches = sample.match(0, np.inf, 0.50)[1]
            selected = [
                match for match in mask_matches if match.target is not None and match.score >= 0.25
            ]
            selected_ids = {match.target for match in selected}
            outcomes = Counter(
                mask_matches=len(selected),
                geometry_misses=len(boxes - selected_ids),
                box_misses=len(annotations) - len(boxes),
                box_matches=len(boxes),
                box_and_mask_matches=len(boxes & selected_ids),
                mask_without_box_match=len(selected_ids - boxes),
            )
            boundaries, ious = [], []
            for match in selected:
                assert match.target is not None
                truth_mask, prediction = target_masks[match.target], masks[match.prediction]
                b = boundary_f1(prediction, truth_mask)
                iou = float(overlap_scores[match.prediction, match.target])
                ious.append(iou)
                if b is not None:
                    boundaries.append(b)
                target_topology, actual_topology = topology(truth_mask), topology(prediction)
                outcomes["matched_target_multipart"] += target_topology[0] > 1
                outcomes["matched_target_holes"] += target_topology[1] > 0
                outcomes["matched_component_agreement"] += target_topology[0] == actual_topology[0]
                outcomes["matched_hole_agreement"] += target_topology[1] == actual_topology[1]
                if iou >= 0.75 and "success" not in examples.get(name, {}):
                    examples.setdefault(name, {})["success"] = {
                        "image": key,
                        "iou": iou,
                        "boundary_f1": b,
                        "box": annotations[match.target][1],
                    }
            misses = boxes - selected_ids
            if misses and "mask_failure_after_box_match" not in examples.get(name, {}):
                index = min(misses)
                examples.setdefault(name, {})["mask_failure_after_box_match"] = {
                    "image": key,
                    "box": annotations[index][1],
                    "best_mask_iou": float(overlap_scores[:, index].max(initial=0)),
                }
            results = {}
            for metric, scores in (("box", box_scores), ("mask", overlap_scores)):
                sample.iou = scores
                for size, (low, high) in AREA.items():
                    for iou in IOU_GRID:
                        n, matches = sample.match(low, high, iou)
                        results[(metric, size, iou)] = (
                            n,
                            [
                                replace(match, ignored=True)
                                if match.target is None and under_ignore[match.prediction]
                                else match
                                for match in matches
                            ],
                        )
            entries.setdefault(name, []).append((results, outcomes, boundaries, ious))
    result = {}
    for name, class_entries in entries.items():
        scores_by_metric = {}
        for metric in ("box", "mask"):
            sizes = {}
            for size in AREA:
                values = []
                report = {}
                for iou in IOU_GRID:
                    comparisons = [row[0][(metric, size, iou)] for row in class_entries]
                    count = sum(n for n, _ in comparisons)
                    pooled = [item for _, matched in comparisons for item in matched]
                    ap = average_precision(pooled, count)
                    if iou == 0.50:
                        report = tally(pooled, count, 0.25) | {"AP50": ap}
                    if ap is not None:
                        values.append(ap)
                report["AP50_95"] = float(np.mean(values)) if values else None
                sizes[size] = report
            scores_by_metric[metric] = sizes
        outcomes: Counter = Counter()
        all_boundaries, all_ious = [], []
        for _, sub, edges, overlaps_matched in class_entries:
            outcomes.update(sub)
            all_boundaries.extend(edges)
            all_ious.extend(overlaps_matched)
        result[name] = {
            "box_sizes": scores_by_metric["box"],
            "sizes": scores_by_metric["mask"],
            "instance_outcomes": dict(outcomes),
            "matched_boundary_count": len(all_boundaries),
            "matched_boundary_f1": float(np.mean(all_boundaries)) if all_boundaries else None,
            "matched_mask_iou": float(np.mean(all_ious)) if all_ious else None,
        }
    macro = {}
    for metric, key in (("box", "box_sizes"), ("mask", "sizes")):
        by_size = {}
        for size in AREA:
            values = [
                row[key][size]["AP50_95"]
                for row in result.values()
                if row[key][size]["AP50_95"] is not None
            ]
            by_size[size] = float(np.mean(values)) if values else None
        macro[f"macro_{metric}_ap50_95_by_size"] = by_size
    return {"classes": result, **macro, "legacy_geometry": dict(geometry), "examples": examples}


def originals(path: Path, keys: set[str], class_ids: dict[int, int]):
    payload = json.loads(path.read_bytes())
    groups = {key: [] for key in keys}
    for row in payload["annotations"]:
        key = str(row["image_id"])
        category = class_ids.get(row["category_id"])
        if key in groups and category is not None:
            groups[key].append((category, row))
    return groups
