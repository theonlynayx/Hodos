"""Prepare deterministic, validated road-object subsets from COCO and BDD100K."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import stat
import time
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile, ZipInfo

from PIL import Image

from hodos.research import (
    ClassDefinition,
    DatasetRecord,
    Registry,
    identifier,
    now,
    sha256,
    storage_guard,
    tree_bytes,
    verify_hash,
    within,
    write_json,
)

COCO_HOST = "https://s3.amazonaws.com/images.cocodataset.org"
COCO_ANNOTATIONS = f"{COCO_HOST}/annotations/annotations_trainval2017.zip"
COCO_BYTES = 252_907_541
COCO_SHA256 = "113a836d90195ee1f884e704da6304dfaaecff1f023f49b6ca93c4aaae470268"
IMAGE_LIMIT = 10_000_000
SPLITS = ("train", "val")
CANONICAL = (
    "pedestrian",
    "rider",
    "bicycle",
    "motorcycle",
    "car",
    "bus",
    "truck",
    "traffic_light",
    "traffic_sign",
    "person",
    "stop_sign",
)
COCO_CLASSES = {
    1: ("person", "person"),
    2: ("bicycle", "bicycle"),
    3: ("car", "car"),
    4: ("motorcycle", "motorcycle"),
    6: ("bus", "bus"),
    8: ("truck", "truck"),
    10: ("traffic light", "traffic_light"),
    13: ("stop sign", "stop_sign"),
}
BDD_CLASSES = {
    name: canonical
    for name, canonical in (
        ("pedestrian", "pedestrian"),
        ("rider", "rider"),
        ("bicycle", "bicycle"),
        ("motorcycle", "motorcycle"),
        ("car", "car"),
        ("bus", "bus"),
        ("truck", "truck"),
        ("traffic light", "traffic_light"),
        ("traffic sign", "traffic_sign"),
    )
}
BDD_ALIASES = {"person": "pedestrian", "bike": "bicycle", "motor": "motorcycle"}
BDD_IMAGES_MD5 = "5a0359c86a0b8713adab1eee9a3041cb"
BDD_DETECTION_MD5 = "b86a3e1b7edbcad421b7dad2b3987c94"


@dataclass
class Candidate:
    key: str
    split: str
    filename: str
    width: int | None = None
    height: int | None = None
    license_id: int | None = None
    attribution_url: str | None = None
    stratum: str = "unavailable"
    boxes: list[tuple[int, list]] = field(default_factory=list)
    invalid: bool = False


def class_definitions(source: str) -> list[ClassDefinition]:
    if source == "coco2017":
        mapped = sorted(
            (CANONICAL.index(name), source_name, source_id)
            for source_id, (source_name, name) in COCO_CLASSES.items()
        )
    else:
        mapped = sorted(
            (CANONICAL.index(name), source_name, None) for source_name, name in BDD_CLASSES.items()
        )
    return [
        ClassDefinition(
            canonical_id=canonical,
            name=CANONICAL[canonical],
            model_id=index,
            source_name=source_name,
            source_id=source_id,
        )
        for index, (canonical, source_name, source_id) in enumerate(mapped)
    ]


def safe_zip(archive: ZipFile) -> None:
    seen = set()
    for entry in archive.infolist():
        name = PurePosixPath(entry.filename)
        key = entry.filename.rstrip("/").casefold()
        if (
            name.is_absolute()
            or ".." in name.parts
            or ":" in entry.filename
            or "\\" in entry.filename
            or stat.S_ISLNK(entry.external_attr >> 16)
            or key in seen
        ):
            raise ValueError("Unsafe or conflicting ZIP member")
        seen.add(key)


def retrieve(url: str, dest: Path, limit: int, expected_size: int | None = None) -> int:
    """Fetch a bounded asset. A complete file is published with an atomic rename."""
    if dest.is_file():
        size = dest.stat().st_size
        if size > limit or (expected_size is not None and size != expected_size):
            raise ValueError(f"Existing file size is inconsistent for {dest.name}")
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(4):
        offset = partial.stat().st_size if partial.exists() else 0
        if expected_size is not None and offset == expected_size:
            partial.replace(dest)
            return offset
        headers = {"User-Agent": "Hodos academic road-safety research"}
        if offset:
            headers["Range"] = f"bytes={offset}-"
        try:
            with urlopen(Request(url, headers=headers), timeout=20) as response:
                if response.status != 206:
                    offset = 0
                elif not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                    raise ValueError("Unexpected download continuation range")
                total = offset
                with partial.open("ab" if offset else "wb") as output:
                    while chunk := response.read(256 * 1024):
                        total += len(chunk)
                        if total > limit:
                            raise ValueError(f"Download exceeds the recorded bound for {dest.name}")
                        output.write(chunk)
                if expected_size is not None and total != expected_size:
                    raise OSError(f"Short download for {dest.name}")
                partial.replace(dest)
                return total
        except (URLError, TimeoutError, OSError) as exc:
            if attempt == 3 or (isinstance(exc, HTTPError) and exc.code in {403, 404}):
                raise
            time.sleep(0.35 * 2**attempt)
    raise RuntimeError("Download attempts exhausted")


def acquire_coco_annotations(root: Path) -> Path:
    data = within(root, Path("data"))
    archive = within(data, Path("coco2017/annotations_trainval2017.zip"))
    storage_guard(root, 2 * COCO_BYTES, dataset_used=tree_bytes(data))
    retrieve(COCO_ANNOTATIONS, archive, COCO_BYTES, COCO_BYTES)
    verify_hash(archive, COCO_SHA256)
    with ZipFile(archive) as bundle:
        safe_zip(bundle)
        members = [bundle.getinfo(f"annotations/instances_{split}2017.json") for split in SPLITS]
        extract_bytes = sum(member.file_size for member in members)
        storage_guard(root, extract_bytes, dataset_used=tree_bytes(data))
        for member in members:
            extract_member(bundle, member, within(archive.parent, Path(member.filename)))
    return archive


def extract_member(bundle: ZipFile, member: ZipInfo, destination: Path) -> None:
    if destination.exists() and destination.stat().st_size == member.file_size:
        checksum = 0
        with destination.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                checksum = zlib.crc32(chunk, checksum)
        if checksum == member.CRC:
            return
        raise ValueError(f"Existing source file conflicts with archive: {destination.name}")
    if destination.exists():
        raise ValueError(f"Existing source file has the wrong size: {destination.name}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    with bundle.open(member) as source, partial.open("wb") as output:
        shutil.copyfileobj(source, output, length=1024 * 1024)
    partial.replace(destination)


def import_bdd(root: Path, images: Path, labels: Path) -> dict:
    """Verify publisher archives before extracting only Detection 2020 inputs."""
    data = within(root, Path("data"))
    source = within(data, Path("bdd100k"))
    checksums = {}
    for role, path, expected in (
        ("images", images, BDD_IMAGES_MD5),
        ("labels", labels, BDD_DETECTION_MD5),
    ):
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, lambda: hashlib.md5(usedforsecurity=False))
        if digest.hexdigest() != expected:
            raise ValueError(f"BDD publisher checksum mismatch for {role}")
        checksums[role] = sha256(path)
    with ZipFile(images) as image_archive, ZipFile(labels) as label_archive:
        safe_zip(image_archive)
        safe_zip(label_archive)
        selected = []
        for split in SPLITS:
            annotation = label_archive.getinfo(f"bdd100k/labels/det_20/det_{split}.json")
            selected.append((label_archive, annotation, Path("annotations", f"det_{split}.json")))
            members = [
                info
                for info in image_archive.infolist()
                if PurePosixPath(info.filename).parent.parts == ("bdd100k", "images", "100k", split)
                and PurePosixPath(info.filename).suffix.lower() in {".jpg", ".jpeg"}
            ]
            if not members:
                raise ValueError(f"BDD image archive has no official {split} images")
            selected.extend(
                (image_archive, item, Path("images", split, Path(item.filename).name))
                for item in members
            )
        destinations = [within(source, name) for _, _, name in selected]
        if len(set(destinations)) != len(destinations):
            raise ValueError("BDD members conflict at the extraction destination")
        expected_growth = sum(
            item.file_size
            for (_, item, _), target in zip(selected, destinations, strict=True)
            if not target.exists()
        )
        storage_guard(root, expected_growth, dataset_used=tree_bytes(data))
        for (archive, item, _), target in zip(selected, destinations, strict=True):
            extract_member(archive, item, target)
    provenance = {
        "imported_at": now(),
        "archive_sha256": checksums,
        "expanded_bytes": sum(item.file_size for _, item, _ in selected),
    }
    write_json(source / "import.json", provenance)
    return provenance


def coco_candidates(
    annotation: Path,
    split: str,
    classes: list[ClassDefinition],
    issues: Counter,
) -> list[Candidate]:
    payload = json.loads(annotation.read_bytes())
    categories = {row["id"]: row["name"] for row in payload["categories"]}
    if any(categories.get(cls.source_id) != cls.source_name for cls in classes):
        raise ValueError("COCO category identifiers differ from the declared taxonomy")
    rights = {row["id"]: row["url"] for row in payload["licenses"]}
    if "/licenses/by/2.0" not in rights.get(4, ""):
        raise ValueError("COCO license 4 disagrees with the observed CC BY 2.0 mapping")
    model_ids = {cls.source_id: cls.model_id for cls in classes}
    images: dict[int, Candidate] = {}
    all_ids = set()
    for image in payload["images"]:
        raw_id = image["id"]
        if raw_id in all_ids:
            raise ValueError("Conflicting COCO image ID within an official split")
        all_ids.add(raw_id)
        if image["license"] != 4:
            issues["source_images_excluded_by_license"] += 1
            continue
        filename = image["file_name"]
        if filename != f"{raw_id:012d}.jpg":
            raise ValueError("COCO image filename disagrees with its identifier")
        images[raw_id] = Candidate(
            str(raw_id),
            split,
            filename,
            image["width"],
            image["height"],
            image["license"],
            image.get("flickr_url"),
        )
    for label in payload["annotations"]:
        match = images.get(label["image_id"])
        if match is None:
            if label["image_id"] not in all_ids:
                issues["annotation_image_id_unknown"] += 1
            continue
        category = label["category_id"]
        if category not in model_ids:
            issues[f"category_excluded:{categories.get(category, category)}"] += 1
            continue
        if label.get("iscrowd"):
            issues["crowd_boxes_excluded"] += 1
            continue
        bounds = label.get("bbox")
        if not isinstance(bounds, list) or len(bounds) != 4 or not usable_numbers(bounds):
            issues["malformed_boxes"] += 1
            match.invalid = True
            continue
        x, y, width, height = bounds
        match.boxes.append((model_ids[category], [x, y, x + width, y + height]))
    return list(images.values())


def bdd_candidates(
    annotation: Path,
    split: str,
    classes: list[ClassDefinition],
    issues: Counter,
) -> list[Candidate]:
    source_ids = {cls.source_name: cls.model_id for cls in classes}
    payload = json.loads(annotation.read_bytes())
    if not isinstance(payload, list):
        raise ValueError("Expected BDD Detection 2020 Scalabel frame list")
    images = {}
    for frame in payload:
        if not isinstance(frame, dict):
            issues["malformed_frames"] += 1
            continue
        name = frame.get("name")
        if (
            not isinstance(name, str)
            or not name.lower().endswith((".jpg", ".jpeg"))
            or Path(name).name != name
            or "/" in name
            or "\\" in name
            or ":" in name
        ):
            issues["malformed_image_names"] += 1
            continue
        if name.casefold() in images:
            raise ValueError("Conflicting BDD frame name within an official split")
        attrs = frame.get("attributes") or {}
        candidate = Candidate(
            name.casefold(),
            split,
            name,
            stratum="/".join(
                str(attrs.get(k, "unknown")) for k in ("scene", "timeofday", "weather")
            ),
        )
        images[name.casefold()] = candidate
        labels = frame.get("labels")
        if not isinstance(labels, list):
            issues["annotation_coverage_unknown"] += 1
            candidate.invalid = True
            continue
        for label in labels:
            if not isinstance(label, dict) or not isinstance(label.get("category"), str):
                issues["malformed_labels"] += 1
                candidate.invalid = True
                continue
            category = label["category"]
            source_name = BDD_ALIASES.get(category, category)
            if source_name not in source_ids:
                issues[f"category_excluded:{category}"] += 1
                continue
            box = label.get("box2d")
            if not isinstance(box, dict):
                issues["malformed_boxes"] += 1
                candidate.invalid = True
                continue
            candidate.boxes.append(
                (source_ids[source_name], [box.get(key) for key in ("x1", "y1", "x2", "y2")])
            )
    return list(images.values())


def usable_numbers(values: list) -> bool:
    return all(type(value) in (int, float) and math.isfinite(value) for value in values)


def yolo_box(bounds: list, width: int, height: int) -> tuple[tuple[float, ...], bool]:
    if len(bounds) != 4 or not usable_numbers(bounds) or min(width, height) <= 0:
        raise ValueError("Invalid box or image dimensions")
    x1, y1, x2, y2 = bounds
    clipped = max(0, x1), max(0, y1), min(width, x2), min(height, y2)
    left, top, right, bottom = clipped
    if right <= left or bottom <= top:
        raise ValueError("Empty, inverted or entirely out-of-frame box")
    return (
        (left + right) / (2 * width),
        (top + bottom) / (2 * height),
        (right - left) / width,
        (bottom - top) / height,
    ), tuple(bounds) != clipped


def select(candidates: list[Candidate], count: int, seed: int) -> list[Candidate]:
    ranked = sorted(
        (item for item in candidates if not item.invalid),
        key=lambda item: (hashlib.sha256(f"{seed}:{item.key}".encode()).digest(), item.key),
    )
    by_class = defaultdict(list)
    strata = defaultdict(list)
    for item in ranked:
        strata[item.stratum].append(item)
        for category in sorted({label[0] for label in item.boxes}):
            by_class[category].append(item)
    chosen: dict[str, Candidate] = {}

    def take(items, limit):
        for item in items:
            if limit <= 0 or len(chosen) >= count:
                return
            if item.key not in chosen:
                chosen[item.key] = item
                limit -= 1

    for category in sorted(by_class, key=lambda category: (len(by_class[category]), category)):
        take(by_class[category], max(1, count // (4 * len(by_class))))
    if len(strata) > 1:
        for stratum in sorted(strata, key=lambda key: (-len(strata[key]), key)):
            take(strata[stratum], count // (5 * len(strata)))
    take((item for item in ranked if not item.boxes), count // 20)
    take(ranked, count)
    return list(chosen.values())


def acquire_images(root: Path, groups: dict[str, list[Candidate]], workers: int) -> int:
    data = within(root, Path("data"))
    used = tree_bytes(data)
    batch_size = max(1, workers) * 2
    jobs = [
        (
            f"{COCO_HOST}/{split}2017/{item.filename}",
            within(data, Path("coco2017/images", split, item.filename)),
        )
        for split, entries in groups.items()
        for item in entries
    ]
    pending = [(url, target) for url, target in jobs if not target.exists()]
    acquired = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for index in range(0, len(pending), batch_size):
            batch = pending[index : index + batch_size]
            storage_guard(root, len(batch) * IMAGE_LIMIT, dataset_used=used + acquired)
            results = executor.map(lambda job: retrieve(job[0], job[1], IMAGE_LIMIT), batch)
            acquired += sum(results)
    return acquired


def convert(
    root: Path,
    source: Path,
    target: Path,
    groups: dict[str, list[Candidate]],
    classes: list[ClassDefinition],
    issues: Counter,
) -> tuple[list[dict], dict]:
    storage_guard(root, 32 * 1024 * 1024, dataset_used=tree_bytes(root / "data"))
    manifest = []
    seen_hashes = set()
    instances: dict[str, Counter] = {split: Counter() for split in SPLITS}
    per_image: dict[str, Counter] = {split: Counter() for split in SPLITS}
    distributions: dict[str, Counter] = {split: Counter() for split in SPLITS}
    exclusions = []
    for split in ("val", "train"):
        for candidate in groups[split]:
            image = within(source, Path("images", split, candidate.filename))
            try:
                with Image.open(image) as inspected:
                    dimensions = inspected.size
                    inspected.verify()
                if candidate.width is not None and dimensions != (
                    candidate.width,
                    candidate.height,
                ):
                    raise ValueError("Image dimensions conflict with the source annotation")
                digest = sha256(image)
                if digest in seen_hashes:
                    reason = "duplicate_image_content"
                    issues[reason] += 1
                    exclusions.append({"split": split, "key": candidate.key, "reason": reason})
                    continue
                if not all(0 <= idx < len(classes) for idx, _ in candidate.boxes):
                    raise ValueError("Source contains an invalid output class ID")
                labels = []
                row_classes = Counter()
                for idx, bounds in candidate.boxes:
                    values, clipped = yolo_box(bounds, dimensions[0], dimensions[1])
                    issues["clipped_boxes"] += int(clipped)
                    labels.append(f"{idx} " + " ".join(f"{value:.9f}" for value in values))
                    row_classes[classes[idx].name] += 1
            except (ValueError, OSError, SyntaxError) as exc:
                reason = (
                    "missing_image"
                    if isinstance(exc, FileNotFoundError)
                    else "invalid_image_or_annotation"
                )
                issues[reason] += 1
                exclusions.append(
                    {
                        "split": split,
                        "key": candidate.key,
                        "reason": reason,
                        "detail": str(exc),
                    }
                )
                continue
            seen_hashes.add(digest)
            images = target / "images" / split
            labels_dir = target / "labels" / split
            images.mkdir(parents=True, exist_ok=True)
            labels_dir.mkdir(parents=True, exist_ok=True)
            link = images / candidate.filename
            if not link.exists():
                os.link(image, link)
            elif sha256(link) != digest:
                raise ValueError(f"Inconsistent existing prepared image: {link.name}")
            (labels_dir / (link.stem + ".txt")).write_text(
                "\n".join(labels) + ("\n" if labels else ""), encoding="utf-8"
            )
            instances[split].update(row_classes)
            per_image[split].update(row_classes.keys())
            distributions[split][candidate.stratum] += 1
            issues["empty_images_preserved"] += int(not labels)
            manifest.append(
                {
                    "split": split,
                    "key": candidate.key,
                    "image": link.relative_to(target).as_posix(),
                    "image_sha256": digest,
                    "license_id": candidate.license_id,
                    "attribution_url": candidate.attribution_url,
                    "stratum": candidate.stratum,
                    "label_sha256": sha256(labels_dir / (link.stem + ".txt")),
                }
            )
    summary = {
        "class_instances": instances,
        "class_images": per_image,
        "strata": distributions,
        "issues": issues,
        "exclusions": exclusions,
    }
    return sorted(manifest, key=lambda row: (row["split"], row["key"])), summary


def prepare(
    root: Path,
    dataset_id: str,
    source: str,
    counts: tuple[int, int],
    seed: int,
    workers: int = 16,
    dry_run: bool = False,
) -> DatasetRecord | dict:
    identifier(dataset_id)
    if source not in {"coco2017", "bdd100k"} or min(counts) < 1 or not 1 <= workers <= 32:
        raise ValueError("Invalid dataset selection parameters")
    source_dir = within(root, Path("data", source))
    target = within(root, Path("data/prepared", dataset_id))
    classes = class_definitions(source)
    issues: Counter = Counter()
    archive = None
    if source == "coco2017":
        if not dry_run:
            archive = acquire_coco_annotations(root)
        annotations = {
            split: source_dir / "annotations" / f"instances_{split}2017.json" for split in SPLITS
        }
        reader = coco_candidates
    else:
        annotations = {split: source_dir / "annotations" / f"det_{split}.json" for split in SPLITS}
        reader = bdd_candidates
    groups = {}
    for split, count in zip(SPLITS, counts, strict=True):
        candidates = reader(annotations[split], split, classes, issues)
        groups[split] = select(candidates, count, seed)
    if {item.key for item in groups["train"]} & {item.key for item in groups["val"]}:
        raise ValueError("A source identifier appears in both selected official splits")
    hashes = {split: sha256(path) for split, path in annotations.items()}
    if archive is not None:
        hashes["archive"] = sha256(archive)
    if source == "bdd100k" and (source_dir / "import.json").is_file():
        imported = json.loads((source_dir / "import.json").read_bytes())
        hashes.update(
            {f"{kind}_archive": digest for kind, digest in imported["archive_sha256"].items()}
        )
    selection = {"source": source, "counts": list(counts), "seed": seed, "annotations": hashes}
    if dry_run:
        membership = {split: [item.key for item in rows] for split, rows in groups.items()}
        return {
            "selection": selection,
            "membership_sha256": hashlib.sha256(
                json.dumps(membership, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            "selected": {split: len(rows) for split, rows in groups.items()},
            "issues": dict(issues),
            "missing_images": {
                split: sum(
                    not (source_dir / "images" / split / row.filename).is_file() for row in rows
                )
                for split, rows in groups.items()
            },
        }
    registry = Registry(root)
    if (registry.directory / "datasets" / f"{dataset_id}.json").exists():
        record = registry.read("datasets", dataset_id, DatasetRecord)
        if record.provenance["selection"] != selection:
            raise ValueError("Prepared dataset ID is already used for a different selection")
        validate(root, record)
        return record
    if (target / "selection.json").exists():
        if json.loads((target / "selection.json").read_bytes()) != selection:
            raise ValueError("A different selection already uses this output directory")
    write_json(target / "selection.json", selection)
    downloaded = acquire_images(root, groups, workers) if source == "coco2017" else 0
    manifest, summary = convert(root, source_dir, target, groups, classes, issues)
    splits = {split: sum(row["split"] == split for row in manifest) for split in SPLITS}
    if not all(splits.values()):
        raise ValueError("Both splits must contain validated images")
    write_json(target / "manifest.json", manifest)
    write_json(target / "summary.json", summary)
    # JSON is a subset of YAML. No absolute host path needs to be written.
    write_json(
        target / "dataset.yaml",
        {
            "train": "images/train",
            "val": "images/val",
            "names": [item.name for item in classes],
        },
    )
    metadata = DatasetRecord(
        id=dataset_id,
        name="COCO 2017 road-object subset" if source == "coco2017" else "BDD100K Detection 2020",
        version="2017" if source == "coco2017" else "Detection 2020",
        official_source="https://cocodataset.org/"
        if source == "coco2017"
        else "https://github.com/bdd100k/bdd100k",
        acquisition_source=COCO_HOST
        if source == "coco2017"
        else "operator-verified original archives",
        license="COCO annotations CC BY 4.0 and selected images CC BY 2.0"
        if source == "coco2017"
        else "BDD100K dataset terms",
        restrictions="Preserve source attribution and respect dataset and image-specific terms.",
        acquired_at=now(),
        local_paths={
            key: (target / name).relative_to(root).as_posix()
            for key, name in {
                "manifest": "manifest.json",
                "config": "dataset.yaml",
                "summary": "summary.json",
            }.items()
        },
        checksums=hashes
        | {
            key: sha256(target / filename)
            for key, filename in (
                ("manifest", "manifest.json"),
                ("config", "dataset.yaml"),
                ("summary", "summary.json"),
            )
        },
        annotation_format="COCO bbox to YOLO" if source == "coco2017" else "Scalabel box2d to YOLO",
        task="detect",
        classes=classes,
        splits=splits,
        status="validated",
        limitations=[
            "Provider split isolation does not establish independence from upstream pretraining.",
            "The subset is not a representative Jinju evaluation sample.",
        ],
        provenance={
            "selection": selection,
            "selection_algorithm": "sha256-rarity-strata-v1",
            "source_image_bytes": sum((target / row["image"]).stat().st_size for row in manifest),
            "new_image_download_bytes": downloaded,
        },
        statistics={
            key: summary[key] for key in ("class_instances", "class_images", "strata", "issues")
        },
    )
    validate(root, metadata)
    registry.put("datasets", metadata)
    return metadata


def polygon_area(points: list[tuple[float, float]]) -> float:
    return (
        abs(
            sum(
                ax * by - bx * ay
                for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1], strict=True)
            )
        )
        / 2
    )


def validate(root: Path, record: DatasetRecord) -> dict[str, int]:
    manifest = within(root, Path(record.local_paths["manifest"]))
    config = within(root, Path(record.local_paths["config"]))
    verify_hash(manifest, record.checksums["manifest"])
    verify_hash(config, record.checksums["config"])
    target = manifest.parent
    rows = json.loads(manifest.read_bytes())
    keys = set()
    hashes = set()
    actual: dict[str, set[str]] = {split: set() for split in SPLITS}
    for row in rows:
        relative = Path(row["image"])
        split = row["split"]
        if (
            split not in actual
            or relative.parts[:2] != ("images", split)
            or len(relative.parts) != 3
        ):
            raise ValueError("Manifest image is outside its official split")
        image = within(target, relative)
        verify_hash(image, row["image_sha256"])
        if row["key"] in keys or row["image_sha256"] in hashes:
            raise ValueError("Duplicate identifiers or image content in prepared data")
        keys.add(row["key"])
        hashes.add(row["image_sha256"])
        actual[split].add(image.name)
        labels = within(target, Path("labels", split, image.stem + ".txt"))
        verify_hash(labels, row["label_sha256"])
        for line in labels.read_text(encoding="utf-8").splitlines():
            category, *coordinates = line.split()
            values = [float(value) for value in coordinates]
            if record.task == "segment":
                if (
                    not 0 <= int(category) < len(record.classes)
                    or len(values) < 6
                    or len(values) % 2
                    or not all(0 <= value <= 1 for value in values)
                    or polygon_area(list(zip(values[::2], values[1::2], strict=True))) <= 0
                ):
                    raise ValueError("Invalid normalized polygon in prepared data")
                continue
            if len(values) != 4 or not all(0 <= value <= 1 for value in values):
                raise ValueError("Invalid normalized annotation in prepared data")
            if not (0 <= int(category) < len(record.classes) and min(values[2:]) > 0):
                raise ValueError("Invalid class ID or empty prepared box")
            x, y, width, height = values
            if min(x - width / 2, y - height / 2, 1 - x - width / 2, 1 - y - height / 2) < -1e-8:
                raise ValueError("Normalized box crosses the image boundary")
    for split, present in actual.items():
        if {path.name for path in (target / "images" / split).iterdir()} != present:
            raise ValueError("Unexpected image files in the prepared dataset")
    counts = {split: len(items) for split, items in actual.items()}
    if counts != record.splits:
        raise ValueError("Registry split totals differ from the manifest")
    return counts
