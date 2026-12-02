# Phase D verification

Requirements covered include AI-01, AI-02, DATA-02, SCI-01, MED-01, JOB-01 and SEC-01. The [main experiment](../experiments/yolo11n-main.md), [model card](../artificial-intelligence/yolo11n-main.md) and [public data protocol](../datasets/public-road-scenes.md) record the evidence and scope.

| Gate | Status | Evidence |
| --- | --- | --- |
| A · Diagnosis and optimization | PASS | Classifier score equivalence, pilot diagnosis, CUDA short runs and selected FP32 configuration. |
| B · Main training | PASS | 30 real CUDA epochs, 2,421 optimizer updates, both checkpoint hashes verified, best checkpoint reloaded, standalone same-split comparison completed, and controlled checkpoint resume passed on a separate probe. |
| C · Detection engine | PASS | Actual licensed image and video inference, pixel transforms, structured results, offline execution, invalid media handling, persistent progress and cancellation. |
| D · Desktop integration | PASS | Embedded Tauri and WebView2 launched on Windows. The Hodos engineering probe produced ten boxes on the Paris image and analyzed fourteen frames of the moving-camera MP4 using the explicit CPU option. Verified overlays, original-file checksum relinking, JSON export, real video cancellation, loopback authentication and supervised cleanup. |
| E · Scientific readiness | PASS | Fixed public KITTI test with published annotations, overlap audit, actual independent baseline and main evaluation, per-class evidence, separate licensed demos and documented human review process for future test sets. |

## Detection and quality evidence

The evaluated main checkpoint produced eight boxes on the Paris image and 212 frame-local detections on the stationary Shibuya clip at confidence 0.25. CUDA decoded 420 Shibuya video frames and analyzed 14 at 1 Hz. The moving-camera clip decoded 420 frames and analyzed 14, with zero detections at confidence 0.25 and one at 0.10. These are qualitative checks. Results and media fingerprints are preserved under `artifacts/analysis/verification/`. Video detection totals are frame-local.

The quality suite passed 57 Python, five frontend, and two Rust tests. Ruff, Pyright, Prettier, ESLint, TypeScript, Clippy, the frontend and embedded Rust builds, and strict MkDocs passed. The separate Windows graphical check used a local WebView2 profile and permitted assets. The Python test run emitted one Starlette/AnyIO deprecation warning.

The independent panel measures Car and Truck. Current public validation and functional media support this generic milestone. A future academic case study requires local evidence for claims about Jinju.
