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
