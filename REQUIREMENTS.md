# Requirements and traceability

| ID | Requirement | Verification or planned evidence |
| --- | --- | --- |
| DOC-01 | Canonical English project and scientific documentation, strict docs build | Phase A acceptance and strict MkDocs build |
| ENG-01 | Installable typed engine with structured logging, health, version, and capabilities | Engine quality script and API tests |
| SEC-01 | Loopback, ephemeral session authentication, strict origins, and controlled filesystem access | Config, HTTP and process tests, native runtime check |
| UI-01 | Tauri shell with ten sections, three locales and three theme options | Frontend tests, visual runtime check |
| UX-012 | Preserve project-scoped research selections and consistent keyboard-accessible shell controls | v0.12 shell tests and isolated native comparison |
| UX-013 | Queue verified project media durably and persist requested scene analytics and risk assessment | Queue recreation regression and real CUDA demonstration inference |
| UX-014 | Provide localized, accessible desktop UI foundations and visibly distinguish scientific availability and simulation states | [Design system](docs/design/design-system.md), component tests and native showcase evidence |
| UX-015 | Inspect verified media and exact saved analyses in a resizable Studio with timestamp-aligned predictions and contextual results | [Analysis Studio](docs/user-guide/analysis-studio.md), Studio evidence tests and native scene verification |
| UX-016 | Explore real analytics and risk results with explicit missingness, original denominators, and independent scenario and DQI reporting | [Analytics](docs/user-guide/analytics.md), [Risk Assessment](docs/user-guide/risk-assessment.md), dashboard tests and native evidence |
| UX-017 | Review mapped observations, segment-level evidence, territorial coverage, and site-wide recommendations without mixing simulation and field evidence | [Spatial Map](docs/user-guide/spatial-map.md), [Risk Assessment](docs/user-guide/risk-assessment.md), [Recommendations](docs/user-guide/recommendations.md), and the [rule diagnostic](docs/development/v012-recommendation-diagnostic.md) |
| UX-018 | Open and recover projects, inspect persisted project activity and distinct media coverage, and browse or relink verified media with explicit synthetic provenance | [Home and project management](docs/user-guide/home-projects.md), [Media library](docs/user-guide/media-library.md), and [native evidence](docs/development/v012-visual-traceability.md#v0125-home-project-and-media) |
| UX-019 | Inspect registered scientific evidence and compatible evaluations, and persist local application defaults independently of saved analyses | [Model Lab](docs/user-guide/model-lab.md), [Settings](docs/user-guide/settings.md), and [acceptance evidence](docs/development/v012-ledger.md#v0126-model-laboratory-and-application-settings) |
| UX-020 | Demonstrate the integrated native workflow with source-linked scientific comparisons and explicit distinctions between confirmed, simulated, and synthetic evidence | [Demonstration walkthrough](docs/user-guide/university-demonstration.md), [visual traceability](docs/development/v012-visual-traceability.md#v0127-coordinated-visual-review), and [acceptance evidence](docs/development/v012-ledger.md#v0127-final-product-polish) |
| UI-02 | Real supervised engine lifecycle and connection states | Native desktop request and process cleanup |
| ENV-01 | Verified toolchain and real CUDA tensor execution when supported | Environment report and native CUDA probe |
| DEV-01 | Repeatable setup, launch, quality gates and lockfiles | Frozen installs and public CPU CI |
| PRJ-01 | Create, open, save, relocate and archive portable projects with linked media | [Phase J](docs/validation/phase-j.md) lifecycle and native evidence |
| PRJ-02 | Verify database migrations, referential integrity, interrupted jobs and backups | [Phase J](docs/validation/phase-j.md) migration, archive and recovery tests |
| REC-01 | Generate versioned intervention screening with project, segment and evidence references | [Phase J](docs/validation/phase-j.md) deterministic recommendation fixtures |
| REC-02 | Evaluate all segments in a selected snapshot and export site-wide coverage, missingness and candidate actions | Mixed-coverage fixture and the offline Jinju project |
| EXP-01 | Export project-level evidence, missing states, bounds and provenance in JSON, CSV and Markdown | [Phase J](docs/validation/phase-j.md) export verification |
| GIS-01 | Confirm school locations, acquire and cache roads, and compute configurable metric buffers with a 500 m default | Phase I projection, real Jinju acquisition, cache fallback and native vector map |
| GIS-02 | Associate observations with explicit segment provenance and preserve bounds in comparison and exports | Phase I association and overlap tests, illustrative native association, and verified geographic exports |
| GIS-03 | Search public places using a configured provider and retain attributed offline geographic context | Live school and address searches, portable project and offline restore |
| GIS-04 | Persist geographic simulation as a separate project mode and exclude simulated placements from genuine site assessments | [Jinju simulation](docs/development/v012-jinju-simulation.md), archive and export regression |
| MED-01 | Import permitted images and videos for detection, with stationary and simplified mobile survey workflows as later milestones | Phase D real-media image and video checks |
| AI-01 | Reproducible Hodos training or fine-tuning for every production model, with YOLO11 first | Phase C CUDA pilot and Phase D controlled resume, main training, checkpoint verification and comparable evaluations |
| DATA-01 | Acquire, select and verify licensed detection data under storage constraints | COCO SHA-256 manifests, split isolation and storage tests |
| DATA-02 | Keep licensed independent annotated public test media and qualitative demonstration media separate from train and validation | KITTI manifests, exact and perceptual overlap checks, published boxes, asset attribution and independent [evaluation protocol](docs/datasets/public-road-scenes.md) |
| SCI-01 | Verify independent road-scene performance and document the limits of the evidence | Phase D public results by class, annotation review workflow, and evaluation provenance. Future Jinju claims require separate evidence. |
| LAB-01 | Local model, dataset, and experiment records with minimal read-only desktop visibility | Registry and API tests, Model Lab frontend and Windows native smoke |
| AI-02 | Detect road users, track/count, segment relevant classes and preserve unknown observations | Phases D and E, real YOLO11 inference, ByteTrack, original-coordinate instance contours and indexed semantic masks |
| AI-03 | Train YOLO11 instance segmentation and semantic segmentation in Hodos and retain real evaluation | Phase E COCO mask comparison and held-out KITTI pixel evaluation |
| AI-04 | Fuse boxes, instance contours, trajectories and semantic evidence with canonical frame identity | Phase F same-source binding, deterministic association, partial-stage behavior and native scene checks |
| SCI-02 | Preserve benchmark scopes, annotation provenance and comparable tracking and mask metrics | Phase E KITTI identity panel, COCO mask conversion audit, KITTI semantic split audit and per-class results |
| SCI-03 | Preserve geometric provenance, time gaps, uncertainty, unsupported classes and camera limitations in scene observations | Phase F version 3 scene results and fixed, mobile and unknown camera verification |
| RES-01 | Provenanced traffic statistics, trajectories and spatial relationships with calibration controls | Phase G scene-derived indicators, eligible interval and export tests, and public-media verification. Calibrated physical measurements follow. |
| SCI-04 | Measure independent stationary passage errors against human annotations and preserve denominators | Phase G published-trajectory protocol and evidence report. |
| RISK-01 | Configurable SRRI, missing-data policy, sensitivity analysis and independent DQI | Phase H source review, controlled calculation, saved scene demonstrations, and native Risk workspace |
| REC-01 | Evidence-linked priorities and improvement recommendations, GIS view and structured exports | Planned review and export round trip |
| JOB-01 | Persistent jobs with progress, cancellation, failures and interruption recovery | Phase D SQLite recovery, authenticated progress polling and job lifecycle tests. CUDA jobs share a device lease. |
| PRIV-01 | No telemetry or required paid service, protect original media and sensitive evidence | Dependency review, data flow audit and staged-file audit |
| SCI-05 | Maintain a checksum-verified performance baseline and scoped error analysis | [Phase K](docs/validation/phase-k.md) audit and archived comparisons |
| SCI-06 | Separate development and independent confirmation by source and protocol | [Refinement plan](docs/experiments/refinement-plan.md) frozen panels and [Phase K](docs/validation/phase-k.md) stationary development preparation |
| DATA-03 | Verify candidate access and terms and retain exact class/geometry mappings before training | [Dataset review](docs/datasets/refinement-sources.md) and [research taxonomy](docs/datasets/infrastructure-taxonomy.md) |
| AI-05 | Run controlled detector refinements with fixed validation, per-class selection and reserved confirmation | [Phase L](docs/validation/phase-l.md) and [contrast](docs/experiments/yolo11n-v0101-enrichment.md) |
| AI-06 | Compare instance refinements on immutable development and independent masks, with boundary, topology and per-size evidence | [Phase M](docs/validation/phase-m.md) and [YOLO11n-seg protocol](docs/experiments/yolo11n-v0102-instance-refinement.md) |
| AI-07 | Preserve predicted instance topology in export and display and reopen historical projects | [Instance schema](docs/architecture/tracking-and-segmentation.md) and [native verification](docs/validation/phase-m.md) |
| AI-08 | Compare SegFormer transfer and class weighting using frozen surface labels, directional errors, boundary metrics and independent evidence | [Phase N acceptance](docs/validation/phase-n.md) and [controlled surface comparison](docs/experiments/segformer-b0-v0103-infrastructure.md) |
| AI-09 | Evaluate multi-object tracking and passages under frozen perception, geometry and annotation contracts | [Phase O acceptance](docs/validation/phase-o.md) and [controlled tracking replay](docs/experiments/bytetrack-v0104-refinement.md) |
| SCI-07 | Prepare independent human annotation, blind submission, agreement, adjudication and export for final validation | [Human annotation protocol](docs/scientific-methodology/annotation-validation.md) and [annotation catalog](docs/datasets/annotation-panels.md) |
