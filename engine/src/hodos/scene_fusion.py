"""Same-frame object matching and projection of semantic evidence."""

import base64
import io
from collections import Counter
from dataclasses import dataclass
from math import ceil, floor
from statistics import median
from typing import Literal

from PIL import Image

from hodos.detection_types import Box, Detection, SemanticLayer
from hodos.scene_types import (
    FrameIdentity,
    LinkedObject,
    MaskValidity,
    SceneConfig,
    SurfaceEvidence,
)
from hodos.semantic_data import IGNORE, SUPPORTED


@dataclass(frozen=True)
class ObjectOutput:
    frame: FrameIdentity
    boxes: list[Detection]


def box_iou(a: Box, b: Box) -> float:
    intersection = max(0, min(a.x2, b.x2) - max(a.x1, b.x1)) * max(
        0, min(a.y2, b.y2) - max(a.y1, b.y1)
    )
    union = (a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - intersection
    return intersection / union


def associate(
    frame: FrameIdentity,
    instance: ObjectOutput | None,
    detector: ObjectOutput | None,
    config: SceneConfig,
) -> list[tuple[Detection, LinkedObject]]:
    if any(output is not None and output.frame != frame for output in (instance, detector)):
        raise ValueError("Cannot associate object predictions from another frame")
    primary = instance.boxes if instance is not None else []
    secondary = detector.boxes if detector is not None else []
    result = [
        (
            item,
            LinkedObject(id=i + 1, primary="instance", origin_index=i, association="single_source"),
        )
        for i, item in enumerate(primary)
    ]
    instance_links: set[int] = set()
    same_class = {}
    conflicts = {}
    for j, item in enumerate(secondary):
        matching = [
            (box_iou(base.box, item.box), i)
            for i, base in enumerate(primary)
            if min(base.box.x2, item.box.x2) > max(base.box.x1, item.box.x1)
            and min(base.box.y2, item.box.y2) > max(base.box.y1, item.box.y1)
        ]
        same_class[j] = sorted(
            [
                (overlap, i)
                for overlap, i in matching
                if overlap >= config.association_iou
                and primary[i].canonical_id == item.canonical_id
            ],
            key=lambda pair: (-pair[0], pair[1]),
        )
        conflicts[j] = sorted(
            [
                (overlap, i)
                for overlap, i in matching
                if overlap >= 0.75 and primary[i].canonical_id != item.canonical_id
            ],
            key=lambda pair: (-pair[0], pair[1]),
        )
    # Strongest evidence wins first. Close alternatives and duplicate boxes remain traceable.
    for j in sorted(
        range(len(secondary)), key=lambda k: (-same_class[k][0][0] if same_class[k] else 0, k)
    ):
        item = secondary[j]
        candidates = same_class[j]
        if candidates:
            overlap, i = candidates[0]
            alternatives = [
                (other, offset)
                for other, offset in candidates
                if overlap - other <= config.ambiguity_margin
            ]
            reused = i in instance_links
            instance_links.add(i)
            for score, offset in alternatives:
                linked = result[offset][1]
                linked.linked_indices.append(j)
                linked.detector_scores.append(item.confidence)
                linked.detector_classes.append(item.canonical_id)
                linked.overlaps.append(score)
                if reused or len(alternatives) > 1 or linked.association != "single_source":
                    linked.association = "ambiguous"
                else:
                    linked.association = "matched"
        elif conflicts[j]:
            score, offset = conflicts[j][0]
            linked = result[offset][1]
            linked.association = "conflicting"
            linked.linked_indices.append(j)
            linked.detector_scores.append(item.confidence)
            linked.detector_classes.append(item.canonical_id)
            linked.overlaps.append(score)
        else:
            result.append(
                (
                    item,
                    LinkedObject(
                        id=len(result) + 1,
                        primary="detector",
                        origin_index=j,
                        association="single_source",
                    ),
                )
            )
    return result


def ground_contact(item: Detection) -> tuple[float, float, Literal["mask_base", "box_base"]]:
    points = [point for ring in item.mask or [] for point in ring]
    box = item.box
    if points:
        bottom = max(y for _, y in points)
        band = max(1, (box.y2 - box.y1) * 0.08)
        base = [(x, y) for x, y in points if y >= bottom - band]
        return float(median(x for x, _ in base)), float(median(y for _, y in base)), "mask_base"
    return (box.x1 + box.x2) / 2, box.y2, "box_base"


class SurfaceGrid:
    def __init__(self, layer: SemanticLayer, validity: MaskValidity):
        with Image.open(io.BytesIO(base64.b64decode(layer.data, validate=True))) as image:
            if (
                image.format != "PNG"
                or image.mode != "P"
                or image.size != (layer.width, layer.height)
                or max(image.size) > 1024
            ):
                raise ValueError("Invalid indexed semantic grid")
            self.grid = image.copy()
        self.validity = validity

    def sample(
        self, frame: FrameIdentity, box: tuple[float, float, float, float]
    ) -> tuple[Counter[int], float]:
        w, h = self.grid.size
        x1, y1, x2, y2 = box
        a = max(0, min(w - 1, floor(x1 * w / frame.width)))
        b = max(0, min(h - 1, floor(y1 * h / frame.height)))
        c = max(a + 1, min(w, ceil(x2 * w / frame.width)))
        d = max(b + 1, min(h, ceil(y2 * h / frame.height)))
        counts = Counter(self.grid.crop((a, b, c, d)).tobytes())
        for value in tuple(counts):
            if value == IGNORE or value >= len(SUPPORTED):
                del counts[value]
        return counts, sum(counts.values()) / ((c - a) * (d - b))


def surface_evidence(
    frame: FrameIdentity,
    target: Detection,
    peers: list[Detection],
    grid: SurfaceGrid | None,
) -> SurfaceEvidence:
    x, y, method = ground_contact(target)
    half_width = max(frame.width * 0.008, (target.box.x2 - target.box.x1) * 0.26)
    half_height = frame.height * 0.014
    sample = (
        max(0, x - half_width),
        max(0, y - half_height),
        min(frame.width, x + half_width),
        min(frame.height, y + half_height),
    )
    if grid is None:
        return SurfaceEvidence(
            state="unknown",
            sample_box=sample,
            anchor=(x, y),
            anchor_method=method,
            semantic=MaskValidity(status="unavailable"),
            reasons=["semantic_missing"],
        )
    counts, valid = grid.sample(frame, sample)
    reason = []
    if y >= frame.height - half_height or x <= half_width or x >= frame.width - half_width:
        reason.append("contact_clipped")
    if any(
        peer is not target
        and peer.box.x1 < x < peer.box.x2
        and peer.box.y1 < y < peer.box.y2
        and peer.box.y2 > target.box.y2 + half_height
        for peer in peers
    ):
        reason.append("possible_occlusion")
    if grid.validity.status == "aged":
        reason.append("semantic_aged")
    common = counts.most_common(2)
    total = sum(counts.values())
    if not common or valid < 0.5:
        return SurfaceEvidence(
            state="unknown",
            valid_fraction=valid,
            sample_box=sample,
            anchor=(x, y),
            anchor_method=method,
            semantic=grid.validity,
            reasons=[*reason, "insufficient_surface"],
        )
    label, count = common[0]
    share, runner_up = count / total, (common[1][1] / total if len(common) > 1 else 0)
    if share < 0.60 or share - runner_up < 0.18:
        reason.append("mixed_surface")
    return SurfaceEvidence(
        state="uncertain" if reason else "observed",
        label=SUPPORTED[label],
        fraction=share,
        second_fraction=runner_up,
        valid_fraction=valid,
        sample_box=sample,
        anchor=(x, y),
        anchor_method=method,
        semantic=grid.validity,
        reasons=reason,
    )
