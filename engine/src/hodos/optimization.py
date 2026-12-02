"""Small fixed-input optimization experiment on real prepared COCO images."""

import gc
import json
import statistics
import subprocess
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from time import perf_counter

from hodos.gpu_lock import gpu_lease
from hodos.head_transfer import transfer_classifier
from hodos.research import DatasetRecord, ModelRecord, Registry, now, within, write_json
from hodos.training import Samples, mapped_classes, runtime, trusted_weight

SIZE = 640
MEASURED = 96


@dataclass
class BatchInputs:
    rows: list[tuple[Path, Path]]
    cached: list | None = None

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        if self.cached is not None:
            return self.cached[index]
        cv = import_module("cv2")
        np = import_module("numpy")
        image_path, label_path = self.rows[index]
        image = cv.imdecode(np.fromfile(image_path, dtype=np.uint8), cv.IMREAD_COLOR)
        height, width = image.shape[:2]
        scale = min(SIZE / width, SIZE / height)
        rw, rh = round(width * scale), round(height * scale)
        dx, dy = (SIZE - rw) // 2, (SIZE - rh) // 2
        rgb = cv.resize(image, (rw, rh))[:, :, ::-1]
        tile = np.full((SIZE, SIZE, 3), 114, dtype=np.uint8)
        tile[dy : dy + rh, dx : dx + rw] = rgb
        labels = []
        for line in label_path.read_text(encoding="utf-8").splitlines():
            kind, x, y, w, h = map(float, line.split())
            labels.append(
                [kind, (x * rw + dx) / SIZE, (y * rh + dy) / SIZE, w * rw / SIZE, h * rh / SIZE]
            )
        return np.ascontiguousarray(tile.transpose(2, 0, 1)), labels


def collate(samples):
    torch = import_module("torch")
    np = import_module("numpy")
    batch_index, classes, boxes = [], [], []
    for index, (_, labels) in enumerate(samples):
        for label, *coordinates in labels:
            batch_index.append(index)
            classes.append([label])
            boxes.append(coordinates)
    return {
        "img": torch.from_numpy(np.stack([sample[0] for sample in samples])),
        "batch_idx": torch.tensor(batch_index, dtype=torch.float32),
        "cls": torch.tensor(classes, dtype=torch.float32).reshape(-1, 1),
        "bboxes": torch.tensor(boxes, dtype=torch.float32).reshape(-1, 4),
    }


def nvidia_snapshot(device: int) -> str | None:
    try:
        return subprocess.check_output(
            [
                "nvidia-smi",
                "-i",
                str(device),
                "--query-gpu=temperature.gpu,pstate,clocks.current.sm,power.draw",
                "--format=csv,noheader",
            ],
            text=True,
            timeout=3,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def benchmark(
    root: Path, name: str = "yolo11n-v03-optimization", device: int = 0, fp32_followup: bool = False
) -> dict:
    registry = Registry(root)
    dataset = registry.read("datasets", "coco2017-road-pilot", DatasetRecord)
    reference = registry.read("models", "yolo11n-upstream", ModelRecord)
    manifest = within(root, Path(dataset.local_paths["manifest"]))
    rows = []
    for item in json.loads(manifest.read_bytes()):
        if item["split"] == "train":
            image = manifest.parent / item["image"]
            rows.append((image, manifest.parent / "labels" / "train" / (image.stem + ".txt")))
    inputs = BatchInputs(rows[: MEASURED + 32])
    output = within(root, Path("artifacts/experiments", name))
    output.mkdir(parents=True, exist_ok=False)
    with gpu_lease(root, device):
        ultra, torch = runtime(root, device)
        cv = import_module("cv2")
        cv.setNumThreads(0)
        torch.set_num_threads(2)
        pretrained = ultra.YOLO(str(trusted_weight(root, reference))).model
        DetectionModel = import_module("ultralytics.nn.tasks").DetectionModel
        defaults = import_module("ultralytics.utils").DEFAULT_CFG

        mapping = mapped_classes(pretrained.names, dataset.classes)
        ids = sorted(mapping, key=lambda key: mapping[key])
        report: dict = {
            "created_at": now(),
            "device": torch.cuda.get_device_name(device),
            "manifest_sha256": dataset.checksums["manifest"],
            "checkpoint_sha256": reference.weight_sha256,
            "images_per_trial": MEASURED,
            "image_size": SIZE,
            "gpu_snapshot_fields": ["temperature", "pstate", "sm_clock", "power"],
            "trials": [],
        }

        def trial(batch, amp, workers=0, cache=False, pinned=True):
            gc.collect()
            torch.cuda.empty_cache()
            row = {
                "batch": batch,
                "amp": amp,
                "workers": workers,
                "ram_cache": cache,
                "pinned": pinned,
            }
            start = perf_counter()
            source = BatchInputs(
                inputs.rows, [inputs[i] for i in range(len(inputs))] if cache else None
            )
            try:
                torch.manual_seed(42)
                model = DetectionModel(pretrained.yaml, nc=len(ids), verbose=False)
                model.load(pretrained, verbose=False)
                row["transfer"] = transfer_classifier(model, pretrained, ids)
                model.args = defaults
                gpu = f"cuda:{device}"
                model.to(gpu)
                if "raw_logit_max_abs_delta" not in report:
                    reference_network = pretrained.to(gpu).eval()
                    model.eval()
                    with torch.inference_mode():
                        example = torch.from_numpy(inputs[0][0]).to(gpu)[None].float() / 255
                        old_logits = reference_network(example)[0][
                            :, 4 + torch.tensor(ids, device=gpu), :
                        ]
                        new_logits = model(example)[0][:, 4:, :]
                        difference = float((old_logits - new_logits).abs().max().item())
                    report["raw_logit_max_abs_delta"] = difference
                    if difference > 1e-5:
                        raise RuntimeError("Copied classifier logits differ before training")
                    pretrained.cpu()
                model.train()
                optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
                scaler = torch.amp.GradScaler("cuda", enabled=amp)
                loader = torch.utils.data.DataLoader(
                    source,
                    batch_size=batch,
                    num_workers=workers,
                    collate_fn=collate,
                    pin_memory=pinned,
                    drop_last=True,
                )
                warmup = max(1, 32 // batch)
                batches, waiting, losses, scales = [], [], [], []
                before = nvidia_snapshot(device)
                with Samples(device) as samples:
                    iterator = iter(loader)
                    for index in range(warmup + MEASURED // batch):
                        began = perf_counter()
                        item = next(iterator)
                        loaded = perf_counter()
                        if index == warmup:
                            torch.cuda.reset_peak_memory_stats(device)
                        optimizer.zero_grad(set_to_none=True)
                        item = {
                            key: value.to(gpu, non_blocking=pinned) for key, value in item.items()
                        }
                        item["img"] = item["img"].float().div_(255.0)
                        with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=amp):
                            loss = model(item)[0].sum()
                        scaler.scale(loss).backward()
                        scaler.step(optimizer)
                        scaler.update()
                        observed = float(loss.detach().item())
                        if not torch.isfinite(loss.detach()).item():
                            raise RuntimeError("Non-finite loss")
                        torch.cuda.synchronize(device)
                        if index >= warmup:
                            batches.append(perf_counter() - began)
                            waiting.append(loaded - began)
                            losses.append(observed)
                            scales.append(scaler.get_scale())
                after = nvidia_snapshot(device)
                stable = all(a <= b for a, b in zip(scales, scales[1:], strict=False))
                row.update(
                    {
                        "status": "stable" if stable else "scaler_overflow",
                        "images_per_second": MEASURED / sum(batches),
                        "mean_batch_seconds": statistics.mean(batches),
                        "mean_wait_seconds": statistics.mean(waiting),
                        "warmup_batches": warmup,
                        "total_process_seconds": perf_counter() - start,
                        "allocated_bytes": torch.cuda.max_memory_allocated(device),
                        "reserved_bytes": torch.cuda.max_memory_reserved(device),
                        "sampled_utilization": max(
                            (p.get("gpu_utilization_percent", 0) for p in samples.rows), default=0
                        ),
                        "sampled_vram_mib": max(
                            (p.get("gpu_memory_used_mib", 0) for p in samples.rows), default=0
                        ),
                        "rss_bytes": max((p["rss_bytes"] for p in samples.rows), default=0),
                        "loss_min": min(losses),
                        "loss_max": max(losses),
                        "amp_scales": scales,
                        "gpu_before": before,
                        "gpu_after": after,
                    }
                )
            except (RuntimeError, OSError) as exc:
                row.update({"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
            report["trials"].append(row)
            write_json(output / "benchmark.json", report)
            print(json.dumps(row), flush=True)

        if fp32_followup:
            for batch in (4, 8, 16, 24):
                trial(batch, False, workers=2)
            return report
        for batch, amp in [(4, False), (4, True), (8, True), (16, True), (24, True), (32, True)]:
            trial(batch, amp)
        eligible = [
            item
            for item in report["trials"]
            if item["status"] == "stable"
            and item["reserved_bytes"] < 6 * 2**30
            and item["sampled_vram_mib"] < 6800
        ]
        if not eligible:
            raise RuntimeError("No stable benchmark setting with the required GPU headroom")
        best = max(eligible, key=lambda item: item["images_per_second"])
        batch, amp = best["batch"], best["amp"]
        trial(batch, amp, workers=2)
        trial(batch, amp, cache=True)
        trial(batch, amp, pinned=False)
        return report


if __name__ == "__main__":
    import sys

    from hodos.research import workspace

    followup = "--fp32-followup" in sys.argv
    name = "yolo11n-v03-optimization-fp32" if followup else "yolo11n-v03-optimization"
    benchmark(workspace(), name, fp32_followup=followup)
