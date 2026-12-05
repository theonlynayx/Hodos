"""Read-only summaries for the authenticated Model Lab."""

from pydantic import BaseModel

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


class ModelLab(BaseModel):
    datasets: list[DatasetView]
    models: list[ModelView]
    experiments: list[ExperimentView]


def model_lab() -> ModelLab:
    registry = Registry(workspace())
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
            ExperimentView.model_validate(row, from_attributes=True)
            for row in registry.listing("experiments")
            if isinstance(row, ExperimentRecord)
        ],
    )
