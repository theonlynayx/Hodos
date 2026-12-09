# v0.12.4 storage audit

The C drive had 54.77 GiB free at the start. A bounded walk measured file lengths and used Windows file identities and link counts to separate exclusive content from shared or externally linked content. Recovered space depends on allocation, compression and retained links.

| Selected location | Logical GiB | Exclusive GiB |
| --- | ---: | ---: |
| Main Cargo target | 18.97 | 13.68 |
| Active Jinju Windows target | 4.05 | 4.05 |
| Studio and Urban Windows targets | 4.88 | 4.43 |
| In-tree Cargo target | 1.42 | 1.29 |
| Frontend output and dependencies | 0.26 | 0.02 |
| Isolated native profiles | 0.91 | 0.91 |
| Thumbnail cache | <0.01 | <0.01 |
| Redesign evidence and portable projects | 8.62 | 8.62 |
| Recent verification outputs and temporary fixtures | 0.60 | 0.60 |
| Local datasets | 5.03 | 2.62 |
| Experiment evidence | 0.67 | 0.67 |
| Engine environment | 7.65 | 0.10 |

The scan found 7.79 GiB in shared or externally linked identities. The main, alternate Studio and Urban, and in-tree Cargo targets account for approximately 19.40 GiB of exclusive build files. These are possible future cleanup candidates after confirming they are idle. Reproducible WebView profiles account for a further 0.91 GiB after identifying any live applications. The native build reused the active Jinju target.

The audit preserved all project copies, archives, checkpoints, experiment evidence, media, and datasets. It performed no cleanup. The raw measurement is local at `artifacts/territorial-v0.12.4/storage.log`.

## v0.12.5 targeted cleanup

The owner authorized cleanup of four inactive, reproducible Hodos targets. Each target resolved to its exact workspace path and contained Rust build metadata and build-output directories. No candidate contained a junction, symbolic link, tracked file or inspected evidence file type. Windows file identity and link-count checks accounted for duplicated build files within each directory.

| Removed directory relative to Hodos | Logical bytes | Exclusive byte estimate |
| --- | ---: | ---: |
| `cache/tauri-target` | 20,367,668,302 | 14,692,414,139 |
| `cache/tauri-target-studio-dev` | 2,270,616,793 | 2,002,943,639 |
| `cache/tauri-target-urban-demo` | 2,969,971,375 | 2,749,592,173 |
| `apps/desktop/src-tauri/target` | 1,529,789,170 | 1,389,419,184 |

Immediately before removal, the drive had 51,145,805,824 bytes available. Immediately afterward it had 71,982,649,344 bytes available. The measured gain was **20,836,843,520 bytes** (19.41 GiB). The active build directory `cache/tauri-target-jinju-simulation` was retained and reused. Scientific evidence, project archives, source media, dependencies and native verification results were preserved. See the local `artifacts/library-v0.12.5/cleanup-before.json` and `cleanup-result.json` records.
