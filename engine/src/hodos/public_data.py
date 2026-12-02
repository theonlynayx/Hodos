"""Acquire permitted public research media and a separate annotated test panel."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import ZipFile

from PIL import Image, ImageOps

from hodos.datasets import retrieve, safe_zip
from hodos.research import (
    ClassDefinition,
    DatasetRecord,
    Registry,
    now,
    sha256,
    storage_guard,
    tree_bytes,
    verify_hash,
    within,
    workspace,
    write_json,
)

KITTI_PAGE = "https://www.cvlibs.net/datasets/kitti/eval_object.php"
KITTI_BASE = "https://s3.eu-central-1.amazonaws.com/avg-kitti/"
KITTI_LABELS = KITTI_BASE + "data_object_label_2.zip"
KITTI_IMAGES = KITTI_BASE + "data_object_image_2.zip"
LICENCE = "https://creativecommons.org/licenses/by-nc-sa/3.0/"
KITTI_IMAGES_BYTES = 12_569_945_557
KITTI_LABEL_BYTES = 5_601_213
KITTI_LABEL_SHA256 = "4efc76220d867e1c31bb980bbf8cbc02599f02a9cb4350effa98dbb04aaed880"


class RemoteZip(io.RawIOBase):
    """Read bounded HTTP ranges while pinning the publisher's archive ETag."""

    def __init__(self, url: str, length: int):
        self.url, self.length = url, length
        self.position = 0
        self.transferred = 0
        with urlopen(Request(url, method="HEAD"), timeout=20) as response:
            if int(response.headers["Content-Length"]) != length:
                raise ValueError("Publisher archive length changed")
            self.etag = response.headers["ETag"]
        self.block_offset = -1
        self.block = b""

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.position

    def seek(self, offset: int, whence: int = 0) -> int:
        self.position = (
            0 if whence == 0 else self.position if whence == 1 else self.length
        ) + offset
        if self.position < 0:
            raise OSError("Negative archive position")
        return self.position

    def read(self, size: int = -1) -> bytes:
        remaining = self.length - self.position
        size = min(remaining, remaining if size < 0 else size)
        if size <= 0:
            return b""
        start, end = self.position, self.position + size
        if not self.block_offset <= start or end > self.block_offset + len(self.block):
            fetch_end = min(self.length, max(end, start + 64 * 1024))
            requested = fetch_end - start
            if self.transferred + requested > 300 * 1024**2:
                raise OSError("Independent archive range budget exceeded")
            expected_range = f"bytes {start}-{fetch_end - 1}/{self.length}"
            request = Request(
                self.url, headers={"Range": f"bytes={start}-{fetch_end - 1}", "If-Match": self.etag}
            )
            with urlopen(request, timeout=30) as response:
                if (
                    response.status != 206
                    or response.headers.get("Content-Range") != expected_range
                ):
                    raise ValueError("Publisher did not return the exact requested bytes")
                self.block = response.read(requested + 1)
            if len(self.block) != requested:
                raise OSError("Truncated archive byte range")
            self.block_offset = start
            self.transferred += len(self.block)
        self.position = end
        a = start - self.block_offset
        return self.block[a : a + size]


def difference_hash(image: Image.Image) -> int:
    pixels = ImageOps.grayscale(image).resize((9, 8), Image.Resampling.LANCZOS).tobytes()
    result = 0
    for row in range(8):
        for column in range(8):
            index = row * 9 + column
            result = (result << 1) | int(pixels[index] > pixels[index + 1])
    return result


def coco_fingerprints(root: Path, canvas: Path) -> tuple[set[str], list[int], dict]:
    main = Registry(root).read("datasets", "coco2017-road-main", DatasetRecord)
    path = within(root, Path(main.local_paths["manifest"]))
    digest = verify_hash(path, main.checksums["manifest"])
    rows = json.loads(path.read_bytes())
    cache = canvas / "coco-fingerprints.json"
    if cache.is_file():
        existing = json.loads(cache.read_bytes())
        if existing.get("manifest") == digest and len(existing["dhash"]) == len(rows):
            return {row["image_sha256"] for row in rows}, existing["dhash"], main.splits
    similarity = []
    for row in rows:
        image = within(path.parent, Path(row["image"]))
        verify_hash(image, row["image_sha256"])
        with Image.open(image) as picture:
            similarity.append(difference_hash(ImageOps.exif_transpose(picture)))
    write_json(cache, {"manifest": digest, "dhash": similarity})
    return {row["image_sha256"] for row in rows}, similarity, main.splits


def decode_labels(data: bytes, width: int, height: int) -> tuple[list[dict], list[dict]]:
    from hodos.detection import original_box

    boxes, ignore = [], []
    for line in data.decode("ascii").splitlines():
        fields = line.split()
        if len(fields) != 15:
            raise ValueError("Invalid KITTI object annotation width")
        kind = fields[0]
        box = original_box([float(value) for value in fields[4:8]], width, height)
        if box is None:
            continue
        if kind in {"Car", "Truck"}:
            boxes.append(
                {
                    "canonical_id": 4 if kind == "Car" else 6,
                    "source_class": kind,
                    "box": box.model_dump(),
                }
            )
        if kind in {"DontCare", "Van", "Tram", "Misc"}:
            ignore.append({"source_class": kind, "box": box.model_dump()})
    return boxes, ignore


def acquire_kitti(root: Path, size: int = 96) -> dict:
    if not 1 <= size <= 128:
        raise ValueError("Independent panel size must be between 1 and 128")
    data = within(root, Path("data"))
    path = within(data, Path("kitti-independent"))
    path.mkdir(parents=True, exist_ok=True)
    result_path = path / "test-manifest.json"
    if result_path.exists():
        return register_kitti(root)
    storage_guard(root, 300 * 1024**2, dataset_used=tree_bytes(data))
    annotation_zip = path / "data_object_label_2.zip"
    retrieve(KITTI_LABELS, annotation_zip, KITTI_LABEL_BYTES, KITTI_LABEL_BYTES)
    verify_hash(annotation_zip, KITTI_LABEL_SHA256)
    exact, perceptual, coco_splits = coco_fingerprints(root, path)
    rows, exclusions = [], Counter()
    images = path / "images"
    images.mkdir(exist_ok=True)
    with ZipFile(annotation_zip) as annotations:
        safe_zip(annotations)
        label_paths = [
            entry.filename
            for entry in annotations.infolist()
            if entry.filename.startswith("training/label_2/") and entry.filename.endswith(".txt")
        ]
        label_paths.sort(key=lambda name: hashlib.sha256(f"42:{name}".encode()).digest())
        trucks, remaining = [], []
        for label in label_paths:
            target = trucks if b"\nTruck " in b"\n" + annotations.read(label) else remaining
            target.append(label)
        order = trucks[: size // 3] + remaining + trucks[size // 3 :]
        with RemoteZip(KITTI_IMAGES, KITTI_IMAGES_BYTES) as remote, ZipFile(remote) as archive:
            safe_zip(archive)
            for label in order:
                image_id = Path(label).stem
                entry = f"training/image_2/{image_id}.png"
                contents = archive.read(entry)
                checksum = hashlib.sha256(contents).hexdigest()
                if checksum in exact:
                    exclusions["duplicated_bytes"] += 1
                    continue
                with Image.open(io.BytesIO(contents)) as picture:
                    picture.load()
                    width, height = picture.size
                    fingerprint = difference_hash(picture)
                if any((fingerprint ^ other).bit_count() <= 4 for other in perceptual):
                    exclusions["possible_near_duplicate"] += 1
                    continue
                boxes, ignored = decode_labels(annotations.read(label), width, height)
                asset = images / f"{image_id}.png"
                if asset.is_file():
                    verify_hash(asset, checksum)
                else:
                    partial = asset.with_suffix(".part")
                    partial.write_bytes(contents)
                    partial.replace(asset)
                exact.add(checksum)
                perceptual.append(fingerprint)
                rows.append(
                    {
                        "id": image_id,
                        "path": asset.relative_to(root).as_posix(),
                        "asset_url": KITTI_IMAGES,
                        "archive_member": entry,
                        "sha256": checksum,
                        "acquired_at": now(),
                        "bytes": len(contents),
                        "width": width,
                        "height": height,
                        "author": (
                            "Karlsruhe Institute of Technology and Toyota Technological Institute "
                            "at Chicago"
                        ),
                        "license": LICENCE,
                        "use": "independent noncommercial public road-scene test",
                        "redistribution": (
                            "Attribution required, noncommercial, adapted media share alike"
                        ),
                        "boxes": boxes,
                        "ignore_regions": ignored,
                        "dhash": fingerprint,
                    }
                )
                if len(rows) == size:
                    break
            etag, downloaded = remote.etag, remote.transferred
    if len(rows) != size:
        raise RuntimeError("Could not fill the independent test panel")
    counts = Counter(box["source_class"] for row in rows for box in row["boxes"])
    report = {
        "schema_version": 1,
        "id": "kitti-road-independent",
        "split": "test",
        "seed": 42,
        "official_source": KITTI_PAGE,
        "license": LICENCE,
        "annotation_sha256": sha256(annotation_zip),
        "archive_etag": etag,
        "range_bytes": downloaded,
        "image_count": len(rows),
        "box_counts": dict(counts),
        "compared_to_coco": coco_splits,
        "exclusions": dict(exclusions),
        "limitations": [
            "Uses the provider's publicly annotated training partition as Hodos test; "
            "not the KITTI leaderboard",
            "Measures Car and Truck only, with seeded enrichment of Truck",
        ],
        "assets": rows,
    }
    write_json(result_path, report)
    return register_kitti(root)


def verify_kitti(root: Path) -> dict:
    canvas = within(root, Path("data/kitti-independent"))
    manifest = canvas / "test-manifest.json"
    registry = Registry(root)
    record_path = registry.directory / "datasets/kitti-road-independent.json"
    if record_path.is_file():
        record = registry.read("datasets", "kitti-road-independent", DatasetRecord)
        verify_hash(manifest, record.checksums["manifest"])
    report = json.loads(manifest.read_bytes())
    exact, candidates, coco_splits = coco_fingerprints(root, canvas)
    label_archive = canvas / "data_object_label_2.zip"
    verify_hash(label_archive, KITTI_LABEL_SHA256)
    if report["annotation_sha256"] != KITTI_LABEL_SHA256:
        raise ValueError("Independent annotation archive provenance changed")
    with ZipFile(label_archive) as annotations:
        for row in report["assets"]:
            path = within(canvas, within(root, Path(row["path"])))
            digest = verify_hash(path, row["sha256"])
            with Image.open(path) as picture:
                fingerprint = difference_hash(picture)
                labels = annotations.read(f"training/label_2/{row['id']}.txt")
                boxes, ignored = decode_labels(labels, *picture.size)
                if boxes != row["boxes"] or ignored != row["ignore_regions"]:
                    raise ValueError("Independent annotations differ from the published labels")
            if digest in exact or any(
                (fingerprint ^ other).bit_count() <= 4 for other in candidates
            ):
                raise ValueError("Independent test image overlaps the comparison corpus")
            exact.add(digest)
            candidates.append(fingerprint)
    return {key: value for key, value in report.items() if key != "assets"} | {
        "manifest_sha256": sha256(manifest),
        "compared_to_coco": coco_splits,
        "image_bytes": sum(row["bytes"] for row in report["assets"]),
    }


def register_kitti(root: Path) -> dict:
    verified = verify_kitti(root)
    registry = Registry(root)
    existing = registry.directory / "datasets/kitti-road-independent.json"
    if not existing.is_file():
        registry.put(
            "datasets",
            DatasetRecord(
                id="kitti-road-independent",
                name="KITTI independent road panel",
                version="2012",
                official_source=KITTI_PAGE,
                acquisition_source=KITTI_IMAGES,
                license=LICENCE,
                restrictions="Noncommercial use, attribution, share alike for adaptations",
                acquired_at=now(),
                local_paths={"manifest": "data/kitti-independent/test-manifest.json"},
                checksums={
                    "manifest": verified["manifest_sha256"],
                    "archive": verified["annotation_sha256"],
                },
                annotation_format="KITTI 2D box and ignore regions",
                task="detect",
                classes=[
                    ClassDefinition(canonical_id=4, name="car", model_id=0, source_name="Car"),
                    ClassDefinition(canonical_id=6, name="truck", model_id=1, source_name="Truck"),
                ],
                splits={"test": verified["image_count"]},
                status="validated",
                limitations=verified["limitations"],
                provenance={"publisher_archive_etag": verified["archive_etag"]},
                statistics={"class_instances": {"test": verified["box_counts"]}},
            ),
        )
    return verified


def acquire_demos(root: Path) -> dict:
    data = within(root, Path("data"))
    target = within(data, Path("public-demo"))
    target.mkdir(parents=True, exist_ok=True)
    config = json.loads((root / "configs/public-demo-media.json").read_bytes())
    manifest = target / "provenance.json"
    preserved = (
        {row["id"]: row for row in json.loads(manifest.read_bytes())["assets"]}
        if manifest.exists()
        else {}
    )
    storage_guard(root, len(config) * 128 * 1024**2, dataset_used=tree_bytes(data))

    def download(item):
        if previous := preserved.get(item["id"]):
            verify_hash(within(target, within(root, Path(previous["path"]))), item["sha256"])
            if derivative := previous.get("derivative"):
                verify_hash(
                    within(target, within(root, Path(derivative["path"]))), derivative["sha256"]
                )
            return previous | item
        name = item["title"].replace(" ", "_")
        key = hashlib.md5(name.encode(), usedforsecurity=False).hexdigest()
        url = f"https://upload.wikimedia.org/wikipedia/commons/{key[0]}/{key[:2]}/{quote(name)}"
        asset = within(target, Path(f"{item['id']}.{item['extension']}"))
        retrieve(url, asset, 128 * 1024**2)
        verify_hash(asset, item["sha256"])
        row = item | {
            "source_url": f"https://commons.wikimedia.org/wiki/File:{quote(name)}",
            "download_url": url,
            "acquired_at": now(),
            "bytes": asset.stat().st_size,
            "path": asset.relative_to(root).as_posix(),
            "intended_use": "Local qualitative demonstration, no ground-truth labels",
        }
        if "clip_start" in item:
            clip = asset.with_suffix(".mp4")
            recipe = [
                "-ss",
                str(item["clip_start"]),
                "-i",
                str(asset),
                "-t",
                "14",
                "-an",
                "-vf",
                "scale=min(960\\,iw):-2,format=yuv420p",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-movflags",
                "+faststart",
            ]
            if not clip.exists():
                subprocess.run(
                    [
                        "ffmpeg",
                        "-nostdin",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-n",
                        *recipe,
                        str(clip),
                    ],
                    check=True,
                )
            row["derivative"] = {
                "path": clip.relative_to(root).as_posix(),
                "sha256": sha256(clip),
                "bytes": clip.stat().st_size,
                "changes": "14 s excerpt, H.264 conversion, no audio",
                "license": item["license"],
                "acquired_at": now(),
                "source_sha256": row["sha256"],
            }
        return row

    assets, unavailable = [], []
    with ThreadPoolExecutor(max_workers=2) as workers:
        for item, work in [(item, workers.submit(download, item)) for item in config]:
            try:
                assets.append(work.result())
            except URLError as exc:
                unavailable.append({"id": item["id"], "reason": str(exc)})
    report = {"schema_version": 1, "assets": assets, "unavailable": unavailable}
    write_json(manifest, report)
    if not any("derivative" in row for row in assets) or not any(
        row["extension"] == "jpg" for row in assets
    ):
        raise RuntimeError("A usable demonstration collection requires both an image and a video")
    return report


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("acquire", "verify", "demos"))
    parser.add_argument("--size", type=int, default=96)
    args = parser.parse_args()
    if args.action == "demos":
        result = acquire_demos(workspace())
    else:
        result = (
            acquire_kitti(workspace(), args.size)
            if args.action == "acquire"
            else verify_kitti(workspace())
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
