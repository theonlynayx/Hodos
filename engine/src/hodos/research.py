"""Versioned local research records and shared storage controls."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

GIB = 2**30
FREE_FLOOR = 40 * GIB
DATA_BUDGET = 15 * GIB
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")
FINGERPRINT = re.compile(r"[0-9a-f]{64}")


def workspace() -> Path:
    return Path(os.environ.get("HODOS_WORKSPACE", ".")).resolve()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def identifier(value: str) -> str:
    if (
        not IDENTIFIER.fullmatch(value)
        or value.endswith(".")
        or value.split(".")[0]
        in {
            "con",
            "prn",
            "aux",
            "nul",
            *(f"com{n}" for n in range(1, 10)),
            *(f"lpt{n}" for n in range(1, 10)),
        }
    ):
        raise ValueError(f"Invalid record identifier: {value!r}")
    return value


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_hash(path: Path, expected: str) -> str:
    if not FINGERPRINT.fullmatch(expected) or sha256(path) != expected:
        raise ValueError(f"SHA-256 verification failed for {path.name}")
    return expected


def within(root: Path, path: Path) -> Path:
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root.resolve()):
        raise ValueError("Path escapes its designated storage directory")
    return candidate


def storage_guard(root: Path, additional: int = 0, *, dataset_used: int | None = None) -> int:
    free = shutil.disk_usage(root).free
    if additional < 0 or free - additional < FREE_FLOOR:
        raise OSError("The operation would cross the 40 GiB free-space floor")
    if dataset_used is not None and dataset_used + additional > DATA_BUDGET:
        raise OSError("The operation would cross the 15 GiB dataset budget")
    return free


def tree_bytes(root: Path) -> int:
    seen: set[tuple[int, int]] = set()
    total = 0
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        stat = path.stat()
        key = stat.st_dev, stat.st_ino
        if stat.st_ino and key in seen:
            continue
        seen.add(key)
        total += stat.st_size
    return total


def write_json(path: Path, data: BaseModel | dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
    ) as stream:
        temporary = Path(stream.name)
        json.dump(payload, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


class ClassDefinition(BaseModel):
    canonical_id: int = Field(ge=0)
    name: str
    model_id: int = Field(ge=0)
    source_name: str
    source_id: int | None = None


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    schema_version: Literal[1] = 1
    _valid_id = field_validator("id")(identifier)


class DatasetRecord(Record):
    name: str
    version: str
    official_source: str
    acquisition_source: str
    license: str
    restrictions: str
    acquired_at: str
    local_paths: dict[str, str]
    checksums: dict[str, str]
    annotation_format: str
    task: Literal["detect", "segment"]
    classes: list[ClassDefinition]
    splits: dict[str, int]
    status: Literal["acquired", "prepared", "validated"]
    limitations: list[str]
    provenance: dict
    statistics: dict


class ProductionApproval(BaseModel):
    training_kind: Literal["main"]
    independent_validation_id: str = Field(min_length=1)
    reviewer: str = Field(min_length=1)
    approved_at: str = Field(min_length=1)


class ModelRecord(Record):
    version: str
    architecture: str
    task: Literal["detect", "segment"]
    framework: str
    weight_path: str
    weight_sha256: str
    dataset_id: str | None
    experiment_id: str | None
    classes: list[ClassDefinition]
    initialization: dict
    status: Literal[
        "pretrained_reference",
        "pilot_trained",
        "trained",
        "evaluated",
        "production_approved",
        "rejected",
    ]
    evaluation_status: Literal["not_evaluated", "evaluated"]
    license: str
    restrictions: str
    metrics: dict[str, float] = Field(default_factory=dict)
    limitations: list[str]
    approval: ProductionApproval | None = None

    @field_validator("weight_sha256")
    @classmethod
    def valid_sha256(cls, value: str) -> str:
        if not FINGERPRINT.fullmatch(value):
            raise ValueError("Expected lowercase SHA-256")
        return value

    @model_validator(mode="after")
    def lifecycle_evidence(self) -> ModelRecord:
        if self.status in {"pilot_trained", "trained", "evaluated", "production_approved"}:
            if not self.dataset_id or not self.experiment_id:
                raise ValueError("A trained checkpoint requires dataset and experiment provenance")
        if self.status == "production_approved" and (
            self.approval is None or self.evaluation_status != "evaluated"
        ):
            raise ValueError(
                "Production approval requires main training and independent evaluation"
            )
        return self


class ExperimentRecord(Record):
    kind: Literal["baseline", "pilot", "main", "evaluation"]
    status: Literal["running", "completed", "interrupted", "failed"]
    created_at: str
    dataset_id: str
    manifest_sha256: str
    architecture: str
    initialization: dict
    configuration: dict
    software: dict
    git_commit: str
    hardware: dict
    seed: int
    log: str
    metrics: dict[str, float] = Field(default_factory=dict)
    checkpoints: dict[str, str] = Field(default_factory=dict)
    observations: dict = Field(default_factory=dict)
    failure: str | None = None
    limitations: list[str]


type ResearchRecord = DatasetRecord | ModelRecord | ExperimentRecord
type RecordKind = Literal["datasets", "models", "experiments"]
RECORD_TYPES = {"datasets": DatasetRecord, "models": ModelRecord, "experiments": ExperimentRecord}


class Registry:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.directory = within(self.root, Path("artifacts/registry"))

    def put(self, kind: RecordKind, record: ResearchRecord) -> None:
        if not isinstance(record, RECORD_TYPES[kind]):
            raise ValueError("Record belongs to a different catalog")
        write_json(within(self.directory, Path(kind, f"{record.id}.json")), record)

    def read[T: ResearchRecord](self, kind: RecordKind, key: str, schema: type[T]) -> T:
        path = within(self.directory, Path(kind, f"{identifier(key)}.json"))
        record = schema.model_validate_json(path.read_bytes())
        if record.id != key:
            raise ValueError("Record key and filename disagree")
        return record

    def listing(self, kind: RecordKind) -> list[ResearchRecord]:
        schema = RECORD_TYPES[kind]
        return [
            self.read(kind, path.stem, schema)
            for path in sorted(within(self.directory, Path(kind)).glob("*.json"))
        ]
