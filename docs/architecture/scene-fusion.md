# Scene fusion and result schema

The existing authenticated Upload and Jobs API accepts `task: "scene"`. Select a trained YOLO11n-seg checkpoint in `model_id`, a trained SegFormer in `scene.semantic_model_id`, and optionally a trained YOLO11 detector in `scene.detector_model_id`. Model provenance is verified at job creation and checked again at execution. Image and video inputs share the same original display-coordinate contract. Adapters run sequentially in the existing worker. A job may return partial results and exposes stage failures and cancellation boundaries.

## Synchronization and association

One decoder supplies all model inputs for a sampled frame. The canonical identity includes media SHA-256, decoded frame index, presentation timestamp and its source, width and height. An oriented still has null time and clock. Instance polygons and boxes are restored from model input and letterbox coordinates to the displayed source. SegFormer grids cover the same source extent. Reject object outputs whose source, dimensions, index or timestamp disagree.

YOLO11n-seg supplies object boxes and instance polygons in one model pass. With the optional detector, compare same-class box IoU using 0.45 by default. Sort proposals by descending overlap with input order as tie-breaker. Keep one instance object and log detector candidate indices, classes, confidence and overlap. Mark competitors within 0.08 overlap and repeated matches as ambiguous. An incompatible candidate overlapping an instance at 0.75 IoU or higher becomes conflicting evidence. Unmatched detector candidates remain separate. ByteTrack runs on the fused boxes once.

Masks are sampled by time. Fixed-camera reuse is limited to the same source and dimensions and an explicit age, one second by default. A scheduled semantic failure clears the cache. On mobile and unknown views the interval creates unavailable masks between fresh samples. In native playback, scene overlays are shown only within half a source frame plus a small clock allowance of the sampled timestamp. Seeking from the observation view uses the recorded timestamp.

## Spatial and temporal interpretation

Estimate ground contact using the lower contour band or the box base when a contour is missing. Project an original-coordinate patch around the anchor onto the semantic grid. A dominant label needs at least 60% of valid cells, a margin of 18 percentage points over the next class and at least half the patch with valid labels. Aged masks, clipped contact, possible occlusion, low-confidence tracking candidates and disputed associations reduce certainty. Vehicle overlap with a predicted sidewalk can generate a potential pathway obstruction. The observation retains the patch and models and carries no finding about path continuity or legality.

Fixed-camera region geometry supplies shared occupancy, entries and exits. Stationarity requires a continuous session track staying within 0.015 normalized-frame displacement over at least two seconds. Possible stationarity is an image-space observation. A persistent event requires a session track ID for every participating object. The engine closes events when support changes or when a gap exceeds 1.6 sample periods. It groups by kind, track IDs and region and retains the first and last observed timestamps. It never joins distinct track IDs or fills absent frames. Mobile footage withholds stationarity and fixed-camera flow interpretation. Physical speed and distance require later calibration.

## Version 3

| Field | Meaning |
| --- | --- |
| `source`, `configuration`, `runtime` | Media identity, selection, sampling and executable context |
| `frames[].scene.identity` | Canonical source frame and timestamp |
| `frames[].scene.stages` | Adapter status and failure code |
| `frames[].scene.semantic` | Current, aged or unavailable mask with origin and age |
| `frames[].scene.objects` | Associations aligned by index with the displayed detection array |
| `frames[].scene.observations` | Stable frame-local IDs, object and track links, model roles, geometric samples, completeness and uncertainty |
| `scene.events` | Persistent event spans, observed times and contributing observation IDs |
| `scene.models`, `scene.tracking_reliability` | Model versions, checkpoint hashes and metrics on their stated dataset scopes |
| `scene.capabilities`, `scene.limits` | Unsupported classes, camera or calibration limits and identity-gap warnings |

States are observed, uncertain, not detected, unknown, unsupported and not applicable. An observed relationship is supported by the available geometric evidence. Raw model confidence and annotated benchmark reliability remain separate. Not detected records a completed check with insufficient positive evidence and leaves the object's real-world presence unresolved.
