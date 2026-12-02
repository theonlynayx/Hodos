# Phase E verification

This milestone covers ByteTrack, counting geometry, trained instance and semantic segmentation, and their desktop and scientific verification. See the [experiment evidence](../experiments/tracking-and-segmentation.md) and [dataset cards](../datasets/tracking-and-segmentation.md).

| Gate | Status | Evidence |
| --- | --- | --- |
| A · Tracking | PASS | Real ByteTrack on published KITTI identity annotations and the licensed fixed-camera video. Session reset, directional crossing, duplicate prevention, region transitions and dwell tested. |
| B · Instance segmentation | PASS | Frozen COCO masks, CUDA transfer probe, pilot and 16 main epochs, standalone comparison, checkpoint verification and real CUDA image and video inference. |
| C · Semantic segmentation | PASS | 200 acquired KITTI pairs, checked pixel taxonomy, CUDA pilot and 30 main epochs, frozen test performance, verified checkpoint and real CUDA image and video inference. |
| D · Native desktop integration | PASS | Tauri/WebView2 on Windows ran both trained segmentation models, overlaid instance and semantic masks, created counting geometry, displayed 19 session tracks, and verified progress, cancellation, export, authorization and supervised shutdown. |
| E · Engineering and scientific evidence | PASS | 63 Python tests, five frontend tests and two Rust tests passed, with static checks, builds and strict MkDocs. Dataset and checkpoint provenance and raw evidence remain in local research storage. |

## Real-media and resume checks

On CUDA, the trained YOLO11n-seg produced five instance contours on the Paris still and 978 masks across 70 sampled frames of the fixed Shibuya video. A repeat with an illustrative counting line and region produced 19 tracks, four crossings in both directions combined, five region transitions and 2.20 s of observed dwell for one track. These established functional events. The independent KITTI windows supply the quantitative ID-count error. SegFormer produced a semantic map on the still and 14 maps from 420 decoded frames of the moving-camera clip. The versioned records are under `artifacts/analysis/verification/`.

On a separate SegFormer pilot, Hodos saved the optimizer state at epoch one, verified the file fingerprint and resumed to epoch three in a fresh process with 12 cumulative updates. Direct SHA-256 verification matched all four main best and last files.

The engineering gates do not convey model production approval. Tracking error on public mobile clips, reduced instance AP and limited rare-class semantic IoU constrain downstream interpretation.
