# YOLO11n pilot model card

| Field | Recorded value |
| --- | --- |
| Registry identity | `coco2017-yolo11n-pilot`, version 1, lifecycle `pilot_trained`, evaluated |
| Architecture and task | YOLO11n, object detection, Ultralytics 8.3.252 |
| Training dataset | [COCO 2017 road-object pilot](../datasets/coco2017-road.md), 256 train and 128 validation images |
| Model taxonomy | Bicycle, motorcycle, car, bus, truck, traffic light, person, and stop sign |
| Initialization | [Ultralytics release v8.3.0](https://github.com/ultralytics/assets/releases/tag/v8.3.0), SHA-256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1` |
| Best checkpoint | SHA-256 `f14abeea9a82d7caef7c270bc5a3a0ca8c5fecbdacb02f63ba717d9ded37b77f` |
| Last checkpoint | SHA-256 `bcedafd75d44934441e97234779a1b6db018e2ab4301b769b28ecfb234b53081` |
| Permitted use | Engineering tests and model comparison while repository and distribution terms are reviewed |
| Evaluation | [Pilot experiment](../experiments/yolo11n-pilot.md), precision 0.943, recall 0.0464, mAP50 0.0719 and mAP50–95 0.0403 on matched standalone validation |

The pilot's recall is low. The current validation scope is [independent public road scenes](../datasets/public-road-scenes.md). Future claims about Jinju require local evidence. COCO's person class includes broader appearances than pedestrian, and stop sign covers a narrower concept than traffic sign. Rider, generic traffic sign, and other infrastructure classes are unsupported. A prediction count does not establish absence, distance, speed, or legal behavior.

The registry retains the upstream checkpoint as a separate `pretrained_reference`. The pilot remains `pilot_trained` after evaluation. Artifact redistribution and corresponding source obligations remain subject to the [licensing decision](../decisions/0003-licensing.md).
