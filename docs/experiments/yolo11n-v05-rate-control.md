# YOLO11n full-size learning-rate control

Experiment `coco2017-yolo11n-v05-lower-lr` uses the same 5,000/857 COCO split, upstream weight, class rows, deterministic seed 42, batch 16, two workers, FP32, 640 px inputs and one-epoch warmup as the [accepted detector](yolo11n-main.md). The bias warmup starts at zero. The only training parameter changed is AdamW's starting rate, from 0.001 to 0.00025.

The dataset manifest SHA-256 is `d8ad180605160694fec8f78cff018736546ab36c02d1090113a93bee19f62bcf`. The run started with the accepted Hodos trainer on Windows 11 and an RTX 5070 Laptop GPU, Python 3.12.14, PyTorch 2.8.0+cu128 and Ultralytics 8.3.252. Runtime arguments retained the linear schedule with final factor 0.01, momentum 0.937, warmup momentum 0.8, weight decay 0.0005, nominal batch 64, mosaic closure during the last ten scheduled epochs and image caching disabled. Classifier rows `1, 3, 2, 5, 7, 9, 0, 11` transferred in dataset order.

The training configuration in `configs/yolo11n-v05-lower-lr-main.json` schedules 30 epochs and early stopping after seven epochs without an improvement. The standalone evaluation in `configs/yolo11n-v05-lower-lr-eval.json` uses the same eight-class 857-image development protocol as the earlier standalone run. It runs at 640 px in FP32 with confidence 0.001, NMS IoU 0.7 and at most 300 detections per image. Reported F1 is the harmonic mean of the aggregate precision and recall. The historical upstream and fine-tuned model records remain available. The independent KITTI panel is reserved from this selection.

## Completed run

The GPU completed 30 epochs and 2,421 optimizer updates in 2,773.82 seconds, including final validation and checkpoint reload. Epoch 30 had the highest in-training mAP50–95 of 0.40384. Peak sampled device memory use was 4,650 MiB. PyTorch peak allocated and reserved memory were 4,250,823,168 and 4,745,854,976 bytes. Final standalone evaluation took 12.69 seconds. Direct file hashes matched both saved registry entries. The model and standalone evaluation records reference the verified best checkpoint.

| Checkpoint | SHA-256 |
| --- | --- |
| `best.pt` | `4c81fa8b909cd040c109426699dad9a4a5712af93fa9a31f8fa92be2ce6751f5` |
| `last.pt` | `77afed149a4f1032fe7d75a907b18e0d5613229f5b918db97176d62de77b6134` |

## Standalone COCO validation

| Metric | Upstream reference | Hodos 0.001 | Hodos 0.00025 |
| --- | --- | --- | --- |
| Precision | 0.7703 | 0.5926 | 0.7050 |
| Recall | 0.5458 | 0.4878 | 0.4903 |
| F1 | 0.6389 | 0.5351 | 0.5783 |
| mAP50 | 0.6399 | 0.5086 | 0.5783 |
| mAP50–95 | 0.4603 | 0.3496 | 0.4025 |

Per-class cells show AP50–95 and recall. The recall values are from each evaluation's Ultralytics precision-recall summary. They do not estimate recall at a shared deployed confidence threshold.

| Class | Instances | Reference AP / R | Hodos 0.001 AP / R | Hodos 0.00025 AP / R |
| --- | ---: | --- | --- | --- |
| Bicycle | 39 | 0.3883 / 0.4229 | 0.2197 / 0.3590 | 0.2774 / 0.3590 |
| Motorcycle | 56 | 0.3892 / 0.5869 | 0.2097 / 0.4457 | 0.3360 / 0.4927 |
| Car | 348 | 0.4040 / 0.5040 | 0.3253 / 0.4626 | 0.3493 / 0.4374 |
| Bus | 66 | 0.6599 / 0.7209 | 0.5240 / 0.6818 | 0.5983 / 0.6212 |
| Truck | 71 | 0.4283 / 0.4503 | 0.2673 / 0.3972 | 0.3042 / 0.3239 |
| Traffic light | 110 | 0.1752 / 0.2771 | 0.1059 / 0.2455 | 0.1556 / 0.3000 |
| Person | 1,870 | 0.5429 / 0.6540 | 0.4514 / 0.6027 | 0.5028 / 0.6379 |
| Stop sign | 12 | 0.6945 / 0.7500 | 0.6931 / 0.7079 | 0.6965 / 0.7500 |

## Detector preference

Prefer `coco2017-yolo11n-v05-lower-lr` for experimental detection. Person and traffic-light recall improved by 3.53 and 5.45 percentage points, respectively. Bicycle recall held with an AP gain, and motorcycle AP and recall improved. Car, bus and truck recall fell by 2.53, 6.06 and 7.32 percentage points, respectively, despite higher AP. This warrants caution when interpreting motor-vehicle coverage. The upstream reference remains ahead in aggregate AP and may have seen COCO validation imagery during pretraining. Twelve stop-sign instances and 39 bicycle instances limit conclusions for those categories. This comparison grants no production approval and establishes no new KITTI or Jinju performance. Scene analysis still defaults to the single object pass, so selecting a supplemental detector is explicit.

The protected local `artifacts/experiments/` records `coco2017-yolo11n-v05-lower-lr` and `coco2017-yolo11n-v05-lower-lr-eval` retain training and evaluation parameters, per-class metrics and curves, confusion matrices, resource measurements and checkpoint provenance. The earlier COCO and independent experiments remain available. See the [training workflow](../artificial-intelligence/training-workflow.md) for reproduction.
