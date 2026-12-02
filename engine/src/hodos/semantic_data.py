"""KITTI pixel-label acquisition and versioned road-scene taxonomy."""

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

from hodos.datasets import safe_zip
from hodos.public_data import KITTI_BASE, LICENCE, RemoteZip, difference_hash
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

DATASET = "kitti-semantic-roads"
ARCHIVE = "data_semantics.zip"
OFFICIAL = "https://www.cvlibs.net/datasets/kitti/eval_semseg.php?benchmark=semantics"
TAXONOMY = "hodos-road-semantic-v1"
IGNORE = 255
NAMES = (
    "road",
    "sidewalk",
    "crosswalk",
    "curb",
    "fence",
    "traffic_light",
    "traffic_sign",
    "vegetation",
    "building",
    "bicycle_lane",
    "barrier",
    "parking_area",
    "terrain",
    "road_marking",
    "wall",
    "pole",
    "sky",
    "person",
    "rider",
    "car",
    "truck",
    "bus",
    "train",
    "motorcycle",
    "bicycle",
)
# Original Cityscapes numeric labels, excluding its official ignore labels.
SOURCE = (7, 8, 11, 12, 13, 17, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 31, 32, 33)
SUPPORTED = (
    "road",
    "sidewalk",
    "building",
    "wall",
    "fence",
    "pole",
    "traffic_light",
    "traffic_sign",
    "vegetation",
    "terrain",
    "sky",
    "person",
    "rider",
    "car",
    "truck",
    "bus",
    "train",
    "motorcycle",
    "bicycle",
)
LUT = tuple(SOURCE.index(index) if index in SOURCE else IGNORE for index in range(256))
UNSUPPORTED = tuple(name for name in NAMES if name not in SUPPORTED)


def semantic_mask(original: Image.Image, size: tuple[int, int]) -> Image.Image:
    if original.mode not in {"L", "P"} or original.size != size:
        raise ValueError("Expected an aligned 8-bit indexed semantic mask")
    pixels = original.tobytes()
    if any(value not in range(34) and value != IGNORE for value in set(pixels)):
        raise ValueError("The semantic mask contains an unknown source label")
    mapped = Image.frombytes("L", size, pixels).point(LUT)
    if mapped.getextrema() == (IGNORE, IGNORE):
        raise ValueError("Semantic mask has no supported labelled area")
    return mapped


def assign_splits(rows: list[dict]) -> dict[str, str]:
    groups: list[list[dict]] = []
    for row in sorted(rows, key=lambda item: hashlib.sha256(f"42:{item['id']}".encode()).digest()):
        matching = [
            group
            for group in groups
            if any((old["dhash"] ^ row["dhash"]).bit_count() <= 4 for old in group)
        ]
        group = [row]
        for related in matching:
            group.extend(related)
            groups.remove(related)
        groups.append(group)
    assignment = {}
    count: Counter = Counter()
    for group in groups:
        split = "test" if count["test"] < 20 else "val" if count["val"] < 35 else "train"
        for row in group:
            assignment[row["id"]] = split
        count[split] += len(group)
    return assignment


def prepare_semantic(root: Path) -> DatasetRecord:
    registry = Registry(root)
    base = root / "data/kitti-v04"
    target = base / "semantic"
    manifest = target / "manifest.json"
    if (registry.directory / "datasets" / f"{DATASET}.json").exists():
        existing = registry.read("datasets", DATASET, DatasetRecord)
        read_semantic(root, existing)
        return existing
    storage_guard(root, 512 * 1024**2)
    for directory in (target / "images", target / "original-labels", target / "labels"):
        directory.mkdir(parents=True, exist_ok=True)
    local = base / ARCHIVE

    def archive_source():
        if local.is_file():
            return nullcontext(local)
        return RemoteZip(KITTI_BASE + ARCHIVE, 327_699_796)

    with archive_source() as source, ZipFile(source) as archive:
        safe_zip(archive)
        rgb = sorted(
            path
            for path in archive.namelist()
            if path.startswith("training/image_2/") and path.endswith(".png")
        )
        if len(rgb) != 200:
            raise ValueError(f"Expected 200 left-camera annotated scenes, found {len(rgb)}")
        etag = source.etag if isinstance(source, RemoteZip) else None

    def grab(shard: list[str]):
        result = []
        with archive_source() as source, ZipFile(source) as archive:
            if isinstance(source, RemoteZip) and source.etag != etag:
                raise ValueError("Publisher archive changed during data acquisition")
            for member in shard:
                filename = Path(member).name
                image_path = target / "images" / filename
                mask_path = target / "original-labels" / filename
                label_path = target / "labels" / filename
                raw_member = f"training/semantic/{filename}"
                for path, entry in ((image_path, member), (mask_path, raw_member)):
                    if not path.is_file():
                        content = archive.read(entry)
                        partial = path.with_suffix(".part")
                        partial.write_bytes(content)
                        partial.replace(path)
                with Image.open(image_path) as image, Image.open(mask_path) as mask:
                    fingerprint = difference_hash(image)
                    mapped = semantic_mask(mask, image.size)
                    pixels = {n: count for n, count in enumerate(mapped.histogram()) if count}
                    dimensions = image.size
                mapped.save(label_path)
                result.append(
                    {
                        "id": image_path.stem,
                        "dhash": fingerprint,
                        "pixels": pixels,
                        "width": dimensions[0],
                        "height": dimensions[1],
                        "image": image_path.relative_to(root).as_posix(),
                        "image_sha256": sha256(image_path),
                        "source_image_member": member,
                        "original_label": mask_path.relative_to(root).as_posix(),
                        "original_label_sha256": sha256(mask_path),
                        "source_label_member": raw_member,
                        "label": label_path.relative_to(root).as_posix(),
                        "label_sha256": sha256(label_path),
                        "source": KITTI_BASE + ARCHIVE,
                        "license": LICENCE,
                        "acquired_at": now(),
                        "use": "Noncommercial semantic segmentation research",
                    }
                )
            return result, source.transferred if isinstance(source, RemoteZip) else 0

    with ThreadPoolExecutor(max_workers=10) as pool:
        downloaded = list(pool.map(grab, [rgb[i : i + 20] for i in range(0, len(rgb), 20)]))
    rows = [row for subset, _ in downloaded for row in subset]
    source_provenance = (
        {
            "archive_etag": etag,
            "range_bytes": sum(count for _, count in downloaded),
        }
        if etag
        else {"archive_sha256": sha256(local)}
    )
    splits = assign_splits(rows)
    counts: Counter = Counter()
    coverage = {split: Counter() for split in ("train", "val", "test")}
    for row in rows:
        row["split"] = splits[row["id"]]
        counts[row["split"]] += 1
        coverage[row["split"]].update(row["pixels"])
    if not all(counts.values()) or len(counts) != 3:
        raise ValueError("Every semantic split needs labelled scenes")
    write_json(manifest, rows)
    record = DatasetRecord(
        id=DATASET,
        name="KITTI road-scene semantic masks",
        version="2018",
        official_source=OFFICIAL,
        acquisition_source=KITTI_BASE + ARCHIVE,
        license=LICENCE,
        restrictions="Attribution, noncommercial, share alike for adaptations",
        acquired_at=now(),
        local_paths={"manifest": manifest.relative_to(root).as_posix()},
        checksums={"manifest": sha256(manifest)},
        task="segment",
        annotation_format="KITTI Cityscapes-indexed PNG to Hodos semantic v1",
        classes=[
            ClassDefinition(
                canonical_id=NAMES.index(name),
                name=name,
                model_id=index,
                source_name=name,
                source_id=SOURCE[index],
            )
            for index, name in enumerate(SUPPORTED)
        ],
        splits=dict(counts),
        status="validated",
        limitations=[
            "Single benchmark region and daylight moving-camera domain.",
            "Image and near-duplicate isolation without a published drive-group map.",
            "Provider test labels are unavailable. All splits are from published training labels.",
        ],
        provenance={
            **source_provenance,
            "taxonomy": TAXONOMY,
            "ignore_id": IGNORE,
            "seed": 42,
            "credit": (
                "Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago"
            ),
        },
        statistics={"pixels": coverage, "unsupported_classes": UNSUPPORTED},
    )
    read_semantic(root, record)
    registry.put("datasets", record)
    return record


def read_semantic(root: Path, record: DatasetRecord) -> list[dict]:
    manifest = root / record.local_paths["manifest"]
    verify_hash(manifest, record.checksums["manifest"])
    rows = json.loads(manifest.read_bytes())
    if dict(Counter(row["split"] for row in rows)) != record.splits:
        raise ValueError("Semantic split totals disagree")
    if len(rows) != len({row["image_sha256"] for row in rows}):
        raise ValueError("Duplicate semantic images")
    for row in rows:
        for field in ("image", "original_label", "label"):
            verify_hash(root / row[field], row[f"{field}_sha256"])
        with Image.open(root / row["image"]) as image, Image.open(root / row["label"]) as label:
            if label.size != image.size or not set(label.tobytes()) <= {
                *range(len(SUPPORTED)),
                IGNORE,
            }:
                raise ValueError("Invalid prepared semantic mask")
    for i, row in enumerate(rows):
        if any(
            other["split"] != row["split"] and (other["dhash"] ^ row["dhash"]).bit_count() <= 4
            for other in rows[:i]
        ):
            raise ValueError("Near-duplicate images cross the semantic split boundary")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.parse_args()
    print(prepare_semantic(workspace()).model_dump_json(indent=2))
