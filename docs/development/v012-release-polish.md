# v0.12 release-candidate polish

The owner approved the v0.12.2 Studio visual direction. Track the following refinements for stabilization after the workspace redesigns.

| Analysis Studio refinement | Review target |
| --- | --- |
| Larger central preview | Verify the preview dominates at 1280 × 720 while preserving filmstrip, progress and inspector access. |
| Compact overlay toolbar | Keep the working overlay controls keyboard accessible and reduce chrome above the image. |
| Floating class legend | Use active class labels and colors from the saved result and keep the image unobstructed during editing. |
| Icon-based result cards | Retain words and units alongside icons, and distinguish detections from tracks and passages. |
| Workflow-stage presentation | Show actual configuration, execution and results state using the existing job lifecycle. |

## Spatial review follow-up

- Review marker density when observations are close together. Exact overlaps use one counted marker. Its action cycles through the individual observations, which are also available in the geographic table.
- Review cartographic label density and inspector spacing against the approved references on physical Windows displays. The current map uses stored offline features and reports the snapshot's available details in the inspector.
- Improve road hierarchy and media marker styling, and group geographic exports in a compact menu.
- Refine territorial distributions and the Risk overview inspector around populated and missing-evidence states.
- Review recommendation thumbnails and category badges, and group detailed scientific evidence by source and decision.

## Cross-workspace follow-up

| Area | Outstanding review |
| --- | --- |
| Home and Project | Add the permanent Hodos welcome banner when approved artwork is ready. Refine project alerts and workflow-dependent next actions. |
| Media | Review tags and notes with persisted data. Complete a manual drag from Windows Explorer into Hodos. |
| Analytics | Refine interactive preview and frame selection. |
| Accessibility | Verify scaling on physical Windows displays and complete Windows assistive-technology checks. |
| Scientific evidence | Continue independent human annotation, broader evidence for masks and sidewalk relations, and genuinely observed Jinju validation. See the [validation report](../validation/validation-report.md). |

## v0.12.7 outstanding issues

This register supersedes the corresponding open items above when the implementation is described in the [execution ledger](v012-ledger.md#v0127-final-product-polish). Owner sign-off of the coordinated native layouts is pending.

| Priority | Remaining work | Release assessment |
| --- | --- | --- |
| P0 | Owner visual review of the ten coordinated comparison sheets. | Required before declaring full visual acceptance. The five-project native workflow and scientific presentation were verified. |
| P1 | Complete an actual cross-window Windows Explorer drop, physical DPI transitions and screen-reader testing. | The validation harness could emulate WebView sizes, inspect keyboard focus and replay annotation. It did not perform a cross-window drop or assistive-technology review. Follow the [existing Explorer instructions](../user-guide/media-library.md). |
| P1 | Categorized gallery of known misclassifications, mask failures and uncertain road scenes, after asset-level rights clearance and outcome review. | The app has a verified crossing photograph and preserved overlays. The research journals provide verified failure evidence. |
| P1 | Production-shaped native tests for every settings effect and frame-aligned Analytics playback. | Settings categories open natively and independent defaults have regression coverage. Analytics has source seeking and a separate static aggregate. Studio provides frame-aligned overlay playback. |
| P1 | Deeper active/cancelled analysis, native dialog and missing-media retests on the coordinated build. | The current cycle reused saved results. Prior native evidence is retained in the traceability register. |
| P2 | Media tags and notes, long-name stress testing, more compact Studio overlays, deeper Settings category feedback, richer map marker clustering and optional territorial chart refinements. | Deferred schema and layout expansion. Geographic names and evidence coverage already use the persisted snapshot. |
| Post-release scientific research | Broader independent mask, counting and field evidence, calibration and human-reviewed Jinju observations. | Synthetic annotation workflow and simulation data verify the software. They do not establish real-world model or intervention performance. |
