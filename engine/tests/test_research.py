"""Synthetic fixtures for research bookkeeping and deterministic conversion."""

from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from PIL import Image
from pydantic import ValidationError

from hodos.datasets import (
    Candidate,
    bdd_candidates,
    class_definitions,
    convert,
    safe_zip,
    select,
    yolo_box,
)
from hodos.research import (
    DATA_BUDGET,
    FREE_FLOOR,
    DatasetRecord,
    ExperimentRecord,
    ModelRecord,
    Registry,
    sha256,
    storage_guard,
    write_json,
)
from hodos.training import TrainingConfig, mapped_classes, record_execution, trusted_weight


def test_normalize_and_clip_boxes():
    values, was_clipped = yolo_box([-10, 10, 40, 50], 100, 80)
    assert values == pytest.approx((0.2, 0.375, 0.4, 0.5))
    assert was_clipped


@pytest.mark.parametrize(
    "bad",
    [
        [0, 0, float("nan"), 1],
        [5, 0, 2, 5],
        [0, 5, 2, 5],
        [False, 0, 2, 5],
        [0, 0, 2],
    ],
)
def test_bad_boxes_are_rejected(bad):
    with pytest.raises(ValueError):
        yolo_box(bad, 25, 20)


def test_bdd_normalization_preserves_distinct_road_user_classes(tmp_path):
    labels = tmp_path / "det_train.json"
    box = {"x1": 0, "y1": 1, "x2": 9, "y2": 10}
    write_json(
        labels,
        [
            {
                "name": "one.jpg",
                "attributes": {"scene": "city street"},
                "labels": [
                    {"category": "pedestrian", "box2d": box},
                    {"category": "rider", "box2d": box},
                    {"category": "bicycle", "box2d": box},
                    {"category": "train", "box2d": box},
                ],
            },
            {"name": "two.jpg", "labels": []},
            {"name": "three.jpg", "labels": [{"category": "car"}]},
            {"name": "../escape.jpg", "labels": []},
            {"name": "unannotated.jpg"},
        ],
    )
    issues = Counter()
    frames = bdd_candidates(labels, "train", class_definitions("bdd100k"), issues)
    assert [idx for idx, _ in frames[0].boxes] == [0, 1, 2]
    assert frames[0].stratum == "city street/unknown/unknown"
    assert frames[1].boxes == [] and not frames[1].invalid
    assert frames[2].invalid and frames[3].invalid
    assert issues == {
        "category_excluded:train": 1,
        "malformed_boxes": 1,
        "malformed_image_names": 1,
        "annotation_coverage_unknown": 1,
    }


def test_explicit_reference_mapping_and_unrepresented_bdd_classes():
    coco = class_definitions("coco2017")
    names = {
        0: "person",
        1: "bicycle",
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck",
        9: "traffic light",
        11: "stop sign",
    }
    assert mapped_classes(names, coco) == {1: 0, 3: 1, 2: 2, 5: 3, 7: 4, 9: 5, 0: 6, 11: 7}
    with pytest.raises(ValueError, match="pedestrian"):
        mapped_classes(names, class_definitions("bdd100k"))


def test_selection_is_deterministic_and_reserves_rare_class():
    candidates = [
        Candidate(str(i), "train", f"{i}.jpg", boxes=[(0, [0, 0, 1, 1])]) for i in range(80)
    ]
    candidates += [Candidate("rare", "train", "rare.jpg", boxes=[(1, [0, 0, 1, 1])])]
    picked = [item.key for item in select(candidates, 20, 42)]
    assert picked == [item.key for item in select(list(reversed(candidates)), 20, 42)]
    assert picked != [item.key for item in select(candidates, 20, 43)]
    assert "rare" in picked


def test_conversion_preserves_negatives_and_detects_duplicates_and_missing_images(
    tmp_path, monkeypatch
):
    monkeypatch.setattr("hodos.datasets.storage_guard", lambda *a, **kw: FREE_FLOOR)
    source = tmp_path / "data" / "bdd100k"
    target = tmp_path / "data" / "prepared" / "fixture"
    for split in ("train", "val"):
        folder = source / "images" / split
        folder.mkdir(parents=True)
        Image.new("RGB", (10, 10), "black").save(folder / "same.jpg")
    Image.new("RGB", (10, 10), "red").save(source / "images/train/empty.jpg")
    groups = {
        "train": [
            Candidate("duplicate", "train", "same.jpg"),
            Candidate("negative", "train", "empty.jpg"),
            Candidate("missing", "train", "missing.jpg"),
        ],
        "val": [Candidate("holdout", "val", "same.jpg", boxes=[(0, [0, 0, 5, 5])])],
    }
    stream, report = convert(
        tmp_path, source, target, groups, class_definitions("bdd100k"), Counter()
    )
    assert [(row["split"], row["key"]) for row in stream] == [
        ("train", "negative"),
        ("val", "holdout"),
    ]
    assert report["issues"]["duplicate_image_content"] == report["issues"]["missing_image"] == 1
    assert report["class_instances"]["val"] == {"pedestrian": 1}
    assert (target / "labels/train/empty.txt").read_bytes() == b""
    assert (
        target / "labels/val/same.txt"
    ).read_text().strip() == "0 0.250000000 0.250000000 0.500000000 0.500000000"
    assert (source / "images/train/empty.jpg").samefile(target / "images/train/empty.jpg")


@pytest.mark.parametrize("name", ["../escape.jpg", "C:/escape.jpg", "test\\..\\escape.jpg"])
def test_archive_members_cannot_escape(tmp_path, name):
    archive = tmp_path / "bad.zip"
    with ZipFile(archive, "w") as stream:
        stream.writestr(name, "data")
    with ZipFile(archive) as stream, pytest.raises(ValueError, match="Unsafe"):
        safe_zip(stream)


def test_storage_guard_checks_free_floor_and_dataset_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "hodos.research.shutil.disk_usage", lambda _: SimpleNamespace(free=FREE_FLOOR + 9)
    )
    assert storage_guard(tmp_path, 9, dataset_used=DATA_BUDGET - 9) == FREE_FLOOR + 9
    with pytest.raises(OSError, match="free-space floor"):
        storage_guard(tmp_path, 10)
    with pytest.raises(OSError, match="dataset budget"):
        storage_guard(tmp_path, 9, dataset_used=DATA_BUDGET - 8)


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "bad/../path"},
        {"imgsz": 639},
        {"batch": 0},
        {"architecture": "external.pt"},
        {"epochs": 0},
        {"initialization": "../model"},
        {"learning_rate": float("inf")},
    ],
)
def test_config_validation(changes):
    with pytest.raises(ValidationError):
        TrainingConfig.model_validate({"id": "valid", "dataset_id": "valid"} | changes)


def example_model(tmp_path):
    relative = Path("artifacts/initialization/example.pt")
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"test fixture only")
    return ModelRecord(
        id="upstream",
        version="1",
        architecture="yolo11n",
        task="detect",
        framework="fixture",
        weight_path=relative.as_posix(),
        weight_sha256=sha256(path),
        dataset_id=None,
        experiment_id=None,
        classes=[],
        initialization={"mode": "reference"},
        status="pretrained_reference",
        evaluation_status="not_evaluated",
        license="fixture",
        restrictions="test only",
        limitations=[],
    )


def test_model_registry_roundtrip_and_checkpoint_provenance(tmp_path):
    models = Registry(tmp_path)
    model = example_model(tmp_path)
    models.put("models", model)
    assert models.read("models", model.id, ModelRecord) == model
    actual = trusted_weight(tmp_path, model)
    actual.write_bytes(b"tampered fixture")
    with pytest.raises(ValueError, match="SHA-256"):
        trusted_weight(tmp_path, model)
    with pytest.raises(ValidationError):
        ModelRecord.model_validate(model.model_dump() | {"weight_sha256": "bad"})
    with pytest.raises(ValidationError):
        ModelRecord.model_validate(model.model_dump() | {"status": "production_approved"})


def test_dataset_registry_rejects_incomplete_and_unsafe_records():
    with pytest.raises(ValidationError):
        DatasetRecord.model_validate({"id": "../data", "name": "Incomplete"})


def fixture_run():
    return ExperimentRecord(
        id="test-run",
        kind="pilot",
        status="running",
        created_at="2026-12-02T09:00:00Z",
        dataset_id="example",
        manifest_sha256="1" * 64,
        architecture="yolo11n",
        initialization={},
        configuration={},
        software={},
        git_commit="fixture",
        hardware={},
        seed=42,
        log="artifacts/run.log",
        limitations=[],
    )


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (None, "completed"),
        (RuntimeError("expected"), "failed"),
        (KeyboardInterrupt(), "interrupted"),
    ],
)
def test_experiment_lifecycle_persists_terminal_status(tmp_path, error, status):
    registry = Registry(tmp_path)
    run = fixture_run()
    if error is None:
        with record_execution(registry, run):
            assert registry.read("experiments", run.id, ExperimentRecord).status == "running"
    else:
        with pytest.raises(type(error)), record_execution(registry, run):
            raise error
    stored = registry.read("experiments", run.id, ExperimentRecord)
    assert stored.status == status
    assert bool(stored.failure) == bool(error)


def test_model_lab_api_is_authenticated_and_omits_private_checkpoint_paths(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from hodos.api.app import create_app
    from hodos.core.config import EngineSettings

    monkeypatch.setenv("HODOS_WORKSPACE", str(tmp_path))
    secret = "test-token-123456789012345678901234567890"
    settings = EngineSettings.model_validate({"origin": "http://tauri.localhost", "token": secret})
    registry = Registry(tmp_path)
    registry.put("models", example_model(tmp_path))
    registry.put("experiments", fixture_run())
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
        assert client.get("/v1/model-lab").status_code == 401
        response = client.get("/v1/model-lab", headers={"Authorization": f"Bearer {secret}"})
    assert response.status_code == 200
    assert response.json()["models"][0]["status"] == "pretrained_reference"
    assert response.json()["experiments"][0]["status"] == "running"
    assert "weight_path" not in response.text and "artifacts/" not in response.text
