# Measured tracking and segmentation experiments

## ByteTrack identity panel

The existing experimental YOLO11n detector was held fixed on 148 frames from two public KITTI sequences. ByteTrack ran at 10 Hz on CPU. Hodos matched by class at IoU 0.5, applied the recorded ignore-region rule and computed global IDF1 from valid identity associations. The panel yielded IDTP 109, IDFP 159, IDFN 417, **IDF1 0.2746**, 8 identity switches and 9 fragmentations.

| Sequence | Annotated IDs | Predicted IDs | Absolute unique-count error |
| --- | ---: | ---: | ---: |
| 0012 | 3 | 6 | 3 |
| 0014 | 9 | 10 | 1 |
| Total | 12 | 16 | 4 |

Directional counts and observed dwell are validated with controlled trajectory fixtures and exercised on licensed fixed-camera video. The moving-camera identity panel supplies no roadside-flow error estimate. Exact parameters and per-sequence results are under `artifacts/experiments/kitti-tracking-heldout-coco2017-yolo11n-main/`. These results characterize the combined detector and tracker with the selected thresholds and class mapping.

## YOLO11n-seg

The transfer probe copied 24 classifier output rows. Maximum absolute differences for the selected class scores, mask coefficients and mask prototypes were all zero on a real CUDA input. The 256/128-image pilot completed two epochs with batch 8, 512 px and FP32 in 32.09 s, reaching 2,294 MiB sampled device memory and mask mAP50–95 of 0.3801. Different split sizes limit comparison with the main run.

The 2,400/480-image main run used batch 8 and two workers at 512 px, FP32, seed 42, AdamW 0.0004, one warmup epoch and zero bias warmup rate. It completed **16 epochs in 590.27 s** with 654 optimizer updates, 1,937,334,272 peak allocated CUDA bytes and 2,438 MiB peak sampled device memory. The reference and fine-tuned model used the same 480 images and class mapping for the following standalone evaluation.

| Measure | Publisher reference | Hodos fine-tuned |
| --- | ---: | ---: |
| Box precision / recall | 0.6437 / 0.4955 | 0.5804 / 0.4279 |
| Box mAP50 / mAP50–95 | 0.5492 / 0.3706 | 0.4592 / 0.2970 |
| Mask precision / recall | 0.6661 / 0.4685 | 0.5592 / 0.4033 |
| Mask mAP50 / mAP50–95 | 0.5323 / 0.3242 | 0.4322 / 0.2539 |
| End-to-end validation images/s | 45.31 | 47.21 |

| Class | Reference box AP50–95 | Hodos box AP50–95 | Reference mask AP50–95 | Hodos mask AP50–95 |
| --- | ---: | ---: | ---: | ---: |
| Bicycle | 0.1876 | 0.1849 | 0.1245 | 0.1123 |
| Bus | 0.5060 | 0.3701 | 0.4699 | 0.3248 |
| Car | 0.3799 | 0.3034 | 0.3012 | 0.2485 |
| Motorcycle | 0.3363 | 0.2253 | 0.3189 | 0.1910 |
| Person | 0.4883 | 0.4419 | 0.3933 | 0.3654 |
| Stop sign | 0.5512 | 0.5366 | 0.5382 | 0.5118 |
| Traffic light | 0.1360 | 0.0565 | 0.1210 | 0.0480 |
| Truck | 0.3794 | 0.2572 | 0.3269 | 0.2297 |

The tuned model scored below the publisher reference. The COCO validation split may overlap publisher pretraining and uses the same polygon approximation for both models. Per-class JSON, PR curves, confusion matrices, timing and memory samples are under `artifacts/experiments/coco2017-yolo11n-seg-*/`.

## SegFormer B0

The model started from seeded random initialization. The pilot completed three CUDA epochs at 384 × 160, batch 8 and FP32 in 16.58 s with 1,380 MiB peak sampled device memory. The main run completed **30 epochs in 114.96 s** and 570 AdamW updates. Its measured peak CUDA allocation was 917,096,960 bytes and peak sampled device memory was 1,392 MiB. Validation mIoU was 0.2403 and pixel accuracy 0.7667 over 35 scenes. The selected checkpoint scored **0.2783 mIoU** and **0.7732 pixel accuracy** over 20 held-out scenes. A training-majority vegetation predictor yielded 0.0195 mIoU and 0.3321 accuracy. The held-out GPU pass measured 25.29 images/s on resized tensors, including mask resampling and confusion accumulation.

| Semantic class | Held-out IoU | Labelled pixels on the evaluation grid |
| --- | ---: | ---: |
| Road | 0.7607 | 275,201 |
| Sidewalk | 0.2675 | 46,849 |
| Building | 0.5469 | 146,708 |
| Wall | 0.0262 | 23,231 |
| Fence | 0.0260 | 2,322 |
| Pole | 0.1141 | 11,933 |
| Traffic light | 0.2743 | 2,743 |
| Traffic sign | 0.0826 | 3,953 |
| Vegetation | 0.7654 | 393,566 |
| Terrain | 0.6372 | 107,783 |
| Sky | 0.8879 | 90,297 |
| Person | 0.0000 | 249 |
| Rider | 0.0000 | 39 |
| Car | 0.3432 | 77,238 |
| Truck | 0.0000 | 2,203 |
| Bus | 0.0000 | 112 |
| Bicycle | 0.0000 | 690 |
| Train | Unscored | 0 |
| Motorcycle | Unscored | 0 |

The mean includes classes with labelled pixels in the scored split. Metrics, per-class coverage and confusion matrices are preserved in `artifacts/experiments/kitti-segformer-b0-main/evaluation.json`. Coverage on the resized grid differs from original PNG pixel counts. The two KITTI tasks use separately documented sample definitions.

## Main checkpoint identities

| Model | File | SHA-256 |
| --- | --- | --- |
| YOLO11n-seg | `best.pt` | `89c0ba13e1fbc8f7e1142c014bbfb801168f449df3efa84062be4ec766dd90e2` |
| YOLO11n-seg | `last.pt` | `993763cf5bdb74736dfa2ca40ad5cca3b367a0fc785b587553751c5c65184572` |
| SegFormer B0 | `best.pt` | `f6d6f7dc05f79c4a6c1b19feabd65c4fc94a3783703a2f3a98a3aa4277679b31` |
| SegFormer B0 | `last.pt` | `f4501a4eaefc3b90c7d13aecd8c10ed195b569d4296825f75779f6238da36b3a` |

## Detection learning-rate control

Run `coco2017-yolo11n-v04-lower-lr-probe` changed only AdamW's start rate from 0.001 to 0.00025 on the existing two-epoch, 256/128-image development pilot. Validation mAP50–95 went from 0.4268 to 0.5186, precision from 0.5686 to 0.8693, and recall from 0.5670 to 0.5533. This small experiment guides a future full-size control. The originally accepted detector and its model status were retained. The independent KITTI detection test was kept out of this comparison.
