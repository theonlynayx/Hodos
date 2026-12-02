"""Acquire a bounded KITTI identity panel and evaluate actual ByteTrack output."""

import argparse
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from hodos.datasets import retrieve, safe_zip
from hodos.detection import image_inputs, inference_runtime, original_box, resolve_model
from hodos.detection_types import Box, DetectionConfig
from hodos.independent_eval import area, intersection, iou
from hodos.public_data import KITTI_BASE, LICENCE, RemoteZip, coco_fingerprints, difference_hash
from hodos.research import (
    ClassDefinition,
    DatasetRecord,
    Registry,
    now,
    sha256,
    storage_guard,
    verify_hash,
    workspace,
    write_json,
)
from hodos.tracking import TrackSession

PANEL = "kitti-tracking-heldout"
SOURCE = "https://www.cvlibs.net/datasets/kitti/eval_tracking.php"
IMAGES = KITTI_BASE + "data_tracking_image_2.zip"
LABELS = KITTI_BASE + "data_tracking_label_2.zip"
LABEL_HASH = "6ad1fa0125e3cddcbe4d182e41cd12a854a11b0c733b26c706595f6db5c254e0"
SEQUENCES = {"0012": 78, "0014": 70}
TARGET = {"Car": 4, "Pedestrian": 9}


def decode_tracking(labels: bytes, frames: int) -> dict[int, list[dict]]:
    rows = defaultdict(list)
    for line in labels.decode("ascii").splitlines():
        fields = line.split()
        if len(fields) != 17:
            raise ValueError("Invalid KITTI tracking annotation")
        frame, identity, label = int(fields[0]), int(fields[1]), fields[2]
        if frame >= frames or label not in {*TARGET, "DontCare", "Van", "Person_sitting", "Misc"}:
            continue
        rows[frame].append(
            {
                "identity": identity,
                "source_class": label,
                "canonical_id": TARGET.get(label),
                "xyxy": [float(value) for value in fields[6:10]],
            }
        )
    return rows


def acquire_tracking(root: Path) -> DatasetRecord:
    registry = Registry(root)
    if (registry.directory / "datasets" / f"{PANEL}.json").exists():
        return registry.read("datasets", PANEL, DatasetRecord)
    storage_guard(root, 400 * 1024**2)
    base = root / "data/kitti-v04"
    dest = base / "tracking"
    dest.mkdir(parents=True, exist_ok=True)
    archive_labels = base / "data_tracking_label_2.zip"
    retrieve(LABELS, archive_labels, 2_259_128, 2_259_128)
    verify_hash(archive_labels, LABEL_HASH)
    known, fingerprints, compared = coco_fingerprints(root, dest)
    with ZipFile(archive_labels) as bundle:
        safe_zip(bundle)
        labels = {
            key: decode_tracking(bundle.read(f"training/label_02/{key}.txt"), length)
            for key, length in SEQUENCES.items()
        }

    def grab(shard):
        result = []
        with RemoteZip(IMAGES, 15_813_146_295) as remote, ZipFile(remote) as archive:
            for sequence, frame in shard:
                member = f"training/image_02/{sequence}/{frame:06}.png"
                path = dest / f"{sequence}-{frame:06}.png"
                if not path.is_file():
                    contents = archive.read(member)
                    staged = path.with_suffix(".part")
                    staged.write_bytes(contents)
                    staged.replace(path)
                digest = sha256(path)
                with Image.open(path) as image:
                    dhash = difference_hash(image)
                    width, height = image.size
                if digest in known or any(
                    (dhash ^ reference).bit_count() <= 4 for reference in fingerprints
                ):
                    raise ValueError("Tracking image may overlap with Hodos training or validation")
                result.append(
                    {
                        "id": f"{sequence}-{frame:06}",
                        "sequence": sequence,
                        "frame": frame,
                        "path": path.relative_to(root).as_posix(),
                        "sha256": digest,
                        "width": width,
                        "height": height,
                        "labels": labels[sequence].get(frame, []),
                        "source": IMAGES,
                        "archive_member": member,
                        "acquired_at": now(),
                        "license": LICENCE,
                        "use": "Independent tracking evaluation",
                    }
                )
            return result, remote.etag, remote.transferred

    keys = [(sequence, frame) for sequence, length in SEQUENCES.items() for frame in range(length)]
    with ThreadPoolExecutor(max_workers=8) as workers:
        parts = list(workers.map(grab, [keys[i : i + 20] for i in range(0, len(keys), 20)]))
    etags = {tag for _, tag, _ in parts}
    if len(etags) != 1:
        raise ValueError("Provider tracking archive changed during acquisition")
    items = [entry for part, _, _ in parts for entry in part]
    manifest = dest / "manifest.json"
    write_json(manifest, items)
    record = DatasetRecord(
        id=PANEL,
        name="KITTI sequence identity panel",
        version="2012",
        official_source=SOURCE,
        acquisition_source=IMAGES,
        license=LICENCE,
        restrictions="Attribution, noncommercial use and share-alike for adaptations",
        acquired_at=now(),
        local_paths={"manifest": manifest.relative_to(root).as_posix()},
        checksums={"manifest": sha256(manifest), "labels": LABEL_HASH},
        annotation_format="KITTI identity and 2D box labels",
        task="detect",
        classes=[
            ClassDefinition(canonical_id=4, model_id=0, name="car", source_name="Car"),
            ClassDefinition(canonical_id=9, model_id=1, name="person", source_name="Pedestrian"),
        ],
        splits={"test": len(items)},
        status="validated",
        limitations=[
            "Moving-camera sequence windows. Scope covers Car and Pedestrian labels only.",
            "Hodos COCO person predictions are scored against the narrower KITTI Pedestrian class.",
            "Metrics are for a separate Hodos panel and protocol.",
        ],
        provenance={
            "labels_source": LABELS,
            "image_archive_etag": next(iter(etags)),
            "range_bytes": sum(count for _, _, count in parts),
            "compared_to_coco": compared,
            "credit": (
                "Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago"
            ),
        },
        statistics={"sequences": SEQUENCES},
    )
    registry.put("datasets", record)
    return record


def tracking_manifest(root: Path, registration: DatasetRecord) -> list[dict]:
    manifest = root / registration.local_paths["manifest"]
    verify_hash(manifest, registration.checksums["manifest"])
    rows = json.loads(manifest.read_bytes())
    if len(rows) != registration.splits["test"]:
        raise ValueError("Tracking sample count disagrees with registry")
    for row in rows:
        verify_hash(root / row["path"], row["sha256"])
    return rows


def evaluate_tracking(root: Path, model_id: str) -> dict:
    registry = Registry(root)
    dataset = registry.read("datasets", PANEL, DatasetRecord)
    rows = tracking_manifest(root, dataset)
    config = DetectionConfig(
        model_id=model_id,
        kind="video",
        extension="mp4",
        task="track",
        device="cpu",
        camera_mode="mobile",
        sample_hz=10,
        classes=list(TARGET.values()),
        allow_experimental=True,
    )
    model, weight, classes = resolve_model(root, config)
    predict, runtime = inference_runtime(root, config, weight, classes)
    scipy = import_module("scipy.optimize")
    np = import_module("numpy")
    aggregate = Counter()
    reports = []
    for sequence in SEQUENCES:
        session = TrackSession(config.tracking, "mobile", config.sample_hz)
        gt_instances, pred_instances = Counter(), Counter()
        possible_identity_hits: Counter = Counter()
        last_match = {}
        missed = set()
        switches, fragmentations = 0, 0
        for row in (row for row in rows if row["sequence"] == sequence):
            pixels, _ = image_inputs(root / row["path"], row["sha256"])
            predictions = predict(pixels, pixels.width, pixels.height)
            assigned = session.update(
                predictions,
                pixels.width,
                pixels.height,
                row["frame"],
                row["frame"] / 10,
            )
            targets, ignored = [], []
            for item in row["labels"]:
                box = original_box(item["xyxy"], pixels.width, pixels.height)
                if box is None:
                    continue
                if item["canonical_id"] is None:
                    ignored.append(box)
                else:
                    targets.append(((item["canonical_id"], item["identity"]), box))
            proposals: list[tuple[int, int, Box]] = []
            for index, identity in assigned.items():
                det = predictions[index]
                if any(
                    category == det.canonical_id and iou(box, det.box) >= 0.5
                    for (category, _), box in targets
                ) or not any(
                    intersection(region, det.box) / area(det.box) >= 0.5 for region in ignored
                ):
                    proposals.append((det.canonical_id, identity, det.box))
            overlaps = np.zeros((len(targets), len(proposals)), dtype=float)
            for i, (key, truth) in enumerate(targets):
                gt_instances[key] += 1
                for j, (category, identity, prediction) in enumerate(proposals):
                    overlap = iou(truth, prediction) if key[0] == category else 0
                    if overlap >= 0.5:
                        overlaps[i, j] = overlap
                        possible_identity_hits[key, identity] += 1
            pred_instances.update(identity for _, identity, _ in proposals)
            indices = scipy.linear_sum_assignment(overlaps, maximize=True)
            matched = {
                targets[i][0]: proposals[j][1]
                for i, j in zip(*indices, strict=True)
                if overlaps[i, j] >= 0.5
            }
            for key, _ in targets:
                if key in matched:
                    switches += int(key in last_match and last_match[key] != matched[key])
                    fragmentations += int(key in missed)
                    last_match[key] = matched[key]
                    missed.discard(key)
                elif key in last_match:
                    missed.add(key)
        truth_keys, prediction_keys = list(gt_instances), list(pred_instances)
        hits = np.array(
            [
                [possible_identity_hits[key, identity] for identity in prediction_keys]
                for key in truth_keys
            ],
            dtype=int,
        ).reshape(len(truth_keys), len(prediction_keys))
        assignment = scipy.linear_sum_assignment(hits, maximize=True)
        idtp = int(hits[assignment].sum())
        idfp = sum(pred_instances.values()) - idtp
        idfn = sum(gt_instances.values()) - idtp
        values = {
            "idtp": idtp,
            "idfp": idfp,
            "idfn": idfn,
            "id_switches": switches,
            "fragmentations": fragmentations,
            "truth_tracks": len(truth_keys),
            "predicted_tracks": len(prediction_keys),
            "absolute_unique_count_error": abs(len(truth_keys) - len(prediction_keys)),
        }
        aggregate.update(values)
        reports.append({"sequence": sequence, "frames": SEQUENCES[sequence], **values})
        session.finish("evaluation_window_end")
    total = 2 * aggregate["idtp"] + aggregate["idfp"] + aggregate["idfn"]
    report = {
        "model_id": model_id,
        "checkpoint_sha256": model.weight_sha256,
        "dataset": PANEL,
        "manifest_sha256": dataset.checksums["manifest"],
        "configuration": config.model_dump(),
        "runtime": runtime,
        "metrics": dict(aggregate) | {"idf1": 2 * aggregate["idtp"] / total if total else 0},
        "sequences": reports,
        "created_at": now(),
        "protocol": [
            "Same-class IoU >= 0.5 and all annotated sizes.",
            "Global identity matching uses valid IoU pairs across frames.",
            "Unmatched detections in ignore regions are dropped at 0.5 overlap of prediction area.",
            "Counting error measures unique IDs on mobile footage.",
        ],
    }
    write_json(root / f"artifacts/experiments/{PANEL}-{model_id}/evaluation.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("acquire", "evaluate"))
    parser.add_argument("--model", default="coco2017-yolo11n-main")
    args = parser.parse_args()
    result = (
        acquire_tracking(workspace()).model_dump()
        if args.action == "acquire"
        else evaluate_tracking(workspace(), args.model)
    )
    print(json.dumps(result, indent=2))
