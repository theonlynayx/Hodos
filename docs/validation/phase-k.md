# Phase K · Scientific refinement foundation

| Gate | Result | Evidence |
| --- | --- | --- |
| A · Baseline audit | PASS | Verified seven registered datasets, 13 model identities, 19 registry experiments and all 24 distinct checkpoint files. Catalogued 25 experiment directories and historic auxiliary panels. Comparable protocols, missing metrics and independent scope recorded. |
| B · Error analysis | PASS | Recovered development box misses, false detections and class swaps; compared mask metrics; quantified directional sidewalk confusion; separated moving-camera identity and fixed-camera counts. Reserved historic independent panels. |
| C · Dataset and taxonomy | PASS | Reviewed authoritative catalogs, terms and class encodings. Verified a 15.3 MB official MOT17 clip and matching publisher annotations. Documented gated sources and withheld package-specific mappings pending rights and access. |
| D · Experiment methodology | PASS | Set versioned mappings, locked evaluation rules, selection criteria and resource limits. Established MOT17-09 as an initial independent-camera development source and retained MOT17-04 as confirmation evidence. Further panel expansion is a promotion prerequisite. |
| E · Engineering and documentation | PASS | 91 Python, eight frontend and two Rust tests, static checks, Windows build and strict MkDocs. Native Windows WebView2 completed CPU image/video and project regression, then reopened the restored project in a fresh process. |

## Reproduction and artifacts

The accepted audit is `artifacts/refinement/v0.10/baseline-verified.json`. Generate another snapshot with `engine/.venv/Scripts/python.exe -m hodos.refinement_audit --output refinement/v0.10/baseline-recheck.json`. Existing snapshots remain intact. The first audit recorded a label checksum discrepancy because it compared the ZIP's documented hash with a member hash. The corrected audit verifies the ZIP and records the human label entry's digest separately. No source artifacts were changed.

The reproducible preparation command is `engine/.venv/Scripts/python.exe tests/analytics-mot17.py --prepare-development`. It reuses the verified publisher label ZIP, gets the single official MOT17-09 video, compares three archival frame samples, and screens 18 video samples against 5,857 COCO development images and the reserved MOT17-04 camera. The minimum dHash separation was eight and 24 bits, respectively, against a four-bit triage threshold. The sampled facade and roof positions were stable. The 525-frame clip provides 3,029 eligible annotated boxes from 25 identities and five trajectory-derived passages using the fixed central line. This is a development feasibility panel with limited event and camera coverage. Its provenance, alignment and overlap results remain under `artifacts/refinement/v0.10/mot17-09/`. [MOT17 archive and CC BY-NC-SA terms](https://motchallenge.net/data/MOT17/)

BDD100K remains inaccessible as a verified matching local pair. The tested ETH endpoint failed name resolution and the Berkeley portal failed certificate validation. Cityscapes, Vistas, Korean candidate packages and AI City material remain conditional on the relevant authorized access and edition-specific rights. Broad held-out mask, infrastructure, mixed-street tracking and pedestrian-to-surface panels remain unmeasured. This milestone did not change operational checkpoints, SRRI or DQI. [Source review](../datasets/refinement-sources.md) · [Baselines](../experiments/refinement-baseline.md) · [Plan](../experiments/refinement-plan.md)

The native summaries, captures, engineering check and evidence checksums are retained under `artifacts/refinement/v0.10/`.

The current Windows session reported no available CUDA GPU in PyTorch 2.8.0+cu128. A direct CUDA tensor probe failed and NVIDIA SMI reported insufficient permissions. This host check does not invalidate the preserved historical GPU measurements. A fresh successful CUDA probe is required before the next training run.
