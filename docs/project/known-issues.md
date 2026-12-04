# Known issues

| Scope | Known limitation |
| --- | --- |
| Detection and masks | The checkpoints remain experimental. The preferred detector gained AP on COCO and lost recall on cars, buses and trucks at the reported summary points. Consult the [controlled comparison](../experiments/yolo11n-v05-rate-control.md) and [segmentation experiments](../experiments/tracking-and-segmentation.md) for the measured limits. |
| Tracking and counting | Fragmentation and ID switches affect identity, duration and counts. Public stationary counts have functional evidence. Annotated stationary counting accuracy remains open. |
| Scene interpretation | Curbs and crosswalks are outside the selected semantic taxonomy. Physical speeds, distances and local performance in Jinju require separate evidence. |
| Fusion and time | No independent public dataset currently measures the accuracy of Hodos's fused relationships. Low-IoU duplicates can survive association. Camera mode is operator-supplied, and apparent stationary counts have unverified accuracy. |
| Distribution | Repository and model distribution licensing review remains open. See the [licensing decision](../decisions/0003-licensing.md). |
| Analytics scope | The independent passage result covers three events in one stationary clip. Per-class traffic validity and human-verified sidewalk relationships require broader panels. Image-plane sidewalk proxies and occupancy depend on framing, coverage and segmentation error. |
| Assessment scope | SRRI scenarios use provisional weights and scales. Short clips, conditions outside the view and missing source-specific validation limit comparisons. DQI does not measure empirical correctness. No local or certified risk rating is established. |
| Geographic scope | OSM tags and centerline completeness depend on the snapshot. Overlapping mapped lines can contribute to summed segment length. The desktop uses cached vector layers without a full basemap. Association and coverage limitations constrain geographical comparisons. |

## Portable project limitations

- Project and media paths refer to local drives. Portable copies require relinking when external files are excluded.
- Archives have per-entry, total-size and entry-count limits. Large research collections can be exported as research summaries with separately retained project evidence.
- Physical infrastructure, temporal representativeness and local applicability still require independent evidence. The recommendation thresholds remain experimental.

## Phase L detection limits

The enriched detector improved aggregate COCO development AP but did not meet the predeclared person/class recall and precision criteria. The independent KITTI panel covers cars and trucks. Larger camera-separated panels are still needed for vulnerable-road-user confirmation and instance-mask boundary evaluation. See the [controlled detector contrast](../experiments/yolo11n-v0101-enrichment.md).

## Phase M instance mask limits

Predicted topology survives serialization and rendering at the prediction grid resolution. Disjoint polygons and holes remain limited by the stock single-polygon training targets. The 640-pixel model lost bicycle, motorcycle and truck recall under the selection rule. The 20-image KITTI mask check supports a narrow comparison dominated by cars. The Shibuya replay documents observed scene differences with no ground-truth accuracy estimate. See the [instance refinement record](../experiments/yolo11n-v0102-instance-refinement.md).

## Phase N infrastructure limits

The transfer candidate improved sidewalk IoU on reserved KITTI while increasing sidewalk pixels labeled as road from 18.31% to 31.24%. Narrow sidewalk performance varies by split and class weighting. Human labels for pedestrian-to-surface relations, continuity and obstructions remain unavailable in the demonstration. Crosswalk center and markings, curbs and protective barriers remain unsupported. The candidate is available for explicit research use pending owner approval for runtime promotion. See the [SegFormer refinement evidence](../experiments/segformer-b0-v0103-infrastructure.md).

## Phase O tracking limits

The 10 Hz experiment improved development event F1 with the same directional count error. On the reserved fixed camera it increased identity switches and fragments at common scoring times. Three reserved pedestrian events and two moving KITTI windows leave stationary vehicle counting and broad camera generalization unverified. Broader human assessment must review pedestrian ground contact and surface relationships. [Tracking replay](../experiments/bytetrack-v0104-refinement.md) · [Final validation plan](../experiments/refinement-cycle.md)

## Scientific annotation preparation

The catalog contains nine prepared panels and no new human reference labels. Confirmation staging has two fixed passage cameras. Independent rater aliases rely on a local trusted workflow. The framework carries observable support rectangles and frozen passage lines. Full infrastructure polygon and dense identity annotation remain open. [Annotation and selection protocol](../scientific-methodology/annotation-validation.md)
