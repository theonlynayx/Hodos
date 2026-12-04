"""Prepare a bounded, rights-reviewed local annotation catalog."""

import json
from importlib import import_module
from pathlib import Path

from PIL import Image, ImageOps

from hodos.annotation_types import PanelInput
from hodos.detection import video_capture
from hodos.public_data import difference_hash
from hodos.research import sha256, storage_guard, verify_hash, within, workspace, write_json

CATALOG = Path("artifacts/refinement/v0.11.0/panels.json")


def load_catalog(root: Path) -> dict:
    path = root / CATALOG
    return json.loads(path.read_bytes())["presets"] if path.exists() else {}


def prepare(root: Path):
    from hodos.annotations import at_frame

    storage_guard(root, 64 * 1024**2)
    source = root / "configs/refinement/annotation-panels.json"
    catalog = json.loads(source.read_bytes())
    known = json.loads((root / "data/kitti-independent/coco-fingerprints.json").read_bytes())
    presets, fingerprints = {}, {}
    for asset in catalog:
        path = within(root, Path(asset["path"]))
        digest = verify_hash(path, asset["sha256"])
        if "original" in asset:
            verify_hash(
                within(root, Path(asset["original"])), asset["provenance"]["original_sha256"]
            )
        sample_keys = []
        if path.suffix in {".jpg", ".png"}:
            with Image.open(path) as picture:
                sample_keys.append(difference_hash(ImageOps.exif_transpose(picture)))
            end = 0
        else:
            with video_capture(path) as (capture, cv, fps, frames):
                if not frames:
                    raise ValueError("Unknown source duration")
                end = frames - 1
                for index in sorted({round(end * k / 7) for k in range(8)}):
                    image = at_frame(capture, cv, index, fps)
                    sample_keys.append(
                        difference_hash(Image.fromarray(cv.cvtColor(image, cv.COLOR_BGR2RGB)))
                    )
        fingerprints[asset["id"]] = {
            "split": asset["split"],
            "sha256": digest,
            "dhash": sample_keys,
            "camera": asset["provenance"]["camera_group"],
            "sequence": asset["provenance"]["sequence_group"],
            "COCO_minimum_distance": min(
                (a ^ b).bit_count() for a in sample_keys for b in known["dhash"]
            ),
        }
        for task in asset["tasks"]:
            key = f"{asset['id']}-{task}"
            panel = {
                "title": asset["title"],
                "split": asset["split"],
                "task": task,
                "start": 0,
                "end": end,
                "stationary": asset["stationary"],
                "provenance": asset["provenance"],
                "line": asset.get("line") if task == "passage" else None,
            }
            # Validate structure without allocating research annotator identities.
            PanelInput.model_validate(
                panel
                | {
                    "media_id": "0" * 32,
                    "annotators": ["schema-A", "schema-B"],
                    "reviewer": "schema-review",
                }
            )
            presets[key] = panel | {"path": asset["path"], "sha256": digest}
    separations = {}
    for a, x in fingerprints.items():
        for b, y in fingerprints.items():
            if a < b and x["split"] != y["split"]:
                distance = min((p ^ q).bit_count() for p in x["dhash"] for q in y["dhash"])
                separations[f"{a}:{b}"] = distance
                if (
                    x["sha256"] == y["sha256"]
                    or x["camera"] == y["camera"]
                    or x["sequence"] == y["sequence"]
                    or distance <= 4
                ):
                    raise ValueError(f"Potential cross-split overlap: {a}, {b}")
    if any(
        row["COCO_minimum_distance"] <= 4
        for row in fingerprints.values()
        if row["split"] == "confirmation"
    ):
        raise ValueError("Confirmation media may overlap COCO")
    payload = {
        "schema": "hodos-annotation-catalog-v1",
        "protocol_source_sha256": sha256(source),
        "presets": presets,
        "assets": fingerprints,
        "minimum_cross_split_distances": separations,
        "cohort_state": "unannotated",
        "opencv": import_module("cv2").__version__,
    }
    write_json(root / CATALOG, payload)
    return payload


if __name__ == "__main__":
    result = prepare(workspace())
    print(
        json.dumps({"presets": list(result["presets"]), "assets": len(result["assets"])}, indent=2)
    )
