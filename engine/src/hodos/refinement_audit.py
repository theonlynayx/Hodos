"""Inventory saved research and verify file provenance without running inference."""

import argparse
import json
from hashlib import sha256 as hash_bytes
from pathlib import Path
from zipfile import ZipFile

from hodos.datasets import validate
from hodos.public_data import verify_kitti
from hodos.research import (
    DatasetRecord,
    ExperimentRecord,
    ModelRecord,
    Registry,
    now,
    sha256,
    storage_guard,
    tree_bytes,
    within,
    workspace,
    write_json,
)
from hodos.semantic_data import read_semantic
from hodos.tracking_eval import tracking_manifest

SCORE_FILES = {"evaluation.json", "benchmark.json"}
EXTRA_EVIDENCE = SCORE_FILES | {
    "evaluation-curves.json",
    "history.json",
    "predictions.json",
    "resource-samples.json",
}
WEIGHT_TYPES = {".pt", ".pth", ".ckpt", ".onnx", ".safetensors"}


def fingerprint(root: Path, path: Path, expected: str | None = None) -> dict:
    relative = path.relative_to(root).as_posix()
    if not path.is_file():
        return {"path": relative, "state": "missing", "expected_sha256": expected}
    actual = sha256(path)
    return {
        "path": relative,
        "bytes": path.stat().st_size,
        "sha256": actual,
        "expected_sha256": expected,
        "state": "recorded"
        if expected is None
        else "verified"
        if actual == expected
        else "mismatch",
    }


def confusion_errors(classes: list[str], matrix: list[list[int]], *, background: bool) -> dict:
    """Ultralytics rows are predictions. SegFormer rows are ground truth."""
    size = len(classes) + background
    if (
        len(matrix) != size
        or any(len(row) != size for row in matrix)
        or any(value < 0 or int(value) != value for row in matrix for value in row)
    ):
        raise ValueError("Confusion matrix has invalid dimensions or counts")
    targets = list(zip(*matrix, strict=True)) if background else matrix
    result = {}
    for index, label in enumerate(classes):
        counts = targets[index]
        result[label] = {
            "support": int(sum(counts)),
            "correct": int(counts[index]),
            "classified_as": {
                other: int(counts[j]) for j, other in enumerate(classes) if j != index and counts[j]
            },
        }
        if background:
            result[label].update(
                unmatched_truth=int(counts[-1]), unmatched_prediction=int(targets[-1][index])
            )
    return result


def file_checks(root: Path, registry: Registry):
    models, experiments, datasets = {}, {}, {}
    restrictions = []

    for record in registry.listing("datasets"):
        assert isinstance(record, DatasetRecord)
        files = [
            fingerprint(root, within(root, Path(path)), record.checksums.get(role))
            for role, path in record.local_paths.items()
        ]
        try:
            if record.id == "kitti-road-independent":
                verify_kitti(root)
            elif record.id == "kitti-semantic-roads":
                read_semantic(root, record)
            elif record.id == "kitti-tracking-heldout":
                tracking_manifest(root, record)
            else:
                validate(root, record)
            verification = "validated"
        except (OSError, ValueError, KeyError) as exc:
            verification = "failed"
            restrictions.append(f"{record.id}: {type(exc).__name__}: {exc}")
        datasets[record.id] = {
            "record": record.model_dump(mode="json"),
            "files": files,
            "verification": verification,
        }

    for record in registry.listing("models"):
        assert isinstance(record, ModelRecord)
        models[record.id] = {
            "record": record.model_dump(mode="json"),
            "weights": fingerprint(
                root, within(root, Path(record.weight_path)), record.weight_sha256
            ),
        }
        if record.dataset_id and record.dataset_id not in datasets:
            restrictions.append(f"{record.id}: unknown dataset")

    for record in registry.listing("experiments"):
        assert isinstance(record, ExperimentRecord)
        directory = root / "artifacts/experiments" / record.id
        checkpoints = []
        for name, expected in sorted(record.checkpoints.items()):
            # The two existing trainers publish at these paths.
            candidates = [directory / f"{name}.pt", directory / "train/weights" / f"{name}.pt"]
            selected = next((item for item in candidates if item.is_file()), candidates[0])
            checkpoints.append(fingerprint(root, within(root, selected), expected))
        manifest = (
            datasets.get(record.dataset_id, {})
            .get("record", {})
            .get("checksums", {})
            .get("manifest")
        )
        if manifest != record.manifest_sha256:
            restrictions.append(f"{record.id}: dataset manifest differs from the registered one")
        experiments[record.id] = {
            "record": record.model_dump(mode="json"),
            "checkpoints": checkpoints,
            "log": fingerprint(root, within(root, Path(record.log))),
        }

    for key, row in models.items():
        model = row["record"]
        if model["experiment_id"]:
            run = experiments.get(model["experiment_id"], {}).get("record", {})
            if (
                run.get("dataset_id") != model["dataset_id"]
                or run.get("checkpoints", {}).get("best") != model["weight_sha256"]
            ):
                restrictions.append(f"{key}: training provenance differs from its run")

    return datasets, models, experiments, restrictions


def experiment_evidence(root: Path) -> dict:
    catalog = {}
    for directory in sorted((root / "artifacts/experiments").iterdir()):
        if not directory.is_dir():
            continue
        files = [
            fingerprint(root, directory / name)
            for name in sorted(EXTRA_EVIDENCE)
            if (directory / name).is_file()
        ]
        scores = {
            name: json.loads((directory / name).read_bytes())
            for name in sorted(SCORE_FILES)
            if (directory / name).is_file()
        }
        catalog[directory.name] = {"files": files, "scores": scores}
    return catalog


def passage_panel(root: Path) -> dict:
    records = root / "artifacts/analysis/verification/v06-mot17-04"
    provenance = json.loads((records / "provenance.json").read_bytes())
    source = root / "data/analytics-independent/mot17-04"
    label_archive = source / "MOT17Labels.zip"
    with ZipFile(label_archive) as labels, labels.open(provenance["labels"]["entry"]) as stream:
        annotation = hash_bytes(stream.read()).hexdigest()
    outcome = json.loads((records / "evaluation-release.json").read_bytes())
    stage_files = [
        fingerprint(root, records / name, expected)
        for name, expected in (
            ("analytics-release.json", outcome["analytics_sha256"]),
            ("derived-human-passages.json", outcome["annotations_sha256"]),
        )
    ]
    return {
        "video": fingerprint(root, source / "source.mp4", provenance["video"]["sha256"]),
        "label_archive": fingerprint(root, label_archive, provenance["labels"]["sha256"]),
        "human_label_entry": {
            "entry": provenance["labels"]["entry"],
            "sha256": annotation,
            "state": "recorded",
        },
        "stage_files": stage_files,
        "records": {
            name: fingerprint(root, records / f"{name}.json")
            for name in ("provenance", "overlap-audit", "alignment", "evaluation-release")
        },
        "score": outcome,
    }


def run_audit(root: Path) -> dict:
    datasets, models, experiments, issues = file_checks(root, Registry(root))
    evidence = experiment_evidence(root)
    passage = passage_panel(root)
    linked_weights = {
        item["path"] for row in experiments.values() for item in row["checkpoints"]
    } | {row["weights"]["path"] for row in models.values()}
    unregistered = [
        fingerprint(root, path)
        for directory in ("artifacts/experiments", "artifacts/initialization")
        for path in sorted((root / directory).rglob("*"), key=lambda item: item.as_posix())
        if path.is_file()
        and path.suffix.lower() in WEIGHT_TYPES
        and path.relative_to(root).as_posix() not in linked_weights
    ]
    issues.extend(f"Unregistered checkpoint: {row['path']}" for row in unregistered)
    checks = (
        [item for row in experiments.values() for item in [*row["checkpoints"], row["log"]]]
        + [row["weights"] for row in models.values()]
        + [item for row in datasets.values() for item in row["files"]]
        + [passage["video"], passage["label_archive"], *passage["stage_files"]]
    )
    issues.extend(
        f"{item.get('path', 'MOT17 human label entry')}: {item['state']}"
        for item in checks
        if item["state"] in {"missing", "mismatch"}
    )

    audits = {}
    for key in (
        "coco2017-yolo11n-main-eval",
        "coco2017-yolo11n-v05-lower-lr-eval",
        "coco2017-yolo11n-seg-eval",
    ):
        score = evidence[key]["scores"]["evaluation.json"]
        audits[key] = confusion_errors(
            score["class_order"], score["confusion_matrix"], background=True
        )
    score = evidence["kitti-segformer-b0-main"]["scores"]["evaluation.json"]["validation"]
    semantic = datasets["kitti-semantic-roads"]["record"]["classes"]
    classes = [item["name"] for item in sorted(semantic, key=lambda item: item["model_id"])]
    audits["kitti-segformer-b0-main/validation"] = confusion_errors(
        classes, score["confusion_matrix"], background=False
    )
    return {
        "schema_version": 1,
        "generated_at": now(),
        "free_bytes": storage_guard(root),
        "data_bytes": tree_bytes(root / "data"),
        "datasets": datasets,
        "models": models,
        "experiments": experiments,
        "experiment_evidence": evidence,
        "mot17_passage": passage,
        "development_errors": audits,
        "unique_checkpoint_files": len(linked_weights),
        "issues": sorted(set(issues)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", required=True, type=Path, help="New audit JSON under artifacts/"
    )
    args = parser.parse_args()
    root = workspace()
    output = within(root / "artifacts", args.output)
    if output.exists():
        parser.error("Output already exists. Choose a new evidence path.")
    report = run_audit(root)
    write_json(output, report)
    print(
        json.dumps(
            {
                "output": output.relative_to(root).as_posix(),
                "datasets": len(report["datasets"]),
                "models": len(report["models"]),
                "experiments": len(report["experiments"]),
                "checkpoints": report["unique_checkpoint_files"],
                "issues": report["issues"],
            }
        )
    )
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
