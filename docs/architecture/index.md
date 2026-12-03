# Desktop and engine boundary

Tauri supervises Python. React invokes a narrowly scoped Tauri command for connection metadata then reads the local HTTP API. Credentials are per process and remain in memory. API clients with an Origin must use the configured webview origin. Origins are a browser control and the credential authorizes API access. Jobs will use scoped WebSocket authentication when introduced.

The threat model includes unsolicited web origins and accidental network exposure. The trusted local user, authenticated desktop and installed dependencies form the trust boundary. A hostile same-user process with debugging rights is outside this boundary. Runtime builds use a content security policy and the native shell exposes only its required command surface.

Python owns SQLite-backed work and geographic evidence. Geographic studies use WGS84 GeoJSON and EPSG:5179 for Korean metric calculations. The [geographic workflow](geography.md) records source, date, CRS and attribution, and enables offline access to cached vectors. Portable project storage remains a future integration step.
