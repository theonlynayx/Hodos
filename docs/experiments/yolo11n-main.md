# YOLO11n main experiment

Run ID `coco2017-yolo11n-main`. Windows 11, RTX 5070 Laptop GPU, Python 3.12.14, PyTorch 2.8.0+cu128 and Ultralytics 8.3.252. The 5,000/857 COCO train/validation manifest SHA-256 is `d8ad180605160694fec8f78cff018736546ab36c02d1090113a93bee19f62bcf`.

## Pilot diagnosis and controls

The original pilot transferred 448 of 499 tensors through shape matching. The output layer and shape-dependent portions of the classifier received incomplete pretrained initialization. Phase D copies each full upstream classification branch and slices the output rows by class name. The copied rows matched upstream CUDA scores exactly on the verification image. Canonical COCO person and stop sign IDs remain distinct from pedestrian and generic traffic sign.

The dense Hodos head uses upstream rows `1, 3, 2, 5, 7, 9, 0, 11` in dataset order. The main trainer recorded 2,606,568 trainable parameter elements, only the DFL projection weight frozen, and initial accumulation of four at batch sixteen. Hodos reverified the full prepared split and label hashes before evaluation. The mapped baseline uses the same class order and evaluation images as the adapted model.

The original configured AdamW rate was 0.001 but the logged first-epoch bias rate was 0.0675156 during a three-epoch warmup seeded at 0.1. The two-epoch resume probe retained that bias setting and lost validation performance. An engineering probe with the same small split, one warmup epoch and zero starting bias rate finished with mAP50–95 0.4268, mAP50 0.5859, recall 0.5670 and 25 optimizer updates. These runs diagnose startup sensitivity. Their training histories and evaluation split sizes limit comparisons with the main run.

The controlled resume test stopped after epoch one, verified the saved optimizer checkpoint and started a new process using it. It completed epoch two, recorded eight resumed updates and verified the finished checkpoint reload.

## CUDA benchmark

Each measured trial used 96 decoded and resized training inputs after warmup and logged device memory, scaler state, host RSS, data wait, batch duration and GPU snapshots. Reproduce with `python -m hodos.optimization` and `python -m hodos.optimization --fp32-followup` from the locked Hodos environment with unused output directories.

| Configuration | Batch sizes | Throughput in images/s |
| --- | --- | --- |
| FP32, two workers, pinned staging, cache off | 4 / 8 / 16 / 24 | 92.44 / 127.77 / 134.45 / 129.74 |
| AMP screening | 4 / 8 / 16 / 24 / 32 | 62.99 / 87.21 / 106.35 / 108.87 / 102.38 |
| FP32 batch 4 control changes | Zero workers / two workers / RAM cache with zero workers / unpinned with zero workers | 65.67 / 95.01 / 90.56 / 66.32 |

All AMP screening runs recorded decreases in the gradient scaler. Batch 16 FP32 with two workers achieved the highest stable throughput with a measured 4,488 MiB peak reserved. Typical batch time was about 119 ms. GPU temperature snapshots moved from about 52°C to 58°C for that trial. This short measurement cannot establish steady-state thermal behavior. The main preset uses 30 maximum epochs, patience seven and the stable configuration above.

## Completed training

The RTX 5070 completed 30 epochs on December 2, 2026. The run took 1,860.26 seconds including final validation and checkpoint reload. The optimizer completed 2,421 updates. The best in-run validation epoch was 27 with mAP50–95 0.35418. The highest sampled GPU utilization was 96%, highest sampled device memory was 4,650 MiB, and PyTorch peak allocated and reserved memory were 4,250,823,168 and 4,745,854,976 bytes. Direct file verification matched both registry checksums.

| Checkpoint | SHA-256 |
| --- | --- |
| `best.pt` | `90c40f615bca0a555ee1e5ec99f463e95027f6e670552451da3ebc7c36dfeb6b` |
| `last.pt` | `ebc68341c338cb4fcfafa736f67ad195a2c1f78dec4840b9f559a8de6a2df632` |

## COCO validation comparison

Both standalone CUDA evaluations used the same 857 images, 2,572 boxes, 640 px input, batch 16, FP32, minimum confidence 0.001 and NMS IoU 0.7. The upstream evaluator gathers the eight common class scores before NMS and the per-image detection cap. Upstream initialization may overlap the COCO provider validation split.

| Metric | Pretrained reference | Hodos fine-tuned |
| --- | --- | --- |
| Precision | 0.7703 | 0.5926 |
| Recall | 0.5458 | 0.4878 |
| F1 | 0.6389 | 0.5351 |
| mAP50 | 0.6399 | 0.5086 |
| mAP50–95 | 0.4603 | 0.3496 |
| Standalone validation images/s including setup and plots | 79.33 | 79.84 |
| Inference milliseconds/image reported by Ultralytics | 1.900 | 1.842 |
| Peak CUDA allocated / reserved MiB | 521.5 / 1,196.0 | 455.5 / 1,196.0 |
| Checkpoint bytes | 5,613,764 | 5,490,458 |

| Class | Instances | Reference AP50–95 | Hodos AP50–95 |
| --- | --- | --- | --- |
| Bicycle | 39 | 0.3883 | 0.2197 |
| Motorcycle | 56 | 0.3892 | 0.2097 |
| Car | 348 | 0.4040 | 0.3253 |
| Bus | 66 | 0.6599 | 0.5240 |
| Truck | 71 | 0.4283 | 0.2673 |
| Traffic light | 110 | 0.1752 | 0.1059 |
| Person | 1,870 | 0.5429 | 0.4514 |
| Stop sign | 12 | 0.6945 | 0.6931 |

The fine-tuned model scored 0.111 lower on aggregate mAP50–95. Stop sign AP50 increased from 0.7434 to 0.7761 on 12 instances. Each experiment directory, `coco2017-yolo11n-main-baseline-measured` and `coco2017-yolo11n-main-eval`, preserves the full per-class results, confusion matrix, precision-recall data and plots, and CUDA memory samples.

## Independent test

Both models were evaluated on the same fixed KITTI images with published Car and Truck labels. At the fixed operating point, the tuned model recorded 274 true positives and 154 false positives for Car, and 10 true positives and 14 false positives for Truck.

| Measure | Pretrained reference | Hodos fine-tuned |
| --- | --- | --- |
| Macro precision at score 0.25 | 0.7109 | 0.5284 |
| Macro recall at score 0.25 | 0.5034 | 0.5285 |
| Mean per-class F1 at score 0.25 | 0.5638 | 0.5228 |
| Macro AP50 | 0.5722 | 0.4972 |
| Macro AP50–95 | 0.3277 | 0.2720 |
| Car AP50 / AP50–95 | 0.7649 / 0.4296 | 0.7562 / 0.4148 |
| Truck AP50 / AP50–95 | 0.3795 / 0.2258 | 0.2383 / 0.1292 |

The two-epoch engineering probe measured macro AP50 0.4607 and AP50–95 0.2429 on the [96-image KITTI panel](../datasets/public-road-scenes.md). Detailed records preserve per-class metrics, PR curves, parameters and checkpoint hashes under `artifacts/experiments/kitti-independent-*/`. The engineering probe checkpoint SHA-256 is `8d792c6e3c74ff388e51c5f018f72e621a4edc1100c005d40f54e21a1f1623d8`.

Training increased sample macro recall and reduced aggregate AP on this independent panel. The model is registered as evaluated and remains experimental. Main training evidence is under `artifacts/experiments/coco2017-yolo11n-main/` and in the corresponding experiment registry record. See the [Phase D acceptance record](../validation/phase-d.md).
