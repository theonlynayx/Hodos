# Release-candidate validation

## Scope

This report summarizes the reported local technical acceptance of Hodos RC1 and RC2 on December 10, 2026.

It does not constitute independent software certification or scientific field validation.

## Software checkpoints

| Milestone | Commit |
| --- | --- |
| RC1 | 2b51576 |
| RC2 | 0798c42 |

## Automated verification

| Suite | Passed |
| --- | ---: |
| Python | 129 |
| Desktop | 36 |
| Rust | 2 |
| Total | 167 |

Static checks, the production frontend build, the native Windows build and strict MkDocs validation passed during the reported release-candidate acceptance.

## Installed application

The development-machine verification reported successful:

- Installation and application launch.
- Local engine startup.
- CUDA image inference.
- CUDA video inference.
- Portable project export and restoration.
- Clean shutdown.
- Uninstallation preserving project data and the separate runtime.

The unsigned Windows x64 installer measured 3,350,578 bytes.

## Research inventory

| Category | Count |
| --- | ---: |
| Registered models | 19 |
| Locally trained checkpoints | 17 |
| Datasets | 9 |
| Experiments | 32 |
| Demonstration media | 106 |
| Saved demonstration analyses | 106 |

Operational neural checkpoints remain experimental.

ByteTrack is an object tracking algorithm rather than an independently trained neural checkpoint.

## Geographic simulation

| Category | Count |
| --- | ---: |
| Road segments | 370 |
| Partially assessed segments | 48 |
| Unavailable segments | 322 |
| Simulated placements | 64 |
| Confirmed local observations | 0 |

Public media associated with simulated geographic locations must not be represented as authentic local field observations.

See the [simulation record](../development/v012-jinju-simulation.md).

## Scientific interpretation

The experimental SRRI assessment is not a calibrated probability of collision.

DQI measures aspects of evidence quality independently of the experimental risk indicator.

Missing evidence remains distinct from an observed zero.

Partial assessments must retain their coverage limitations.

Recommendation records are evidence-linked screening outputs requiring independent engineering review before intervention.

## Outstanding limitations

- Independent human annotation and broader field validation.
- Confirmed local road observations in Jinju.
- Installation on a clean Windows machine.
- Digital installer signing.
- Public redistribution clearance for external assets.
- Remaining accessibility and native interaction checks.

## Verdict

RC1 passed local technical acceptance.

RC2 passed installed application verification on the existing development machine.

These results support an academic software demonstration, subject to the documented limitations.

They do not establish operational road safety effectiveness.
