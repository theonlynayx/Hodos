# Public road-scene collections

Hodos uses licensed public road scenes for development and validation. The Jinju case study is a future academic application. Keep the independent test panel out of model fitting, tuning and threshold selection.

## Independent KITTI test panel

On December 2, 2026, Hodos selected 96 PNG images from the provider's publicly annotated object-detection training partition with seed 42, enriching for less frequent Truck examples. This partition supplies Hodos's held-out test, with 368 Car and 32 Truck boxes from the published KITTI annotations. Report the resulting metrics as a two-class panel and state the sample composition. KITTI credited the Karlsruhe Institute of Technology and Toyota Technological Institute at Chicago and publishes the data under CC BY-NC-SA 3.0. Use is noncommercial, with attribution and share-alike for adaptations. [Object benchmark](https://www.cvlibs.net/datasets/kitti/eval_object.php) · [Provider terms](https://www.cvlibs.net/datasets/kitti/) · [License](https://creativecommons.org/licenses/by-nc-sa/3.0/)

Each local manifest row records the source archive URL and entry, creator, license, UTC acquisition timestamp, SHA-256, dimensions, purpose and redistribution requirements. The versioned test manifest SHA-256 is `990f5f62136bb38da4d7525982dc71e44191db889192def0b53d727a8d93fffe`. The published label archive SHA-256 is `4efc76220d867e1c31bb980bbf8cbc02599f02a9cb4350effa98dbb04aaed880`. ZIP range requests selected 79,179,487 bytes of media without storing the entire image archive. The verifier compares exact SHA-256 and 64-bit difference hashes against all 5,000 training and 857 validation images. A Hamming distance of at most four excludes a possible near-duplicate. Selection discarded six candidates under this rule, which also compares against previously selected test images. Cropped or heavily transformed scenes and undisclosed upstream pretraining material remain outside the guarantees of these checks.

The 256 training and 128 validation images in the earlier COCO pilot are already covered by the main corpus comparison. All 384 pilot SHA-256 values are present in the main manifest. On verification, Hodos also compares the stored test labels against freshly decoded provider labels.

Metrics use class-wise one-to-one matching, 101-point interpolated AP at IoU 0.5 and at 0.50–0.95, and precision/recall at score 0.25 and IoU 0.50. Treat KITTI DontCare, Van, Tram and Misc regions as ignored according to the evaluator's overlap rule. Scores include all documented box sizes. Sampling, ignore rules and class coverage differ from the official leaderboard. This panel covers only cars and trucks and provides no geographic evidence for Jinju.

```powershell
engine/.venv/Scripts/python.exe -m hodos.public_data acquire
node scripts/hodos.mjs research validate kitti-road-independent
engine/.venv/Scripts/python.exe -m hodos.independent_eval yolo11n-upstream --device cpu
```

## Functional demonstration media

Four assets and two local 14-second, silent H.264 excerpts were acquired on December 2, 2026. `data/public-demo/provenance.json` contains exact acquisition timestamps and full SHA-256 hashes for every original and derivative, plus source URLs, attribution, license, changes and redistribution information.

| Asset | Author | License and permitted use | Source |
| --- | --- | --- | --- |
| Portland bike and pedestrian crossing | nickfalbo | CC BY-SA 2.0. Credit the author, indicate changes and share adaptations alike. | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Bike_and_pedestrian_crossing_in_Portland,_Oregon.jpg) |
| Cycling through Paris in the rain | Steve McDonald | CC BY 2.0. Credit the author, link the license and indicate changes. | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Cycling_through_Paris_in_the_rain_(48565821286).jpg) |
| Urban moving-camera recording | Fernost | CC0. Retain the source and credit in the project record. | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Dashcam_Recording_(urban).ogv) |
| Shibuya Crossing stationary recording | Emran Kassim | CC BY 2.0. Credit the author, link the license and identify the excerpt and conversion. | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Shibuya_Crossing.ogv) |

Run `engine/.venv/Scripts/python.exe -m hodos.public_data demos` from the repository root with FFmpeg in PATH to obtain the originals and local clips. Use demonstration media for functional checks and qualitative review. Keep original assets, clips and manifests outside the public Git repository.

## Human verification for additional test material

1. Check the original file's license and record source, attribution, permitted use and restrictions. Stage a manifest of up to twelve approved original assets with `path`, `source_url`, `author`, `license` and `redistribution`. Keep drives and sessions out of both training and validation. Record the grouping and any manual visual review of possible overlap.
2. Run `python -m hodos.holdout stage study-id sources.json` in the Hodos environment. The tool checks overlap against COCO, saves stills or uniformly samples up to eight frames per video, and writes a labeling template tied to the manifest checksum.
3. Record the target canonical IDs in `canonical_classes` and have an annotator label all instances in original display coordinates. Mark reviewed negative images explicitly. A second human independently checks class, boundaries, omissions and questionable objects. Resolve disagreements and document annotation instructions, agreement and any exclusions before freezing the labels. Machine proposals require human verification before use.
4. Run `python -m hodos.holdout confirm study-id reviewed.json`. This checks distinct declared review identities, manifest hashes, coverage, taxonomy and box geometry. The command adds a frozen test split to Model Lab. Preserve the audit as evidence of the human verification.
