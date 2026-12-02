# ADR 0001 · Local engine and trust boundary

Status: accepted.

Use Tauri and a modular FastAPI process for native desktop integration and Python scientific tooling. Use a per-launch credential and explicit webview origins. Use HTTP for requests and add WebSocket job events when job persistence is implemented. A single-engine deployment reduces infrastructure and keeps research observations local. See the [boundary and threat model](../architecture/index.md).
