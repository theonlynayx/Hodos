# Phase G verification

| Gate | Status | Evidence |
| --- | --- | --- |
| A · Observation coverage | PASS | Actual timestamps, gap, duplicate-time and stage eligibility checks passed. |
| B · Analytics engine | PASS | Deterministic fixtures and recalculation of saved fixed, mobile and still scenes verified counts, covariates, surface estimates, evidence and exports. |
| C · Scientific validation | PASS | A reserved stationary public clip was scored against MOTChallenge human trajectory annotations. A corresponding sidewalk relationship panel was unavailable. |
| D · Desktop analytics | PASS | Native Tauri/WebView2 rendered timeline and heatmap, inspected a directional indicator and downloaded JSON and CSV. |
| E · Engineering and documentation | PASS | 74 Python, five frontend and two Rust tests, static checks, builds and strict MkDocs. Raw evidence stays in protected local storage. |

## Independent pedestrian counting

MOT17-04-DPM is a 35-second elevated night recording. The publisher distributes the clip and human annotations under CC BY-NC-SA 3.0, with attribution to MOTChallenge and the Technical University of Munich. The acquired 960 × 540 MP4 has 1,050 frames at 30 Hz. Three frame comparisons with range-fetched 1920 × 1080 original JPEGs gave perceptual distances of 2, 0 and 1. Screening 35 clip frames against the 5,857 Hodos COCO development fingerprints gave a minimum Hamming distance of 14 with an exclusion threshold of four. This screen leaves unsampled frames, transformed matches and upstream pretraining exposure unresolved. [Benchmark and license](https://motchallenge.net/data/MOT17/)

Derive crossings from the publisher's eligible pedestrian box bottom-centres. Require a valid pedestrian label and at least 0.5 published visibility. Use the oriented normalized line (0.50, 0.40) to (0.50, 0.99), with a dead band of 0.015, one-second per-track cooldown and reset on annotation gaps. The annotation subset includes 27,291 boxes across 64 IDs. Run the locally trained instance model and SegFormer on CUDA at 5 Hz, with an object filter for person and the default tracking thresholds. Freeze the clip, geometry and one-second matching tolerance before scoring. No detector or tracker tuning used this clip.

| Direction | Human-derived counts | Observed passages | Matched | Absolute / relative count error |
| --- | ---: | ---: | ---: | --- |
| Negative to positive | 1 | 1 | 1 | 0 / 0% |
| Positive to negative | 2 | 2 | 2 | 0 / 0% |

Coverage was 34.8 of 35.0 seconds (99.43%). No missed, unmatched or duplicate passages were observed in this three-event comparison. Hodos reported 100 session tracks, 113 lost transitions and 32 recoveries. These indicate tracking interruptions during the clip. The three-event agreement cannot establish general counting accuracy. Published trajectories have their own occlusion and box-anchor limitations. Suitable human sidewalk relationship labels were unavailable. Prior pixel-segmentation IoU is scoped to its own benchmark.

Run `engine/.venv/Scripts/python.exe tests/analytics-mot17.py --verify-alignment` and then omit the option to reproduce the evaluation with a fresh evidence directory. The protected `artifacts/analysis/verification/v06-mot17-04/` directory retains source and annotation digests, acquisition provenance, alignment and overlap audits, original and derived counts and preserved scene evidence.

## Functional observations

The saved Shibuya scene provided 13.8138 eligible object seconds from 70 samples, 14 fresh masks and 56 aged masks. Visible mean occupancy was 20.62 road-user objects. Road and sidewalk occupied 20.57% and 1.76% of valid mask cells on average. The saved moving clip retained 13.8 seconds of object exposure, 14 usable semantic snapshots and zero eligible paired semantic time. Its fixed-camera flow is unavailable. The Paris still produced semantic snapshot proportions without temporal exposure. These clips have qualitative scope.

Run `node scripts/hodos.mjs check` and `node tests/desktop-runtime.mjs` to repeat engineering and Windows acceptance. The native screenshot, result exports and summary are under `artifacts/analysis/verification/v06-native/`.

## Frozen human evaluation protocol

Freeze a licensed stationary clip and recording group outside fitting and tuning, its source fingerprint, timestamp clock, duration and normalized oriented line geometry. Give reviewers the footage, line overlay, class codebook and inclusion rules. Have a human record the event timestamp, class and direction at each observable anchor crossing. Use a second human reviewer to resolve disagreement, label ambiguous observations separately and record the review date. Preserve the original annotation source, license, checksum and review record locally. Do not show model output during independent annotation.

Export the matching analytics JSON and run the following command with an unused output path.

```powershell
engine/.venv/Scripts/python.exe -m hodos.analytics_eval analytics.json reviewed-annotations.json evaluation.json --tolerance 1
```

The scorer matches events one-to-one within class, geometry, direction and a declared timestamp tolerance. It preserves counts, absolute and relative error, missed passages, unmatched and possible duplicate predictions, and eligible coverage including human events outside support. Inspect unmatched and duplicate cases for fragmentation and identity switches. Compare outputs against complete observations over the labelled interval and report inadequate coverage. For sidewalk observations, freeze timestamped independent human labels for road, sidewalk, other, or ambiguous per visible pedestrian anchor. Compare matched objects and track missed and false spatial observations separately. No human relationship panel is currently available.
