# Detection and result contract

Analysis Studio stages selected media through an authenticated loopback POST. The engine validates request size and options before staging an upload. One worker leases a SQLite queue. On restart, an active job transitions to interrupted and pending jobs can continue. The worker cleans up managed inputs after terminal processing. A cooperative cancellation check runs around frame inference. A CUDA job waits for the shared device lease and CPU inference requires an explicit selection.

Eligible models come from the local registry. The engine verifies the checkpoint SHA-256, declared class names and canonical mapping. Training-derived checkpoints need a completed experiment with matching checkpoint provenance. A research model requires explicit acknowledgment. Rejected models and invalid checkpoints are unavailable.

| Endpoint | Purpose |
| --- | --- |
| `GET /v1/detection-models` | Eligible model IDs, supported classes and lifecycle |
| `POST /v1/analysis` | Local raw bytes with the `X-Hodos-Analysis` JSON configuration header |
| `GET /v1/analysis` and `GET /v1/analysis/{id}` | Recent jobs and selected job status |
| `GET /v1/analysis/{id}/events?after={sequence}` | Persisted recent progress snapshots |
| `POST /v1/analysis/{id}/cancel` | Request cancellation |
| `GET /v1/analysis/{id}/result?download=true` | Read a completed or partial JSON result when available |

## Result schema version 1

| Field | Contents |
| --- | --- |
| `id`, `schema_version`, `status` | Job identifier, format version and terminal result state |
| `source` | Media SHA-256, size, decoded dimensions, orientation and available video metadata |
| `model` | Model ID, version, architecture, lifecycle and checkpoint SHA-256 |
| `configuration`, `runtime` | Effective thresholds, classes, device, image size, sampling and software versions |
| `started_at`, `completed_at`, `decoded_frames` | UTC execution timestamps and number of input frames decoded |
| `frames[]` | Zero-based frame index, displayed dimensions, optional timestamp and clock source, and detections |
| `frames[].detections[]` | Canonical class ID, model class ID, label, confidence and original display `x1,y1,x2,y2` pixel box |
| `warnings`, `errors` | Machine-readable diagnostics |

Images apply EXIF orientation before inference. The decoder uses video timestamps when monotonic and falls back to nominal FPS with a recorded warning. An analyzed frame can have an empty detection array. Frame indices and timestamps support later tracking and segmentation integration. The schema records frame-local detections and does not establish unique counts, trajectories, distances or speed.
