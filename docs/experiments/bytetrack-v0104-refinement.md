# ByteTrack refinement on frozen perception outputs

## Frozen inputs and baseline

The study pinned the SHA-256 digests of `coco2017-yolo11n-seg-main` (primary instance masks), `coco2017-yolo11n-v05-lower-lr` (optional detector) and `kitti-segformer-b0-main` (semantic surfaces). The registered [protocol](../experiments/refinement-plan.md) fixes CUDA FP32 capture at 640 px, class-aware NMS IoU 0.70 and a candidate floor of 0.10. MOT studies use the person class only. The 5 Hz and 10 Hz arms reuse predictions at matching timestamps. The source swap uses a separate capture and the same tracker. No perception model is fitted or promoted. The cache contains the boxes, class IDs, confidence and exact source timestamp that ByteTrack consumes.

The experimental baseline is 5 Hz, detector floor 0.10, low/high/new confidence 0.10/0.25/0.30, association cost limit 0.80 and retention 1 s. The finite counting line runs from (0.5, 0.40) to (0.5, 0.99) in normalized image coordinates. It keeps the original 0.015 dead band and 1 s per-track cooldown. The positive side is image-left. The two prepared MOT17 fixed-camera videos are 960 × 540 derivatives of the publisher's 1920 × 1080 annotation grid. The MOT17-05 moving-camera video is 640 × 480, the publisher's annotation grid. The original and projected box axes and source frame timing are explicit.

The archived CPU KITTI baseline has 148 frames, 12 human IDs, 16 predicted IDs, 109 IDTP, 159 IDFP, 417 IDFN, 8 switches and 9 fragmentations. IDF1 is 0.2746, ID precision 0.4067 and ID recall 0.2072. Its earlier YOLO11n-main checkpoint and 10 Hz policy differ from the v0.10.4 paired comparison. The historical stationary MOT17-04 record matched three of three passages at 99.43% coverage. Both reports and checkpoint identities were verified and retained.

## Scoring and audit

Human MOT17 associations use publisher valid person annotations at visibility ≥0.5. Boxes are projected using the provider's `seqinfo.ini` and clipped to the decoded frame. Unmatched tracker boxes with intersection over prediction area ≥0.5 against non-target or lower-visibility boxes are ignored. KITTI uses the preserved car and pedestrian mappings and ignore regions. Identity links require same-class IoU ≥0.5. Global per-camera identity assignment maximizes frame-level valid overlaps to compute ID precision, recall and IDF1. Frame association first maximizes valid matched pairs, then matched IoU. A changed predicted identity on a subsequent eligible match is a switch. A match following an eligible unmatched observation of a previously matched target counts as a fragmentation. These are declared panel metrics. HOTA and official benchmark leaderboard scores were outside this implementation.

A miss with no acceptable cached box is attributed to perception at the selected floor. A miss with an acceptable box indicates association, tracker eligibility or competition. Multiple acceptable assigned boxes are duplicate-track candidates. These categories help locate failure stages and do not identify physical causes for every event. The observed continuity ratio is the number of trajectory points marked continuous divided by all reported trajectory points, including track starts in the denominator.

Passage events come from the existing human-box derivation. Earliest feasible one-to-one pairs use identical line, class and direction within ±1 s. An extra prediction near a matched event is a possible duplicate. An unmatched prediction near an unmatched opposite-direction event is a possible direction error. Directional MAE is the mean absolute count error across the two directions. Relative error uses human counts and is unavailable when the denominator is zero. Tracking coverage is the eligible timestamp span. Enabling stationary events also requires stationary-camera mode. The 5 Hz projection report scores both sets of IDs on the same source frames to make cadence results easier to interpret.

The first identity scoring pass compared full-size labels to half-size stationary videos. The corrected run reads the archive dimensions and projects each box before evaluation. It used the same raw captures, counting line, event annotations, sealed candidates and prediction timestamps. An explicit guard verifies that the sealed configuration was unchanged. The failed report and its superseded identity results are kept under `unscaled-labels/`.

## Development

| Single-factor arm | MOT17-09 IDF1 | Switches / fragments | Predicted / missed / extras | Passage F1 | Directional MAE |
| --- | ---: | --- | --- | ---: | ---: |
| Baseline | 0.596 | 69 / 26 | 3 / 4 / 2 | 0.250 | 1.0 |
| Detector floor 0.15 | 0.600 | 68 / 27 | 3 / 4 / 2 | 0.250 | 1.0 |
| High confidence 0.30 | 0.595 | 69 / 26 | 3 / 4 / 2 | 0.250 | 1.0 |
| Low confidence 0.15 | 0.600 | 68 / 27 | 3 / 4 / 2 | 0.250 | 1.0 |
| New-track confidence 0.35 | 0.592 | 68 / 26 | 3 / 4 / 2 | 0.250 | 1.0 |
| Association cost limit 0.70 | 0.543 | 76 / 46 | 5 / 1 / 1 | 0.800 | 1.0 |
| Retention 0.5 s | 0.592 | 68 / 26 | 3 / 4 / 2 | 0.250 | 1.0 |
| Retention 2.0 s | 0.587 | 70 / 28 | 3 / 4 / 2 | 0.250 | 1.0 |
| Sampling 10 Hz | 0.695 | 43 / 16 | 7 / 0 / 2 | 0.833 | 1.0 |
| Separate detector source swap, 5 Hz | 0.653 | 63 / 22 | 4 / 2 / 1 | 0.667 | 0.5 |

MOT17-09 supplies 25 identities on the common 88 frames, five passage events and 99.43% timestamp coverage. The baseline ID precision and recall were 0.599 and 0.592. The 10 Hz arm matched all five passages, had two extra predictions and one possible duplicate. Event precision and recall were 0.714 and 1.000, compared with 0.333 and 0.200. The stricter association arm reached the human total of five with one miss and one extra. Every tracking arm left directional MAE unchanged. The source swap reduced directional MAE for this one camera and remains separate from tracker selection.

Among 525 eligible boxes at 5 Hz, 11 misses lacked a same-class retained detection at IoU 0.5 and 62 had a matching box available without a track assignment. Target 21 was visible at 0.561 on frame 6 during a missed assignment and reappeared at frame 24 under a new track. Frame 54 contained both a missed detection for target 43 and competing tracked boxes around target 22. The baseline had one possible wrong-direction event. Those observed cases are compatible with occlusion, duplicate identities or transitions near the margin. The annotations do not identify every cause. Higher sampling reduces the time between observations and changes the number of opportunities to associate, create, drop or reidentify tracks.

The separately acquired mobile development sequence MOT17-05 has 837 frames at 14 fps. Across 299 common sampled frames, 5 Hz and 10 Hz tracking produced IDF1 0.676 and 0.739, 89 and 64 switches, and 34 and 24 fragmentations. The comparison had 109 human identities. The 2 s retention worsened native-cadence IDF1 to 0.648. The program emitted zero stationary-camera passage events in mobile mode. The video was registered against three publisher archive images and screened by sample against COCO and both fixed MOT17 cameras. [MOT17 source and terms](https://motchallenge.net/data/MOT17/)

## Reserved confirmation and decision

No tracker arm met the directional error criterion on development. The 10 Hz contrast led the prespecified ranking by event F1 among the tied directional errors and was sealed as exploratory. MOT17-04 and the two KITTI clips have been used in prior baseline reporting. They are reserved for this comparison and are historical evidence panels.

| Reserved panel at common 5 Hz scoring frames | IDF1, 5 Hz → 10 Hz | Switches, 5 Hz → 10 Hz | Fragmentations, 5 Hz → 10 Hz |
| --- | --- | --- | --- |
| MOT17-04, 175 frames, person | 0.680 → 0.696 | 51 → 68 | 66 → 84 |
| KITTI, 74 frames, car and pedestrian | 0.173 → 0.313 | 4 → 4 | 4 → 4 |

Both MOT17-04 runs matched all three passages, with zero extras, missed events or directional error. Eligible coverage was 99.43% and 99.71%. KITTI has 12 human identities across its two moving-camera sequences. At respective analysis cadences its IDF1 was 0.173 and 0.313, with 4 and 5 switches and 4 and 7 fragmentations. Car IDF1 was 0.212 and 0.414 at those cadences. Pedestrian IDF1 was 0.088 and 0.078. Mobile identity results do not substantiate vehicle passage accuracy. With one reserved stationary camera and three events, a credible camera-level uncertainty interval and broad generalization remain unavailable. The plan requires at least three independent fixed cameras and 50 eligible events per primary cohort. The historical configuration was retained.

## Integrated results and reproduction

On the licensed unannotated Shibuya clip, the application pipeline pinned all three perception checkpoints and both replayed settings. From 5 to 10 Hz, analyzed samples changed from 70 to 140, tracks from 37 to 53, eligible tracking from 13.81 to 13.91 s and observed aggregate dwell from 43.04 to 49.85 track-seconds. The original integrated demo line yielded one directional passage at 5 Hz and zero at 10 Hz. The integrated demo region had zero entries and exits. The separate native fixture exercises observed crossings, entry and exit events with its previously preserved test geometry. Person-on-sidewalk observations marked observed remained at one, with uncertain observations rising from nine to 19. Flow, composition, occupancy, region and temporal records are preserved with their observation denominators.

With unchanged settings, SRRI remained partial, with an illustrative value of 45.83 versus 43.66 and the interaction component unavailable. DQI remained partial at the same 85.00 illustrative value. These are descriptive changes over an unannotated clip. Tracker-only and complete scene timings are archived. The sequential runs have different startup costs and do not establish relative processing speed.

Run `python -m hodos.tracking_refinement historical`, `development` and `confirmation` with the locked local environment. The alignment recovery for the existing scientific lock uses `confirmation --alignment-correction`. Run `python tests/tracking-common-cadence.py` for the same-frame projection and `python tests/tracking-refinement-scene.py` for the descriptive CUDA comparison. The permanent local evidence includes all model hashes, materialized frame predictions and events, timing samples, original split fingerprints, both locks and the results index.
