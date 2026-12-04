"""Prepare the fixed-size COCO composition experiment on a frozen validation split."""

import hashlib
import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageOps

from hodos.datasets import Candidate, acquire_images, coco_candidates, convert, validate, yolo_box
from hodos.public_data import coco_fingerprints, difference_hash
from hodos.research import (
    DatasetRecord,
    Registry,
    now,
    sha256,
    storage_guard,
    verify_hash,
    workspace,
    write_json,
)

BASE = "coco2017-road-main"
DATASET = "coco2017-road-v0101-enriched"
SEED = 42
QUOTAS = {"bicycle": 150, "motorcycle": 150, "traffic_light": 150}
SIZE = 5000
MAX_NEAR = 4


def rank(key: str) -> bytes:
    return hashlib.sha256(f"v0101:{SEED}:{key}".encode()).digest()


def size_group(area: float) -> str:
    return "small" if area < 32**2 else "medium" if area < 96**2 else "large"


def composition(items, classes):
    instances = Counter()
    sizes = {item.name: Counter() for item in classes}
    images = Counter()
    empty = 0
    for item in items:
        present = set()
        if item.width is None or item.height is None:
            raise ValueError("COCO image dimensions are required")
        for index, box in item.boxes:
            values, _ = yolo_box(box, item.width, item.height)
            name = classes[index].name
            present.add(name)
            instances[name] += 1
            sizes[name][size_group(values[2] * item.width * values[3] * item.height)] += 1
        empty += not present
        images.update(present)
    return {
        "instances": dict(instances),
        "images": dict(images),
        "sizes": sizes,
        "empty_images": empty,
    }


def near(value, group):
    return any((value ^ other).bit_count() <= MAX_NEAR for other in group)


def eligible(item: Candidate) -> bool:
    if item.invalid or not item.width or not item.height:
        return False
    try:
        for _, box in item.boxes:
            yolo_box(box, item.width, item.height)
    except ValueError:
        return False
    return True


def prepare(root: Path):
    registry = Registry(root)
    base = registry.read("datasets", BASE, DatasetRecord)
    if (registry.directory / "datasets" / f"{DATASET}.json").is_file():
        existing = registry.read("datasets", DATASET, DatasetRecord)
        validate(root, existing)
        return existing
    storage_guard(root, 3 * 1024**3)
    source = root / "data/coco2017"
    target = root / "data/prepared" / DATASET
    target.mkdir(parents=True, exist_ok=True)
    issues: Counter = Counter()
    annotation = source / "annotations/instances_train2017.json"
    verify_hash(annotation, base.checksums["train"])
    verify_hash(source / "annotations/instances_val2017.json", base.checksums["val"])
    candidates = {
        item.key: item
        for item in coco_candidates(annotation, "train", base.classes, issues)
        if eligible(item)
    }
    original_path = root / base.local_paths["manifest"]
    verify_hash(original_path, base.checksums["manifest"])
    original = json.loads(original_path.read_bytes())
    training = [row for row in original if row["split"] == "train"]
    validation = [row for row in original if row["split"] == "val"]
    if len(training) != SIZE or len(validation) != 857:
        raise ValueError("Unexpected parent split membership")
    original_keys = {row["key"] for row in original}
    _, perceptual, _ = coco_fingerprints(root, root / "data/kitti-independent")
    by_key = dict(zip([row["key"] for row in original], perceptual, strict=True))
    frozen_hashes = [by_key[row["key"]] for row in validation]
    frozen_exact = {row["image_sha256"] for row in validation}
    # Use image identity only. No independent annotations or model scores guide selection.
    frozen_images = json.loads((root / "data/kitti-independent/test-manifest.json").read_bytes())[
        "assets"
    ]
    frozen_exact.update(row["sha256"] for row in frozen_images)
    frozen_hashes.extend(row["dhash"] for row in frozen_images)

    names = {entry.name: entry.model_id for entry in base.classes}
    person = names["person"]

    def labels(item):
        return {i for i, _ in item.boxes}

    baseline_training = [candidates[row["key"]] for row in training]
    screened = set()
    exact_screened = set()
    for row in training:
        value = by_key[row["key"]]
        if row["image_sha256"] in frozen_exact or near(value, frozen_hashes):
            screened.add(row["key"])
            if row["image_sha256"] in frozen_exact:
                exact_screened.add(row["key"])
    removal_order = sorted(
        (
            item
            for item in baseline_training
            if item.key not in screened and labels(item) == {person}
        ),
        key=lambda item: (len(item.boxes), rank(item.key)),
    )
    if len(screened) > sum(QUOTAS.values()):
        raise ValueError("Leakage screening exceeds the planned replacement budget")
    removed = screened | {
        item.key for item in removal_order[: sum(QUOTAS.values()) - len(screened)]
    }
    survivors = {row["key"]: row for row in training if row["key"] not in removed}
    exact = frozen_exact | {row["image_sha256"] for row in survivors.values()}
    seen = frozen_hashes + [by_key[key] for key in survivors]
    selected = {}
    exposures = {}

    def inspect(item: Candidate):
        path = source / "images/train" / item.filename
        with Image.open(path) as image:
            if image.size != (item.width, item.height):
                raise ValueError(f"Unexpected source dimensions for {item.key}")
            return sha256(path), difference_hash(ImageOps.exif_transpose(image))

    for name, wanted in QUOTAS.items():
        category = names[name]
        pool = iter(
            sorted(
                (
                    item
                    for item in candidates.values()
                    if item.key not in original_keys and category in labels(item)
                ),
                key=lambda item: (person not in labels(item), rank(item.key)),
            )
        )
        accepted = 0
        while accepted < wanted:
            batch = []
            while len(batch) < min(wanted - accepted, 64):
                item = next(pool)
                if item.key not in selected:
                    batch.append(item)
            acquire_images(root, {"train": batch}, 16)
            with ThreadPoolExecutor(max_workers=8) as workers:
                results = list(workers.map(inspect, batch))
            for item, (digest, dhash) in zip(batch, results, strict=True):
                if digest in exact or near(dhash, seen):
                    issues["new_near_or_exact_duplicate_excluded"] += 1
                    continue
                exact.add(digest)
                seen.append(dhash)
                exposures[item.key] = name
                selected[item.key] = item
                accepted += 1

    new_rows, summary = convert(
        root, source, target, {"train": list(selected.values()), "val": []}, base.classes, issues
    )
    if len(new_rows) != sum(QUOTAS.values()) or set(exposures) != {row["key"] for row in new_rows}:
        raise ValueError("Prepared training replacements differ from the screened selection")

    parent = original_path.parent
    for row in [*survivors.values(), *validation]:
        relative = Path(row["image"])
        for part, asset in (
            ("image_sha256", relative),
            ("label_sha256", Path("labels", *relative.parts[1:]).with_suffix(".txt")),
        ):
            verify_hash(parent / asset, row[part])
            path = target / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                os.link(parent / asset, path)
            else:
                verify_hash(path, row[part])
    manifest = sorted(
        [*survivors.values(), *new_rows, *validation], key=lambda row: (row["split"], row["key"])
    )
    if (
        len(manifest) != SIZE + 857
        or [row for row in manifest if row["split"] == "val"] != validation
    ):
        raise ValueError("Frozen validation membership changed")
    config = target / "dataset.yaml"
    config.write_bytes((root / base.local_paths["config"]).read_bytes())
    distribution = {
        "original_training": composition(baseline_training, base.classes),
        "refined_training": composition(
            [candidates[key] for key in survivors] + list(selected.values()), base.classes
        ),
        "validation_class_instances": base.statistics["class_instances"]["val"],
        "validation_sha256": hashlib.sha256(
            json.dumps(validation, sort_keys=True).encode()
        ).hexdigest(),
        "seed": SEED,
        "quotas": QUOTAS,
        "added": exposures,
        "removed": sorted(removed),
        "original_near_or_exact_screened": sorted(screened),
        "original_exact_screened": sorted(exact_screened),
        "near_hamming_cutoff": MAX_NEAR,
        "conversion_issues": summary["issues"],
    }
    write_json(target / "manifest.json", manifest)
    write_json(target / "summary.json", distribution)
    metadata = base.model_copy(
        update={
            "id": DATASET,
            "name": "COCO 2017 road detection composition experiment",
            "acquired_at": now(),
            "local_paths": {
                "manifest": (target / "manifest.json").relative_to(root).as_posix(),
                "config": config.relative_to(root).as_posix(),
                "summary": (target / "summary.json").relative_to(root).as_posix(),
            },
            "checksums": base.checksums
            | {
                "manifest": sha256(target / "manifest.json"),
                "config": sha256(config),
                "summary": sha256(target / "summary.json"),
            },
            "provenance": {
                "parent_dataset": BASE,
                "parent_manifest_sha256": base.checksums["manifest"],
                "selection_algorithm": "coco-vulnerable-target-quota-v1",
                "seed": SEED,
                "validation_sha256": distribution["validation_sha256"],
                "selection": {"source": "coco2017", "counts": [SIZE, 857], "seed": SEED},
            },
            "statistics": distribution,
        }
    )
    validate(root, metadata)
    registry.put("datasets", metadata)
    return metadata


if __name__ == "__main__":
    result = prepare(workspace())
    print(
        json.dumps(
            {
                "id": result.id,
                "splits": result.splits,
                "manifest_sha256": result.checksums["manifest"],
            }
        )
    )
