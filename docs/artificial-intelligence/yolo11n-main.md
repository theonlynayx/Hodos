# YOLO11n main model card

| Item | Detail |
| --- | --- |
| Model candidate | `coco2017-yolo11n-main`, YOLO11n initialized from verified Ultralytics release |
| Intended use | Local experimental road-object detection in still images and sampled video |
| Classes | COCO person, bicycle, motorcycle, car, bus, truck, traffic light and stop sign |
| Data | [COCO 2017 road-object subsets](../datasets/coco2017-road.md) for training and validation. [Independent KITTI public panel](../datasets/public-road-scenes.md) for cars and trucks. |
| Configuration | 640 px, FP32, batch 16, two workers, AdamW 0.001, seed 42 |
| Lifecycle | Evaluated, experimental. The checkpoint completed 30 epochs and underwent comparable COCO and independent KITTI testing. It scored below the upstream reference on aggregate AP in both evaluations. See the [experiment record](../experiments/yolo11n-main.md). |

Person includes appearances outside the pedestrian concept. Stop sign is a single sign subtype. The detector has no rider, pavement, crosswalk, sidewalk or other general infrastructure class. Varied weather, lighting, geography, camera motion and occlusion can affect performance. The independent panel measures two classes in its observed domain. The qualitative demo collection supplies functional evidence. Jinju performance requires a future study.

## Phase F experimental preference

`coco2017-yolo11n-v05-lower-lr` uses the same architecture, class mapping and development data with AdamW initialized at 0.00025. It is the preferred trained detector for local experimental analysis. The [controlled comparison](../experiments/yolo11n-v05-rate-control.md) records its checkpoint hashes, aggregate and class-specific gains, and recall losses for cars, buses and trucks. Independent KITTI metrics on this card belong to `coco2017-yolo11n-main`. The newer detector ran on permitted public scenes for qualitative verification.

The [licensing decision](../decisions/0003-licensing.md) documents Ultralytics and model artifact considerations.

## Phase L registered composition candidate

`coco2017-yolo11n-v0101-enriched` is a locally trained YOLO11n alternative using the same eight classes, transferred upstream initialization and FP32 configuration with a composition-controlled 5,000-image train set. The best checkpoint is `315a27cc056acfb246517d57a11e3a06f84466f74d43d367e268bbec7dea2b40`. COCO development AP50–95 was 0.4223, compared with 0.4025 for the preferred incumbent. The required vulnerable-class recall and precision combination was unmet. The recorded KITTI confirmation covers cars and trucks. Keep the candidate experimental and retain `coco2017-yolo11n-v05-lower-lr` as the preferred detector. [Evidence](../experiments/yolo11n-v0101-enrichment.md)
# Phase O tracking provenance

The preferred `coco2017-yolo11n-v05-lower-lr` detector was frozen as the optional scene source and used in a separate detector-only arm. No detector candidate was promoted. See the [refinement decisions](../experiments/refinement-cycle.md).
