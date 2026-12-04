# Phase O · Multi-object tracking refinement

| Gate | State | Evidence |
| --- | --- | --- |
| A · Baseline and controls | PASS | Verified the archived 148-frame KITTI result. Froze checkpoint, line, visibility, timestamp and annotation identities. Separated detector misses from assignment gaps and verified label projection into the video grid. |
| B · Controlled tracking | PASS | Replayed eight single-factor arms and a separate detector-source swap over real CUDA predictions. MOT17-05 supplied a distinct annotated mobile development source. No tracking arm improved directional MAE on the stationary development clip. |
| C · Scientific evaluation | PASS | Scored five human-derived development passages, three reserved passages, and two reserved KITTI mobile windows. Evaluated switches, fragmentation and common-frame identity. The larger confirmation campaign remains blocked by the three-camera and 50-event support limits. No configuration was promoted. |
| D · Integrated native validation | PASS | Ran real CUDA instance perception and native ByteTrack. Exported trajectories, four directional crossings, two entries and three exits, verified scene fusion with the preferred optional detector, analytics JSON and CSV, Risk and geography. Restored and reopened the verification project in a fresh process. |
| E · Engineering and documentation | PASS | 104 Python, eight frontend and two Rust automated tests, static checks, native build and strict MkDocs. Published the bounded experiment, cycle summary and final human validation plan and retained checksum-indexed evidence. |

The native Tauri/WebView2 instance-tracking run used the existing CUDA YOLO11n-seg checkpoint and exercised the historical demonstration line and region. The saved scene used the optional preferred YOLO11n detector and historical SegFormer. A genuine older version 3 scene retained its prior SHA-256 after loading. The fixed comparison on public Shibuya media exercised scene and assessment evidence with fixed weights. The tracking outputs and SRRI differences are descriptive.

The independent MOT17-04 and KITTI sources are reused reserved evidence. The newly acquired, rights-reviewed moving MOT17-05 sequence is development-only. Stationary counting has no annotated vehicle confirmation or general reliability estimate. No new neural training ran. The GPU inference, package versions, frozen configuration, candidate decision and provenance are recorded under `artifacts/refinement/v0.10.4/` and `artifacts/registry/`.

See the [tracking experiment](../experiments/bytetrack-v0104-refinement.md) and the [refinement cycle and final validation plan](../experiments/refinement-cycle.md).
