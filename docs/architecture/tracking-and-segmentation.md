# Tracking, counting and segmentation

Analysis Studio sends the requested task with the model ID and checksum-verified analysis options. The authenticated local queue keeps one worker and shares the GPU lease with training. Detector and instance adapter produce the same canonical box objects. The instance adapter also returns mask contours and can feed those boxes to ByteTrack in the same pass. SegFormer produces a semantic class grid in its own canonical taxonomy.

## Session tracking and counting

Each video creates a new Ultralytics ByteTrack session. The tracker associates detections by class, initializes anonymous IDs local to the result, and records creation, loss, recovery and termination. Below the high threshold, eligible detections can maintain existing tracks. Confidence is the observed detection confidence. Persisted paths use normalized box bottom centers and break after missed observations. A track duration is elapsed time from the first to last observation. A fragmented physical object can produce multiple tracks.

Phase O keeps the existing runtime configuration and result schemas. The scientific replay freezes media timestamps, candidate boxes, trajectory settings and counting geometry. Its 5 Hz control and separate 10 Hz experiment include same-frame identity diagnostics. Scientific results and candidate configurations have an independent history alongside the operational settings. [Controlled tracking replay](../experiments/bytetrack-v0104-refinement.md)

Fit counting geometry to a fixed camera. Line crossings require a transition between stable sides and intersection with the finite drawn segment. The boundary margin and cooldown suppress small oscillations and fast repeated transitions. Entry and exit use polygon containment with a boundary margin. Dwell sums observed intervals with continuous inside endpoints. Missing observations reset counting continuity and do not establish a physical exit. Unknown and mobile modes expose image-space tracking and withhold flow and dwell. Speed and physical distance require external calibration and are outside this contract.

## Result schema version 2

Detection-only results keep schema version 1. New analysis tasks emit version 2 and share the same media identity, model, configuration, output dimensions, timestamps and warnings.

| Field | Representation |
| --- | --- |
| `configuration.task`, `configuration.camera_mode` | Requested task and fixed, mobile or unknown camera mode |
| `configuration.tracking` | Normalized line and polygon coordinates and effective ByteTrack thresholds, time buffer and counting hysteresis |
| `frames[].detections[].track_id` | Optional anonymous video-session identity |
| `frames[].detections[].mask` | List of external polygon rings in original displayed pixels. Holes and subpixel structure are approximated. |
| `frames[].detections[].mask_raster` | Optional original-oriented instance projection. `row-rle-v1` alternates background and foreground run lengths across a row-major unpadded prediction grid. An initial zero denotes foreground at the first pixel. |
| `frames[].semantic` | Indexed PNG encoded as Base64 at the model grid size, with listed observed canonical IDs |
| `semantic_taxonomy` | Canonical IDs, dense output IDs, unsupported classes, ignore index and model checkpoint |
| `tracking.tracks` | Timestamped trajectories, confidence, lifecycle, elapsed track time and observed dwell by region |
| `tracking.events`, `tracking.passage_counts` | Directional crossing and region entry/exit events, and passage counts by line, direction and class |
| `tracking.unique_tracks` | Unique exported track IDs by canonical class |

For rendered output, the instance mask and box coordinate frame follows the oriented original media. The semantic palette indices are dense model IDs. Index 255 marks transparent unknown or filtered cells. Upscale the semantic class grid with nearest-neighbor rendering. Observed indicates predicted coverage. A supported class with zero predicted coverage is not detected. Unsupported categories, excluded or unobservable pixels, and ambiguous observations remain distinct in interpretation. No absence claim follows from non-detection.

Studio fills raster cells in the source frame, with a contour fallback for historical analyses. The raster keeps predicted disconnected components and holes inside the same object and preserves overlaps between separate objects. ByteTrack uses boxes and scene ground contact uses the existing contour proxy. The raster is optional in version 2 instance exports and version 3 scene exports.
