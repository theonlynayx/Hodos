"""Read-only summaries for the authenticated Model Lab."""

import csv
import json
import math
from pathlib import Path

from pydantic import BaseModel, TypeAdapter, ValidationError

from hodos.research import DatasetRecord, ExperimentRecord, ModelRecord, Registry, workspace


class DatasetView(BaseModel):
    id: str
    name: str
    status: str
    splits: dict[str, int]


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


class DetectionEvaluation(BaseModel):
    per_class: dict[str, dict[str, float]]
    class_order: list[str]
    confusion_matrix: list[list[int]]


class ModelLab(BaseModel):
    datasets: list[DatasetView]
    models: list[ModelView]
    experiments: list[ExperimentView]


def experiment_view(root: Path, row: ExperimentRecord) -> ExperimentView:
    directory = root / "artifacts" / "experiments" / row.id
    training = {}
    metrics = ("metrics/mAP50-95(B)", "metrics/mAP50-95(M)")
    try:
        with (directory / "train" / "results.csv").open(encoding="utf-8", newline="") as stream:
            for data in csv.DictReader(stream):
                epoch = int(data["epoch"])
                for key in metrics:
                    if data.get(key):
                        value = float(data[key])
                        if math.isfinite(value) and 0 <= value <= 1:
                            training.setdefault(key, []).append((epoch, value))
    except (OSError, UnicodeError, ValueError, KeyError, csv.Error):
        training = {}

    evaluation = None
    if row.architecture.startswith("yolo") and row.kind == "evaluation":
        try:
            payload = json.loads((directory / "evaluation.json").read_text(encoding="utf-8"))
            evaluation = TypeAdapter(DetectionEvaluation).validate_python(payload)
        except (OSError, UnicodeError, ValueError, ValidationError):
            pass
    names = evaluation.class_order if evaluation else []
    matrix = evaluation.confusion_matrix if evaluation else []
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
    )


def model_lab() -> ModelLab:
    root = workspace()
    registry = Registry(root)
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
    )
