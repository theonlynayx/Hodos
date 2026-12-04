# YOLO11n-seg resolution and mask representation

## Controlled design

The resolution arm `coco2017-yolo11n-seg-v0102-640` tests whether a 640-pixel training input improves small-object masks and vulnerable-road-user recall over the registered 512-pixel incumbent. Both use YOLO11n-seg, the same transferred initialization, the fixed 2,400/480 image membership, eight classes, the corresponding single-polygon targets, seed 42, FP32, batch eight, two workers, no image cache, AdamW at 0.0004, one warmup epoch with zero bias warmup, and a 16-epoch limit with patience six. No batch or accumulation change was introduced. The reference receives the same validation class mapping and is comparative evidence.

| One-epoch CUDA probe | FP32 batch | Optimizer updates | Wall time (s) | Peak sampled device memory (MiB) |
| --- | ---: | ---: | ---: | ---: |
| 640 px | 8 | 18 | 43.36 | 3,638 |
| 768 px | 8 | 18 | 44.42 | 5,376 |

These small-cohort probes include validation and checkpoint checks. The accepted matrix sets 640 first and the 768-pixel probe used 1,738 MiB more sampled device memory. The controlled run used 640. A 960-pixel run was outside the selected contrast.

## Measurement

The three checkpoints use 512 px in the primary comparison. Ultralytics scores the prepared labels using FP32, NMS IoU 0.70, a 0.001 score floor, and a 300-detection cap. Its precision and recall correspond to the library's maximum-F1 operating point for each task. Inference speed is the library's per-image forward pass during batch validation. The fixed-point analysis below uses a 0.25 score threshold and describes a different operating point.

The supplementary original-label analysis uses the same images and post-NMS predictions. It unions the publisher's polygons on the oriented source pixel grid with OpenCV fixed-point filling and decodes publisher RLE in column-major order. Predicted masks come from the validator raster, cropped to remove letterboxing and resampled with nearest-neighbor pixel centers. The polygon rasterizer and class-scoped ignore procedure are documented research choices. [COCO mask encoding](https://github.com/cocodataset/cocoapi/blob/master/common/maskApi.c)

Matches are same-class, per image, greedy in descending confidence, with at most one match per ordinary target. For an unmatched prediction with at least half its predicted mask inside a crowd or ignore region for its class, the prediction is excluded from the false-positive denominator. Precision uses eligible predictions and recall uses ordinary eligible targets. Box and mask AP use independent IoU matches, 101 recall samples and thresholds 0.50 to 0.95 in 0.05 steps. Original-pixel bounding-box areas below 32², from 32² to below 96², and at least 96² define small, medium and large. Size-stratum means exclude classes with zero eligible targets. Supplemental mask AP and size AP use these conventions across all arms.

For a class at confidence 0.25, an instance matched at box IoU 0.50 but without a same-class match at mask IoU 0.50 indicates a geometry miss after box recognition. A ground-truth instance without a same-class box match counts as a recognition miss. A mask can match even when its box fails. Boundary F1 uses the one-pixel inner contours and bidirectional Euclidean matching within 2 original pixels. Boundary and overlap averages are conditional on mask matches at IoU 0.50. Foreground components use eight-connectivity and holes use four-connectivity over background. The per-class record keeps match denominators and original-image IDs for representative successes and geometry failures.

## Fixed-checkpoint representation experiment

The historical target keeps one valid outer polygon per object and omits crowd annotations. Ultralytics' YOLO label row has one class followed by one polygon vertex sequence. Assigning each disjoint ring to a separate row changes the target identity. A joined ring fabricates a connection and the format has no hole delimiter. The unchanged training targets retain this limitation.

The separate experiment freezes the incumbent and replays its exact post-NMS mask grid through external contours and through the additive row-run raster. Raster round trips are checked at grid resolution. The historical display path uses polygon approximation and removes contours with area below one grid unit. The new path removes padding and retains the grid bits. The fixed-checkpoint comparison isolates export and rendering, so it needs no retraining. It cannot restore structures absent from the predicted grid. ByteTrack remains box-based and fused surface association retains the established contact proxy. Studio and saved results can use the additional mask representation. Historical analyses retain their original exteriors and provenance.

Ultralytics applies box cropping and thresholding before Hodos receives each mask. The standalone validator can expose the lower-resolution prototype grid. The runtime normally upsamples to the model input grid and the stock predictor filters empty masks. Thin parts can disappear at either grid resolution. The format preserves the decoded grid and its per-instance boundaries after vendor postprocessing.

## Independent mask panel

The archived KITTI Semantic Instance release supplies the source masks. Hodos reuses the 20 reserved scenes from the frozen semantic split and excludes KITTI rider from the person mapping. Supported comparisons cover person, bicycle, motorcycle, car, bus and truck when a class has eligible instances. KITTI annotates visible geometry and scene overlap differs from COCO. Group and void pixels are handled by the sealed class-specific ignore rule. The two locally trained checkpoint hashes, membership, overlap checks and operating point are frozen before scoring. The panel provides a small independent cross-domain check for the YOLO11n-seg checkpoints. [KITTI semantic-instance benchmark](https://www.cvlibs.net/datasets/kitti/eval_instance_seg.php?benchmark=instanceSegmentation)

The public Shibuya demonstration clip serves a separate qualitative role. The matched scene replay compares model observations, continuity, associations and occupancy with the same source, auxiliary models, sampling and geometry. It supplies no accuracy denominator.

## Reproduction and evidence

Use the locked training environment. Run the one-epoch presets and then `python -m hodos research train configs/yolo11n-seg-v0102-640.json`. Use `python -m hodos.segmentation_refinement run` to capture the three fixed evaluations. Use the same module with `compare`, `independent` and `downstream` for the original-label, sealed panel and scene analyses. Checkpoints, resources and raw captures belong in `artifacts/experiments/` and `artifacts/registry/`. Derived evidence belongs in `artifacts/refinement/v0.10.2/`. The comparable capture requires original dataset membership and checkpoint fingerprints.

Run `python -m hodos.segmentation_refinement geometry` after `compare` to replay the legacy renderer using the saved incumbent predictions.

## Observed results

The 640-pixel run completed 16 epochs in 686.02 s with 654 optimizer updates and a peak sampled device allocation of 3,583 MiB. The historical 512-pixel run used 590.27 s and 2,438 MiB. Both ran 16 epochs. The 640-pixel arm's internal 640-pixel evaluation produced box AP50–95 of 0.3257 and mask AP50–95 of 0.2766. Resolution is fixed at 512 for the comparable results below.

The logged trainer arguments differ only in image size and output paths. The protected `as-run-controls.json` records both argument-file digests and the differences.

| Checkpoint | Box P / R | Box AP50 / AP50–95 | Mask P / R | Mask AP50 / AP50–95 | GPU forward ms/image |
| --- | --- | --- | --- | --- | ---: |
| Upstream reference | 0.644 / 0.496 | 0.5492 / 0.3706 | 0.666 / 0.468 | 0.5323 / 0.3242 | 2.34 |
| Hodos 512 incumbent | 0.580 / 0.428 | 0.4592 / 0.2970 | 0.559 / 0.403 | 0.4322 / 0.2539 | 1.80 |
| Hodos 640 candidate | 0.558 / 0.431 | 0.4570 / 0.2958 | 0.569 / 0.397 | 0.4236 / 0.2562 | 1.86 |

| Size on original labels | Reference box / mask AP50–95 | Incumbent box / mask AP50–95 | Candidate box / mask AP50–95 |
| --- | --- | --- | --- |
| Small | 0.1096 / 0.0533 | 0.0843 / 0.0398 | 0.0660 / 0.0341 |
| Medium | 0.3621 / 0.3114 | 0.2515 / 0.2072 | 0.2537 / 0.2084 |
| Large | 0.7413 / 0.6498 | 0.5543 / 0.4823 | 0.5458 / 0.4874 |

| Class | Targets | Reference mask AP50–95 | Incumbent mask AP50–95 | Candidate mask AP50–95 | Mask recall at 0.25, incumbent → candidate | Boundary F1, incumbent → candidate |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Bicycle | 26 | 0.1224 | 0.1117 | 0.0584 | 0.308 → 0.192 | 0.471 → 0.495 |
| Bus | 50 | 0.5250 | 0.3598 | 0.3827 | 0.420 → 0.500 | 0.412 → 0.440 |
| Car | 213 | 0.2805 | 0.2172 | 0.2270 | 0.390 → 0.385 | 0.608 → 0.597 |
| Motorcycle | 27 | 0.2902 | 0.1779 | 0.1813 | 0.407 → 0.370 | 0.437 → 0.410 |
| Person | 1,072 | 0.3547 | 0.3302 | 0.3318 | 0.590 → 0.578 | 0.572 → 0.573 |
| Stop sign | 7 | 0.6842 | 0.6518 | 0.6469 | 0.714 → 0.714 | 0.513 → 0.532 |
| Traffic light | 58 | 0.1027 | 0.0363 | 0.0611 | 0.103 → 0.172 | 0.824 → 0.770 |
| Truck | 47 | 0.3546 | 0.2432 | 0.2571 | 0.340 → 0.298 | 0.497 → 0.439 |

For people, the incumbent had 413 recognition misses and 39 geometry misses after box matching. The candidate had 420 and 45. Person mean matched mask IoU was 0.7585 on 633 matches and 0.7622 on 620 matches. The candidate matched a large person in COCO image 442456 at mask IoU 0.751 and missed the mask criterion after a box match in image 7281, with best mask IoU 0.448. On bicycle image 356387 the candidate's best mask IoU was 0.443 for the target recognized by box. Protected results give complete class/size box and mask precision, recall, AP, match counts, topology and sample coordinates.

At least 20 original targets were used to recognize a supported minority gain in the selection calculation. The candidate improved original-label mask AP for person, motorcycle and traffic light. Bicycle, motorcycle and truck exceeded the two-point box or mask recall loss guardrail. The candidate also lost 0.0057 small-mask AP and 0.0183 small-box AP. The incumbent remains preferred and the 640-pixel checkpoint remains evaluated and experimental. The combined training experiment was deferred.

### Geometry replay

Of 1,500 ordinary source instances, 153 had multiple source polygons. A total of 140 disconnected instances lost components, six multipart instances lost holes, and 152 instances lost pixels when the historical one-polygon label was reconstructed. The omitted area was 360,041 of 14,596,534 source pixels (2.47%). Twenty-four source crowds were ignored separately. Polygon-union topology on this reference grid can also reflect occlusion gaps and rasterization. The source carries no explicit occlusion strata for this analysis.

In 1,139 incumbent predictions at 0.25 or above, 183 rasters had multiple components and 149 had holes. The legacy rendering differed in component count on 165 predictions and in hole count on 149. All 1,139 decoded masks exactly reproduced the unpadded grid. With the checkpoint, scores and boxes fixed, the legacy contour replay yielded original-label mask AP50–95 of 0.2350 and the raster yielded 0.2660. Mean boundary F1 was 0.429 on 709 legacy matches and 0.569 on 783 raster matches. These are match-conditional means. The multipart target matches increased from 43 to 46, and the hole-bearing target matches from 63 to 67. Agreement counts alone include gains and errors introduced by the changed match set. This improvement measures representation fidelity and the geometry delivered to an evaluator, with the same neural predictions.

### Independent panel

The initial decode incorrectly treated the KITTI packed PNG like an already-converted Cityscapes instance file and returned zero supported instances. The correction follows the KITTI devkit high-byte class and low-byte instance layout and verifies the class plane against the provider semantic PNG on each image. Hodos rescored the original sealed prediction files without rerunning inference or tuning parameters. The invalid result remains in the protected evidence.

| Held-out KITTI class | Targets | Incumbent mask AP50–95 | Candidate mask AP50–95 | Mask TP at 0.25, incumbent → candidate |
| --- | ---: | ---: | ---: | --- |
| Person | 3 | 0.0003 | 0.0112 | 0 → 0 |
| Bicycle | 3 | 0.0000 | 0.0000 | 0 → 0 |
| Motorcycle | 0 | unavailable | unavailable | 0 → 0 |
| Car | 198 | 0.1660 | 0.1590 | 66 → 59 |
| Bus | 2 | 0.0000 | 0.0000 | 0 → 0 |
| Truck | 6 | 0.1347 | 0.1178 | 1 → 1 |

Supported-class macro mask AP50–95 was 0.0602 for the incumbent and 0.0576 for the candidate. The narrow support precludes a robust vulnerable-road-user conclusion. The median warmed end-to-end inference call was 36.8 ms versus 32.1 ms per KITTI image, including host mask extraction and encoding. This descriptive timing has no alternating-order benchmark.

### Scene comparison

Both runs completed the 70-frame CUDA replay at 5 Hz with the same detector, semantic checkpoint and stationary geometry. The incumbent and candidate had 496 and 559 matched cross-model objects, 237 and 281 ambiguous associations, and 46 and 48 tracks. The candidate had 642 continuous points out of 716, compared with 683 out of 754 for the incumbent. Predicted person-sidewalk observations marked observed increased from one to two and uncertain from 15 to 16. Visible occupancy changed from 31.12 to 31.55 object-equivalents over 13.81 eligible seconds. Differences are exploratory and the clip has no relation or tracking ground truth for this comparison. Full stage, association, lifecycle and analytics records remain protected.

### Fingerprints

| Checkpoint | SHA-256 |
| --- | --- |
| Upstream YOLO11n-seg | `55ed65c56c91713d23e8402371c6c49a6fd84f257f7dce452e8d70e41dcbe152` |
| Hodos 512 best | `89c0ba13e1fbc8f7e1142c014bbfb801168f449df3efa84062be4ec766dd90e2` |
| Hodos 640 best | `920879357c2f9e26f10f36160b765d75016e58831f979ce0eb634a1629353dd5` |
| Hodos 640 last | `b975a12b7d258e1f401d9b5c041a7b2fab12159fd9a0c67be8b4146e3f99a5f5` |
| Frozen COCO mask manifest | `8de96416b943141ba072d84a77c5cfaec7d86564f263db6d8805cca0b18c8665` |
| Original COCO validation annotations | `e8c7f7908f1d7278341fae127d0da654f102f11bd7b21d8aeefa635b8c810b6f` |
| Frozen KITTI split manifest | `0af5ad470cfa0203692eb19bdcb6a9c60283b545d9cb124956fda7b89793571c` |

See the [acceptance report](../validation/phase-m.md) for native and engineering evidence.
