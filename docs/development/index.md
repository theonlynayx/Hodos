# Development

The project uses Python 3.12 and uv, Node and pnpm, and Rust with Cargo. See the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) for Windows Build Tools, WebView2, and Linux system packages.

## Desktop setup and verification

From the repository root, use Node.js 24, pnpm 11.25.0 and uv 0.9.18 with a stable Rust toolchain that supports `Cargo.lock`:

```text
node scripts/hodos.mjs environment
node scripts/hodos.mjs setup
node scripts/hodos.mjs dev
node scripts/hodos.mjs check
```

Setup uses lockfiles and keeps build and dependency caches in `cache/`. The engine uses `engine/.venv`. Set `HODOS_PYTHON` to a compatible Python executable if it cannot be discovered, and `HODOS_UV` if uv is outside `PATH`. Dev starts Vite on `127.0.0.1:1420` and launches Tauri with the project interpreter. Tauri starts and supervises its own engine on a separate loopback port. Closing the window shuts down that session. The frontend served in an ordinary browser shows that the desktop bridge is unavailable.

Direct Tauri development launches can place Cargo output under `apps/desktop/src-tauri/target`. The Windows Vite watcher previously reached that directory while Cargo was replacing or the application was holding an executable, producing `EBUSY`. Vite now ignores `**/src-tauri/target/**` through `server.watch.ignored`. Existing Cargo artifacts and frontend HMR remain available. The root launcher also directs Cargo to `cache/tauri-target`.

The quality command runs formatting, lint, static typing, unit and integration tests, the Vite production build, native checks, the executable build with embedded assets, and the documentation build. Public CI runs CPU checks on Windows and Linux. Installer bundling and independent Linux graphical verification are outside foundation acceptance.

### Windows graphical check

After the quality command, run `node tests/desktop-runtime.mjs` from an interactive Windows session. The check launches the embedded Windows executable with an isolated WebView2 profile, observes actual HTTP responses in the rendered webview, checks authentication and bind address, closes the window normally, and checks its engine processes and port have exited. When the [licensed demo media](../datasets/public-road-scenes.md) are available, the check also uses the locally trained `coco2017-yolo11n-stability-probe` checkpoint for image inference, overlays, checksum-based preview recovery, video inference, JSON export and cancellation. The check uses a temporary loopback DevTools endpoint and saves screenshots in `cache/`.

For manual verification, launch via `node scripts/hodos.mjs dev`, check the Home engine badge, engine version and live capabilities, then close Hodos and verify its Python engine process has ended. The Windows embedded binary in `cache/tauri-target/debug/hodos.exe` can also be launched after setting `HODOS_ENGINE_PYTHON` to the absolute project interpreter path.

### CUDA check

For locked Ultralytics training dependencies and dataset commands, see the [YOLO11 research workflow](../artificial-intelligence/training-workflow.md).

Run `node scripts/hodos.mjs setup --cuda`, then `node scripts/hodos.mjs gpu`. The optional group installs a CUDA 12.8 PyTorch build for Windows and Linux x64. The probe executes and synchronizes a CUDA tensor calculation and verifies the scalar result `30.0`. Its exit code is `0` for verified execution, `2` for CUDA unavailable or unsuccessful, and `1` for an engine error. See the [PyTorch wheel reference](https://pytorch.org/get-started/previous-versions/).

## Documentation

For a documentation-only setup, run:

```text
uv venv cache/docs-venv --python 3.12
uv pip sync --python cache/docs-venv/Scripts/python.exe --require-hashes docs/requirements.lock
cache/docs-venv/Scripts/python.exe -m mkdocs build --strict
```

On Linux, use `cache/docs-venv/bin/python`. Run MkDocs from the repository root. Regenerate the documentation lock with `uv pip compile docs/requirements.in --universal --python-version 3.12 --generate-hashes -o docs/requirements.lock` when updating pins.
