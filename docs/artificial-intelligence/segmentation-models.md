# Segmentation model cards

## YOLO11n-seg

Run `coco2017-yolo11n-seg-main` fine-tuned the Ultralytics YOLO11n-seg release for 16 epochs. The engine uses the best registered Hodos checkpoint for experimental instance masks and for the joint instance and tracking task. Classes are COCO person, bicycle, motorcycle, car, bus, truck, traffic light and stop sign. The same-split validation comparison shows lower aggregate box and mask AP than the reference. Crowd and multipart annotations introduce limits. Model weights and attribution require distribution review. [Ultralytics licensing](https://www.ultralytics.com/license) · [Dataset and conversion](../datasets/tracking-and-segmentation.md)

The evaluated `coco2017-yolo11n-seg-v0102-640` experimental candidate used the same local dataset and controls at 640 pixels. The preferred checkpoint remains `coco2017-yolo11n-seg-main`. The candidate missed the class recall guardrail despite a small aggregate mask AP increase. The KITTI holdout had sparse support for people and bicycles. Both can emit the predicted instance raster in addition to legacy outlines. [Controlled refinement and checkpoints](../experiments/yolo11n-v0102-instance-refinement.md)

## SegFormer B0

Run `kitti-segformer-b0-main` trained a randomly initialized SegFormer B0 on 145 licensed KITTI color and indexed-mask pairs. The checkpoint is experimental. It uses a 384 × 160 input and a 96 × 40 output grid, with 19 classes mapped into `hodos-road-semantic-v1`. Rare and small classes have limited accuracy. Crosswalk and curb are outside the selected annotation taxonomy. The validation does not cover performance in Jinju. [SegFormer architecture](https://github.com/NVlabs/SegFormer) · [Experiment evidence](../experiments/tracking-and-segmentation.md)
