"""Rescore 5 Hz and 10 Hz saved tracks on the same 5 Hz frames."""

from collections import Counter

from hodos.detection import original_box
from hodos.detection_types import Detection
from hodos.research import DatasetRecord, Registry, sha256, workspace, write_json
from hodos.tracking_eval import PANEL, tracking_manifest
from hodos.tracking_refinement import OUT, mot_labels, read, sample_rows, video_specs
from hodos.tracking_refinement_metrics import id_scores, identity_metrics

root = workspace()
evidence = root / OUT
sealed = read(evidence / "confirmation-lock.json")["plan"]
candidate = next(name for name in sealed["arms"] if name != "baseline")
if sealed["arms"][candidate] != {"sample_hz": 10}:
    raise ValueError("This diagnostic requires the sealed cadence-only contrast")
specs = video_specs(root, False) | video_specs(root, True)
model = next(key for key in sealed["checkpoints"] if key.endswith("-seg-main"))
report = {}


def project(name, raw, labels, classes):
    rows = {r["frame"]: r for r in sample_rows(raw, 5)}
    results = {}
    for variant in ("baseline", candidate):
        path = evidence / f"tracks-{name}-{variant}.json"
        predictions = read(path)
        associations = {r["frame"]: r["tracks"] for r in predictions["assignments"]}
        if not rows.keys() <= associations.keys():
            raise ValueError("Cadence schedules are not nested")
        frames = []
        for index, row in rows.items():
            detections = [Detection.model_validate(entry) for entry in row["boxes"]]
            lookup = {
                (d.canonical_id, tuple(d.box.model_dump().values()), d.confidence): i
                for i, d in enumerate(detections)
            }
            assigned = {}
            for pred in associations[index]:
                d = Detection.model_validate(pred["detection"])
                assigned[
                    lookup[
                        d.canonical_id, tuple(d.box.model_dump().values()), d.confidence
                    ]
                ] = pred["track"]
            frames.append((index, detections, assigned))
        results[variant] = identity_metrics(frames, labels, classes) | {
            "predictions_sha256": sha256(path)
        }
    return results


for name, spec in specs.items():
    cached = read(evidence / f"cache-{name}-{model}.json")
    truth, _ = mot_labels(
        root, spec[2], cached["source"]["width"], cached["source"]["height"], 0.5
    )
    report[name] = project(name, cached["frames"], truth, [9])

panel = Registry(root).read("datasets", PANEL, DatasetRecord)
videos = read(evidence / "cache-kitti.json")["rows"]
records = tracking_manifest(root, panel)
for sequence in videos:
    truth = {}
    for row in records:
        if row["sequence"] != sequence:
            continue
        targets, ignored = [], []
        for source in row["labels"]:
            box = original_box(source["xyxy"], row["width"], row["height"])
            if box is None:
                continue
            if source["canonical_id"] is None:
                ignored.append(box.model_dump())
            else:
                targets.append(
                    (source["canonical_id"], source["identity"], box.model_dump(), None)
                )
        truth[row["frame"]] = targets, ignored
    report[f"kitti-{sequence}"] = project(
        f"kitti-{sequence}", videos[sequence], truth, [4, 9]
    )

kitti = {}
for variant in ("baseline", candidate):
    totals = Counter()
    for name, rows in report.items():
        if name.startswith("kitti-"):
            totals.update(rows[variant]["counts"])
    kitti[variant] = id_scores(totals)
write_json(
    evidence / "common-cadence.json",
    {
        "confirmation_lock_sha256": sha256(evidence / "confirmation-lock.json"),
        "cadence_hz": 5,
        "results": report,
        "kitti_aggregate": kitti,
    },
)
