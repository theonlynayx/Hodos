"""Local, provenance-checked Ultralytics YOLO11 training and evaluation."""

from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import json
import logging
import math
import os
import platform
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from time import perf_counter
from typing import Literal

import psutil
from pydantic import BaseModel, ConfigDict, Field, field_validator

from hodos.datasets import validate
from hodos.gpu_lock import gpu_lease
from hodos.head_transfer import preserving_trainer
from hodos.research import (
    GIB,
    ClassDefinition,
    DatasetRecord,
    ExperimentRecord,
    ModelRecord,
    Registry,
    identifier,
    now,
    sha256,
    storage_guard,
    tree_bytes,
    verify_hash,
    within,
    write_json,
)

ULTRALYTICS_SOURCE = "https://github.com/ultralytics/assets/releases/download/v8.3.0/"
YOLO11N_UPSTREAM_SHA256 = "0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1"
YOLO11N_SEG_UPSTREAM_SHA256 = "55ed65c56c91713d23e8402371c6c49a6fd84f257f7dce452e8d70e41dcbe152"
YOLO_ARCHITECTURES = frozenset({"yolo11n", "yolo11s", "yolo11n-seg"})
LIMITATIONS = [
    "Development experiment on provider splits. Independent public test evidence is required.",
    "COCO provider validation may overlap the upstream YOLO11 pretraining corpus.",
]


class TrainingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    dataset_id: str
    architecture: str = "yolo11n"
    initialization: str | None = "yolo11n-upstream"
    epochs: int = Field(default=2, ge=1, le=500)
    imgsz: int = Field(default=640, ge=64, le=2048, multiple_of=32)
    batch: int = Field(default=4, ge=1, le=128)
    device: int = Field(default=0, ge=0, le=31)
    workers: int = Field(default=0, ge=0, le=16)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    learning_rate: float = Field(default=0.001, gt=0, le=1, allow_inf_nan=False)
    optimizer: str = "AdamW"
    patience: int = Field(default=10, ge=0, le=500)
    amp: bool = False
    preserve_classifier: bool = False
    warmup_epochs: float = Field(default=3.0, ge=0, le=10)
    warmup_bias_lr: float = Field(default=0.1, ge=0, le=1, allow_inf_nan=False)
    cache_images: Literal[False, "ram", "disk"] = False
    save_period: int = Field(default=-1, ge=-1)
    output_directory: str = "artifacts/experiments"
    kind: str = "pilot"

    _valid_identifiers = field_validator("id", "dataset_id")(identifier)

    @field_validator("architecture", "optimizer", "kind")
    @classmethod
    def known_values(cls, value: str, info) -> str:
        choices = {
            "architecture": YOLO_ARCHITECTURES,
            "optimizer": {"AdamW", "SGD", "Adam", "auto"},
            "kind": {"pilot", "main"},
        }[info.field_name]
        if value not in choices:
            raise ValueError(f"Expected one of {', '.join(sorted(choices))}")
        return value

    @field_validator("initialization")
    @classmethod
    def initialization_id(cls, value: str | None) -> str | None:
        return identifier(value) if value is not None else None


def register_reference(root: Path, architecture: str, digest: str) -> ModelRecord:
    if architecture not in YOLO_ARCHITECTURES:
        raise ValueError("Unsupported upstream YOLO11 architecture")
    if architecture == "yolo11n" and digest != YOLO11N_UPSTREAM_SHA256:
        raise ValueError("Expected the verified publisher release SHA-256 for YOLO11n")
    if architecture == "yolo11n-seg" and digest != YOLO11N_SEG_UPSTREAM_SHA256:
        raise ValueError("Expected the verified publisher release SHA-256 for YOLO11n-seg")
    filename = f"{architecture}.pt"
    weight_path = Path("artifacts/initialization", filename)
    weight = within(root, weight_path)
    verify_hash(weight, digest)
    registry = Registry(root)
    upstream_id = f"{architecture}-upstream"
    if (registry.directory / "models" / f"{upstream_id}.json").exists():
        previous = registry.read("models", upstream_id, ModelRecord)
        if previous.weight_sha256 != digest:
            raise ValueError("An upstream reference already exists with a different identity")
        return previous
    record = ModelRecord(
        id=upstream_id,
        version="v8.3.0",
        architecture=architecture,
        task="segment" if architecture.endswith("-seg") else "detect",
        framework="Ultralytics YOLO11",
        weight_path=weight_path.as_posix(),
        weight_sha256=digest,
        dataset_id=None,
        experiment_id=None,
        classes=[],
        initialization={
            "source": ULTRALYTICS_SOURCE + filename,
            "upstream_size": weight.stat().st_size,
            "verification": "publisher HTTPS release and pinned local SHA-256",
        },
        status="pretrained_reference",
        evaluation_status="not_evaluated",
        license="Ultralytics AGPL-3.0",
        restrictions="Local research. Review before distribution.",
        limitations=["Publisher weights. No Hodos optimizer updates."],
    )
    registry.put("models", record)
    return record


def trusted_weight(root: Path, model: ModelRecord) -> Path:
    path = within(root, Path(model.weight_path))
    if not path.is_relative_to(within(root, Path("artifacts"))) or path.suffix != ".pt":
        raise ValueError("Checkpoint must be a registered artifact")
    verify_hash(path, model.weight_sha256)
    return path


def offline_runtime(root: Path):
    yolo_config = within(root, Path("cache/ultralytics"))
    state = yolo_config / "Ultralytics"
    state.mkdir(parents=True, exist_ok=True)
    matplotlib_config = within(root, Path("cache/matplotlib"))
    matplotlib_config.mkdir(parents=True, exist_ok=True)
    # Ultralytics uses this cache filename for plot annotation fonts.
    # Seed it with the bundled DejaVu font to keep plots offline.
    font_cache = state / "Arial.ttf"
    if not font_cache.exists():
        spec = importlib.util.find_spec("matplotlib")
        if spec is None or spec.origin is None:
            raise RuntimeError("Matplotlib is required by the locked training environment")
        font = Path(spec.origin).with_name("mpl-data") / "fonts/ttf/DejaVuSans.ttf"
        shutil.copyfile(font, font_cache)
    os.environ["YOLO_CONFIG_DIR"] = str(yolo_config)
    os.environ["YOLO_OFFLINE"] = "true"
    os.environ["MPLCONFIGDIR"] = str(matplotlib_config)
    ultralytics = importlib.import_module("ultralytics")
    torch = importlib.import_module("torch")
    disabled = (
        "sync",
        "clearml",
        "comet",
        "dvc",
        "hub",
        "mlflow",
        "neptune",
        "raytune",
        "tensorboard",
        "wandb",
    )
    settings: dict[str, str | bool] = {
        key: False for key in disabled if key in ultralytics.settings
    }
    settings["weights_dir"] = str(within(root, Path("artifacts/initialization")))
    ultralytics.settings.update(settings)
    return ultralytics, torch


def runtime(root: Path, device: int):
    ultralytics, torch = offline_runtime(root)
    if not torch.cuda.is_available() or torch.cuda.device_count() <= device:
        raise RuntimeError(f"Expected the requested CUDA device {device}")
    with torch.cuda.device(device):
        check = torch.tensor([2.0, 3.0], device=f"cuda:{device}").square().sum()
        torch.cuda.synchronize()
        if float(check.item()) != 13.0:
            raise RuntimeError("CUDA tensor verification failed before experiment")
    return ultralytics, torch


def create_experiment(
    root: Path,
    run: Path,
    dataset: DatasetRecord,
    config: TrainingConfig,
    kind,
    initialization: dict,
    torch,
) -> ExperimentRecord:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    source_checksums = {}
    for filename in (
        "training.py",
        "datasets.py",
        "research.py",
        "head_transfer.py",
        "gpu_lock.py",
    ):
        source = Path(__file__).with_name(filename)
        relative = f"engine/src/hodos/{filename}"
        snapshot = run / "source" / relative
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, snapshot)
        source_checksums[relative] = sha256(snapshot)
    return ExperimentRecord(
        id=config.id,
        kind=kind,
        status="running",
        created_at=now(),
        dataset_id=dataset.id,
        manifest_sha256=dataset.checksums["manifest"],
        architecture=config.architecture,
        initialization=initialization,
        configuration=config.model_dump(),
        software={
            "python": sys.version.split()[0],
            **{
                pkg: importlib.metadata.version(pkg)
                for pkg in (
                    "ultralytics",
                    "torch",
                    "torchvision",
                    "numpy",
                    "opencv-python",
                    "hodos-engine",
                )
            },
            "source_sha256": source_checksums,
        },
        git_commit=commit,
        hardware={
            "os": platform.platform(),
            "device": f"cuda:{config.device}",
            "gpu": torch.cuda.get_device_name(config.device),
            "cuda": torch.version.cuda,
            "vram_bytes": torch.cuda.get_device_properties(config.device).total_memory,
        },
        seed=config.seed,
        log=(run / "console.log").relative_to(root).as_posix(),
        limitations=list(LIMITATIONS) + dataset.limitations,
    )


@contextmanager
def record_execution(registry: Registry, record: ExperimentRecord):
    registry.put("experiments", record)
    log = logging.FileHandler(within(registry.root, Path(record.log)), encoding="utf-8")
    logger = logging.getLogger("ultralytics")
    logger.addHandler(log)
    try:
        yield
    except BaseException as exc:
        record.status = "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed"
        record.failure = f"{type(exc).__name__}: {exc}"
        logger.error("Experiment did not complete: %s", record.failure)
        raise
    else:
        record.status = "completed"
        record.failure = None
    finally:
        logger.removeHandler(log)
        log.close()
        registry.put("experiments", record)


class Samples:
    """Collect local process RSS and coarse device-wide NVIDIA samples."""

    def __init__(self, device: int):
        self.device = device
        self.stop = Event()
        self.rows: list[dict] = []
        self.thread = Thread(target=self.sample, daemon=True)

    def sample(self):
        process = psutil.Process()
        while not self.stop.is_set():
            row: dict = {"at": now(), "rss_bytes": process.memory_info().rss}
            try:
                result = subprocess.run(
                    [
                        "nvidia-smi",
                        "-i",
                        str(self.device),
                        "--query-gpu=utilization.gpu,memory.used",
                        "--format=csv,noheader,nounits",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=2,
                    check=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                utilization, memory = (
                    int(part.strip()) for part in result.stdout.strip().split(",")
                )
                row.update({"gpu_utilization_percent": utilization, "gpu_memory_used_mib": memory})
            except (OSError, subprocess.SubprocessError, ValueError):
                pass
            self.rows.append(row)
            self.stop.wait(1)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(timeout=3)


def finite_metrics(metrics) -> dict[str, float]:
    result = {
        str(name): float(value)
        for name, value in metrics.results_dict.items()
        if math.isfinite(float(value))
    }
    precision, recall = result.get("metrics/precision(B)"), result.get("metrics/recall(B)")
    if precision is not None and recall is not None:
        result["f1_from_mean_precision_recall"] = (
            2 * precision * recall / (precision + recall) if precision + recall else 0.0
        )
    return result


def mapped_classes(names: dict[int, str], classes: list[ClassDefinition]) -> dict[int, int]:
    upstream = {name.replace(" ", "_"): index for index, name in names.items()}
    unsupported = [cls.name for cls in classes if cls.name not in upstream]
    if unsupported:
        raise ValueError(f"No comparable upstream classes for: {', '.join(unsupported)}")
    return {upstream[cls.name]: cls.model_id for cls in classes}


def baseline_validator(
    mapping: dict[int, int], classes: list[ClassDefinition], task: str = "detect"
):
    vendor = importlib.import_module(f"ultralytics.models.yolo.{task}.val")
    base = vendor.SegmentationValidator if task == "segment" else vendor.DetectionValidator
    confusion = importlib.import_module("ultralytics.utils.metrics").ConfusionMatrix
    source_classes = sorted(mapping, key=mapping.__getitem__)
    channels = [0, 1, 2, 3, *(4 + model_id for model_id in source_classes)]

    class MappedValidator(base):
        def init_metrics(self, model):
            super().init_metrics(model)
            self.source_nc = len(model.names)
            self.names = {cls.model_id: cls.name for cls in classes}
            self.nc = len(self.names)
            self.metrics.names = self.names
            self.class_map = list(range(len(self.names)))
            self.confusion_matrix = confusion(names=self.names)

        def postprocess(self, preds):
            prediction = preds[0] if isinstance(preds, (list, tuple)) else preds
            if task == "segment":
                keep = channels + list(range(4 + self.source_nc, prediction.shape[1]))
                return super().postprocess((prediction[:, keep, :], preds[1]))
            return super().postprocess(prediction[:, channels, :])

    return MappedValidator


def metrics_report(metrics, classes: list[ClassDefinition]) -> dict:
    by_id = {entry.model_id: entry.name for entry in classes}

    def report_classes(metric):
        per_class = {}
        for offset, category in enumerate(metric.ap_class_index):
            p, r, map50, map_all = (float(value) for value in metric.class_result(offset))
            per_class[by_id[int(category)]] = {
                "precision": p,
                "recall": r,
                "f1": 2 * p * r / (p + r) if p + r else 0.0,
                "map50": map50,
                "map50_95": map_all,
            }
        return per_class

    result = {
        "aggregate": finite_metrics(metrics),
        "per_class": report_classes(metrics.box),
        "class_order": [item.name for item in classes],
        "speed_ms_per_image": metrics.speed,
        "confusion_matrix": metrics.confusion_matrix.matrix.tolist(),
    }
    if hasattr(metrics, "seg"):
        result["mask_per_class"] = report_classes(metrics.seg)
    return result


def capturing_validator(base, rows: list[dict], *, segment: bool = False):
    """Capture the same post-NMS boxes and optional masks seen by the validator."""

    from hodos.instance_masks import mask_raster

    ops = importlib.import_module("ultralytics.utils.ops")

    class CapturingValidator(base):
        def update_metrics(self, preds, batch):
            super().update_metrics(preds, batch)
            for index, pred in enumerate(preds):
                source = self._prepare_batch(index, batch)

                def coordinates(boxes, source=source):
                    return ops.scale_boxes(
                        source["imgsz"],
                        boxes.clone(),
                        source["ori_shape"],
                        ratio_pad=source["ratio_pad"],
                    ).tolist()

                row = {
                    "image_id": str(int(Path(source["im_file"]).stem)),
                    "shape": source["ori_shape"],
                    "targets": [
                        [int(kind), *coords]
                        for kind, coords in zip(
                            source["cls"].tolist(), coordinates(source["bboxes"]), strict=True
                        )
                    ],
                    "predictions": [
                        [int(kind), conf, *coords]
                        for kind, conf, coords in zip(
                            pred["cls"].tolist(),
                            pred["conf"].tolist(),
                            coordinates(pred["bboxes"]),
                            strict=True,
                        )
                    ],
                }
                if segment:
                    h, w = source["ori_shape"]
                    image_h, image_w = source["imgsz"]
                    dx, dy = source["ratio_pad"][1]
                    row["predicted_masks"] = [
                        mask_raster(
                            mask, w, h, (dx * mask.shape[1] / image_w, dy * mask.shape[0] / image_h)
                        ).model_dump()
                        for mask in pred["masks"].detach().cpu().numpy()
                    ]
                rows.append(row)

    return CapturingValidator


def evaluate(
    root: Path,
    config: TrainingConfig,
    model_id: str,
    *,
    save_detections: bool = False,
    record_model: bool = True,
) -> ExperimentRecord:
    with gpu_lease(root, config.device):
        return _evaluate(
            root, config, model_id, save_detections=save_detections, record_model=record_model
        )


def _evaluate(
    root: Path,
    config: TrainingConfig,
    model_id: str,
    *,
    save_detections: bool = False,
    record_model: bool = True,
) -> ExperimentRecord:
    registry = Registry(root)
    dataset = registry.read("datasets", config.dataset_id, DatasetRecord)
    model = registry.read("models", model_id, ModelRecord)
    if model.architecture != config.architecture or model.task != dataset.task:
        raise ValueError("Model, evaluation dataset and configuration tasks must match")
    if save_detections and dataset.version != "2017":
        raise ValueError("Detection capture requires COCO image identifiers")
    validate(root, dataset)
    weight = trusted_weight(root, model)
    storage_guard(root, GIB)
    ultra, torch = runtime(root, config.device)
    output = within(
        within(root, Path("artifacts")), Path(config.output_directory.removeprefix("artifacts/"))
    )
    run = within(output, Path(config.id))
    run.mkdir(parents=True, exist_ok=False)
    baseline = model.status == "pretrained_reference"
    record = create_experiment(
        root,
        run,
        dataset,
        config,
        "baseline" if baseline else "evaluation",
        {"model_id": model_id, "sha256": model.weight_sha256},
        torch,
    )
    with record_execution(registry, record), Samples(config.device) as samples:
        network = ultra.YOLO(str(weight), task=dataset.task)
        options = {}
        detections: list[dict] = []
        if baseline:
            mapping = mapped_classes(network.names, dataset.classes)
            options["validator"] = baseline_validator(mapping, dataset.classes, dataset.task)
            record.observations["class_mapping"] = {
                str(key): value for key, value in mapping.items()
            }
        elif model.classes != dataset.classes:
            raise ValueError("Checkpoint taxonomy does not match the evaluation dataset")
        if save_detections:
            segment = dataset.task == "segment"
            vendor = importlib.import_module(f"ultralytics.models.yolo.{dataset.task}.val")
            validator = options.get("validator") or (
                vendor.SegmentationValidator if segment else vendor.DetectionValidator
            )
            options["validator"] = capturing_validator(validator, detections, segment=segment)
        protocol = {"conf": 0.001, "iou": 0.7, "max_det": 300, "half": False}
        torch.cuda.reset_peak_memory_stats(config.device)
        started = perf_counter()
        result = network.val(
            data=str(within(root, Path(dataset.local_paths["config"]))),
            imgsz=config.imgsz,
            batch=config.batch,
            device=config.device,
            workers=config.workers,
            split="val",
            project=str(run),
            name="validation",
            exist_ok=True,
            plots=True,
            seed=config.seed,
            **protocol,
            **options,
        )
        elapsed = perf_counter() - started
        report = metrics_report(result, dataset.classes)
        evaluated = dataset.splits["val"]
        record.observations.update(
            {
                "evaluation_protocol": protocol,
                "evaluated_images": evaluated,
                "checkpoint_bytes": weight.stat().st_size,
                "elapsed_seconds": elapsed,
                "images_per_second_end_to_end": evaluated / elapsed,
                "torch_peak_allocated_bytes": torch.cuda.max_memory_allocated(config.device),
                "torch_peak_reserved_bytes": torch.cuda.max_memory_reserved(config.device),
                "peak_device_memory_used_mib": max(
                    (row.get("gpu_memory_used_mib", 0) for row in samples.rows), default=0
                ),
            }
        )
        curves = [
            {
                "name": name,
                "x": x.tolist(),
                "y": y.tolist(),
                "x_axis": x_name,
                "y_axis": y_name,
            }
            for name, (x, y, x_name, y_name) in zip(
                result.curves, result.curves_results, strict=True
            )
        ]
        write_json(run / "evaluation-curves.json", curves)
        if save_detections:
            manifest = json.loads((root / dataset.local_paths["manifest"]).read_bytes())
            expected = {
                row["key"]: row["image_sha256"] for row in manifest if row["split"] == "val"
            }
            observed = {row["image_id"] for row in detections}
            if observed != expected.keys() or len(detections) != len(expected):
                raise ValueError(
                    "Captured detections do not match the frozen validation membership"
                )
            path = run / "detections.json"
            write_json(
                path,
                {
                    "model_id": model.id,
                    "checkpoint_sha256": model.weight_sha256,
                    "manifest_sha256": dataset.checksums["manifest"],
                    "protocol": protocol,
                    "class_order": report["class_order"],
                    "images": [
                        row | {"image_sha256": expected[row["image_id"]]} for row in detections
                    ],
                },
            )
            record.observations["detections_sha256"] = sha256(path)
        write_json(run / "resource-samples.json", list(samples.rows))
        report["measurements"] = record.observations
        write_json(run / "evaluation.json", report)
        record.metrics = report["aggregate"]
        if record_model:
            model.evaluation_status = "evaluated"
            model.metrics = record.metrics
            registry.put("models", model)
    return record


def train(
    root: Path, config: TrainingConfig, resume: bool = False, stop_after: int | None = None
) -> ExperimentRecord:
    if stop_after is not None and (
        resume or config.kind != "pilot" or not 1 <= stop_after < config.epochs
    ):
        raise ValueError("A controlled interruption requires a separate incomplete pilot")
    with gpu_lease(root, config.device):
        return _train(root, config, resume, stop_after)


def _train(
    root: Path, config: TrainingConfig, resume: bool, stop_after: int | None
) -> ExperimentRecord:
    registry = Registry(root)
    dataset = registry.read("datasets", config.dataset_id, DatasetRecord)
    task = "segment" if config.architecture.endswith("-seg") else "detect"
    if dataset.task != task:
        raise ValueError("Training dataset task does not match the YOLO11 architecture")
    validate(root, dataset)
    free_before = storage_guard(root, 2 * GIB)
    output = within(
        within(root, Path("artifacts")), Path(config.output_directory.removeprefix("artifacts/"))
    )
    run = within(output, Path(config.id))
    ultra, torch = runtime(root, config.device)
    source = None
    if config.initialization is not None:
        source = registry.read("models", config.initialization, ModelRecord)
        if source.status != "pretrained_reference" or source.architecture != config.architecture:
            raise ValueError("Expected the matching verified upstream initialization")
        trusted_weight(root, source)
    if resume:
        record = registry.read("experiments", config.id, ExperimentRecord)
        if record.status == "completed" or record.manifest_sha256 != dataset.checksums["manifest"]:
            raise ValueError("Resume requires an interrupted experiment with the original dataset")
        role = "resume" if "resume" in record.checkpoints else "last"
        checkpoint = within(run, Path(f"train/weights/{role}.pt"))
        verify_hash(checkpoint, record.checkpoints.get(role, ""))
        network = ultra.YOLO(str(checkpoint), task=task)
        if not network.ckpt or network.ckpt.get("optimizer") is None:
            raise ValueError("The verified checkpoint does not contain resumable optimizer state")
        record.status = "running"
    else:
        run.mkdir(parents=True, exist_ok=False)
        initialization = {"mode": "random", "architecture": f"{config.architecture}.yaml"}
        if source is not None:
            initialization = {
                "mode": "transfer",
                "model_id": source.id,
                "sha256": source.weight_sha256,
            }
        record = create_experiment(
            root,
            run,
            dataset,
            config,
            "main" if config.kind == "main" else "pilot",
            initialization,
            torch,
        )
        checkpoint = None
        network = None

    steps = 0
    tracked = {}
    epochs = list(record.observations.get("epochs", []))
    epoch_started = 0.0
    started = perf_counter()

    def optimizer_step(*_):
        nonlocal steps
        steps += 1

    def start_epoch(_):
        nonlocal epoch_started
        epoch_started = perf_counter()

    def train_start(trainer):
        if trainer.device.type != "cuda":
            raise RuntimeError("Ultralytics did not select CUDA")
        name, parameter = next(
            (key, value) for key, value in trainer.model.named_parameters() if value.requires_grad
        )
        tracked.update(
            {"name": name, "before": parameter.detach().cpu().clone(), "parameter": parameter}
        )
        trainer.optimizer.register_step_post_hook(optimizer_step)
        record.observations["runtime_training"] = {
            "device": str(trainer.device),
            "amp": bool(trainer.amp),
            "initial_accumulation": int(trainer.accumulate),
            "batch": int(trainer.batch_size),
            "start_epoch": int(trainer.start_epoch) + 1,
            "trainable_parameter_elements": sum(
                p.numel() for p in trainer.model.parameters() if p.requires_grad
            ),
            "frozen_names": [
                name for name, p in trainer.model.named_parameters() if not p.requires_grad
            ],
        }
        torch.cuda.reset_peak_memory_stats(config.device)

    def epoch_end(trainer):
        storage_guard(root, 64 * 1024 * 1024)
        epoch = int(trainer.epoch) + 1
        if not epochs or epochs[-1]["epoch"] != epoch:
            epochs.append({"epoch": epoch, "seconds": perf_counter() - epoch_started})

    def checkpoint_saved(trainer):
        record.checkpoints = {
            role: sha256(Path(path))
            for role, path in (("last", trainer.last), ("best", trainer.best))
            if Path(path).is_file()
        }
        last = Path(trainer.last)
        backup = last.with_name("resume.pt")
        staged = last.with_name("resume.pt.partial")
        shutil.copyfile(last, staged)
        staged.replace(backup)
        record.checkpoints["resume"] = sha256(backup)
        epoch = int(trainer.epoch) + 1
        if not epochs or epochs[-1]["epoch"] != epoch:
            epochs.append({"epoch": epoch, "seconds": perf_counter() - epoch_started})
        record.observations.update({"completed_epochs": epoch, "epochs": epochs})
        record.metrics = {
            str(key): float(value)
            for key, value in trainer.metrics.items()
            if math.isfinite(float(value))
        }
        registry.put("experiments", record)
        if stop_after == epoch:
            raise KeyboardInterrupt("Controlled resume verification after a complete checkpoint")

    with record_execution(registry, record), Samples(config.device) as samples:
        if network is None:
            target = str(trusted_weight(root, source)) if source else f"{config.architecture}.yaml"
            network = ultra.YOLO(target, task=task)
        callbacks = {
            "on_train_start": train_start,
            "on_train_epoch_start": start_epoch,
            "on_fit_epoch_end": epoch_end,
            "on_model_save": checkpoint_saved,
        }
        for event, callback in callbacks.items():
            network.add_callback(event, callback)
        data = str(within(root, Path(dataset.local_paths["config"])))
        options = {
            "data": data,
            "imgsz": config.imgsz,
            "batch": config.batch,
            "device": config.device,
            "workers": config.workers,
            "save_period": config.save_period,
        }
        if config.preserve_classifier:
            if source is None:
                raise ValueError("Classifier preservation requires transfer initialization")
            options["trainer"] = preserving_trainer(
                [entry.name for entry in dataset.classes], record.observations, task
            )
        if resume:
            result = network.train(resume=str(checkpoint), **options)
        else:
            result = network.train(
                epochs=config.epochs,
                seed=config.seed,
                deterministic=True,
                optimizer=config.optimizer,
                lr0=config.learning_rate,
                patience=config.patience,
                amp=config.amp,
                project=str(run),
                name="train",
                exist_ok=True,
                cache=config.cache_images,
                warmup_epochs=config.warmup_epochs,
                warmup_bias_lr=config.warmup_bias_lr,
                plots=True,
                pretrained=source is not None,
                **options,
            )
        weight_dir = run / "train" / "weights"
        last, best = weight_dir / "last.pt", weight_dir / "best.pt"
        if not (last.is_file() and best.is_file()):
            raise RuntimeError("Training did not produce both expected checkpoints")
        before = tracked["before"]
        after = tracked["parameter"].detach().cpu()
        max_delta = float((after - before).abs().max().item())
        changed = int(torch.count_nonzero(after != before).item())
        if steps <= 0 or changed <= 0 or not math.isfinite(max_delta):
            raise RuntimeError("Training completed without verified parameter updates")
        record.checkpoints = {"best": sha256(best), "last": sha256(last)}
        reloaded = ultra.YOLO(str(best), task=task)
        if list(reloaded.names.values()) != [item.name for item in dataset.classes]:
            raise ValueError("Reloaded checkpoint has an unexpected detection taxonomy")
        manifest = within(root, Path(dataset.local_paths["manifest"]))
        holdout = next(row for row in json.loads(manifest.read_bytes()) if row["split"] == "val")
        preview = str(within(manifest.parent, Path(holdout["image"])))
        predictions = reloaded.predict(
            source=preview, device=config.device, imgsz=config.imgsz, save=False, verbose=False
        )
        if len(predictions) != 1 or predictions[0].boxes is None:
            raise RuntimeError("Reloaded checkpoint did not return a detection result")
        record.metrics = finite_metrics(result)
        report = metrics_report(result, dataset.classes)
        write_json(run / "evaluation.json", report)
        record.observations.update(
            {
                "elapsed_seconds": perf_counter() - started,
                "epochs": epochs,
                "optimizer_steps": steps,
                "parameter_name": tracked["name"],
                "changed_parameter_elements": changed,
                "parameter_max_abs_delta": max_delta,
                "best_sha256_differs_from_initialization": source is None
                or record.checkpoints["best"] != source.weight_sha256,
                "torch_peak_allocated_bytes": torch.cuda.max_memory_allocated(config.device),
                "torch_peak_reserved_bytes": torch.cuda.max_memory_reserved(config.device),
                "peak_rss_bytes": max((row["rss_bytes"] for row in samples.rows), default=0),
                "peak_device_memory_used_mib": max(
                    (row.get("gpu_memory_used_mib", 0) for row in samples.rows), default=0
                ),
                "peak_device_utilization_percent": max(
                    (row.get("gpu_utilization_percent", 0) for row in samples.rows), default=0
                ),
                "free_before_bytes": free_before,
                "free_after_bytes": storage_guard(root),
                "artifact_bytes": tree_bytes(run),
                "inference": {
                    "source_sha256": holdout["image_sha256"],
                    "detections": len(predictions[0].boxes),
                    "speed_ms": predictions[0].speed,
                },
            }
        )
        write_json(run / "resource-samples.json", list(samples.rows))
        model = ModelRecord(
            id=config.id,
            version="1",
            architecture=config.architecture,
            task=task,
            framework=f"Ultralytics {ultra.__version__}",
            weight_path=best.relative_to(root).as_posix(),
            weight_sha256=record.checkpoints["best"],
            dataset_id=dataset.id,
            experiment_id=config.id,
            classes=dataset.classes,
            initialization=record.initialization,
            status="pilot_trained" if config.kind == "pilot" else "trained",
            evaluation_status="evaluated",
            license="Ultralytics AGPL-3.0",
            restrictions="Local research. Distribution review and independent validation required.",
            metrics=record.metrics,
            limitations=record.limitations,
        )
        registry.put("models", model)
        (weight_dir / "resume.pt").unlink(missing_ok=True)
    return record
