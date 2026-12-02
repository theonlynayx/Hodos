# YOLO11n pilot experiment record

Run `coco2017-yolo11n-pilot` completed on December 2, 2026 Korea time. Reference `coco2017-yolo11n-baseline` was measured first. The separate `coco2017-yolo11n-pilot-eval` measured the saved pilot checkpoint with the same validation batch as the reference.

## Configuration and provenance

- 256 train and 128 validation images from [COCO 2017](../datasets/coco2017-road.md). Split manifest SHA-256 `828912ca28639d1517334e78fcc341b52494cfca99a6b41a4307ea58c868e93f`.
- YOLO11n, upstream transfer initialization, 640 pixels, batch 4, 2 epochs, AdamW at 0.001, zero loader workers, seed 42, deterministic mode, FP32, and best and last checkpoints. Ultralytics transferred 448 of 499 tensors to the new eight-class model.
- Windows 11 26H2, RTX 5070 Laptop GPU `cuda:0`, NVIDIA driver 621.24, Python 3.12.14, PyTorch 2.8.0+cu128, torchvision 0.23.0+cu128, and Ultralytics 8.3.252.
- The first run used the working tree based on `46fc27858b97fdfc3860e9f971dea8db1039c988`. The local registry stores the code digests and exact configuration observed at launch. New runs also store the source snapshot.

## Observed validation

| Run | Precision | Recall | F1 from mean P/R | mAP50 | mAP50–95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Upstream, explicitly remapped, standalone batch 4 | 0.8459 | 0.5989 | 0.7013 | 0.6971 | 0.5280 |
| Pilot best, standalone batch 4 | 0.9427 | 0.0464 | 0.0884 | 0.0719 | 0.0403 |
| Pilot best, final trainer validation batch 8 | 0.9423 | 0.0464 | 0.0884 | 0.0772 | 0.0441 |

The reference mapping connects upstream model IDs `0,1,2,3,5,7,9,11` to local IDs `6,0,2,1,3,4,5,7`. Both standalone evaluations read the same 358 validation boxes. The low recall and lower mAP make the pilot unsuitable for production. This short run also adapted an eight-class head by transferring only matching tensors. The reference's upstream training may contain COCO validation material. These scores measure a provider split and do not establish Jinju generalization.

| Class | Reference mAP50–95 | Pilot mAP50–95 |
| --- | ---: | ---: |
| bicycle | 0.4075 | 0 |
| motorcycle | 0.4126 | 0.0459 |
| car | 0.4335 | 0.0529 |
| bus | 0.9164 | 0 |
| truck | 0.5504 | 0.0122 |
| traffic_light | 0.2047 | 0 |
| person | 0.5627 | 0.2117 |
| stop_sign | 0.7359 | 0 |

Standalone evaluation reported 12.54 ms per image for reference inference and 5.14 ms per image for the pilot checkpoint. These are measurements from two individual runs and do not isolate a speed improvement. At the evaluator's reported operating point, pilot recall was zero for seven of eight classes.

## Observed execution

| Measurement | Result |
| --- | --- |
| Epoch durations including per-epoch validation | 29.05 s and 28.13 s |
| Elapsed training workflow including validation, save, reload and inference | 83.05 s |
| Verified optimizer steps | 31 |
| Observed weight change | All 432 elements of `model.0.conv.weight` changed. Maximum absolute change 0.00144640 |
| PyTorch peak allocated and reserved | 1,105,944,064 and 1,583,349,760 bytes |
| Peak sampled device memory and utilization | 1,682 MiB and 39% in one-second NVIDIA samples |
| Peak process RSS | 2,517,082,112 bytes |
| Experiment artifacts | 15,001,236 bytes measured before writing the final resource samples |
| Reloaded best checkpoint | Inference produced 3 boxes on one validation image. One cold inference took 137.61 ms inside the model |

Ultralytics fired the epoch-end callback again during final validation. The original record retains this additional callback measurement (36.60 s since epoch 2 began). The estimate uses the two actual epoch durations. New runs keep one duration per epoch. Validation calls and inference succeeded. The three inference boxes are a reload check, with quality measured separately.

The full CSV, actual per-class metrics, confusion matrices, console logs, checkpoint files and resource samples are retained locally under the three experiment directories in `artifacts/experiments/`. The [model card](../artificial-intelligence/yolo11n-pilot.md) records checkpoint hashes.

## Main training estimate

The [main configuration and commands](../artificial-intelligence/training-workflow.md) use 640 pixels, batch 4 and FP32 at the measured settings, with 30 epochs and patience 7. Scaling the 28.59 s mean pilot epoch by 5,000 / 256 yields approximately 9.3 minutes per epoch and 4.65 hours for 30 epochs. The main validation set has 857 images and scales by a smaller factor. The estimate assumes similar GPU load, I/O and utilization. Early stopping can shorten it. The main training run remains pending.
