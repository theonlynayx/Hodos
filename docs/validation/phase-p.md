# Phase P · Scientific annotation and validation foundation

| Gate | State | Evidence |
| --- | --- | --- |
| A · Validation methodology | PASS | Versioned pedestrian contact and passage protocols, separated pilot/development/confirmation roles, fixed sampling and annotation rules, prespecified final comparisons and decision thresholds. |
| B · Data preparation | PASS | Six verified sources and nine locally importable panels, with media and source-side hashes, rights, geometry and group separation. The prepared new confirmation set has two fixed passage cameras and 45 seconds of video. New human class and event counts remain unknown. |
| C · Annotation functionality | PASS | Source-anchored frames, independent submissions, ambiguity and visibility states, revision integrity, contact and time matching, agreement, adjudication, exports and a portable archive round trip. |
| D · Native application | PASS | Windows Tauri/WebView2 exercised source frame navigation, both annotation tasks, two separated synthetic submissions, disagreement review, JSON and CSV exports and reopening the restored project after restart. Existing scene, analytics, geography, risk and project workflows passed the native regression. |
| E · Engineering and handoff | PASS | 108 Python, eight frontend and two Rust tests, static checks, native build and strict MkDocs. The [annotator guide](../user-guide/annotations.md) defines human work, workload and remaining coverage. |

No new human labels were collected in this milestone. Native interactions used the declared synthetic test mode and exported both an adjudicated support-region record and a directional passage record. They establish application behavior. Early native checks exposed a catalog-loading race and required synchronizing the test with frame decoding and the first support-corner update. The fixed workspace waits for panel and source availability. The earlier logs are retained with the final outputs.

The [catalog](../datasets/annotation-panels.md) has two pilot, two development and five confirmation staging panels. At least one additional fixed camera and sufficient independently reviewed events are still needed for the principal passage cohort. The [final scientific protocol](../scientific-methodology/annotation-validation.md) pins model and tracker selection rules before final annotation inspection. Current model preferences and assessment methods are unchanged. No training ran and no infrastructure capability was activated.

Permanent evidence is under `artifacts/refinement/v0.11.0/`. It includes the prepared catalog and fingerprints, source rights/derivative records, locked protocol, engineering logs, explicitly synthetic reference exports, rendered review captures and the checksum index. Private annotation data stays in its project archive and outside Git.
