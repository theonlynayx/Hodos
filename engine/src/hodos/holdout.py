"""Prepare a small, manually verified independent evaluation set."""

import argparse
import io
import json
from pathlib import Path

from hodos.datasets import CANONICAL
from hodos.detection import image_inputs, original_box, video_capture
from hodos.public_data import coco_fingerprints, difference_hash
from hodos.research import (
    ClassDefinition,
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


def stage(root: Path, key: str, sources: list[dict]) -> dict:
    holdout = within(root, Path("data/public-holdouts", identifier(key)))
    if not 1 <= len(sources) <= 12:
        raise ValueError("Use between one and twelve rights-reviewed source assets")
    if (Registry(root).directory / "datasets" / f"{key}.json").exists():
        raise ValueError("Dataset identifier is already registered")
    storage_guard(root, 512 * 1024**2)
    holdout.mkdir(parents=True, exist_ok=False)
    cache = root / "data/public-holdouts"
    exact, near, comparison = coco_fingerprints(root, cache)
    entries = []

    def store(image, source, digest, timestamp=None):
        fingerprint = difference_hash(image)
        if digest in exact or any((fingerprint ^ candidate).bit_count() <= 4 for candidate in near):
            return
        key = f"image-{len(entries) + 1:04d}"
        name = f"{key}.png"
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        storage_guard(root, buffer.tell())
        (holdout / name).write_bytes(buffer.getvalue())
        entries.append(
            {
                "id": key,
                "path": name,
                "sha256": sha256(holdout / name),
                "source_sha256": digest,
                "timestamp_seconds": timestamp,
                "width": image.width,
                "height": image.height,
                "provenance": source,
            }
        )
        near.append(fingerprint)
        if timestamp is None:
            exact.add(digest)

    for source in sources:
        if not all(
            isinstance(source.get(key), str) and source[key].strip()
            for key in ("path", "source_url", "author", "license", "redistribution")
        ):
            raise ValueError(
                "Every test source requires attribution, license and redistribution status"
            )
        path = Path(source["path"])
        digest = sha256(path)
        provenance = {
            key: source[key] for key in ("source_url", "author", "license", "redistribution")
        }
        provenance.update({"acquired_at": now(), "intended_use": "independent test only"})
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            image, _ = image_inputs(path, digest)
            store(image, provenance, digest)
        else:
            from PIL import Image

            with video_capture(path) as (capture, cv, fps, frames):
                if not frames:
                    raise ValueError(
                        "Video requires a finite frame count for uniform annotation sampling"
                    )
                for index in sorted({round((frames - 1) * sample / 7) for sample in range(8)}):
                    if not capture.set(cv.CAP_PROP_POS_FRAMES, index):
                        raise ValueError("Video frame seeking failed")
                    ok, frame = capture.read()
                    if not ok:
                        raise ValueError("Video sample decoding failed")
                    rgb = Image.fromarray(cv.cvtColor(frame, cv.COLOR_BGR2RGB))
                    store(rgb, provenance, digest, index / fps)
    if not entries:
        raise ValueError("All proposed test frames overlapped or no images were available")
    manifest = {
        "schema_version": 1,
        "id": key,
        "split": "test",
        "state": "awaiting_human_review",
        "compared_to": comparison,
        "images": entries,
    }
    write_json(holdout / "manifest.json", manifest)
    write_json(
        holdout / "annotations-template.json",
        {
            "manifest_sha256": sha256(holdout / "manifest.json"),
            "annotator": "",
            "reviewer": "",
            "reviewed_at": "",
            "canonical_classes": [],
            "images": [{"id": row["id"], "reviewed": False, "boxes": []} for row in entries],
        },
    )
    return manifest


def confirm(root: Path, key: str, labels: Path) -> dict:
    holdout = within(root, Path("data/public-holdouts", identifier(key)))
    registry = Registry(root)
    if (registry.directory / "datasets" / f"{key}.json").exists():
        raise ValueError("Dataset identifier is already registered")
    manifest = json.loads((holdout / "manifest.json").read_bytes())
    review = json.loads(labels.read_bytes())
    verify_hash(holdout / "manifest.json", review["manifest_sha256"])
    annotator, reviewer, date = (
        review.get(key, "").strip() for key in ("annotator", "reviewer", "reviewed_at")
    )
    if not annotator or not reviewer or not date or annotator.casefold() == reviewer.casefold():
        raise ValueError(
            "Independent human review requires separate documented annotator and reviewer"
        )
    categories = review["canonical_classes"]
    if (
        not categories
        or any(
            type(category) is not int or not 0 <= category < len(CANONICAL)
            for category in categories
        )
        or len(set(categories)) != len(categories)
    ):
        raise ValueError("Declare the unique canonical classes reviewed in every image")
    assets = {row["id"]: row for row in manifest["images"]}
    checked = set()
    for row in review["images"]:
        asset = assets.get(row["id"])
        if asset is None or row["id"] in checked or row["reviewed"] is not True:
            raise ValueError("Each manifest image needs one reviewed annotation record")
        checked.add(row["id"])
        verify_hash(within(holdout, Path(asset["path"])), asset["sha256"])
        for item in row["boxes"]:
            coords = item["xyxy"]
            category = item["canonical_id"]
            if type(category) is not int or category not in categories:
                raise ValueError("Annotation class is outside the reviewed taxonomy")
            box = original_box(coords, asset["width"], asset["height"])
            if box is None or list(box.model_dump().values()) != coords:
                raise ValueError("Manual box has invalid original coordinates")
    if checked != assets.keys():
        raise ValueError("Review is incomplete")
    registered = holdout / "registered-test.json"
    registered_at = now()
    write_json(
        registered,
        manifest
        | {
            "state": "human_review_declared",
            "review": review,
            "registered_at": registered_at,
        },
    )
    registry.put(
        "datasets",
        DatasetRecord(
            id=key,
            name=key,
            version="1",
            official_source="Per-asset sources in the private holdout manifest",
            acquisition_source="Rights-reviewed imported media",
            license="Per-asset licenses in the private holdout manifest",
            restrictions="Independent test only. Follow per-asset restrictions.",
            acquired_at=registered_at,
            local_paths={"manifest": registered.relative_to(root).as_posix()},
            checksums={"manifest": sha256(registered)},
            annotation_format="Human-reviewed original-pixel boxes",
            task="detect",
            classes=[
                ClassDefinition(
                    canonical_id=category,
                    model_id=index,
                    name=CANONICAL[category],
                    source_name=CANONICAL[category],
                )
                for index, category in enumerate(categories)
            ],
            splits={"test": len(assets)},
            status="validated",
            limitations=["Declared reviewed taxonomy only. Sampling limits are study-specific."],
            provenance={"reviewed_at": date},
            statistics={},
        ),
    )
    return {"id": key, "split": "test", "images": len(assets), "state": "human_review_declared"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("stage", "confirm"))
    parser.add_argument("id")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    result = (
        stage(workspace(), args.id, json.loads(args.input.read_bytes()))
        if args.action == "stage"
        else confirm(workspace(), args.id, args.input)
    )
    print(json.dumps(result, indent=2))
