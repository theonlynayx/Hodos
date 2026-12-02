# Phase B acceptance

**PASS** on December 2, 2026 (Korea time) for the Windows foundation. This is a development milestone.

## Engine and build checks

| Gate | Status | Evidence |
| --- | --- | --- |
| Locked setup and Python package | PASS | `node scripts/hodos.mjs setup --cuda` used the checked-in uv, pnpm and documentation locks. Built and installed the engine wheel in a separate CPU-only Python 3.12 environment. |
| Python format, lint, types and tests | PASS | Ruff format and lint passed. Pyright reported zero errors or warnings. Pytest reported 19 passed, 0 failed and 0 skipped in both the development environment and the CPU-only wheel environment. Starlette TestClient emitted an AnyIO alias deprecation warning. |
| Frontend format, lint, types, tests and build | PASS | Prettier, ESLint and TypeScript passed. Vitest reported 4 passed, 0 failed and 0 skipped. Vite built the UI with local assets. The package registry marked ESLint 9 deprecated. |
| Native format, compile, Clippy and tests | PASS | Rustfmt and Clippy passed, Cargo compiled Tauri using the locked dependencies, and 2 tests passed, 0 failed and 0 skipped. The Windows executable was built with embedded frontend assets. |
| Documentation | PASS | Hash-locked MkDocs Material dependencies and a strict site build. |
| CPU-only public CI definitions | PASS | Windows and Ubuntu workflows use CPU-only setup, and the Windows CPU-only wheel ran locally. Hosted reruns are NOT TESTED because the milestone is local for owner review. |

## Windows graphical runtime and engine lifecycle

**PASS.** The actual Windows Tauri executable created a 1260 × 820 CSS-pixel WebView2 workspace. The rendered French Home page showed the connected engine, version 0.1.0.dev0, and seven live diagnostic rows including RTX 5070 and verified CUDA. The harness observed HTTP 200 GET responses for `/v1/health`, `/v1/version` and `/v1/capabilities` from the webview. Closing the native window normally exited Hodos and both supervised Python processes, and the loopback port stopped responding.

The documented `node scripts/hodos.mjs dev` command also started Vite, the native window and its Python engine. Closing the development window exited the supervised engine and the launcher.

An initial graphical run identified a stall when NumPy initialized with a blocking Windows pipe read pending on engine stdin. The supervisor now checks the lifetime pipe without initiating a blocking read. The final subprocess integration test includes the real capability endpoint, and the graphical run verified the fix.

## Environment and CUDA

| Component | Verified value |
| --- | --- |
| Windows | Windows 11 Home 26H2, build 26300.9974, x64 |
| CPU and memory | 16 logical CPUs, 31.64 GiB total. Free RAM varies with activity |
| Python | Bundled CPython 3.12.14 used by Hodos, with Python 3.14.5 and 3.11.9 also detected |
| Package managers and compiler | uv 0.9.18 project bootstrap, Node 24.19.0, pnpm 11.25.0, Rust and Cargo 1.98.0 using x86_64-pc-windows-msvc |
| Desktop stack | MSVC 14.44.35207, WebView2 158.0.4370.45, Tauri Rust, JS API and CLI 2.13.0, React 19.2.9, Vite 7.3.8 |
| GPU and NVIDIA driver | NVIDIA GeForce RTX 5070 Laptop GPU, driver 621.24, compute capability 12.0, 8,151 MiB driver-reported VRAM with 7,891 MiB free at the environment snapshot |
| Actual CUDA execution | PyTorch 2.8.0+cu128, CUDA runtime 12.8. A CUDA tensor was created, squared, reduced and synchronized. The GPU returned the expected scalar 30.0. The driver advertised CUDA 13.5 compatibility. |

The workspace held approximately 11.1 GiB of unique logical file content after verification, mostly reproducible dependency and build caches. The drive reported about 118.8 GiB free, compared with 130.4 GiB at the initial inspection. Drive totals include other activity.

## Security and privacy

**PASS.** The live listener bound only to 127.0.0.1 and a request without the session credential returned HTTP 401. HTTP tests also reject unapproved origins, invalid hosts, and duplicate or invalid credentials. The engine uses ephemeral session credentials delivered through a private pipe. The application stores preferences locally and only exposes the scoped connection command and three read endpoints. Frontend dependency audit reported zero known advisories after upgrading i18next. Git ignore and staged-file checks cover raw data, manifests, databases, model weights and local build output.

## Research readiness and limits

The [acquisition plan](../datasets/index.md) records rights, sizes, source availability, proposed mappings and commands. BDD100K Detection 2020 still needs a trusted matching label archive. COCO128 and the COCO 2017 publisher storage endpoints passed metadata checks. Full datasets, research footage and model training are outside this milestone. No experimental metrics, production model or GIS results exist.

Linux graphical execution and distribution installers are NOT TESTED. Project persistence, media workflows, jobs, model training, analysis and GIS are upcoming. [Repository licensing](../decisions/0003-licensing.md) and the DQI methodology remain unresolved.
