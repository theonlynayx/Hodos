# Storage and privacy

The initial allocation is a planning estimate of 75 GiB. Check current free space and archive expanded sizes before acquisition, extraction or training. Budget approximately 35 GiB for research data, 8 GiB for scientific evidence, 7 GiB for checkpoints, and 25 GiB for builds and disposable caches. Revisit allocations using measured sizes.

| Storage | Purpose | Retention |
| --- | --- | --- |
| Local projects or protected `data/` | Original media, linked datasets, school records | Preserve and back up with study-appropriate controls |
| Protected evidence alongside projects or under `artifacts/` | Run manifests, validation, calibration and derived evidence | Preserve approved records and their checksums |
| Model storage under `artifacts/` | Trusted baseline, accepted checkpoints and active resume checkpoints | Keep referenced weights and active resume state. Review redundant intermediates after confirming evidence is backed up |
| `cache/`, compilation targets and dependency stores | Repeatable files | Rebuild as needed. Remove only documented disposable paths |

Keep footage, images and exports containing people or vehicle identifiers locally under access controls. Follow study consent and collection rules, especially around minors. Avoid exact identities in scientific reports. Remove identifying metadata or obscure identifiers before sharing cleared outputs. Record approved retention periods with the study owner. External geography providers may receive the address or coordinates expressly submitted for lookup. Hodos has no telemetry.

Use linked media by default. Log run IDs and operational events with minimal metadata. Keep credential material, source paths, coordinates, and raw diagnostics out of shared logs. Leave separate projects and their caches alone.
