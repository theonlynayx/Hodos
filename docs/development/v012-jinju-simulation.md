# Jinju School Safety Simulation

This university demonstration combines a genuine Jinju Middle School location, a 500 m study area and 370 OpenStreetMap road segments with 106 permitted benchmark assets and their existing CUDA scene analyses. The benchmark footage retains its individual source location where recorded. The simulated locations exist only as explicit project associations and do not change embedded GPS or original media provenance. The archive inherits the source media terms, including noncommercial share-alike terms on some clips. The [Urban Road Safety Demonstration](v012-urban-demonstration.md) documents the source inventory and camera classification.

## Local deliverables

Paths are relative to `artifacts/v012-redesign/jinju-simulation/`.

| Deliverable | Path |
| --- | --- |
| Open the demonstration in Hodos | `Jinju-School-Safety-Simulation/project.hodos` |
| Import the portable archive from Project | `Jinju-School-Safety-Simulation/exports/portable-62d6657c3eac46a78fb828b90b2471a8.hodos.zip` |
| Open the separately restored project | `offline-restore/e49235f715dd472dbb672c6f88f3c57e/project.hodos` |
| Inspect placement and source provenance | `placements.json` |
| Inspect the full territorial output | `site-assessment.json` |
| Inspect project reports and checksums | `research-summary.json`, `research-summary.csv`, `research-summary.md` and `verification.json` |

The archive SHA-256 is `2a30ced32577b4958bca8a3799ec6fd23ef41946da5cf6c928d25d4c1fe84dc7`. The builder is `scripts/build_jinju_simulation.py`. It ranks suitable scenes against existing road classes and crossings, and associates one existing analyzed scene and real evidence hash with each placement. It creates a second association on selected segments for inspection. A mobile clip receives an illustrative point and segment without a trajectory.

## Geographic results

| Measure | Recorded result |
| --- | ---: |
| Completed source analyses | 106 |
| Simulated placements | 64 |
| Road segments with partial simulation-derived assessments | 48 of 370 (13.0%) |
| Road segments with unavailable assessments | 322 of 370 |
| Fully assessed or verified field segments | 0 |
| Site-wide recommendation records | 377 |
| Further study / inspection / candidate intervention | 372 / 5 / 0 |

Per-scene traffic analytics, image-plane occupation, eligible directional passages, SRRI scenarios and independent DQI use the existing engine. Each territorial segment keeps the bounds of applicable source scenes and preserves unavailable indicators. Pooling and site-to-site inference are unavailable for simulated placements. The five inspection records describe uncertain screening results. The project supports software demonstration and provides no measured road-safety conditions in Jinju.

## Separation and visual review

The project mode is carried in the manifest, database, archive and project export. Geographic exports also identify simulated assessments and retain empty scores and bounds for unobserved roads. The project validates observation and recommendation provenance on opening and restoration. The regression suite exercises those boundaries, including attempts to write simulated observations to a research project or confirm them as field observations.

The [visual traceability register](v012-visual-traceability.md) records the native evidence and open reference differences. Owner visual acceptance remains open.

The Windows application reopened the restored archive with the external geocoder disabled. Native verification selected three of the 106 media items, restored a saved CUDA scene and sought to a filmstrip frame, switched the map layer, clicked a simulated marker, decoded its original evidence thumbnail, evaluated the full site, and inspected a generated road recommendation. It downloaded three project reports, five geographic exports, and two site-recommendation exports. All retained the simulation disclosure and the GeoJSON preserved unavailable segments. The run is in `native-acceptance.log`. `native-wide.log` also records still-image Analytics and the populated map at 1920 × 1080. A fresh RTX 5070 CUDA tensor check confirmed device access. The verification reused the original inference results.

`integrity-final.log` records matching SHA-256 values for all 106 media files and 106 selected result files across the original benchmark archive, the simulation, and the restored project. The original Jinju and urban archives and the three operational checkpoints also matched their recorded hashes.

The regression logs record 117 engine, 18 desktop and two Rust tests. Static checks, the embedded Windows build and strict MkDocs passed. The final photo check uses the verified original image and saved detections, localizes surface names, and keeps temporal measurements out of the photo view. Its evidence is in `native-final-photo.log`.
