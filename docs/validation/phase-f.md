# Phase F verification

| Gate | Status | Evidence |
| --- | --- | --- |
| A · Synchronization and fusion | PASS | Verified source identity, geometry, deterministic matches, conflict evidence, stale-mask boundaries, and partial failure handling. |
| B · Scene understanding | PASS | Actual road and sidewalk observations, shared regions and temporal spans, explicit uncertainty, fixed/mobile constraints, and version 3 round-trips. |
| C · Detector experiment | PASS | 30 CUDA epochs on the 5,000/857 split, comparable standalone metrics, verified best and last checkpoints, and an experimental preference grounded in class-level results. |
| D · Native desktop | PASS | Windows Tauri/WebView2 displayed the actual three-model analysis, selected a scene observation, withheld layers between sampled frames, checked mask alignment, inspected persistence, exported version 3 and cancelled a scene job. |
| E · Quality and evidence | PASS | 70 Python, five frontend and two Rust tests, static checks, build and strict MkDocs. Scientific evidence stayed in local storage. |

## Permitted public media

`tests/scene-real.py --device cpu` verified actual media fingerprints. Paris yielded five instance masks with a single object pass. Its additional detection pass retained three matched, one ambiguous and one conflicting instance association, plus three standalone boxes. No accuracy comparison is inferred from the unlabelled image.

The fixed Shibuya clip decoded 420 frames and sampled 70 at 5 Hz. The instance and optional detector ran on all 70 sampled frames. SegFormer emitted 14 current masks and 56 explicitly aged masks. The moving clip sampled 70 frames, used 14 current masks, and withheld masks for the other 56. It produced no stationary or fixed-camera flow interpretation. Scene outputs are under `artifacts/analysis/verification/`.

The final RTX 5070 check used the newly trained detector as the optional third model. It retained the five Paris instance masks and recorded four matches, one cross-class conflict and seven standalone detections. It repeated the same mask schedule on the two clips. The fixed clip yielded 39 session track IDs and two uncertain vehicle-on-road event spans of 1.40 and 1.00 s, both closed by evidence gaps. These are functional observations from unannotated scenes. The final summaries and frame evidence are in `artifacts/analysis/verification/v05-scene-cuda-*.json`.

## Windows runtime and quality checks

Run `node scripts/hodos.mjs check` for the format, lint, type, test, build and strict documentation checks. Run `node tests/desktop-runtime.mjs` from an interactive Windows session to test the actual Tauri executable and its WebView2. The native check uses the earlier detector for reproducible association checks. Scene inspection verified model provenance, a fixed-camera event, semantic pixel alignment against the video element, exact-time overlay visibility, unauthorized request rejection and supervised shutdown. The local `artifacts/analysis/verification/` directory retains `v05-native-runtime-summary.json`, `v05-native-scene-export.json` and `v05-native-scene-overlay.png`.

[Scene contract](../architecture/scene-fusion.md) · [Detector experiment](../experiments/yolo11n-v05-rate-control.md)
