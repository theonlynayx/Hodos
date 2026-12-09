"""Read-only summaries for the authenticated Model Lab."""

import csv
import json
import math
import os
import shutil
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, TypeAdapter, ValidationError
from starlette.responses import FileResponse

from hodos.api.refinement_evidence import RefinementPanel, refinement_panels
from hodos.detection import available_models
from hodos.research import DatasetRecord, ExperimentRecord, ModelRecord, Registry, within, workspace
from hodos.semantic_data import SUPPORTED

FIGURES = ("BoxPR_curve.png", "MaskPR_curve.png", "confusion_matrix_normalized.png")


class DatasetView(BaseModel):
    id: str
    name: str
    status: str
    splits: dict[str, int]
    task: str
    official_source: str
    license: str
    restrictions: str
    annotation_format: str
    limitations: list[str]
    provenance: dict
    statistics: dict


class ModelView(BaseModel):
    id: str
    architecture: str
    status: str
    evaluation_status: str
    dataset_id: str | None
    experiment_id: str | None
    weight_sha256: str
    license: str
    restrictions: str
    limitations: list[str]
    metrics: dict[str, float]
    task: str
    initialization: dict
    framework: str


class ExperimentView(BaseModel):
    id: str
    kind: str
    status: str
    dataset_id: str
    created_at: str
    metrics: dict[str, float]
    limitations: list[str]
    training: dict[str, list[tuple[int, float]]]
    per_class: dict[str, dict[str, float]]
    class_order: list[str]
    confusion_matrix: list[list[int]]
    architecture: str
    initialization: dict
    configuration: dict
    observations: dict
    hardware: dict
    manifest_sha256: str
    figures: list[str]
    evaluation: dict


class DetectionEvaluation(BaseModel):
    per_class: dict[str, dict[str, float]]
    class_order: list[str]
    confusion_matrix: list[list[int]]


class ModelLab(BaseModel):
    datasets: list[DatasetView]
    models: list[ModelView]
    experiments: list[ExperimentView]
    operational: dict[str, str]
    refinement: list[RefinementPanel]


def evidence_json(path: Path) -> dict | list:
    try:
        if path.stat().st_size <= 4 * 1024**2:
            value = json.loads(path.read_bytes())
            if isinstance(value, (dict, list)):
                return value
    except (OSError, ValueError):
        pass
    return {}


def tracking_panels(root: Path) -> dict:
    directory = root / "artifacts/refinement/v0.10.4"
    output = {}
    for file, field in (("development", "results"), ("confirmation", "stationary")):
        saved = evidence_json(directory / f"{file}.json")
        if not isinstance(saved, dict) or not isinstance(saved.get(field), dict):
            continue
        output[file] = {}
        for arm, result in saved[field].items():
            overall = result.get("overall", {})
            passage = result.get("passage", {})
            output[file][arm] = {
                key: val
                for key, val in (
                    overall | passage | {"tracking_hz": result.get("tracking_hz")}
                ).items()
                if key
                in {
                    "idf1",
                    "id_switches",
                    "fragmentations",
                    "event_f1",
                    "directional_mae",
                    "coverage",
                    "eligible_seconds",
                    "human_count",
                    "tracking_hz",
                }
                and isinstance(val, (float, int))
                and math.isfinite(val)
            }
    return output


def experiment_view(root: Path, row: ExperimentRecord) -> ExperimentView:
    directory = root / "artifacts" / "experiments" / row.id
    training = {}
    try:
        with (directory / "train" / "results.csv").open(encoding="utf-8", newline="") as stream:
            for data in csv.DictReader(stream):
                epoch = int(data.get("epoch") or "")
                for key, raw in data.items():
                    if key and key.startswith(("train/", "val/", "metrics/", "lr/")) and raw:
                        try:
                            value = float(raw)
                        except ValueError:
                            continue
                        if math.isfinite(value):
                            training.setdefault(key, []).append((epoch, value))
    except (OSError, UnicodeError, ValueError, KeyError, csv.Error):
        training = {}

    history = evidence_json(directory / "history.json")
    if isinstance(history, list):
        for sample in history:
            if not isinstance(sample, dict) or not isinstance(sample.get("epoch"), int):
                continue
            for key in ("train_loss", "val_miou", "val_pixel_accuracy"):
                value = sample.get(key)
                if isinstance(value, (int, float)) and math.isfinite(value):
                    training.setdefault(key, []).append((sample["epoch"], value))
    evaluation = None
    saved = evidence_json(directory / "evaluation.json")
    structured = saved if isinstance(saved, dict) else {}
    if row.architecture.startswith("yolo") and row.kind == "evaluation":
        try:
            evaluation = TypeAdapter(DetectionEvaluation).validate_python(structured)
        except (OSError, UnicodeError, ValueError, ValidationError):
            pass
    names: list[str] = evaluation.class_order if evaluation else []
    matrix = evaluation.confusion_matrix if evaluation else []
    if row.architecture == "segformer-b0":
        validation = structured.get("validation", {})
        if isinstance(validation, dict) and isinstance(validation.get("per_class"), dict):
            if len(SUPPORTED) == len(validation.get("confusion_matrix", [])):
                names = list(SUPPORTED)
                matrix = validation["confusion_matrix"]
    if (
        matrix
        and len(matrix) == len(names) + 1
        and all(len(line) == len(matrix) for line in matrix)
    ):
        names = [*names, "background"]
    elif len(matrix) != len(names) or any(len(line) != len(names) for line in matrix):
        matrix = []
    return ExperimentView(
        id=row.id,
        kind=row.kind,
        status=row.status,
        dataset_id=row.dataset_id,
        created_at=row.created_at,
        metrics=row.metrics,
        limitations=row.limitations,
        training=training,
        per_class=evaluation.per_class if evaluation else {},
        class_order=names,
        confusion_matrix=matrix,
        architecture=row.architecture,
        initialization=row.initialization,
        configuration=row.configuration,
        observations=row.observations,
        hardware=row.hardware,
        manifest_sha256=row.manifest_sha256,
        figures=[name for name in FIGURES if (directory / "validation" / name).is_file()],
        evaluation={"tracking": tracking_panels(root)}
        if row.id == "bytetrack-v0104-replay"
        else {
            key: structured[key]
            for key in ("validation", "test", "measurements")
            if key in structured
        },
    )


def model_lab() -> ModelLab:
    root = workspace()
    registry = Registry(root)
    options = available_models(root)
    operational = {}
    for role, capability in (("detect", "detect"), ("instance", "scene"), ("semantic", "semantic")):
        compatible = [item for item in options if capability in item["tasks"]]
        chosen = next((item for item in compatible if item["preferred"]), None) or next(
            (
                item
                for item in compatible
                if item["model"]["lifecycle"] in {"production_approved", "evaluated", "trained"}
            ),
            None,
        )
        if chosen:
            operational[role] = chosen["model"]["id"]
    return ModelLab(
        datasets=[
            DatasetView.model_validate(row, from_attributes=True)
            for row in registry.listing("datasets")
            if isinstance(row, DatasetRecord)
        ],
        models=[
            ModelView.model_validate(row, from_attributes=True)
            for row in registry.listing("models")
            if isinstance(row, ModelRecord)
        ],
        experiments=[
            experiment_view(root, row)
            for row in registry.listing("experiments")
            if isinstance(row, ExperimentRecord)
        ],
        operational=operational,
        refinement=refinement_panels(root),
    )


def lab_figure(experiment: str, figure: str):
    root = workspace()
    try:
        Registry(root).read("experiments", experiment, ExperimentRecord)
        if figure not in FIGURES:
            raise ValueError()
        path = within(root, Path("artifacts/experiments", experiment, "validation", figure))
        if not path.is_file() or path.stat().st_size > 8 * 1024**2:
            raise ValueError()
    except (OSError, ValueError):
        raise HTTPException(404, "research_evidence_unavailable") from None
    return FileResponse(path, media_type="image/png")


def local_storage():
    root = workspace()
    disk = shutil.disk_usage(root)
    checkpoints = Registry(root).listing("models")
    size = 0
    files = set()
    for model in checkpoints:
        if isinstance(model, ModelRecord):
            try:
                path = within(root, Path(model.weight_path))
                stat = path.stat()
                key = (stat.st_dev, stat.st_ino)
                if key not in files:
                    files.add(key)
                    size += stat.st_size
            except (OSError, ValueError):
                continue

    def logical_bytes(directory: Path) -> int | None:
        if not directory.is_dir():
            return None
        total = 0
        for folder, dirs, names in os.walk(directory, followlinks=False):
            dirs[:] = [
                name
                for name in dirs
                if not (Path(folder) / name).is_junction()
                and not (Path(folder) / name).is_symlink()
            ]
            for name in names:
                path = Path(folder) / name
                try:
                    if not path.is_symlink():
                        total += path.stat().st_size
                except OSError:
                    continue
        return total

    return {
        "free_bytes": disk.free,
        "total_bytes": disk.total,
        "checkpoint_bytes": size,
        "project_bytes": logical_bytes(root / "artifacts/projects"),
        "dataset_bytes": logical_bytes(root / "data"),
        "cache_bytes": logical_bytes(root / "cache"),
    }
