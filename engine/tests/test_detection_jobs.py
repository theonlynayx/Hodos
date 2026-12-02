from pathlib import Path
from threading import Event
from time import monotonic, sleep
from typing import Literal

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from hodos import detection, holdout
from hodos.analysis_jobs import AnalysisJobs
from hodos.api.app import create_app
from hodos.core.config import EngineSettings
from hodos.detection import MediaError
from hodos.detection_types import (
    AnalysisResult,
    Box,
    Detection,
    DetectionConfig,
    FrameResult,
    JobView,
    ModelSnapshot,
    Progress,
)
from hodos.gpu_lock import GpuBusy, gpu_lease
from hodos.independent_eval import metrics
from hodos.public_data import decode_labels, difference_hash
from hodos.research import (
    ClassDefinition,
    DatasetRecord,
    ModelRecord,
    Registry,
    now,
    sha256,
    write_json,
)

CONFIG = {
    "model_id": "sample-reference",
    "kind": "image",
    "extension": "jpg",
    "device": "cpu",
    "allow_experimental": True,
}


def model_fixture(
    root: Path, status: Literal["pretrained_reference", "rejected"] = "pretrained_reference"
):
    weights = root / "artifacts/initialization/sample.pt"
    weights.parent.mkdir(parents=True, exist_ok=True)
    weights.write_bytes(b"synthetic-checksum-fixture")
    model = ModelRecord(
        id="sample-reference",
        architecture="yolo11n",
        task="detect",
        status=status,
        version="fixture",
        framework="test",
        weight_path=weights.relative_to(root).as_posix(),
        weight_sha256=sha256(weights),
        dataset_id=None,
        experiment_id=None,
        classes=[],
        initialization={},
        evaluation_status="not_evaluated",
        license="fixture",
        restrictions="test only",
        limitations=[],
    )
    Registry(root).put("models", model)
    return model, weights


def test_model_selection_checkpoint_and_explicit_experimental_access(tmp_path):
    model, path = model_fixture(tmp_path)
    configuration = DetectionConfig.model_validate(CONFIG | {"classes": [4]})
    got, checked, available = detection.resolve_model(tmp_path, configuration)
    assert got.id == model.id and checked == path
    assert {"id": 4, "name": "car", "model_id": 2} in available
    with pytest.raises(MediaError, match="experimental_confirmation"):
        detection.resolve_model(
            tmp_path, configuration.model_copy(update={"allow_experimental": False})
        )
    with pytest.raises(MediaError, match="model_taxonomy"):
        detection.resolve_model(tmp_path, configuration.model_copy(update={"classes": [1]}))
    path.write_bytes(b"changed")
    with pytest.raises(MediaError, match="checkpoint_verification"):
        detection.resolve_model(tmp_path, configuration)


def test_rejected_models_and_noncanonical_taxonomy_are_ineligible(tmp_path):
    model, _ = model_fixture(tmp_path, "rejected")
    assert detection.available_models(tmp_path) == []
    with pytest.raises(MediaError, match="model_unavailable"):
        detection.resolve_model(tmp_path, DetectionConfig.model_validate(CONFIG))
    model.classes = [ClassDefinition(canonical_id=6, model_id=0, name="car", source_name="car")]
    with pytest.raises(MediaError, match="model_taxonomy"):
        detection.canonical_classes(model)


def test_orientation_and_pixel_box_validation(tmp_path):
    path = tmp_path / "orientation.jpg"
    image = Image.new("RGB", (80, 40))
    exif = image.getexif()
    exif[274] = 6
    image.save(path, exif=exif)
    view, info = detection.image_inputs(path)
    assert view.size == (40, 80)
    assert info.orientation == 6 and info.sha256 == sha256(path)
    assert detection.original_box([-5, 7, 45, 90], *view.size) == Box(x1=0, y1=7, x2=40, y2=80)
    assert detection.original_box([9, 0, 1, 6], *view.size) is None
    with pytest.raises(ValidationError):
        FrameResult(
            frame_index=0,
            width=40,
            height=80,
            detections=[
                Detection(
                    canonical_id=4,
                    model_class_id=2,
                    confidence=0.7,
                    label="car",
                    box=Box(x1=0, y1=2, x2=50, y2=70),
                ),
            ],
        )


def test_corrupt_image_and_unsupported_inference_options(tmp_path):
    media = tmp_path / "bad.jpg"
    media.write_bytes(b"not a real image")
    with pytest.raises(MediaError, match="image_decode"):
        detection.image_inputs(media)
    with pytest.raises(ValidationError):
        DetectionConfig.model_validate(CONFIG | {"extension": "mp4"})
    with pytest.raises(ValidationError):
        DetectionConfig.model_validate(CONFIG | {"confidence": 1.2})


def test_video_clock_uses_valid_container_timestamps_and_monotonic_fallback():
    assert detection.frame_timestamp(0, 0, 25.0, -1) == (0, "container")
    assert detection.frame_timestamp(61.0, 1, 25.0, 0) == (0.061, "container")
    seconds, source = detection.frame_timestamp(float("nan"), 2, 25.0, 0.061)
    assert seconds == pytest.approx(0.101)
    assert source == "nominal_fps"
    with pytest.raises(MediaError, match="video_fps"):
        detection.valid_fps(0)


def test_kitti_ground_truth_does_not_merge_vans_pedestrians_or_cyclists():
    raw = (
        b"Car 0 0 0 1 2 20 30 0 0 0 0 0 0 0\n"
        b"Truck 0 0 0 1 2 20 30 0 0 0 0 0 0 0\n"
        b"Van 0 0 0 1 2 20 30 0 0 0 0 0 0 0\n"
        b"Cyclist 0 0 0 1 2 20 30 0 0 0 0 0 0 0\n"
    )
    targets, ignored = decode_labels(raw, 40, 80)
    assert [box["canonical_id"] for box in targets] == [4, 6]
    assert [box["source_class"] for box in ignored] == ["Van"]
    assert difference_hash(Image.new("L", (10, 10), 16)) == 0


def test_independent_holdout_requires_distinct_human_review(tmp_path, monkeypatch):
    monkeypatch.setattr(holdout, "coco_fingerprints", lambda *_: (set(), [], {"val": 1}))
    photo = tmp_path / "fixture.png"
    Image.new("RGB", (32, 24), (15, 48, 65)).save(photo)
    holdout.stage(
        tmp_path,
        "reviewed-test",
        [
            {
                "path": str(photo),
                "source_url": "https://example.invalid/fixture",
                "author": "Synthetic fixture",
                "license": "CC0",
                "redistribution": "Allowed",
            }
        ],
    )
    directory = tmp_path / "data/public-holdouts/reviewed-test"
    review = directory / "review.json"
    payload = {
        "manifest_sha256": sha256(directory / "manifest.json"),
        "annotator": "Annotator",
        "reviewer": "Annotator",
        "reviewed_at": now(),
        "canonical_classes": [4],
        "images": [
            {
                "id": "image-0001",
                "reviewed": True,
                "boxes": [{"canonical_id": 4, "xyxy": [1, 2, 16, 20]}],
            }
        ],
    }
    write_json(review, payload)
    with pytest.raises(ValueError, match="separate"):
        holdout.confirm(tmp_path, "reviewed-test", review)
    payload["reviewer"] = "Reviewer"
    write_json(review, payload)
    assert holdout.confirm(tmp_path, "reviewed-test", review)["images"] == 1
    record = Registry(tmp_path).read("datasets", "reviewed-test", DatasetRecord)
    assert record.splits == {"test": 1}
    assert record.classes[0].canonical_id == 4


def test_public_metrics_apply_ignore_regions_and_one_to_one_matching():
    valid = Box(x1=0, y1=0, x2=10, y2=10)
    ignored = Box(x1=20, y1=20, x2=30, y2=30)
    overlay = Detection(canonical_id=4, model_class_id=2, confidence=0.8, label="car", box=valid)
    outcome = metrics(
        [
            {
                "id": "one",
                "boxes": [{"canonical_id": 4, "box": valid.model_dump()}],
                "ignore_regions": [{"box": ignored.model_dump()}],
                "predictions": [overlay, overlay.model_copy(update={"box": ignored}), overlay],
            }
        ]
    )
    score = outcome["per_class"]["car"]
    assert score["recall"] == 1 and score["precision"] == 0.5
    assert score["confusion_at_iou_50_conf_25"]["false_positives"] == 1


def test_gpu_lease_excludes_other_hodos_work(tmp_path):
    with gpu_lease(tmp_path, 0), pytest.raises(GpuBusy):
        with gpu_lease(tmp_path, 0):
            pytest.fail("resource exceeded")
    with gpu_lease(tmp_path, 0):
        assert True


def wait_status(jobs, key, expected):
    deadline = monotonic() + 4
    while monotonic() < deadline:
        view = jobs.get(key)
        if view.status == expected:
            return view
        sleep(0.01)
    raise AssertionError(f"Expected {expected}, observed {jobs.get(key).status}")


def test_persistent_events_cancellation_failure_and_result_export(tmp_path, monkeypatch):
    model_fixture(tmp_path)
    monkeypatch.setattr("hodos.api.analysis.storage_guard", lambda *_: 1)
    monkeypatch.setattr("hodos.analysis_jobs.storage_guard", lambda *_: 1)
    monkeypatch.setenv("HODOS_WORKSPACE", str(tmp_path))
    gate = Event()
    started = Event()

    def analyze_fixture(root, key, path, config, progress, expected_model=None, **kwargs):
        assert expected_model is not None
        if path.read_bytes() == b"broken":
            raise MediaError("video_decode")
        ongoing = progress(1, 1, 2, 0)
        started.set()
        assert ongoing and gate.wait(3)
        return AnalysisResult(
            id=key,
            model=expected_model,
            configuration=config,
            runtime={"device": "cpu"},
            started_at=now(),
            completed_at=now(),
            status="completed" if progress(2, 1, 2, 0) else "cancelled",
            decoded_frames=2,
            frames=[FrameResult(frame_index=0, width=32, height=20, detections=[])],
            warnings=[],
            errors=[],
        )

    monkeypatch.setattr("hodos.analysis_jobs.analyze", analyze_fixture)
    secret = "example-fixture-token-0123456789012345"
    settings = EngineSettings.model_validate({"origin": "http://tauri.localhost", "token": secret})
    configuration = DetectionConfig.model_validate(CONFIG)
    jobs = AnalysisJobs(tmp_path)
    auth = {"Authorization": f"Bearer {secret}"}
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
        assert client.get("/v1/analysis").status_code == 401
        assert client.post("/v1/analysis/invalid/cancel").status_code == 401
        header = auth | {"X-Hodos-Analysis": configuration.model_dump_json()}
        submitted = client.post("/v1/analysis", headers=header, content=b"image-fixture")
        assert submitted.status_code == 202
        key = submitted.json()["id"]
        assert started.wait(3)
        assert (
            client.post(f"/v1/analysis/{key}/cancel", headers=auth).json()["status"] == "cancelling"
        )
        gate.set()
        assert wait_status(jobs, key, "cancelled").result_available
        events = client.get(f"/v1/analysis/{key}/events", headers=auth).json()
        statuses = [item["status"] for item in events]
        assert statuses[0] == "pending" and statuses[-2:] == ["cancelling", "cancelled"]
        assert any(item["progress"]["analyzed_frames"] == 1 for item in events)
        exported = client.get(f"/v1/analysis/{key}/result?download=true", headers=auth)
        assert exported.status_code == 200
        assert exported.headers["content-disposition"].startswith("attachment")
        assert AnalysisResult.model_validate(exported.json()).status == "cancelled"
        failed = client.post("/v1/analysis", headers=header, content=b"broken").json()["id"]
        assert wait_status(jobs, failed, "failed").error == "video_decode"
    assert jobs.get(key).status == "cancelled"


def test_worker_recovers_persisted_running_job(tmp_path, monkeypatch):
    job_service = AnalysisJobs(tmp_path)
    job_service.start()
    job_service.close()
    model = ModelSnapshot(
        id="fixture",
        architecture="yolo11n",
        version="1",
        lifecycle="trained",
        checkpoint_sha256="1" * 64,
    )
    job = JobView(
        id="a" * 32,
        status="running",
        model=model,
        configuration=DetectionConfig.model_validate(CONFIG),
        progress=Progress(updated_at=now()),
    )
    job_service.job_directory(job.id).mkdir()
    job_service.input_path(job).write_bytes(b"temporary")
    job_service.submit(job)
    fresh = AnalysisJobs(tmp_path)
    fresh.start()
    try:
        assert wait_status(fresh, job.id, "interrupted").error == "engine_interrupted"
    finally:
        fresh.close()
    assert not job_service.input_path(job).exists()
