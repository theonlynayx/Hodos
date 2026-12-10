# Desktop and engine boundary

Tauri supervises Python. React invokes narrowly scoped Tauri commands for connection metadata and explicit recovery, then reads the local HTTP API. Credentials rotate when the engine restarts and remain in memory. API clients with an Origin must use the configured WebView origin. The credential authorizes API access. The backend disables WebSocket upgrades and uses authenticated HTTP polling for jobs.

The threat model includes unsolicited web origins and accidental network exposure. The trusted local user, authenticated desktop and installed dependencies form the trust boundary. A hostile same-user process with debugging rights is outside this boundary. Runtime builds use a content security policy and the native shell exposes only its required command surface.

Python owns SQLite-backed work and geographic evidence. Geographic studies use WGS84 GeoJSON and EPSG:5179 for Korean metric calculations. The [geographic workflow](geography.md) records source, date, CRS and attribution, and enables offline access to cached vectors. Portable project storage remains a future integration step.
