# Registered scientific artifacts

Inventory checked on 2026-12-09. The local registry contains 19 models, nine datasets, and 32 experiments. Files below are relative to each experiment's registered output directory. Registry configuration, dataset manifests and model hashes are described in the [research journal](../experiments/journal.md). Local records, raw logs, dataset files, and artifacts are excluded from Git.

The Model Lab exposes 17 recorded training series collections and 13 structured confusion matrices. YOLO loss, epoch precision, recall, AP, mask AP and learning rates come from the saved CSV columns. SegFormer provides saved loss, validation mIoU and pixel accuracy where recorded. The engine preserves missing epochs. It reads available class metrics, the road and sidewalk cross-tabulation, and ByteTrack tracking and passage metrics. Normalized confusion and PR PNGs retain their original pixels. Some runs also retain JSON samples, which are inventoried independently of the PNGs.

Object-size AP and boundary F1 are unavailable in the comparable records. Some runs lack per-class data, separate validation loss, standalone figures, and aligned hardware measurements. Checkpoints can be available locally even when some historical evaluation files are missing. A qualitative prediction preview uses a checksum-verified licensed photograph and predictions from the saved project result. The geographic simulation has no bearing on benchmark independence or field validity.

| Experiment | Dataset | Structured and raw files | Static figures | Registry metrics |
| --- | --- | --- | ---: | ---: |
| `bytetrack-v0104-replay` | `mot17-hodos-v0104-panels` | `refinement/v0.10.4/development.json`, `refinement/v0.10.4/confirmation.json`, `refinement/v0.10.4/development.log` | 0 | 3 |
| `coco2017-yolo11n-baseline` | `coco2017-road-pilot` | `console.log`, `evaluation.json` | 6 | 6 |
| `coco2017-yolo11n-main-baseline-measured` | `coco2017-road-main` | `console.log`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 6 | 6 |
| `coco2017-yolo11n-main-baseline` | `coco2017-road-main` | `console.log`, `evaluation.json` | 6 | 6 |
| `coco2017-yolo11n-main-eval` | `coco2017-road-main` | `console.log`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 6 | 6 |
| `coco2017-yolo11n-main` | `coco2017-road-main` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 6 | 6 |
| `coco2017-yolo11n-pilot-eval` | `coco2017-road-pilot` | `console.log`, `evaluation.json` | 6 | 6 |
| `coco2017-yolo11n-pilot` | `coco2017-road-pilot` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 6 | 6 |
| `coco2017-yolo11n-resume-probe` | `coco2017-road-pilot` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 6 | 6 |
| `coco2017-yolo11n-seg-baseline` | `coco2017-road-mask-main` | `console.log`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 10 | 10 |
| `coco2017-yolo11n-seg-eval` | `coco2017-road-mask-main` | `console.log`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 10 | 10 |
| `coco2017-yolo11n-seg-main` | `coco2017-road-mask-main` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 10 | 10 |
| `coco2017-yolo11n-seg-pilot` | `coco2017-road-mask-pilot` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 10 | 10 |
| `coco2017-yolo11n-seg-v0102-640` | `coco2017-road-mask-main` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 10 | 10 |
| `coco2017-yolo11n-seg-v0102-smoke640` | `coco2017-road-mask-pilot` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 10 | 10 |
| `coco2017-yolo11n-seg-v0102-smoke768` | `coco2017-road-mask-pilot` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 10 | 10 |
| `coco2017-yolo11n-stability-probe` | `coco2017-road-pilot` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 6 | 6 |
| `coco2017-yolo11n-v0101-enriched` | `coco2017-road-v0101-enriched` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 6 | 6 |
| `coco2017-yolo11n-v04-lower-lr-probe` | `coco2017-road-pilot` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 6 | 6 |
| `coco2017-yolo11n-v05-lower-lr-eval` | `coco2017-road-main` | `console.log`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 6 | 6 |
| `coco2017-yolo11n-v05-lower-lr` | `coco2017-road-main` | `console.log`, `evaluation.json`, `resource-samples.json`, `train/args.yaml`, `train/results.csv` | 6 | 6 |
| `kitti-segformer-b0-main` | `kitti-semantic-roads` | `console.log`, `evaluation.json`, `history.json`, `resource-samples.json` | 0 | 6 |
| `kitti-segformer-b0-pilot` | `kitti-semantic-roads` | `console.log`, `evaluation.json`, `history.json`, `resource-samples.json` | 0 | 4 |
| `kitti-segformer-b0-resume-probe` | `kitti-semantic-roads` | `console.log`, `evaluation.json`, `history.json`, `resource-samples.json` | 0 | 4 |
| `kitti-segformer-b0-v0103-transfer` | `kitti-semantic-roads` | `console.log`, `evaluation.json`, `history.json`, `resource-samples.json` | 0 | 4 |
| `kitti-segformer-b0-v0103-unweighted` | `kitti-semantic-roads` | `console.log`, `evaluation.json`, `history.json`, `resource-samples.json` | 0 | 4 |
| `v0101-candidate-dev` | `coco2017-road-main` | `console.log`, `detections.json`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 6 | 6 |
| `v0101-incumbent-dev` | `coco2017-road-main` | `console.log`, `detections.json`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 6 | 6 |
| `v0101-reference-dev` | `coco2017-road-main` | `console.log`, `detections.json`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 6 | 6 |
| `v0102-candidate-512` | `coco2017-road-mask-main` | `console.log`, `detections.json`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 10 | 10 |
| `v0102-incumbent-512` | `coco2017-road-mask-main` | `console.log`, `detections.json`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 10 | 10 |
| `v0102-reference-512` | `coco2017-road-mask-main` | `console.log`, `detections.json`, `evaluation-curves.json`, `evaluation.json`, `resource-samples.json` | 10 | 10 |

## Recorded selection decisions

- Reduced learning rate increased aggregate development AP and produced the preferred experimental detector. The report includes class-level recall tradeoffs. [Learning-rate comparison](../experiments/yolo11n-v05-rate-control.md)
- Class enrichment improved development AP but missed the fixed-threshold recall and precision gates. The incumbent remains preferred. [Class-enrichment comparison](../experiments/yolo11n-v0101-enrichment.md)
- The 640-trained instance candidate raised prepared-label mask AP on the shared grid but did not meet recall guardrails and independent confirmation. The 512-trained model remains preferred. The model-evaluation result and the raster mask representation change have separate evidence. [Instance segmentation refinement](../experiments/yolo11n-v0102-instance-refinement.md)
- SegFormer weighting improved reserved sidewalk and road IoU alongside increased sidewalk-to-road errors. The incumbent remains the operational default. [Infrastructure refinement](../experiments/segformer-b0-v0103-infrastructure.md)
- ByteTrack development and confirmation used disjoint sequences. The existing operational configuration was retained. [Controlled replay](../experiments/bytetrack-v0104-refinement.md)
- Independent KITTI and reserved MOT17 evidence stays tied to its original protocol and split. [Refinement cycle](../experiments/refinement-cycle.md)
