"""Reproducible local SegFormer B0 training and held-out evaluation."""

import argparse
import json
import platform
import shutil
import subprocess
import sys
from importlib import import_module, metadata
from pathlib import Path
from time import perf_counter

from PIL import Image
from pydantic import BaseModel, Field, field_validator

from hodos.gpu_lock import gpu_lease
from hodos.research import (
    DatasetRecord,
    ExperimentRecord,
    ModelRecord,
    Registry,
    identifier,
    now,
    sha256,
    storage_guard,
    verify_hash,
    workspace,
    write_json,
)
from hodos.semantic import image_tensor, make_model, semantic_predictor
from hodos.semantic_data import DATASET, IGNORE, SUPPORTED, TAXONOMY, read_semantic
from hodos.training import Samples, record_execution


class SemanticConfig(BaseModel):
    id: str
    epochs: int = Field(ge=1, le=100)
    width: int = Field(ge=128, le=1024, multiple_of=32)
    height: int = Field(ge=128, le=1024, multiple_of=32)
    batch: int = Field(ge=2, le=32)
    seed: int = 42
    learning_rate: float = Field(default=0.0006, gt=0, le=0.01)
    pilot: bool = False
    development_only: bool = False
    class_weighting: bool = True
    encoder_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    _id = field_validator("id")(identifier)


def scores_from_confusion(matrix, classes=SUPPORTED) -> dict:
    pixels = matrix.sum(axis=1)
    predictions = matrix.sum(axis=0)
    true = matrix.diagonal()
    union = pixels + predictions - true
    per_class = {
        name: {
            "iou": float(true[i] / union[i]) if pixels[i] else None,
            "precision": float(true[i] / predictions[i]) if predictions[i] else None,
            "recall": float(true[i] / pixels[i]) if pixels[i] else None,
            "ground_truth_pixels": int(pixels[i]),
            "predicted_pixels": int(predictions[i]),
            "target_coverage": float(pixels[i] / pixels.sum()) if pixels.sum() else 0.0,
        }
        for i, name in enumerate(classes)
    }
    valid = [item["iou"] for item in per_class.values() if item["iou"] is not None]
    return {
        "mean_iou": sum(valid) / len(valid) if valid else 0.0,
        "pixel_accuracy": float(true.sum() / pixels.sum()) if pixels.sum() else 0.0,
        "scored_classes": len(valid),
        "per_class": per_class,
        "confusion_matrix": matrix.tolist(),
    }


def load_examples(root, rows, config, torch):
    np = import_module("numpy")
    size = config.width, config.height
    examples = []
    for row in rows:
        with Image.open(root / row["image"]) as image, Image.open(root / row["label"]) as label:
            pixels = image_tensor(torch, image, size)
            target = np.array(label.resize(size, Image.Resampling.NEAREST), dtype=np.uint8)
            examples.append((pixels, torch.from_numpy(target)))
    return torch.stack([item[0] for item in examples]), torch.stack([item[1] for item in examples])


def initialize_encoder(root: Path, model, digest: str, seed: int) -> dict:
    """Load a tensor-only, digest-addressed encoder with a fresh task head."""
    path = root / "artifacts/initialization" / f"segformer-encoder-{digest}.safetensors"
    verify_hash(path, digest)
    provenance = json.loads(path.with_suffix(".json").read_bytes())
    if provenance["encoder_sha256"] != digest:
        raise ValueError("Wrong semantic encoder provenance")
    tensors = import_module("safetensors.torch").load_file(str(path), device="cpu")
    model.segformer.encoder.load_state_dict(tensors, strict=True)
    return {
        "mode": "encoder_transfer",
        "head_seed": seed,
        "provenance": provenance,
        "transferred_elements": sum(t.numel() for t in tensors.values()),
        "fresh_head_elements": sum(t.numel() for t in model.decode_head.parameters()),
        "trainable_elements": sum(t.numel() for t in model.parameters() if t.requires_grad),
    }


def evaluate_pixels(torch, model, examples, batch):
    np = import_module("numpy")
    functional = import_module("torch.nn.functional")
    all_images, all_masks = examples
    classes = len(SUPPORTED)
    ground = torch.zeros(classes * classes, dtype=torch.long, device="cuda")
    model.eval()
    torch.cuda.synchronize()
    started = perf_counter()
    with torch.inference_mode():
        for pixels, target in zip(all_images.split(batch), all_masks.split(batch), strict=True):
            pixels, target = pixels.cuda(), target.cuda().long()
            output = model(pixel_values=pixels).logits
            output = functional.interpolate(
                output,
                target.shape[-2:],
                mode="bilinear",
                align_corners=False,
            ).argmax(1)
            valid = target != IGNORE
            pairs = classes * target[valid] + output[valid]
            ground += torch.bincount(pairs, minlength=classes * classes)
    torch.cuda.synchronize()
    elapsed = perf_counter() - started
    matrix = ground.reshape(classes, classes).cpu().numpy()
    if not np.any(matrix):
        raise ValueError("No labelled pixels were scored")
    return scores_from_confusion(matrix) | {
        "inference_seconds": elapsed,
        "images": len(all_images),
        "images_per_second": len(all_images) / elapsed,
    }


def run_training(
    root: Path, config: SemanticConfig, resume: bool = False, stop_after: int | None = None
) -> ExperimentRecord:
    if stop_after is not None and (
        not config.pilot or resume or not 1 <= stop_after < config.epochs
    ):
        raise ValueError("A controlled stop requires an unfinished pilot epoch")
    with gpu_lease(root, 0):
        return train_locked(root, config, resume, stop_after)


def train_locked(
    root: Path, config: SemanticConfig, resume: bool, stop_after: int | None
) -> ExperimentRecord:
    torch = import_module("torch")
    np = import_module("numpy")
    functional = import_module("torch.nn.functional")
    if not torch.cuda.is_available():
        raise RuntimeError("Semantic training requires CUDA")
    torch.set_num_threads(min(torch.get_num_threads(), 4))
    torch.manual_seed(config.seed)
    torch.use_deterministic_algorithms(True, warn_only=True)
    torch.backends.cudnn.benchmark = False
    storage_guard(root, 256 * 1024**2)
    registry = Registry(root)
    dataset = registry.read("datasets", DATASET, DatasetRecord)
    rows = read_semantic(root, dataset)
    prepared = {
        split: load_examples(
            root,
            [row for row in rows if row["split"] == split][:limit],
            config,
            torch,
        )
        for split, limit in (
            ("train", 32 if config.pilot else None),
            ("val", 12 if config.pilot else None),
            ("test", None),
        )
        if split != "test" or not (config.pilot or config.development_only)
    }
    directory = root / "artifacts/experiments" / config.id
    best, last = directory / "best.pt", directory / "last.pt"
    start_epoch, best_iou = 0, -1.0
    saved = None
    if resume:
        record = registry.read("experiments", config.id, ExperimentRecord)
        if (
            record.status == "completed"
            or SemanticConfig.model_validate(record.configuration) != config
            or record.manifest_sha256 != dataset.checksums["manifest"]
        ):
            raise ValueError("Cannot resume with a changed dataset, configuration or completed run")
        verify_hash(last, record.checkpoints["last"])
        saved = torch.load(last, map_location="cpu", weights_only=True)
        start_epoch, best_iou = saved["epoch"], saved["best_iou"]
        record.status = "running"
    else:
        directory.mkdir(parents=True, exist_ok=False)
        sources = {}
        for filename in ("semantic.py", "semantic_training.py", "semantic_data.py"):
            source = Path(__file__).with_name(filename)
            shutil.copyfile(source, directory / filename)
            sources[filename] = sha256(directory / filename)
        record = ExperimentRecord(
            id=config.id,
            kind="pilot" if config.pilot else "main",
            status="running",
            created_at=now(),
            dataset_id=DATASET,
            manifest_sha256=dataset.checksums["manifest"],
            architecture="segformer-b0",
            initialization={"mode": "random", "seed": config.seed},
            configuration=config.model_dump(),
            software={
                "torch": str(torch.__version__),
                "transformers": metadata.version("transformers"),
                "python": sys.version.split()[0],
                "source_sha256": sources,
            },
            git_commit=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=root, text=True
            ).strip(),
            hardware={
                "os": platform.platform(),
                "device": "cuda:0",
                "cuda": torch.version.cuda,
                "gpu": torch.cuda.get_device_name(0),
            },
            seed=config.seed,
            log=(directory / "console.log").relative_to(root).as_posix(),
            limitations=[
                *dataset.limitations,
                "Fixed resized pixel grid.",
            ],
        )
    model = make_model()
    if saved is None and config.encoder_sha256 is not None:
        record.initialization = initialize_encoder(root, model, config.encoder_sha256, config.seed)
    model = model.cuda()
    optimizer = torch.optim.AdamW(model.parameters(), lr=config.learning_rate)
    if saved is not None:
        model.load_state_dict(saved["model"], strict=True)
        optimizer.load_state_dict(saved["optimizer"])

    first = next(model.parameters())
    original = first.detach().cpu().clone()
    started = perf_counter()
    updates = record.observations.get("optimizer_steps", 0)
    history = list(record.observations.get("history", []))
    train_images, train_masks = prepared["train"]
    counts = torch.bincount(train_masks.long().flatten(), minlength=256)[: len(SUPPORTED)].float()
    weights = ((counts.max() / counts.clamp_min(1)) ** 0.35).clamp(max=8)
    record.observations.update(
        training_class_pixels=counts.int().tolist(),
        loss_weights=weights.tolist() if config.class_weighting else None,
    )
    weights = weights.cuda() if config.class_weighting else None

    def checkpoint(path, payload):
        temporary = path.with_suffix(".partial")
        torch.save(payload, temporary)
        temporary.replace(path)
        return sha256(path)

    with record_execution(registry, record), Samples(0) as samples:
        torch.cuda.reset_peak_memory_stats(0)
        for epoch in range(start_epoch, config.epochs):
            epoch_start = perf_counter()
            model.train()
            torch.manual_seed(config.seed + epoch)
            order = torch.randperm(len(train_images)).split(config.batch)
            loss_sum = 0.0
            for indices in order:
                pixels, labels = train_images[indices].cuda(), train_masks[indices].cuda().long()
                flip = torch.rand(len(indices)) < 0.5
                pixels[flip], labels[flip] = pixels[flip].flip(-1), labels[flip].flip(-1)
                optimizer.zero_grad(set_to_none=True)
                logits = model(pixel_values=pixels).logits
                logits = functional.interpolate(
                    logits,
                    labels.shape[-2:],
                    mode="bilinear",
                    align_corners=False,
                )
                loss = functional.cross_entropy(logits, labels, weight=weights, ignore_index=IGNORE)
                if not torch.isfinite(loss):
                    raise RuntimeError("Nonfinite SegFormer training loss")
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0, error_if_nonfinite=True)
                optimizer.step()
                loss_sum += loss.detach().item()
                updates += 1
            metrics = evaluate_pixels(torch, model, prepared["val"], config.batch)
            improved = metrics["mean_iou"] > best_iou
            best_iou = max(best_iou, metrics["mean_iou"])
            pack = {
                "architecture": "segformer-b0",
                "classes": list(SUPPORTED),
                "input_size": [config.width, config.height],
                "epoch": epoch + 1,
                "best_iou": best_iou,
                "model": model.state_dict(),
            }
            if improved:
                record.checkpoints["best"] = checkpoint(best, pack)
            record.checkpoints["last"] = checkpoint(
                last, pack | {"optimizer": optimizer.state_dict()}
            )
            note = {
                "epoch": epoch + 1,
                "train_loss": loss_sum / len(order),
                "seconds": perf_counter() - epoch_start,
                "val_miou": metrics["mean_iou"],
                "val_pixel_accuracy": metrics["pixel_accuracy"],
                "training_images_per_second": len(train_images) / (perf_counter() - epoch_start),
            }
            history.append(note)
            record.observations.update(
                {
                    "completed_epochs": epoch + 1,
                    "optimizer_steps": updates,
                    "history": history,
                }
            )
            record.metrics = {k: metrics[k] for k in ("mean_iou", "pixel_accuracy")}
            registry.put("experiments", record)
            write_json(directory / "history.json", history)
            with (directory / "console.log").open("a", encoding="utf-8") as log:
                print(json.dumps(note), file=log)
            print(json.dumps(note), flush=True)
            storage_guard(root, 128 * 1024**2)
            if stop_after == epoch + 1:
                raise KeyboardInterrupt("Controlled stop after the saved optimizer checkpoint")
        parameter_changed = (first.detach().cpu() - original).abs().max().item() > 0
        if not updates or (start_epoch < config.epochs and not parameter_changed):
            raise RuntimeError("No verified SegFormer parameter updates")
        pack = torch.load(best, map_location="cpu", weights_only=True)
        model.load_state_dict(pack["model"], strict=True)
        val = evaluate_pixels(torch, model, prepared["val"], config.batch)
        report = {"validation": val}
        if "test" in prepared:
            test = evaluate_pixels(torch, model, prepared["test"], config.batch)
            majority = np.argmax(counts.numpy())
            truth = np.asarray(test["confusion_matrix"]).sum(axis=1)
            synthetic_predictions = np.zeros((len(SUPPORTED), len(SUPPORTED)), dtype=np.int64)
            synthetic_predictions[:, majority] = truth
            report.update(
                {
                    "held_out_test": test,
                    "training_majority_baseline": scores_from_confusion(synthetic_predictions),
                    "training_majority_class": SUPPORTED[majority],
                }
            )
            record.metrics.update(
                {
                    "test_mean_iou": test["mean_iou"],
                    "test_pixel_accuracy": test["pixel_accuracy"],
                }
            )
        predictor, _ = semantic_predictor(best, "cuda:0", [])
        sample = next(row for row in rows if row["split"] == "val")
        with Image.open(root / sample["image"]) as image:
            prediction = predictor(image)
        record.metrics.update(
            val_mean_iou=val["mean_iou"], val_pixel_accuracy=val["pixel_accuracy"]
        )
        record.observations.update(
            {
                "best_epoch": pack["epoch"],
                "parameter_max_abs_delta": (first.detach().cpu() - original).abs().max().item(),
                "elapsed_seconds": perf_counter() - started,
                "torch_peak_allocated_bytes": torch.cuda.max_memory_allocated(),
                "torch_peak_reserved_bytes": torch.cuda.max_memory_reserved(),
                "peak_device_memory_used_mib": max(
                    (row.get("gpu_memory_used_mib", 0) for row in samples.rows),
                    default=0,
                ),
                "reload_inference_source_sha256": sample["image_sha256"],
                "reload_observed_canonical_ids": prediction["observed_canonical_ids"],
            }
        )
        write_json(directory / "evaluation.json", report)
        write_json(directory / "resource-samples.json", samples.rows)
        registry.put(
            "models",
            ModelRecord(
                id=config.id,
                version="1",
                architecture="segformer-b0",
                task="segment",
                framework=f"Transformers {metadata.version('transformers')}",
                weight_path=best.relative_to(root).as_posix(),
                weight_sha256=record.checkpoints["best"],
                dataset_id=DATASET,
                experiment_id=config.id,
                classes=dataset.classes,
                initialization=record.initialization,
                status="pilot_trained" if config.pilot else "evaluated",
                evaluation_status="evaluated",
                license=(
                    "Local research checkpoint; KITTI and NVIDIA SegFormer terms apply"
                    if config.encoder_sha256
                    else "Local research checkpoint; KITTI usage terms apply"
                ),
                restrictions=f"Noncommercial research on taxonomy {TAXONOMY}.",
                metrics=record.metrics,
                limitations=record.limitations,
            ),
        )
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--probe-stop-after", type=int)
    args = parser.parse_args()
    print(
        run_training(
            workspace(),
            SemanticConfig.model_validate_json(args.config.read_bytes()),
            args.resume,
            args.probe_stop_after,
        ).model_dump_json(indent=2)
    )
