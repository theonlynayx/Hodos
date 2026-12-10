# Status

## Current release candidate

Updated December 10, 2026.

| Area | Status |
| --- | --- |
| Core application | Implemented |
| Product redesign | Completed with documented reservations |
| RC1 technical stabilization | Accepted locally |
| RC2 Windows installation | Verified on development machine |
| Automated regression | 167 tests passed |
| CUDA image and video inference | Verified |
| Portable project restoration | Verified |
| Clean-machine installation | Not tested |
| Installer signing | Unsigned |
| Independent field validation | Outstanding |
| Public distribution | Pending final publication checks |

RC1 checkpoint: 2b51576.

RC2 checkpoint: 0798c42.

The application remains experimental research software.

Technical acceptance does not establish scientific validity or road safety effectiveness.

See the [release-candidate validation](docs/validation/release-candidates.md) and [Windows installation guide](docs/user-guide/windows-installation.md).

## Historical development record

Phase A project definition passed the [acceptance checks](docs/validation/phase-a.md).

Phase B Windows foundation passed the [acceptance checks](docs/validation/phase-b.md). The multilingual Tauri shell starts and stops its authenticated FastAPI engine. A synchronized tensor operation verified CUDA execution on the RTX 5070 Laptop GPU. The local checks and package builds passed. Hosted CI and Linux graphical execution remain to be verified.

Phase C passed after acquiring and converting COCO 2017 data as the fallback for BDD100K. A genuine YOLO11n CUDA pilot completed, with measured parameter changes, registered checkpoints, and a successful reload and inference. Model Lab shows live local research records. The 5,000-image training split and 857-image validation split are verified for the main run. See the [acceptance evidence](docs/validation/phase-c.md).

Phase D passed the [acceptance checks](docs/validation/phase-d.md). The RTX 5070 completed 30 main YOLO11n epochs and the native Windows Analysis Studio analyzed licensed images and video. The fine-tuned model remains experimental after scoring below the reference on both the COCO validation set and independent KITTI panel. The separate demonstration collection contains licensed stills and clips. See the [experiment record](docs/experiments/yolo11n-main.md) for metrics by class and checkpoint hashes.

Phase E passed the [acceptance checks](docs/validation/phase-e.md). It adds anonymous ByteTrack sessions, fixed-camera counting, trained YOLO11n instance masks and trained SegFormer B0 semantic masks. Both main runs completed. Their measured accuracy and the public tracking panel's ID errors limit the models to experimental use. See the [experiment evidence](docs/experiments/tracking-and-segmentation.md).

Phase F passed the [acceptance checks](docs/validation/phase-f.md). The synchronized scene job records spatial and temporal evidence with explicit uncertainty in native Windows and version 3 exports. The full reduced-rate YOLO11n experiment improved aggregate COCO development AP and produced the preferred experimental detector. The [controlled comparison](docs/experiments/yolo11n-v05-rate-control.md) preserves the original detector evidence and documents class-level recall tradeoffs.

Phase G passed the [acceptance checks](docs/validation/phase-g.md). Analytics recalculates from saved scene results and exposes its observation denominator. One reserved MOT17 clip supplied a narrow human-annotated pedestrian passage check. The test leaves broader counting accuracy and sidewalk relationship accuracy open.

Phase H passed the [acceptance checks](docs/validation/phase-h.md). Risk recalculates experimental SRRI and independent DQI with explicit evidence coverage, scenario bounds, and sensitivity. The method is documented and provisional. Field calibration, wider human-reviewed evidence and geographic comparability remain open.

Phase I passed the [acceptance checks](docs/validation/phase-i.md). Hodos can confirm a geographic study, build a metric buffer, cache and draw OSM road snapshots, and inspect geographically associated evidence. The Jinju demonstration verifies geography. A local road-safety field study remains open.

Phase J passed the [acceptance checks](docs/validation/phase-j.md). Projects retain saved scenes, analytics, assessment evidence, geographic snapshots and rules-based recommendations. Windows WebView2 verified relocation, relinking, portable import, backup restoration and reopening after a fresh launch. Local geographic applicability and the recommendation thresholds require independent evidence. Repository licensing and a matching BDD100K detection label archive remain unresolved.

Phase K passed the [acceptance checks](docs/validation/phase-k.md). The verified scientific baseline, controlled refinement plan and versioned infrastructure mapping are recorded. MOT17-09 is prepared for development, with MOT17-04 held apart. Broader independent mask, sidewalk relationship and mixed-road counting evidence remains pending. During Phase K the CUDA probe failed in the previous power mode.

Phase L passed the [acceptance checks](docs/validation/phase-l.md). CUDA returned after the laptop power-mode change. The fixed-size YOLO11n composition experiment completed on the RTX 5070. Its aggregate development AP increased and its fixed-threshold recall and precision did not meet the selection criteria. The incumbent remains preferred. The candidate is registered as an evaluated experimental alternative and was verified in native Windows with CUDA.

Phase M passed the [acceptance checks](docs/validation/phase-m.md). The 640-pixel YOLO11n-seg training run increased prepared-label mask AP50–95 from 0.2539 to 0.2562 on the common evaluation. The 512-trained checkpoint remains preferred after recall guardrail failures and independent KITTI confirmation. The engine now exports the predicted instance raster and the native Studio renders its holes, overlaps and disconnected regions. Earlier saved scenes continue to load.

Phase N passed the [acceptance checks](docs/validation/phase-n.md). The weighted SegFormer B0 transfer candidate improved reserved KITTI sidewalk IoU from 0.2675 to 0.4896 and road IoU from 0.7607 to 0.8923. The reserved sidewalk-to-road error increased from 18.31% to 31.24%. The incumbent remains preferred at runtime and the validated candidate is available for explicit research use. Native CUDA, scene compatibility and project reopening passed. No new infrastructure class was activated.

Phase O passed the [acceptance checks](docs/validation/phase-o.md). Eight controlled tracking arms and a separate detector swap were evaluated on frozen predictions. At 10 Hz, MOT17-09 passage F1 improved from 0.250 to 0.833 with unchanged directional MAE. No tracker configuration was promoted. Both arms matched all three reserved MOT17-04 events, and broader independent camera and event support remains open. See the [refinement cycle and final validation plan](docs/experiments/refinement-cycle.md).

Phase P passed the [acceptance checks](docs/validation/phase-p.md). Nine pilot, development and confirmation panels are available and no new scientific annotations have been collected. The final setup pins the existing SegFormer and ByteTrack contrasts, separates independent submissions from adjudicated records, and preserves unsupported and ambiguous observations. See the [annotation protocol](docs/scientific-methodology/annotation-validation.md) and [human handoff](docs/user-guide/annotations.md).

The separate product-experience branch passed the [scoped native audit remediation gates](docs/validation/product-experience.md) in preparation for v0.11.4-dev. The latest accepted release remains v0.11.0-dev.

The v0.12 redesign is in development on its own feature branch. The [execution ledger](docs/development/v012-ledger.md) tracks the verified shell, project picker, media previews and CUDA-to-assessment workflow and the remaining acceptance work.

The v0.12.3 Analytics and Risk Assessment checkpoint has native Windows evidence and 147 passing automated tests. The [workspace comparisons](docs/development/v012-visual-traceability.md#v0123-analytics-and-risk-assessment) record the remaining visual differences for owner review.

The v0.12.4 feature branch adds territorial risk alongside the observation dashboard, offline geographic inspection and site-wide recommendation review. The [diagnostic](docs/development/v012-recommendation-diagnostic.md) explains the simulation's zero intervention candidates and records the project-switching behavior.

The v0.12.5 feature branch adds Home, Project and Media dashboards with persisted project history, verified media recovery and a distinct synthetic verification role. Owner visual review is tracked in the [comparison register](docs/development/v012-visual-traceability.md#v0125-home-project-and-media).

The v0.12.6 feature branch adds a scientific Model Lab and persistent application Settings. The [execution ledger](docs/development/v012-ledger.md#v0126-model-laboratory-and-application-settings) records the native Windows evidence, conditional gates and outstanding owner visual review.

The v0.12.7 checkpoint adds coordinated visual polish, recovered historical metrics and an integrated native demonstration walkthrough. The [execution ledger](docs/development/v012-ledger.md#v0127-final-product-polish) records the conditional gates and outstanding visual and accessibility review.
