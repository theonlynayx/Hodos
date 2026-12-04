# Tracking and segmentation dataset cards

Phase O adds the publisher's MOT17-05 moving-camera video for development only. The 837 frames at 14 fps were aligned against three archive frames. Sampled dHash distance was at least seven from the COCO comparison and at least 18 from the two fixed MOT17 cameras. The 17,951,387-byte video and provider labels remain local under noncommercial, attribution and share-alike terms. MOT17-09 remains fixed-camera development. MOT17-04 and the two KITTI mobile windows remain reserved. [MOT17 source](https://motchallenge.net/data/MOT17/) · [Panel and matching details](../experiments/bytetrack-v0104-refinement.md)

## KITTI sequence identity panel

The frozen panel contains 148 consecutive frames from the first 78 frames of sequence 0012 and the first 70 of sequence 0014. It uses published Car and Pedestrian identity boxes. Acquisition derived entries from the official left-image archive, preserved label archive SHA-256 `6ad1fa0125e3cddcbe4d182e41cd12a854a11b0c733b26c706595f6db5c254e0`, and checked the panel against all 5,857 COCO development images by SHA-256 and difference hash. The local manifest SHA-256 is `780d34d6aa2708f9c552fbccc07eae15a98d628d5818628fb2a4d4511e6627e2`. The clips use moving cameras. Evaluation covers session-level ID accuracy and unique counts on the defined windows. [KITTI tracking benchmark](https://www.cvlibs.net/datasets/kitti/eval_tracking.php) · [Provider terms](https://www.cvlibs.net/datasets/kitti/)

## COCO 2017 road-object masks

The original annotations include polygon masks. The main subset uses 2,400 train and 480 validation images over eight road-object classes. The pilot used 256 and 128. Hodos preserved source partitions and reused the verified COCO images by hard link. The manifest SHA-256 for the main masks is `8de96416b943141ba072d84a77c5cfaec7d86564f263db6d8805cca0b18c8665`.

Ultralytics takes one polygon per instance. Preserve the largest valid component and record omitted smaller parts. The conversion omitted 1,232 smaller components and 147 crowd instances in the main selection. Unsupported mask encodings and malformed or subpixel-area polygons are counted and skipped. A scene with source targets and no usable mask is excluded. Scenes with no annotations for the selected classes supply 1,163 verified empty images. Mixed scenes retain usable individually annotated objects. All original annotations stay available. Photos retain their individual COCO source and attribution terms. [COCO terms](https://cocodataset.org/#termsofuse)

Phase M keeps the same training labels and membership. The source-grid audit uses the original `instances_val2017.json` and records discarded components, omitted pixels and ignored crowds separately. See the [original-label protocol](../experiments/yolo11n-v0102-instance-refinement.md).

## KITTI road-scene semantic masks

KITTI supplies 200 authorized labelled image-mask pairs using Cityscapes numeric labels. The acquired archive SHA-256 is `7e64a6a17c1b8c620180e6ddae2736bea4e5e420a9e1088d56c0c4358fcbfa51`. The Hodos manifest SHA-256 is `0af5ad470cfa0203692eb19bdcb6a9c60283b545d9cb124956fda7b89793571c`. We froze 145 training, 35 validation, and 20 held-out test scenes with seed 42 and kept groups connected by difference-hash distance at most four within one split. Provider test labels and raw drive-group IDs are outside this protocol.

Phase M checks the two COCO-trained YOLO11n-seg checkpoints on the 20 frozen KITTI holdout images and the publisher's corresponding 16-bit instance masks. This use follows the existing CC BY-NC-SA 3.0 research terms. The archived manifest records acquisition, dimensions, source attribution and digests. The instance annotations, predictions and selected media remain in protected local storage. [KITTI instance benchmark](https://www.cvlibs.net/datasets/kitti/eval_instance_seg.php?benchmark=instanceSegmentation)

Taxonomy `hodos-road-semantic-v1` maps Cityscapes IDs `7,8,11,12,13,17,19,20,21,22,23,24,25,26,27,28,31,32,33` to dense indices. Covered classes include road, sidewalk, fence, traffic light, traffic sign, vegetation and building. Crosswalk, curb, bicycle lane, barrier, parking area and road markings remain unsupported by the selected mapping. Unknown, ignored and filtered pixels use index 255. The provider's original PNGs and the converted masks are both retained. [KITTI semantic benchmark](https://www.cvlibs.net/datasets/kitti/eval_semseg.php?benchmark=semantics) · [Cityscapes label definitions](https://github.com/mcordts/cityscapesScripts/blob/master/cityscapesscripts/helpers/labels.py)

Phase N kept the 145/35/20 split, verified the original-to-indexed mapping across train and development, and excluded reserved labels from fitting and nomination. Under the frozen grid and held-out comparison, sidewalk IoU improved and directional sidewalk-to-road substitutions increased. See the [surface protocol](../experiments/segformer-b0-v0103-infrastructure.md).

The KITTI assets inherit attribution to the Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago and the CC BY-NC-SA 3.0 terms. Manifests retain each asset's origin, checksum and intended study use. The local data store remains outside Git. [KITTI license](https://www.cvlibs.net/datasets/kitti/)
