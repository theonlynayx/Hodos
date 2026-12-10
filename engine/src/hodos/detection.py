"""Offline model resolution, image orientation, video sampling and detection."""

import json
from collections.abc import Callable
from contextlib import contextmanager
from importlib import import_module, metadata
from math import isfinite
from pathlib import Path
from platform import python_version

from PIL import Image, ImageOps, UnidentifiedImageError

from hodos.datasets import CANONICAL, class_definitions
from hodos.detection_types import (
    AnalysisResult,
    Box,
    Detection,
    DetectionConfig,
    FrameResult,
    MediaInfo,
    ModelSnapshot,
    SemanticLayer,
)
from hodos.instance_masks import mask_contours, mask_raster
from hodos.research import ExperimentRecord, ModelRecord, Registry, now, sha256
from hodos.scene import FAILURES, SceneSession
from hodos.scene_types import FrameIdentity, ModelRole, SceneModel
from hodos.semantic import PALETTE, semantic_predictor
from hodos.semantic_data import IGNORE, NAMES, SUPPORTED, TAXONOMY, UNSUPPORTED
from hodos.tracking import TrackSession
from hodos.training import offline_runtime, trusted_weight

MAX_PIXELS = 40_000_000
MAX_SAMPLES = 2000
MAX_DECODES = 250_000


class MediaError(ValueError):
    """A media error with a stable, localizable diagnostic code."""


class StopAnalysis(Exception):
    """Progress callback requested a controlled stop."""


def model_snapshot(model: ModelRecord) -> ModelSnapshot:
    return ModelSnapshot(
        id=model.id,
        version=model.version,
        architecture=model.architecture,
        lifecycle=model.status,
        checkpoint_sha256=model.weight_sha256,
    )


def canonical_classes(model: ModelRecord) -> list[dict]:
    if model.architecture == "segformer-b0":
        expected = [
            {"id": NAMES.index(name), "name": name, "model_id": index}
            for index, name in enumerate(SUPPORTED)
        ]
        present = [
            {"id": item.canonical_id, "name": item.name, "model_id": item.model_id}
            for item in model.classes
        ]
        if present != expected:
            raise MediaError("model_taxonomy")
        return expected
    if model.status == "pretrained_reference":
        # The upstream COCO-80 IDs differ from dataset category IDs and local dense IDs.
        lookup = {
            "person": 0,
            "bicycle": 1,
            "car": 2,
            "motorcycle": 3,
            "bus": 5,
            "truck": 7,
            "traffic_light": 9,
            "stop_sign": 11,
        }
        return [
            {"id": entry.canonical_id, "name": entry.name, "model_id": lookup[entry.name]}
            for entry in class_definitions("coco2017")
        ]
    result = []
    seen = set()
    model_ids = set()
    for entry in model.classes:
        if (
            entry.canonical_id >= len(CANONICAL)
            or CANONICAL[entry.canonical_id] != entry.name
            or entry.canonical_id in seen
            or entry.model_id in model_ids
        ):
            raise MediaError("model_taxonomy")
        seen.add(entry.canonical_id)
        model_ids.add(entry.model_id)
        result.append({"id": entry.canonical_id, "name": entry.name, "model_id": entry.model_id})
    if not result or model_ids != set(range(len(result))):
        raise MediaError("model_taxonomy")
    return result


def model_tasks(model: ModelRecord) -> tuple[str, ...]:
    if model.task == "detect" and model.architecture in {"yolo11n", "yolo11s"}:
        return "detect", "track"
    if model.task == "segment" and model.architecture == "yolo11n-seg":
        return (
            ("instance", "track_instance")
            if model.status == "pretrained_reference"
            else (
                "instance",
                "track_instance",
                "scene",
            )
        )
    if model.task == "segment" and model.architecture == "segformer-b0":
        return ("semantic",)
    return ()


def resolve_model(root: Path, config: DetectionConfig) -> tuple[ModelRecord, Path, list[dict]]:
    registry = Registry(root)
    try:
        model = registry.read("models", config.model_id, ModelRecord)
    except (OSError, ValueError) as exc:
        raise MediaError("model_unavailable") from exc
    if config.task not in model_tasks(model) or model.status == "rejected":
        raise MediaError("model_unavailable")
    if model.status != "production_approved" and not config.allow_experimental:
        raise MediaError("experimental_confirmation")
    classes = canonical_classes(model)
    if set(config.classes) - {item["id"] for item in classes}:
        raise MediaError("model_taxonomy")
    try:
        weights = trusted_weight(root, model)
        if model.status != "pretrained_reference":
            if model.experiment_id is None:
                raise ValueError("Missing experiment provenance")
            experiment = registry.read("experiments", model.experiment_id, ExperimentRecord)
            if (
                experiment.status != "completed"
                or experiment.dataset_id != model.dataset_id
                or experiment.architecture != model.architecture
                or experiment.checkpoints.get("best") != model.weight_sha256
            ):
                raise ValueError("Training evidence and registered weights disagree")
    except (OSError, ValueError) as exc:
        raise MediaError("checkpoint_verification") from exc
    return model, weights, classes


def available_models(root: Path) -> list[dict]:
    try:
        preferred = json.loads((root / "configs/scene-detector-preference.json").read_bytes())[
            "model_id"
        ]
    except (OSError, ValueError, KeyError, TypeError):
        preferred = None
    items = []
    for model in Registry(root).listing("models"):
        if (
            not isinstance(model, ModelRecord)
            or not model_tasks(model)
            or model.status == "rejected"
        ):
            continue
        try:
            classes = canonical_classes(model)
        except MediaError:
            continue
        items.append(
            {
                "model": model_snapshot(model).model_dump(),
                "classes": [
                    item | {"color": "#{:02x}{:02x}{:02x}".format(*PALETTE[item["model_id"]])}
                    for item in classes
                ]
                if model.architecture == "segformer-b0"
                else classes,
                "tasks": model_tasks(model),
                "preferred": (
                    model.id == preferred
                    and model.task == "detect"
                    and model.status in {"trained", "evaluated", "production_approved"}
                ),
            }
        )
    return items


def scene_sources(root: Path, config: DetectionConfig):
    if config.scene is None:
        return {}
    sources = {}
    for role, key in (
        ("semantic", config.scene.semantic_model_id),
        ("detector", config.scene.detector_model_id),
    ):
        if key is None:
            continue
        if role == "semantic":
            adapter = config.model_copy(
                update={
                    "model_id": key,
                    "task": "semantic",
                    "classes": [],
                    "scene": None,
                }
            )
        else:
            adapter = config.model_copy(
                update={
                    "model_id": key,
                    "task": "track" if config.kind == "video" else "detect",
                    "scene": None,
                    "image_size": 640,
                }
            )
        resolved = resolve_model(root, adapter)
        if resolved[0].status == "pretrained_reference":
            raise MediaError("scene_trained_models")
        sources[role] = (adapter, *resolved)
    return sources


def semantic_taxonomy(classes: list[dict], snapshot: ModelSnapshot) -> dict:
    return {
        "version": TAXONOMY,
        "classes": [
            item | {"color": "#{:02x}{:02x}{:02x}".format(*PALETTE[item["model_id"]])}
            for item in classes
        ],
        "ignore_index": IGNORE,
        "unsupported": UNSUPPORTED,
        "unobserved": ("not_detected", "unknown", "outside_observable_area"),
        "checkpoint": snapshot.checkpoint_sha256,
    }


def original_box(values: list[float], width: int, height: int) -> Box | None:
    if len(values) != 4 or not all(isfinite(value) for value in values):
        return None
    a, b, c, d = values
    x1, x2 = min(width, max(0, a)), min(width, max(0, c))
    y1, y2 = min(height, max(0, b)), min(height, max(0, d))
    if x2 <= x1 or y2 <= y1:
        return None
    return Box(x1=x1, y1=y1, x2=x2, y2=y2)


def media_identity(path: Path, digest: str | None = None) -> dict:
    actual = digest or sha256(path)
    return {"id": actual, "sha256": actual, "bytes": path.stat().st_size}


def image_inputs(path: Path, digest: str | None = None):
    try:
        with Image.open(path) as original:
            if (
                original.format not in {"JPEG", "PNG", "WEBP"}
                or getattr(original, "n_frames", 1) != 1
            ):
                raise MediaError("image_unsupported")
            if original.width * original.height > MAX_PIXELS:
                raise MediaError("media_limit")
            fmt = original.format
            orientation = original.getexif().get(274, 1)
            image = ImageOps.exif_transpose(original).convert("RGB")
    except (OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise MediaError("image_decode") from exc
    return image, MediaInfo(
        **media_identity(path, digest),
        kind="image",
        format=fmt,
        width=image.width,
        height=image.height,
        orientation=orientation if orientation in range(1, 9) else 1,
    )


def valid_fps(value: float) -> float:
    if not isfinite(value) or not 0 < value <= 240:
        raise MediaError("video_fps")
    return value


def frame_timestamp(milliseconds: float, index: int, fps: float, previous: float):
    nominal = index / fps
    if isfinite(milliseconds) and milliseconds >= 0 and milliseconds / 1000 > previous:
        return milliseconds / 1000, "container"
    return max(nominal, previous + 1 / fps), "nominal_fps"


@contextmanager
def video_capture(path: Path):
    cv = import_module("cv2")
    capture = cv.VideoCapture(str(path), cv.CAP_FFMPEG)
    try:
        if not capture.isOpened():
            raise MediaError("video_decode")
        fps = valid_fps(float(capture.get(cv.CAP_PROP_FPS)))
        frames = float(capture.get(cv.CAP_PROP_FRAME_COUNT))
        count = int(frames) if isfinite(frames) and frames > 0 else None
        if count is not None and count > MAX_DECODES:
            raise MediaError("media_limit")
        yield capture, cv, fps, count
    finally:
        capture.release()


def inference_runtime(root: Path, config: DetectionConfig, weights: Path, classes: list[dict]):
    try:
        ultra, torch = offline_runtime(root)
    except ModuleNotFoundError as exc:
        raise MediaError("inference_dependencies") from exc
    if config.device == "cuda" and not torch.cuda.is_available():
        raise MediaError("cuda_unavailable")
    if config.device == "cpu":
        torch.set_num_threads(min(4, torch.get_num_threads()))
    # The vendor's string selector mutates CUDA_VISIBLE_DEVICES for the whole engine.
    device = torch.device("cuda:0" if config.device == "cuda" else "cpu")
    instance = config.task in {"instance", "track_instance"}
    track = config.task in {"track", "track_instance"}
    network = ultra.YOLO(str(weights), task="segment" if instance else "detect")
    by_id = {item["model_id"]: item for item in classes}
    if any(
        network.names.get(key, "").replace(" ", "_") != item["name"] for key, item in by_id.items()
    ):
        raise MediaError("model_taxonomy")
    filters = [
        key for key, item in by_id.items() if not config.classes or item["id"] in config.classes
    ]

    def predict(image, width: int, height: int) -> list[Detection]:
        result = network.predict(
            image,
            device=device,
            imgsz=config.image_size,
            conf=min(config.confidence, config.tracking.low_threshold)
            if track
            else config.confidence,
            iou=config.iou,
            classes=filters,
            max_det=300,
            verbose=False,
            save=False,
        )[0]
        if result.orig_shape != (height, width):
            raise MediaError("coordinate_mismatch")
        output = []
        if result.boxes is None:
            return output
        masks = (
            result.masks.data.detach().cpu().numpy()
            if instance and result.masks is not None
            else None
        )
        for index, row in enumerate(result.boxes.data.detach().cpu().tolist()):
            x1, y1, x2, y2, confidence, cls = row
            item = by_id.get(int(cls))
            box = original_box([x1, y1, x2, y2], width, height)
            if item and box and isfinite(confidence):
                output.append(
                    Detection(
                        canonical_id=item["id"],
                        model_class_id=int(cls),
                        label=item["name"],
                        confidence=confidence,
                        box=box,
                        mask=mask_contours(masks[index], width, height)
                        if masks is not None
                        else None,
                        mask_raster=mask_raster(masks[index], width, height)
                        if masks is not None
                        else None,
                    )
                )
        return output

    info = {
        "python": python_version(),
        "torch": str(torch.__version__),
        "ultralytics": str(ultra.__version__),
        "device": config.device,
    }
    if config.device == "cuda":
        info.update({"cuda": str(torch.version.cuda), "gpu": torch.cuda.get_device_name(0)})
    return predict, info


def analyze(
    root: Path,
    run_id: str,
    path: Path,
    config: DetectionConfig,
    progress: Callable[[int, int, int | None, int], bool],
    digest: str | None = None,
    expected_model: ModelSnapshot | None = None,
    expected_scene_models: dict[ModelRole, ModelSnapshot] | None = None,
) -> AnalysisResult:
    model, weights, classes = resolve_model(root, config)
    snapshot = model_snapshot(model)
    if expected_model is not None and snapshot != expected_model:
        raise MediaError("checkpoint_changed")
    auxiliary = scene_sources(root, config)
    if expected_scene_models is not None and expected_scene_models != {
        role: model_snapshot(spec[1]) for role, spec in auxiliary.items()
    }:
        raise MediaError("checkpoint_changed")
    started = now()
    source = None
    frames: list[FrameResult] = []
    warnings: list[str] = []
    errors: list[str] = []
    runtime = {"python": python_version(), "device": config.device}
    tracker = None
    scene_session: SceneSession | None = None
    segment = config.task == "semantic"
    tracked = config.task in {"track", "track_instance"}
    decoded = detections = 0
    status = "completed"

    def tick(total):
        if not progress(decoded, len(frames), total, detections):
            raise StopAnalysis

    def start_adapter(adapter, weight, taxonomy):
        if adapter.task == "semantic":
            try:
                predict, info = semantic_predictor(
                    weight,
                    "cuda:0" if adapter.device == "cuda" else "cpu",
                    adapter.classes,
                )
            except ModuleNotFoundError as exc:
                raise MediaError("inference_dependencies") from exc
            return (lambda image, *_: predict(image)), {"python": python_version()} | info
        return inference_runtime(root, adapter, weight, taxonomy)

    def start_predictor(total):
        nonlocal scene_session
        if config.scene is None:
            return start_adapter(config, weights, classes)
        primary = config.model_copy(
            update={
                "task": "track_instance" if config.kind == "video" else "instance",
                "scene": None,
            }
        )
        specs = {"instance": (primary, model, weights, classes), **auxiliary}
        predictors = {}
        failures = {}
        provenance = {}
        info = {"python": python_version(), "device": config.device}
        for role, (adapter, active_model, weight, taxonomy) in specs.items():
            metrics = active_model.metrics
            scope = "COCO development validation; experimental checkpoint"
            if role == "semantic":
                scope = "KITTI semantic development validation"
                if active_model.id == "kitti-segformer-b0-main":
                    metrics = metrics | {"road_iou": 0.7607, "sidewalk_iou": 0.2675}
                    scope = (
                        "KITTI semantic held-out test; per-class IoU has class-dependent support"
                    )
                elif {"test_road_iou", "test_sidewalk_iou"} <= metrics.keys():
                    metrics = metrics | {
                        "road_iou": metrics["test_road_iou"],
                        "sidewalk_iou": metrics["test_sidewalk_iou"],
                    }
                    scope = (
                        "KITTI semantic held-out test; per-class IoU has class-dependent support"
                    )
            provenance[role] = SceneModel(
                **model_snapshot(active_model).model_dump(),
                limits=active_model.limitations,
                reliability=metrics,
                reliability_scope=scope,
            )
            tick(total)
            try:
                predictors[role], details = start_adapter(adapter, weight, taxonomy)
                info.update({f"{role}.{key}": value for key, value in details.items()})
            except FAILURES as exc:
                failures[role] = str(exc) if isinstance(exc, MediaError) else type(exc).__name__
        scene_session = SceneSession(config, predictors, failures, provenance)
        return None, info

    def predict_frame(predict, image, index, width, height, at=None, clock=None, total=None):
        if scene_session is not None:
            assert source is not None
            identity = FrameIdentity(
                source_sha256=source.sha256,
                index=index,
                seconds=at,
                clock=clock,
                width=width,
                height=height,
            )
            return scene_session.frame(identity, image, lambda: tick(total))
        semantic = None
        if segment:
            boxes = []
            semantic = SemanticLayer.model_validate(predict(image, width, height))
        else:
            boxes = predict(image, width, height)
        if tracker is not None and at is not None:
            associations = tracker.update(boxes, width, height, index, at)
            for offset, item in enumerate(boxes):
                item.track_id = associations.get(offset)
            boxes = [
                item for item in boxes if item.confidence >= config.confidence or item.track_id
            ]
        return FrameResult(
            frame_index=index,
            timestamp_seconds=at,
            timestamp_source=clock,
            width=width,
            height=height,
            detections=boxes,
            semantic=semantic,
        )

    try:
        tick(None)
        if config.kind == "image":
            image, source = image_inputs(path, digest)
            predict, runtime = start_predictor(1)
            tick(1)
            frame = predict_frame(predict, image, 0, image.width, image.height, total=1)
            decoded, detections = 1, len(frame.detections)
            frames.append(frame)
            tick(1)
        else:
            with video_capture(path) as (capture, cv, fps, total):
                if total and min(total, int(total / fps * config.sample_hz)) > MAX_SAMPLES:
                    raise MediaError("sample_limit")
                predict, runtime = start_predictor(total)
                if scene_session is not None:
                    scene_session.start_tracking(fps)
                    runtime["tracker"] = "Ultralytics ByteTrack"
                if tracked:
                    tracker = TrackSession(
                        config.tracking, config.camera_mode, min(fps, config.sample_hz)
                    )
                    runtime["tracker"] = "Ultralytics ByteTrack"
                    if config.camera_mode != "stationary":
                        warnings.append("tracking_image_space_only")
                tick(total)
                previous, sample_at = -1.0, 0.0
                used_fallback = False
                while True:
                    success, image = capture.read()
                    if not success:
                        break
                    height, width = image.shape[:2]
                    if decoded >= MAX_DECODES or width * height > MAX_PIXELS:
                        raise MediaError("media_limit")
                    index = decoded
                    decoded += 1
                    if source is None:
                        source = MediaInfo(
                            **media_identity(path, digest),
                            kind="video",
                            format=config.extension,
                            width=width,
                            height=height,
                            fps=fps,
                            frame_count=total,
                            duration_seconds=total / fps if total else None,
                        )
                        runtime["opencv"] = metadata.version("opencv-python")
                    at, clock = frame_timestamp(
                        float(capture.get(cv.CAP_PROP_POS_MSEC)), index, fps, previous
                    )
                    previous = at
                    used_fallback |= clock == "nominal_fps"
                    if at + 1e-6 >= sample_at:
                        if len(frames) >= MAX_SAMPLES:
                            raise MediaError("sample_limit")
                        frame = predict_frame(
                            predict, image, index, width, height, at, clock, total
                        )
                        detections += len(frame.detections)
                        frames.append(frame)
                        sample_at = (int(at * config.sample_hz + 1e-6) + 1) / config.sample_hz
                        tick(total)
                    elif decoded % 10 == 0:
                        tick(total)
                if decoded == 0 or (total and decoded + max(2, total // 100) < total):
                    raise MediaError("video_incomplete")
                if used_fallback:
                    warnings.append("timestamps_nominal_fps")
                tick(total)
    except StopAnalysis:
        status = "cancelled"
    except MediaError as exc:
        errors.append(str(exc))
        status = "failed"
    except (OSError, RuntimeError, ValueError) as exc:
        errors.append("inference_failed")
        raise MediaError("inference_failed") from exc
    if scene_session is not None:
        if status == "completed" and not any(
            scene_session.stage_counts.get(role, {}).get("ok", 0)
            for role in ("instance", "detector", "semantic")
        ):
            status = "failed"
            errors.append("scene_models_failed")
        if any(counts.get("failed") for counts in scene_session.stage_counts.values()):
            warnings.append("scene_partial_outputs")
        tracker = scene_session.tracker
    semantic_info = (
        semantic_taxonomy(auxiliary["semantic"][3], model_snapshot(auxiliary["semantic"][1]))
        if "semantic" in auxiliary
        else semantic_taxonomy(classes, snapshot)
        if segment
        else None
    )
    return AnalysisResult(
        schema_version=3 if config.scene is not None else 1 if config.task == "detect" else 2,
        id=run_id,
        source=source,
        model=snapshot,
        configuration=config,
        runtime=runtime,
        started_at=started,
        completed_at=now(),
        status=status,
        decoded_frames=decoded,
        frames=frames,
        warnings=warnings,
        errors=errors,
        tracking=tracker.finish(status) if tracker else None,
        semantic_taxonomy=semantic_info,
        scene=scene_session.finish(status) if scene_session is not None else None,
    )
