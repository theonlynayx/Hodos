"""Prepare real COCO instance masks using the existing licensed image pool."""

import argparse
import hashlib
import json
import os
from collections import Counter, defaultdict
from math import isfinite
from pathlib import Path

from PIL import Image

from hodos.datasets import polygon_area, validate
from hodos.research import (
    DatasetRecord,
    Registry,
    identifier,
    now,
    sha256,
    storage_guard,
    verify_hash,
    within,
    workspace,
    write_json,
)


def mask_polygon(raw, width: int, height: int, issues: Counter) -> list[float] | None:
    if not isinstance(raw, list):
        issues["unsupported_mask"] += 1
        return None
    candidates = []
    for polygon in raw:
        if (
            not isinstance(polygon, list)
            or len(polygon) < 6
            or len(polygon) % 2
            or not all(type(value) in (int, float) and isfinite(value) for value in polygon)
        ):
            issues["invalid_component"] += 1
            continue
        points = [(x / width, y / height) for x, y in zip(polygon[::2], polygon[1::2], strict=True)]
        clipped = [(max(0.0, min(x, 1.0)), max(0.0, min(y, 1.0))) for x, y in points]
        issues["clipped_components"] += int(points != clipped)
        area = polygon_area(clipped)
        if len(set(clipped)) < 3 or area * width * height < 1.0:
            issues["degenerate_component"] += 1
            continue
        candidates.append((area, clipped))
    if not candidates:
        return None
    issues["discarded_smaller_components"] += len(candidates) - 1
    return [value for point in max(candidates, key=lambda pair: pair[0])[1] for value in point]


def prepare_instance(root: Path, key: str, train: int, val: int, seed: int) -> DatasetRecord:
    registry = Registry(root)
    original = registry.read("datasets", "coco2017-road-main", DatasetRecord)
    origin = within(root, Path(original.local_paths["manifest"]))
    verify_hash(origin, original.checksums["manifest"])
    target = within(root, Path("data/prepared", identifier(key)))
    if (registry.directory / "datasets" / f"{key}.json").is_file():
        prior = registry.read("datasets", key, DatasetRecord)
        if prior.provenance.get("selection") != {"train": train, "val": val, "seed": seed}:
            raise ValueError("Use a fresh dataset identifier for a different selection")
        validate(root, prior)
        return prior
    storage_guard(root, 128 * 1024**2)
    if not min(train, val) > 0:
        raise ValueError("Both split targets must be positive")
    source_rows = json.loads(origin.read_bytes())
    classes = {entry.source_id: entry for entry in original.classes}
    manifest, checksums, split_counts, instances, issues = [], {}, {}, {}, Counter()
    hashes = set()
    for split, limit in (("val", val), ("train", train)):
        images, labels = target / "images" / split, target / "labels" / split
        images.mkdir(parents=True, exist_ok=True)
        labels.mkdir(parents=True, exist_ok=True)
        source = root / f"data/coco2017/annotations/instances_{split}2017.json"
        if not source.is_file():
            source = root / f"data/coco2017/annotations/annotations/instances_{split}2017.json"
        source_data = json.loads(source.read_bytes())
        checksums[f"source_{split}"] = sha256(source)
        sample = sorted(
            (row for row in source_rows if row["split"] == split),
            key=lambda row: hashlib.sha256(f"{seed}:{row['key']}".encode()).digest(),
        )
        image_ids = {int(Path(row["image"]).stem) for row in sample}
        dimensions = {
            item["id"]: (item["width"], item["height"])
            for item in source_data["images"]
            if item["id"] in image_ids
        }
        annotations = defaultdict(list)
        for item in source_data["annotations"]:
            if item["image_id"] in image_ids and item["category_id"] in classes:
                annotations[item["image_id"]].append(item)
        del source_data
        count = 0
        split_instances: Counter = Counter()
        for row in sample:
            if count >= limit:
                break
            image = within(origin.parent, Path(row["image"]))
            if not image.is_file():
                issues["missing_image"] += 1
                continue
            digest = verify_hash(image, row["image_sha256"])
            if digest in hashes:
                issues["duplicate_image"] += 1
                continue
            image_id = int(image.stem)
            width, height = dimensions[image_id]
            with Image.open(image) as picture:
                if picture.size != (width, height):
                    raise ValueError("COCO image dimension mismatch")
                picture.verify()
            lines, accepted = [], Counter()
            for annotation in annotations[image_id]:
                if annotation["iscrowd"]:
                    issues["crowd_instances_skipped"] += 1
                    continue
                coordinates = mask_polygon(annotation.get("segmentation"), width, height, issues)
                if coordinates is None:
                    issues["unusable_instances"] += 1
                    continue
                category = classes[annotation["category_id"]]
                lines.append(f"{category.model_id} " + " ".join(f"{x:.9f}" for x in coordinates))
                accepted[category.name] += 1
            if not lines and annotations[image_id]:
                issues["unlabelled_target_images_excluded"] += 1
                continue
            if not lines:
                issues["verified_empty_images"] += 1
            output = images / image.name
            if not output.exists():
                os.link(image, output)
            else:
                verify_hash(output, digest)
            label = labels / f"{output.stem}.txt"
            label.write_text("\n".join(lines), encoding="utf-8")
            manifest.append(row | {"label_sha256": sha256(label)})
            split_instances.update(accepted)
            hashes.add(digest)
            count += 1
        split_counts[split] = count
        instances[split] = dict(split_instances)
    if not all(split_counts.values()):
        raise ValueError("Both splits require usable images")
    files = {"manifest": target / "manifest.json", "config": target / "dataset.yaml"}
    write_json(files["manifest"], manifest)
    write_json(
        files["config"],
        {
            "train": "images/train",
            "val": "images/val",
            "names": [entry.name for entry in original.classes],
        },
    )
    record = original.model_copy(
        update={
            "id": key,
            "name": "COCO 2017 road-object instance masks",
            "task": "segment",
            "annotation_format": "COCO polygons to YOLO instance segmentation",
            "acquired_at": now(),
            "splits": split_counts,
            "local_paths": {
                name: path.relative_to(root).as_posix() for name, path in files.items()
            },
            "checksums": checksums | {name: sha256(path) for name, path in files.items()},
            "provenance": {
                "source_manifest": original.checksums["manifest"],
                "selection": {"train": train, "val": val, "seed": seed},
                "multipart_policy": "largest valid connected polygon by area",
            },
            "statistics": {"class_instances": instances, "issues": dict(issues)},
            "limitations": [
                *original.limitations,
                "Instance parts outside the largest polygon are omitted.",
            ],
        }
    )
    validate(root, record)
    registry.put("datasets", record)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("id")
    parser.add_argument("--train", type=int, required=True)
    parser.add_argument("--val", type=int, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(
        prepare_instance(workspace(), args.id, args.train, args.val, args.seed).model_dump_json(
            indent=2
        )
    )
