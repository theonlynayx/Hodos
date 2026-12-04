"""Deterministic label-blind contact matching and directional passage comparison."""

from collections import Counter
from hashlib import sha256
from math import hypot

from hodos.annotation_types import Panel, PassageMark, Revision, SurfaceMark

CONTACT_TOLERANCE = 0.04
PASSAGE_TOLERANCE = 1.0


def current(panel: Panel, annotator: str) -> list[Revision]:
    newest = {
        entry.id: entry for entry in panel.revisions if entry.observation.annotator == annotator
    }
    return [entry for entry in newest.values() if not entry.observation.withdrawn]


def identity(a: Revision | None, b: Revision | None) -> str:
    key = ":".join(f"{r.id}.{r.revision}" if r else "-" for r in (a, b))
    return sha256(key.encode()).hexdigest()


def contact_distance(a: Revision, b: Revision) -> float | None:
    if a.frame.index != b.frame.index:
        return None
    left, right = a.observation.mark, b.observation.mark
    assert isinstance(left, SurfaceMark) and isinstance(right, SurfaceMark)
    p, q = left.region, right.region
    return hypot((p.x1 + p.x2 - q.x1 - q.x2) / 2, (p.y1 + p.y2 - q.y1 - q.y2) / 2)


def nearest(left, right, distance, tolerance):
    edges = []
    for i, a in enumerate(left):
        for j, b in enumerate(right):
            delta = distance(a, b)
            if delta is not None and delta <= tolerance:
                edges.append((delta, i, j))
    paired_a, paired_b, pairs = set(), set(), []
    for _, i, j in sorted(edges):
        if i not in paired_a and j not in paired_b:
            pairs.append((left[i], right[j]))
            paired_a.add(i)
            paired_b.add(j)
    return (
        pairs,
        [a for i, a in enumerate(left) if i not in paired_a],
        [b for j, b in enumerate(right) if j not in paired_b],
    )


def certain(row: Revision) -> bool:
    return row.observation.state == "certain"


def event_key(row: Revision):
    mark = row.observation.mark
    assert isinstance(mark, PassageMark)
    return mark.line_id, mark.road_user, mark.direction


def label_key(row: Revision):
    mark = row.observation.mark
    return mark.label if isinstance(mark, SurfaceMark) else event_key(row)


def clock_distance(a: Revision, b: Revision) -> float:
    return abs(a.frame.seconds - b.frame.seconds)


def strict_event_pairs(left, right):
    matched = []
    keys = sorted({event_key(row) for row in [*left, *right] if certain(row)})
    for key in keys:
        aa, bb = (
            sorted(
                (r for r in arm if certain(r) and event_key(r) == key),
                key=lambda r: (r.frame.seconds, r.id),
            )
            for arm in (left, right)
        )
        i = j = 0
        while i < len(aa) and j < len(bb):
            diff = aa[i].frame.seconds - bb[j].frame.seconds
            if abs(diff) <= PASSAGE_TOLERANCE:
                matched.append((aa[i], bb[j]))
                i += 1
                j += 1
            elif diff < 0:
                i += 1
            else:
                j += 1
    return matched


def categorical(pairs):
    labels = []
    for a, b in pairs:
        if certain(a) and certain(b):
            ma, mb = a.observation.mark, b.observation.mark
            assert isinstance(ma, SurfaceMark) and isinstance(mb, SurfaceMark)
            labels.append((ma.label, mb.label))
    n = len(labels)
    if not n:
        return {"paired_certain": 0, "raw_agreement": None, "cohen_kappa": None, "confusion": {}}
    confusion = Counter(f"{a}:{b}" for a, b in labels)
    raw = sum(a == b for a, b in labels) / n
    first, second = (Counter(pair[i] for pair in labels) for i in (0, 1))
    chance = sum(first[label] * second[label] for label in first) / n**2
    return {
        "paired_certain": n,
        "raw_agreement": raw,
        "cohen_kappa": (raw - chance) / (1 - chance) if chance < 1 else None,
        "confusion": dict(confusion),
    }


def agreement(panel: Panel):
    a, b = (current(panel, annotator) for annotator in panel.annotators)
    a.sort(key=lambda r: (r.frame.index, r.id))
    b.sort(key=lambda r: (r.frame.index, r.id))
    if panel.task == "surface":
        pairs, left, right = nearest(a, b, contact_distance, CONTACT_TOLERANCE)
        measures = categorical(pairs) | {"contact_tolerance": CONTACT_TOLERANCE}
    else:
        pairs = strict_event_pairs(a, b)
        na, nb = sum(map(certain, a)), sum(map(certain, b))
        pairs_count = len(pairs)
        used_a, used_b = ({t[i].id for t in pairs} for i in (0, 1))
        more, left, right = nearest(
            [r for r in a if r.id not in used_a],
            [r for r in b if r.id not in used_b],
            clock_distance,
            PASSAGE_TOLERANCE,
        )
        pairs.extend(more)
        measures = {
            "strict_matches": pairs_count,
            "first_certain": na,
            "second_certain": nb,
            "event_f1": 2 * pairs_count / (na + nb) if na + nb else None,
            "time_tolerance_seconds": PASSAGE_TOLERANCE,
            "nearby_disagreements": len(more),
        }
    comparison = []
    for first, second in [*pairs, *((x, None) for x in left), *((None, x) for x in right)]:
        same = bool(
            first
            and second
            and first.observation.state == second.observation.state
            and label_key(first) == label_key(second)
        )
        comparison.append(
            {"id": identity(first, second), "first": first, "second": second, "agrees": same}
        )
    return measures | {
        "paired": len(pairs),
        "first_unpaired": len(left),
        "second_unpaired": len(right),
        "disagreements": sum(not r["agrees"] for r in comparison),
    }, comparison
