# Phase C acceptance

**PASS** on December 2, 2026 Korea time. The [dataset card](../datasets/coco2017-road.md), [experiment record](../experiments/yolo11n-pilot.md) and [model card](../artificial-intelligence/yolo11n-pilot.md) retain the summarized evidence. Local JSON records and metric files remain in protected project directories.

| # | Criterion | Status | Evidence |
| ---: | --- | --- | --- |
| 1 | Usable real dataset acquisition | PASS | COCO 2017 publisher annotation archive and 5,857 verified JPEGs. BDD100K source blockers are recorded. |
| 2 | Real annotation inspection | PASS | Verified COCO source task, eight category IDs and names, image licenses, and split metadata. |
| 3 | YOLO conversion | PASS | Generated valid normalized labels. Ultralytics reported zero corrupt pilot images and validation checked label digests and boundaries. |
| 4 | Deterministic selection | PASS | Two independent dry runs with seed 42 produced the same membership SHA-256 `e68bfe71fcbbe6590051db2092ccfd512aa39e6f458d2ecae765a162301bec3e`. |
| 5 | Split isolation | PASS | Validated 256/128 pilot and 5,000/857 main image counts, preserving provider splits with unique IDs and image hashes. |
| 6 | YOLO11n initialization | PASS | Official v8.3.0 checkpoint verified and model constructed. The training log recorded 448/499 tensors transferred. |
| 7 | CUDA pilot | PASS | Two real epochs at 640 pixels on the RTX 5070 Laptop GPU using CUDA 12.8. |
| 8 | Optimizer updates | PASS | 31 AdamW steps and 432 changed weights in the inspected convolution tensor. |
| 9 | Checkpoints | PASS | Best and last checkpoints produced, with distinct SHA-256s. |
| 10 | Checkpoint reload | PASS | Best checkpoint reloaded and matched the eight-class dataset taxonomy. |
| 11 | Post-training inference | PASS | Reloaded checkpoint executed CUDA inference on one validation image and produced three boxes. |
| 12 | Training metrics | PASS | Ultralytics CSV plus local per-class evaluation, confusion matrices and native Model Lab metrics. |
| 13 | Hardware consumption | PASS | Recorded epoch durations, CUDA allocator peaks, sampled GPU utilization and VRAM, RSS, and free-space observations. |
| 14 | Main training command | PASS | Checked-in 30-epoch config, verified main split and initialization, and explicit training and resume commands. |
| 15 | Documentation | PASS | Dataset card, model card, experiment record, workflow and traceability updates. |
| 16 | Regression checks | PASS | 46 Python tests, 5 frontend tests and 2 Rust tests, with zero failures or skips. Ruff, Pyright, Prettier, ESLint, TypeScript, production builds, Rustfmt, Clippy and strict MkDocs passed. All 46 engine tests also passed in a CPU-only environment. |
| 17 | Staged-file privacy | PASS | Staged paths, sizes and credential markers reviewed. Dataset media, archives, labels, logs and weights are excluded. |
| 18 | Storage guardrails | PASS | 40 GiB free-space floor and 15 GiB dataset budget are enforced and tested. Dataset occupied about 1.61 GiB of deduplicated logical content with 115.7 GiB free at final data validation. |

The Windows WebView2 smoke test loaded seven catalog entries with the real pilot metrics, received HTTP 200 from all four authenticated endpoints, rejected an unauthenticated request with HTTP 401, and observed both Python processes exit when the window closed. The Python test harness emitted one existing Starlette/AnyIO deprecation warning.

The longer main run, live resume after a forced interruption, and real BDD100K import await their respective run or source. Linux graphical runtime remains unverified. No checkpoint is production approved.
