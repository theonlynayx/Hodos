# Architecture

Tauri owns OS integration, UI lifetime, process launching, and controlled system access. React renders workflows and visualizations. Python is a modular monolith that owns scientific processing, jobs, local projects, GIS, and persistence. The UI communicates over authenticated loopback HTTP. WebSocket events are planned for jobs.

The engine starts on an OS-assigned IPv4 loopback port. Rust sends an ephemeral credential over a private startup pipe and receives a bounded readiness message over child stdout. The webview receives connection metadata through a Tauri command. The API checks the session credential and the exact allowed browser origins. There is no generic file or shell API. Tauri owns child shutdown, with a parent-held pipe providing a second lifecycle signal.

The first engine modules cover API and core configuration. Add `projects`, `media`, `jobs`, `models`, `detection`, `tracking`, `segmentation`, `scene`, `analytics`, `infrastructure`, `risk`, `spatial`, `recommendations`, `validation`, `training`, `persistence`, and `exports` when their features land. Use one active GPU job by default with scheduling interfaces that permit future resource-aware concurrency. Jobs and scientific data stay on the local machine.

The research CLI owns dataset preparation, run execution and checkpoint verification. It writes separate local JSON registry records for datasets, models and experiments. The authenticated Model Lab endpoint returns these statuses and aggregate metrics. Raw media, checkpoint files and private experiment paths stay on the engine side of the boundary.

See the [desktop boundary](docs/architecture/index.md), [project format](schemas/README.md), and [decisions](docs/decisions/index.md).
