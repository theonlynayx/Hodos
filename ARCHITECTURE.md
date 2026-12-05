# Architecture

Tauri owns OS integration, UI lifetime, process launching, and controlled system access. React renders workflows and visualizations. Python is a modular monolith that owns scientific processing, jobs, local projects, GIS, and persistence. The UI communicates over authenticated loopback HTTP and polls persisted analysis job progress.

The React shell owns project navigation and transient workspace selections. A project path identifies the mounted workspace scope, including relocated copies with the same manifest ID. Switching scope clears selected media, runs and map context. Analytics and Risk check a carried scene against the active project listing. Settings remain local to the desktop profile.

The engine starts on an OS-assigned IPv4 loopback port. Rust sends an ephemeral credential over a private startup pipe and receives a bounded readiness message over child stdout. The webview receives connection metadata through a Tauri command. The API checks the session credential and the exact allowed browser origins. There is no generic file or shell API. Tauri owns child shutdown, with a parent-held pipe providing a second lifecycle signal.

The analysis endpoint stages uploads into app-managed local storage and enqueues jobs in SQLite. One worker leases the analysis queue. CUDA analysis, training and evaluation share a per-device lease. The detector validates registered model provenance and converts predictions to canonical detections in original displayed image coordinates. It persists versioned JSON for the viewer and export. See the [detection architecture and result contract](docs/architecture/detection.md).

The same queue supports ByteTrack and the instance and semantic inference adapters. Combined instance tracking reuses YOLO11n-seg predictions. See the [tracking and segmentation contract](docs/architecture/tracking-and-segmentation.md).

Scene jobs coordinate these adapters over one decoded source and append a versioned spatial and temporal evidence layer. See the [scene fusion contract](docs/architecture/scene-fusion.md).

Analytics reads stored version 3 results through the same authenticated API. Deterministic indicator calculations use explicitly eligible durations and keep source observation references. See the [analytics contract](docs/architecture/analytics.md).

Assessment consumes v1 analytics, evaluates priority and evidence quality separately, and exports reproducible assumptions and contributions. See the [assessment contract](docs/architecture/assessment.md).

The geographic subsystem caches OSM network snapshots behind the engine, uses projected study geometry, and keeps geographic observations linked to source assessments. The desktop displays the resulting local vectors. See the [geography contract](docs/architecture/geography.md).

The research CLI owns dataset preparation, run execution and checkpoint verification. It writes separate local JSON registry records for datasets, models and experiments. The authenticated Model Lab endpoint returns these statuses and aggregate metrics. Raw media, checkpoint files and private experiment paths stay on the engine side of the boundary.

See the [desktop boundary](docs/architecture/index.md), [project format](schemas/README.md), and [decisions](docs/decisions/index.md).
