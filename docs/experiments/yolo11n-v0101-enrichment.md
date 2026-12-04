# YOLO11n fixed-size class enrichment

## Question and controls

Does increasing the density and coverage of vulnerable-road-user labels improve class-specific recall at comparable precision? The candidate `coco2017-yolo11n-v0101-enriched` varies training composition. Its 5,000 training images and the incumbent's 5,000 images have separate manifests. The validation membership, image hashes and label hashes are identical for all 857 images. The matched training settings are constant: YOLO11n and the verified upstream initialization, full classifier row transfer by class, AdamW 0.00025, FP32, 640 px, batch 16, two workers, seed 42, one warmup epoch with zero starting bias rate, no image cache and up to 30 epochs with patience seven. The increased number of objects per image is a consequence of the intervention.

Comparison of the actual Ultralytics argument files found differences only in the dataset path and run output paths. The archived runtime recorded batch 16, initial accumulation four, FP32 and 2,606,568 trainable parameter elements. The original weights and project configuration remain independently identifiable. The Hodos trainer verifies CUDA up front, records effective arguments, logs optimizer step and parameter changes, and publishes checkpoint SHA-256 identities. An in-training validation curve and the standalone comparison serve different purposes. Standalone scores use the original development manifest and the same FP32 protocol for the two Hodos weights and the mapped reference. Reference scores are restricted to the common eight classes before NMS.

## Actual dataset composition

Starting from the registered COCO 2017 road subset, select 150 official training images each for bicycle, motorcycle and traffic light. A fixed SHA-256 rank keyed by seed 42 orders candidates within the person co-occurrence priority. An image may satisfy several concepts and is counted once in the quota that selected it. Replace the same number of original person-only images, prioritizing images with fewer annotated people by the same deterministic tie-break. Empty images stay in both arms. The existing Hodos converters retain source rights and attribution and exclude crowd annotations under the original preparation rules.

| Class | Original instances | Refined instances | Original small | Refined small | Validation boxes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bicycle | 368 | 723 | 111 | 201 | 39 |
| Motorcycle | 421 | 1,038 | 65 | 182 | 56 |
| Car | 2,073 | 2,987 | 1,081 | 1,521 | 348 |
| Bus | 354 | 463 | 33 | 43 | 66 |
| Truck | 521 | 653 | 108 | 136 | 71 |
| Traffic light | 672 | 1,227 | 495 | 928 | 110 |
| Person | 11,017 | 13,186 | 3,714 | 4,865 | 1,870 |
| Stop sign | 188 | 202 | 67 | 73 | 12 |

The 450 added images required 83,776,618 bytes. Both train sets have 1,948 empty images and 2,655 images with people. Person density and several vehicle classes increased through co-occurrence. The enriched set is a designed research contrast and should not be treated as a prevalence sample. The summary records image and instance counts by class, size bins, membership, and screened identities. Exact bytes and image IDs are unique across the prepared splits. A 64-bit difference-hash check at distance four screened train membership against the validation images and the reserved KITTI images. Added images were also checked against retained training imagery. The grouping check is limited to perceptual still-image similarity and source identity, with no inference about geography or full upstream pretraining overlap.

| Evidence | SHA-256 |
| --- | --- |
| Original manifest | `d8ad180605160694fec8f78cff018736546ab36c02d1090113a93bee19f62bcf` |
| Refined manifest | `b300179eb9de5669613a0106516451a94504a9c63df668f5dae1af9aaae1d233` |
| Canonically serialized validation records, both arms | `648f64818fdb90473fdcd78768dbbd2b7cca3b770e00cb8c9bdd22ef43b092cb` |

## Completed training

The run completed 27 of the 30 scheduled epochs. The configured seven-epoch patience stopped the run after epoch 20, whose in-training validation AP50–95 was 0.42233. Training, final validation and best-weight reload took 1,490.86 seconds. The experiment recorded 2,187 optimizer updates and changed 432 elements in the sampled trainable tensor. Peak sampled GPU device memory was 4,680 MiB. PyTorch peak allocated and reserved memory were 4,222,496,768 and 4,773,117,952 bytes. Both checkpoint hashes were independently verified after the run.

| Checkpoint | SHA-256 |
| --- | --- |
| Best | `315a27cc056acfb246517d57a11e3a06f84466f74d43d367e268bbec7dea2b40` |
| Last | `6a095b95701637e80313e7e05c894fc84425fa2df1760a1c7b56b5e40490b16a` |

## Evaluation and selection

The historic 595 unmatched people refer to 1,870 validation annotations. At the vendor confusion operating point (score >0.25, box IoU >0.45), 1,272 were matched to person, three were assigned to other classes and 595 had no scored match. The archived matrix also recorded 431 unmatched person predictions. A low threshold may recover some of these cases. Frame-level confidence and localization effects are examined separately. The historical confusion matrix does not identify which specific targets were below threshold.

The shared frozen COCO evaluator uses confidence 0.001, NMS IoU 0.7 and a 300-detection cap. In addition to vendor AP and P/R summaries, the stable post-NMS detections are retained in original image coordinates. The supplemental per-class scorer uses descending-confidence greedy one-to-one matching, IoU 0.50 for operating points and 0.50–0.95 for a 101-point interpolated AP diagnostic. It retains targets outside the active size slice as ignore matches and ignores otherwise unmatched predictions outside the slice. Clipped original box areas define small (<32²), medium (<96² above that boundary) and large. The prepared subset excludes crowd boxes. This diagnostic follows the declared prepared-box scope and is not an official full COCO leaderboard scorer.

Thresholds are 0.10, 0.15, 0.20, 0.25, 0.35 and 0.50. Compare each candidate point against the incumbent at 0.25 and show fixed-threshold results alongside any gains from calibration. The predeclared margins are at least three absolute recall points for person and at least one minority class with 50 or more targets, with precision loss limited to two points and separate noninferiority guardrails. Paired recall intervals resample images. Record cases for person, bicycle, motorcycle and traffic light with original image IDs and the best low-score and wrong-class overlap. Lack of a post-NMS match can reflect localization, a competing match, a score cutoff, a class assignment, NMS or the global cap.

Lock the candidate checkpoint, development report hash, KITTI manifest and operating points before running the two-class independent comparison. KITTI supports car and truck generalization checks only. It does not establish the vulnerable-class target. A completed negative contrast retains the incumbent. See the [prior baseline](refinement-baseline.md) and [refinement plan](refinement-plan.md).

## Observed development results

| Model | Precision | Recall | F1 | AP50 | AP50–95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Upstream reference | 0.7703 | 0.5458 | 0.6389 | 0.6399 | 0.4603 |
| Hodos incumbent | 0.7050 | 0.4903 | 0.5783 | 0.5783 | 0.4025 |
| Enriched candidate | 0.6666 | 0.5603 | 0.6089 | 0.6141 | 0.4223 |

The shared validator reproduced the preserved reference and incumbent scores exactly. One 2.050-second NMS timing warning appeared in the reference dummy-input warmup. The measured run captured all 857 validation records and 2,572 targets. F1 above is the harmonic mean of the validator's aggregate precision and recall.

Each cell below shows precision, recall, AP50 and AP50–95 in that order. These vendor summaries use the underlying PR curves. They are separate from the explicit 0.25 operating point.

| Class | n | Reference P / R / AP50 / AP50–95 | Incumbent | Candidate |
| --- | ---: | --- | --- | --- |
| bicycle | 39 | 0.6468 / 0.4229 / 0.5214 / 0.3883 | 0.6087 / 0.3590 / 0.4175 / 0.2774 | 0.5654 / 0.5128 / 0.5101 / 0.3169 |
| motorcycle | 56 | 0.8680 / 0.5869 / 0.6732 / 0.3892 | 0.7149 / 0.4927 / 0.5819 / 0.3360 | 0.6301 / 0.5171 / 0.6041 / 0.3392 |
| car | 348 | 0.7713 / 0.5040 / 0.6258 / 0.4040 | 0.7490 / 0.4374 / 0.5558 / 0.3493 | 0.7303 / 0.4825 / 0.5800 / 0.3644 |
| bus | 66 | 0.9224 / 0.7209 / 0.8364 / 0.6599 | 0.9035 / 0.6212 / 0.7495 / 0.5983 | 0.7538 / 0.7273 / 0.7833 / 0.6161 |
| truck | 71 | 0.7109 / 0.4503 / 0.5798 / 0.4283 | 0.5425 / 0.3239 / 0.4511 / 0.3042 | 0.6304 / 0.4805 / 0.5496 / 0.3847 |
| traffic_light | 110 | 0.6160 / 0.2771 / 0.3667 / 0.1752 | 0.5700 / 0.3000 / 0.3571 / 0.1556 | 0.5784 / 0.3182 / 0.3456 / 0.1525 |
| person | 1870 | 0.8431 / 0.6540 / 0.7726 / 0.5429 | 0.7964 / 0.6379 / 0.7404 / 0.5028 | 0.7005 / 0.6941 / 0.7371 / 0.4958 |
| stop_sign | 12 | 0.7840 / 0.7500 / 0.7434 / 0.6945 | 0.7548 / 0.7500 / 0.7727 / 0.6965 | 0.7441 / 0.7500 / 0.8028 / 0.7088 |

### Size and operating-point diagnostics

| Original box size | n | Reference AP50–95 | Incumbent AP50–95 | Candidate AP50–95 |
| --- | ---: | ---: | ---: | ---: |
| small | 853 | 0.1887 | 0.1437 | 0.1790 |
| medium | 874 | 0.3779 | 0.3280 | 0.3857 |
| large | 845 | 0.7948 | 0.6700 | 0.6457 |

The full development JSON preserves class-by-size AP50, AP50–95 and confusion counts at each confidence. The small/medium gains and large-object decline are visible in the common box-area replay.

| Class | Incumbent P / R | Candidate P / R | Incumbent FP / FN | Candidate FP / FN |
| --- | --- | --- | --- | --- |
| bicycle | 0.5517 / 0.4103 | 0.5938 / 0.4872 | 13 / 23 | 13 / 20 |
| motorcycle | 0.6078 / 0.5536 | 0.7105 / 0.4821 | 20 / 25 | 11 / 29 |
| car | 0.6932 / 0.5000 | 0.7751 / 0.4655 | 77 / 174 | 47 / 186 |
| bus | 0.8723 / 0.6212 | 0.7705 / 0.7121 | 6 / 25 | 14 / 19 |
| truck | 0.5306 / 0.3662 | 0.6531 / 0.4507 | 23 / 45 | 17 / 39 |
| traffic_light | 0.5152 / 0.3091 | 0.6346 / 0.3000 | 32 / 76 | 19 / 77 |
| person | 0.7362 / 0.6717 | 0.7315 / 0.6861 | 450 / 614 | 471 / 587 |
| stop_sign | 0.6923 / 0.7500 | 0.8182 / 0.7500 | 4 / 3 | 2 / 3 |

At the fixed 0.25 score and 0.50 IoU, person recall increased 1.44 points with a 0.48-point precision loss. The paired 95% recall-delta interval was +0.15 to +2.69 points. The motorcycle and traffic-light recall changes were −7.14 and −0.91 points respectively. At 0.20, the candidate gained 3.69 person recall points over the incumbent at 0.25 with a 5.78-point precision loss. Lowering the incumbent alone to 0.20 gained 2.46 recall points with a 4.99-point precision loss. No threshold met all development criteria. Bicycle has 39 labels and stays exploratory.

Under the vendor confusion protocol, unmatched person annotations fell from 595 to 564 of 1,870, while unmatched person predictions increased from 431 to 444. Under the separate 0.50 IoU replay, misses were 614 to 587 and false positives were 450 to 471. Among the 587 candidate misses, 430 had a same-class box at 0.50 IoU below the confidence cutoff, 87 had only limited localization overlap, 11 competed for a same-class match, and 59 had no retained same-class candidate with IoU 0.25 even at the capture floor. The diagnostic describes post-NMS evidence.

Representative frozen validation cases include COCO image 105335, with a person match at IoU 0.729 below confidence 0.25, and image 12120, with a retained person box at IoU 0.318. In image 119516, one traffic light had a below-cutoff box at IoU 0.732 and another had a best same-class overlap of 0.097. Image 457884 had a motorcycle target without a same-class post-NMS overlap at the replay floor.

The baseline capture was scored before the candidate development capture. Training had already finished when both frozen evaluation arms ran with the same GPU and configuration. Candidate metrics and the reserved KITTI panel played no role in configuring training or the replay.

## Locked independent result and selection

The development criteria were unmet. Both checkpoints were locked at 0.25 for a descriptive comparison on 96 reserved KITTI images. Matching uses the established two-class protocol, including its ignore regions. The panel contains 368 cars and 32 trucks.

| Model | Macro precision | Macro recall | Macro F1 | Macro AP50 | Macro AP50–95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hodos incumbent | 0.5566 | 0.4368 | 0.4671 | 0.4942 | 0.2776 |
| Enriched candidate | 0.5318 | 0.4558 | 0.4909 | 0.4814 | 0.2716 |

The candidate matched 255 cars with 62 false positives, compared with 264 and 115 for the incumbent. It matched seven trucks with 20 false positives, compared with five and seven. The panel does not contain corresponding target evidence for person, bicycle, motorcycle or traffic light. The enriched checkpoint stays registered as an evaluated experimental alternative. The preferred experimental detector and its 0.25 starting confidence are retained.

Protected results are in `artifacts/refinement/v0.10.1/` and the associated experiment directories. The holdout and its outcomes are excluded from further tuning. The v0.10.2 priority is a controlled YOLO11n-seg study of mask recall and boundaries by object size, with resolution and multipart polygon handling tested separately and camera-separated human-labeled confirmation.
