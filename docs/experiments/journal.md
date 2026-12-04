# Research journal

## 2026-12-02 Â· Detector rate control

- Freeze the existing 5,000/857 COCO split, YOLO11n initialization, FP32, batch 16, two workers and seed 42. Change AdamW's initial learning rate from 0.001 to 0.00025 under a new run ID.
- Use the same development comparison protocol as the accepted detector. Retain the independent KITTI result as prior evidence for its original checkpoint.

## 2026-12-03 Â· Scene evidence and label coverage

- On licensed public media, the instance model supplied the same five masks on the Paris still with and without a second object pass. The supplemental detector contributed additional boxes, ambiguous overlaps and one cross-class conflict. Keep the single object pass as the default until an annotated multimodal benchmark supports accuracy or workload claims.
- Mapillary Vistas is a potential source of explicit crosswalk, curb and barrier labels. The original annotation supplement distinguishes plain and zebra crossings, raised curbs and curb cuts. The publisher's download page requests sign-in. Acquisition was deferred during Phase F. [Publisher portal](https://www.mapillary.com/dataset/vistas) Â· [Primary label definitions](https://openaccess.thecvf.com/content_ICCV_2017/supplemental/Neuhold_The_Mapillary_Vistas_ICCV_2017_supplemental.pdf)
- The full control completed 30 CUDA epochs and improved COCO mAP50â€“95 from 0.3496 to 0.4025. The selection weighs gains for people and signals against recall losses for cars, buses and trucks. The [experiment record](yolo11n-v05-rate-control.md) preserves class support, comparable metrics and both verified checkpoint fingerprints.

## 2026-12-03 Â· Independent passage pilot

- Screened UA-DETRAC and acquired the smaller licensed MOT17-04-DPM media and human-label archives. The full MOT17 archive was sampled by bounded byte ranges to verify registration. The stored human passage records derive from published boxes and a frozen line. See the [Phase G evidence](../validation/phase-g.md).
- No tracking or detector parameters were tuned on the reserved clip. The separate qualitative Shibuya and moving-clip outputs established denominator behavior. A matched human sidewalk relationship panel remains open.
- The Vistas dataset portal still requires sign-in. The public imagery help page does not establish the rights for the curated annotations. Dataset-specific terms and access remain to be verified before acquisition. [Vistas portal](https://www.mapillary.com/dataset/vistas) Â· [Platform imagery licensing](https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data)

## 2026-12-03 Â· Assessment methodology

- Reviewed OECD/JRC composite construction, WHO pedestrian exposure and infrastructure, iRAP school-zone assessment, FHWA systemic and conflict methods, and Korean road safety research. The [literature record](../scientific-methodology/assessment.md) distinguishes scientific guidance from provisional Hodos settings.
- Synthetic data verified bounded monotonic scales and a ranking reversal under traffic reweighting. Saved public scenes returned partial or unavailable assessments. The [Phase H report](../validation/phase-h.md) retains the results and limits.

## 2026-12-03 Â· Jinju geographic demonstration

- Confirmed the published Jinju Elementary School address and an inside-campus point using the OSM polygon. Verified EPSG:5179 against its mathematical origin and kept metric lengths separate from export precision.
- The initial Overpass endpoint was unavailable and the next returned non-JSON. The tested VK Maps endpoint returned the network. A revised request included tagged crossing nodes and a different snapshot ID. Verified the raw fingerprint, clipping, cache reuse and offline fallback. See [Phase I](../validation/phase-i.md).
- Geographic validation used illustrative media association and synthetic comparison cases. A Jinju road-safety evaluation remains open.

## Phase J · Integrated recommendations

Verified the missing-data rule against the cached Jinju school-area network and the rule families against traceable synthetic fixtures. Public-media demonstrations use an illustrative linkage where site provenance is absent. Full persistence tests retain complete, partial and unavailable SRRI states and unsupported indicators, with independent quality components. See [recommendation screening](../scientific-methodology/recommendations.md) and the [Phase J evidence record](../validation/phase-j.md).

## Phase K · Scientific refinement baseline

Verified the historical YOLO11n, YOLO11n-seg, SegFormer B0 and ByteTrack evidence. Documented detector misses and false positives, mask evaluation limits, and the 21,957 sidewalk pixels classified as road on the KITTI semantic development grid. Protected the historic independent panels and froze the initial MOT17-09 development role. The [baseline](refinement-baseline.md) and [refinement plan](refinement-plan.md) record scientific criteria, the unresolved source rights and the bounded training sequence.

## Phase L · Equal-size detector refinement

The class-enriched cohort retained the frozen development split and replaced 450 training images. The controlled 27-epoch CUDA run increased aggregate development AP50–95 from 0.4025 to 0.4223. At fixed confidence the person recall gain was 1.44 points. Lowering confidence to 0.20 exceeded the precision-loss margin. No candidate operating point met the predeclared criteria. Independent KITTI results used the sealed descriptive comparison and support two vehicle classes only. See the [experiment record](yolo11n-v0101-enrichment.md).

## Phase M · Instance resolution and geometry

Ran one-epoch CUDA probes at 640 and 768 pixels and a 16-epoch controlled arm at 640. Kept the 512-trained checkpoint after the candidate missed recall guardrails. Replayed exact versus contour masks at fixed weights and corrected the sealed KITTI scoring decoder using the unchanged prediction files. The [experiment record](yolo11n-v0102-instance-refinement.md) preserves denominators, results and independent panel limits.

## Phase N · Road and sidewalk refinement

The weighted transfer candidate met the preregistered development and reserved IoU criteria. Reserved sidewalk-to-road substitutions increased from 18.31% to 31.24%. The matched weighting contrast had an uncertain sidewalk IoU increment. The [experiment record](segformer-b0-v0103-infrastructure.md) archives the frozen evidence and downstream descriptive differences.

## Phase O · Tracking controls and confirmation

Replayed eight single-factor arms on MOT17-09 and MOT17-05, and compared the sealed cadence contrast on MOT17-04 and KITTI. Preserved the original reports from the label-coordinate correction and rescored the frozen predictions. Retained the historical configuration after the directional error criterion remained unmet. See the [tracking experiment](bytetrack-v0104-refinement.md) and [final validation plan](refinement-cycle.md).

## Phase P · Human reference preparation

Staged nine panels across six sources. Confirmation staging has two independent fixed passage cameras and 17 surface frames. New scientific reference labels remain unavailable. The [protocol](../scientific-methodology/annotation-validation.md) pre-registers the directional surface error, tracking comparisons and scope limits before human confirmation.
