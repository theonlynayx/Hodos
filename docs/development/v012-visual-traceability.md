# v0.12 visual implementation and review

The owner declined visual acceptance after reviewing the comparison sheets and testing the two earlier demonstration projects. The [populated demonstration checkpoint](v012-urban-demonstration.md) has its own native verification and remaining differences below the earlier baseline.

The owner-approved PNGs in `docs/design/v012-reference/references/` are the visual baseline. The original Jinju and public-road benchmark projects supplied the application data. Verification opened copies of both projects in the Windows Tauri application and reused stored analysis. No new model training or inference was required for these captures.

## Screenshot inventory and comparison

The table uses filenames relative to `artifacts/v012-redesign/screenshots/v012-continuation/`. The English dark pairs use a 1536 × 960 WebView2 viewport. The before build uses the committed `15750c4` frontend inside the native Tauri development window. The after build uses the embedded production frontend. Native viewport sizing was set by the verification harness.

| Workspace and reference | Before | After | Comparison, preserved workflow and remaining gap |
|---|---|---|---|
| Home, `01-home.png` | `reference-before-home.png` | `reference-after-home.png` | Project actions sit under a wide image and introduction, with recent projects, shortcuts and real engine status below. The hero uses verified project media. Separate reference-project cards and a project activity feed are still open. |
| Project, `02-project.png` | `reference-before-project.png` | `reference-after-project.png` | The project-led overview now starts with an attributed offline map, actual project counts and separate research records. Metadata, project management and exports remain reachable lower in the view. Contextual tabs and a dedicated progress and activity panel are still open. |
| Media, `03-media.png` | `reference-before-media.png` | `reference-after-media.png` | Left filters, center thumbnail grid and right inspection follow the reference composition. The inspector retains verified paths, source terms, media metadata and relinking. The screenshot contains one embedded city-context photograph. The cross-window Explorer drop remains open. |
| Analysis Studio, `04-analysis-studio.png` | `reference-before-studio.png` | `reference-after-studio.png` | The project media library, dominant review pane and configuration form are independently scrollable on the primary viewport. The saved still renders its actual mask. The separate `reference-benchmark-studio.png` shows saved video analysis. The reference's multi-tab result dashboard and thumbnail filmstrip are still open. |
| Analytics, `05-analytics.png` | `reference-before-analytics.png` | `reference-after-analytics.png` | The overview places coverage, spatial heatmap, passage timeline and road-user composition above tables and evidence. `reference-benchmark-analytics.png` exercises populated stationary traffic data. The Jinju still shows unavailable temporal results. The reference's additional zone and trends panels are still open. |
| Risk, `06-risk.png` | `reference-before-risk.png` | `reference-after-risk.png` | Separate SRRI and DQI panels retain available weight, bounds and limits. Factors and the indicator inspector sit below. `reference-benchmark-risk.png` shows partial assessment from the separate benchmark. Site-wide geographic risk panels and the reference's scenario chart are still open. |
| Spatial Map, `07-spatial-map.png` | `reference-before-map.png` | `reference-after-map.png` | The dark local map dominates the workspace, with layer controls, study area, neutral road network, contextual inspector and searchable road table. Offline provenance and the legend remain available. Jinju has zero confirmed in-area observations. Populated observation markers and thumbnail inspection need additional native evidence. |
| Recommendations, `08-recommendations.png` | `reference-before-recommendations.png` | `reference-after-recommendations.png` | The three columns place coverage and grouped actions beside the site map and selected road evidence. Native site evaluation and group selection retained 370 segments with unavailable SRRI. Geographic and JSON exports remain available. The central map is a read-only preview with routing to the interactive map. Impact, price and construction forecasts require appropriate research evidence. |
| Model Lab, `09-model-lab.png` | `reference-before-models.png` | `reference-after-models.png` | Registry counts, model records, measured metrics, provenance, annotations and diagnostics use separate views. Dataset and experiment records use the registry selector. Curves and cross-model comparisons remain open and require comparable records. |
| Settings, `10-settings.png` | `reference-before-settings.png` | `reference-after-settings.png` | The searchable category rail leads to persisted language and appearance, geography and genuine diagnostics. The remaining controls pictured in the mockup require supporting workflows before they can appear. |

## Evidence and gates

- Engineering passed with 136 tests, including 116 engine, 18 desktop and two Rust tests. TypeScript, ESLint, Prettier, Vite, Ruff, Pyright, the embedded Windows build and strict MkDocs passed. Vite still reports large chunks and the engine test suite reports an upstream deprecation warning.
- The five hashes in the original project and registry records were verified against both portable archives and the three operational checkpoints. Scientific formulas, tracking defaults and operational model selection remain at their prior revisions. Native coverage, bounds, missing observations, provenance and experimental status derive from engine records.
- A native recommendation export preserved all 370 Jinju segments with null SRRI, and selecting a grouped action carried the same segment to the map. Native arrow-key navigation in Model Lab moved focus and updated the selected annotation tab. Evidence is in `native-reference-geojson.log` and `native-reference-after.log`.
- Companion native runs cover all ten workspaces in the French light theme at 1100 × 720 and the Korean dark theme at 1920 × 1080. The main workspace had no horizontal overflow at either size. The `native-reference-*.log` files retain viewport and result details. The remaining accessibility and interaction matrix includes screen reader use, physical display scaling, Explorer drop and sustained native workloads.
- Comparisons against the approved PNGs show visible differences in content density, workspace depth and some component positions. The checkpoint records implementation and evidence. Visual approval belongs to the owner, and formal v0.12 acceptance remains open.

## Owner review

1. Check whether the large viewers, inspection panes and compact controls match the reference hierarchy at your normal window size.
2. Use the separate benchmark captures to check the populated Studio, Analytics and Risk layouts. Check the Jinju map and recommendations for clear treatment of unobserved segments.
3. Try bringing media directly from Explorer into the app and review keyboard focus at your normal display scaling. Record any visual differences that would block approval.

## Populated demonstration comparison

The renewed comparison uses 1536 × 960 Windows captures. `urban-demo-*.png` uses the independently restored benchmark. `urban-jinju-map.png` and `urban-jinju-recommendations.png` use the offline school project, where the 370 unobserved segments still carry unavailable SRRI. The full-resolution originals and both `urban-demo-comparison-*.jpg` sheets are in `artifacts/v012-redesign/screenshots/v012-continuation/`.

| Workspace | Verified change | Difference requiring owner review |
|---|---|---|
| Home | Project actions, verified project preview when available, controls and recent saved analyses | Dedicated reference-project catalogue and activity beyond saved analyses remain open. |
| Project | Actual job progress, scrollable recent-first history and export controls | The mockup's workflow tabs and geographic dashboard panels remain open. The independent benchmark has no validated study-site context. |
| Media | Dense grid and inspector at populated scale, with three items selected natively | The mockup's tag-specific and date controls have no stored equivalents in this checkpoint. Explorer drop remains unverified. |
| Analysis Studio | Scrollable project media grid, verified filmstrip, timestamp selection and searchable saved history | Configuration remains in one scrollable inspector. The mockup's separate results summary and large bottom chart panels remain open. |
| Analytics | Actual coverage, composition, timeline and heatmap from a saved video | Multi-metric zone and trend dashboards remain open. |
| Risk | Separate experimental SRRI and DQI, per-factor limits and details | Geographic score dashboard and additional scenario chart remain open. |
| Spatial Map | Offline campus, road context, coverage and inspector | The illustrated source thumbnails and scored roads require actual confirmed local observations. |
| Recommendations | Interactive map, selected segment evidence and grouped site-wide actions | The benchmark footage has no site associations. Forecasts in the reference require research support. |
| Model Lab | Real registry records and recorded same-dataset metrics with explicit protocol caveats | Training curves and a validated cross-model ranking remain open. |
| Settings | Actual locale, appearance, online geocoding and engine diagnostics | Several controls depicted in the image require supporting product features. |

## Geographic simulation comparison

The `urban-demo-simulation-*.png` captures use the separately restored, explicitly labeled simulated school project. The genuine town context, original benchmark imagery and stored analysis are distinct in the evidence. The approved reference pack remains the comparison baseline.

The ten 1536 × 960 captures in `artifacts/v012-redesign/screenshots/v012-continuation/` are paired with the approved references in `artifacts/v012-redesign/jinju-simulation/native-reference-1.jpg` and `native-reference-2.jpg`. The workspace had no horizontal overflow in the ten captures. Additional 1920 × 1080 screenshots show still-image Analytics, the offline map and Model Lab. Evidence retained in the screenshots includes actual model limitations, simulation status and missing SRRI. The reference uses a more compact control density and includes dashboard arrangements that remain open.

| Workspace and native capture | Delivered visual evidence | Open reference differences |
| --- | --- | --- |
| Home · `urban-demo-simulation-home.png` | Vector mark, compact active-project preview, recent projects and saved activity | Dedicated project template and portfolio entry grid |
| Project · `urban-demo-simulation-project.png` | Offline site map, progress, research activity, management tab and export disclosure | Dedicated workflow step panel and richer activity filtering |
| Media · `urban-demo-simulation-media.png` | Compact thumbnails, filename tooltips, verified state and saved-analysis labels | Duration lives in the selected video inspector and arbitrary tag filters remain open |
| Analysis Studio · `urban-demo-simulation-studio.png` | Large verified source preview, saved-result restore, filmstrip seek and separate controls | Reference-specific bottom result tabs and advanced configuration grouping |
| Analytics · `urban-demo-simulation-analytics.png` | Saved video composition, coverage and image-plane heatmap, plus separate photo counts and overlays | Additional combined trends and zone dashboards |
| Risk · `urban-demo-simulation-risk.png` | Prominent SRRI bounds, independent DQI and available-weight display | Reference-specific scenario chart arrangement and map-wide chart dashboard |
| Spatial Map · `urban-demo-simulation-map.png` | Real offline context, study boundary, simulation markers, evidence preview, thematic legend and inspector | Further toolbar compaction, independent evidence drawer and denser route list |
| Recommendations · `urban-demo-simulation-recommendations.png` | Site-wide counts and groups, interactive map, source thumbnails and inspected road | Reference forecast and cost panels require suitable evidence |
| Model Lab · `urban-demo-simulation-models.png` | Registry summaries and saved same-dataset metrics. `urban-demo-simulation-models-evidence.png` shows preserved detection evaluation evidence. | Reference chart dashboard and protocol-controlled comparative ranking |
| Settings · `urban-demo-simulation-settings.png` | Category navigation and supported locale, theme, provider and diagnostic controls | Project-level preferences and persistent analysis defaults |

Owner visual acceptance remains open. These captures preserve unknown and unavailable values, and show no verified Jinju field observations.

## v0.12.1 design foundation

The native development showcase uses `artifacts/design-system-v0.12.1/`. Its synthetic components carry a visible provenance label. The native shell capture uses the restored Jinju simulation with the real project map and totals. `reference-component-comparison.jpg` pairs component details with the approved references. The original approved PNGs govern subsequent workspace layouts.

| Native capture | Reference comparison |
| --- | --- |
| `shell-en-dark-1536x960.png` | The project reference and native shell share the short navy top bar, left rail and pale body text. The native shell uses a flat vector mark and a separate simulation badge. The reference uses a taller project identity row and more in-workspace route tabs. |
| `controls-en-dark-1536x960.png` | The Studio and Settings references use compact teal actions, muted separators and lined field wells. The shared toolkit uses the same role hierarchy, solid teal primary buttons and explicit keyboard focus. The reference groups control icons more tightly inside individual workspace toolbars. |
| `charts-en-dark-1920x1080.png`, `charts-fr-light-1536x960.png` | The Analytics, Risk and Model Lab references place more charts in denser panels. The showcase uses visible measures and units, segmented data at gaps, separate bounds and chart legends. Light theme uses equivalent semantic roles. |
| `split-en-dark-2560x1440.png` | The Studio, Media and Map references use contextual panels beside a primary view. The showcase demonstrates pixel-independent column resizing and independent scrolling with a table and inspector. The reference's workspace-specific panel content and sizing are future scope. |
| `controls-fr-light-1280x720.png`, `controls-ko-dark-1920x1080.png` | Translated controls keep the same focus order and fit horizontally. Long French headings and actions wrap at 1280 px, increasing vertical scroll. Korean uses the installed font fallback. |

The showcase and restored project recorded zero horizontal overflow in the captured viewports. Physical DPI, screen-reader announcements and physical high-contrast behavior remain unverified. The owner will review the visual foundation before Studio work starts.

## v0.12.2 Analysis Studio

The native Studio captures are under `artifacts/studio-v0.12.2/`. The comparison pairs the approved `04-analysis-studio.png` with the verified saved Shibuya scene at 1536 × 960. It shows a media library and right-side tabs around a dominant viewer, real playhead, actual filmstrip and compact evidence strip. Output derives from the saved source. Counts summed across frames remain labeled as detections. The layout verifies the 1280 × 720 French light view, 1536 × 960 English dark view, and 1920 × 1080 Korean dark view.

The native job bar is a separate strip. The approved illustration embeds workflow steps in the title row, uses an overlay palette floating over the media and shows comparable risk chips next to its configuration. Studio keeps the viewer tools above the source and scientific result detail in a separate inspector tab. Risk Assessment retains the complete SRRI and DQI interpretation. The Studio evidence strip has class totals, with tracking and observation evidence available in the Results inspector. The mockup's bottom result sub-tabs remain a layout difference. Long filenames use truncation and a full-name tooltip. Native viewport evidence covers responsive behavior, with physical DPI and assistive-technology checks still open.

| Evidence | Capture |
| --- | --- |
| Reference and populated desktop Studio | `studio-reference-comparison.jpg`, `stationary-results-1536x960.png` |
| Portrait and mask alignment | `photo-1536x960.png`, `photo-fit-after-actual-1536x960.png` |
| Mobile-camera scene | `mobile-results-1536x960.png` |
| Configuration, saved history, and counting geometry | `configuration-1536x960.png`, `history-1536x960.png`, `tracking-geometry-1920x1080.png` |
| Active and reopened CUDA run | `active-cuda-1536x960.png`, `cuda-reopened-results-1536x960.png` |
| French light and Korean dark | `studio-fr-light-1280x720.png`, `studio-ko-dark-1920x1080.png` |

## v0.12.3 Analytics and Risk Assessment

Full-resolution Windows WebView2 captures and comparison sheets are in `artifacts/dashboard-v0.12.3/`. The illustrated mockups set the visual direction. The native screenshots show actual saved results and the documented measurement limitations.

| Workspace and state | Local evidence |
| --- | --- |
| Analytics reference and public stationary scene reused in the simulation | `analytics-reference-comparison.jpg`, `analytics-en-dark-1536x960.png` |
| Photo and mobile-camera analytics | `analytics-photo-en-dark-1536x960.png`, `analytics-mobile-en-dark-1536x960.png` |
| Risk reference and partial simulated-project assessment | `risk-reference-comparison.jpg`, `risk-en-dark-1536x960.png` |
| Alternative methodology and scenario comparison | `risk-scenarios-en-dark-1920x1080.png` |
| French light benchmark and Korean dark Risk | `analytics-fr-light-1280x720.png`, `risk-ko-dark-1920x1080.png` |
| Native interaction, persistence and integrity | `native.log`, `native-locales.log`, `persisted-dashboard-checks.log`, `preservation.log` |

**Analytics.** The main view uses the original verified still from the saved analysis and the unchanged heatmap cells. The approved reference displays a broader scene composition, media playback and additional chart panels above the fold. Playback is available in Studio. The native Analytics view presents time charts alongside the still, puts coverage under road-user composition and leaves raw observations and technical exports in secondary sections. Recorded zero passages stay visibly distinct from missing exposure. Photo and mobile layouts adapt to available evidence.

**Risk.** The native dashboard gives SRRI and independent DQI equal prominence and pairs the dimension cards with missing inputs. The reference includes an embedded risk map and ranked segments with illustrated thresholds. The native view links to the observed segment and its recommendation evidence in their respective workspaces. Scenario exploration appears below evidence, with separate bounds for each method. Missing inputs, the simulation banner and report controls are more prominent than in the reference.

The captured viewports had no horizontal overflow. Scenario and in-depth evidence inspection still use vertical scrolling. The engine returned a busy response when the harness tried to switch projects immediately after opening Recommendations. The benchmark and locale checks passed in a fresh native session. Physical display scaling and screen-reader behavior remain unverified. Owner visual acceptance is open.

## v0.12.4 Spatial Intelligence

All files below are under `artifacts/territorial-v0.12.4/`. The primary native views use a disposable copy of the populated Jinju School Safety Simulation. The genuine study and the controlled synthetic test use separate projects.

| Native view | Capture |
| --- | --- |
| Spatial Map and layers | `map-overview-en-dark-1536x960.png`, `map-layers-en-dark-1536x960.png` |
| Selected observation and road | `map-observation-en-dark-1536x960.png`, `map-segment-en-dark-1536x960.png` |
| Geographic records | `map-table-en-dark-1536x960.png` |
| Territorial and segment Risk | `risk-site-en-dark-1536x960.png`, `risk-segment-en-dark-1536x960.png` |
| Site-wide Recommendations and inspection | `recommendations-overview-en-dark-1536x960.png`, `recommendation-inspection-en-dark-1536x960.png` |
| Independent synthetic intervention | `synthetic-intervention-1536x960.png` |
| Genuine project and empty state | `map-genuine-fr-light-1280x720.png`, `risk-genuine-ko-dark-1920x1080.png`, `map-empty-en-dark-1536x960.png` |

**Spatial Map.** `spatial-map-reference-comparison.jpg` pairs the reference and native map. Native styling uses the actual cached vector features, a prominent study boundary and simulation-specific marker colors. The layer manager overlays the map and geographic tables open below it. The reference shows denser road labels and a larger segment photograph. The current view places names and evidence in its inspector and tables.

**Territorial Risk.** `territorial-risk-reference-comparison.jpg` pairs an interactive map and segment-availability distribution with the reference. The reference illustrates site scores and ranks. The native view shows measured coverage and availability at segment scale. The road-segment and observation views retain their separate assessment bounds.

**Recommendations.** `recommendations-reference-comparison.jpg` pairs the native three-pane workspace with the reference. The list groups repeated requests for observations and includes the actual inspections. The inspector shows underlying evidence. Impact predictions, costs and schedules have no source in this project and are absent.

Native verification recorded the transient project-switch busy response and subsequent successful switch, zero horizontal overflow in the captured viewports, and a portable archive restoration with 370 segments, 48 segments with simulated placement coverage, zero confirmed segments and 377 recommendation records. See `native-final.log`, `native-layout.log`, `native-synthetic.log`, `rules-demo.log` and `preservation.log`. Physical DPI and assistive-technology coverage remain open.

## v0.12.5 Home, Project and Media

The full-resolution records are under `artifacts/library-v0.12.5/`. The primary views use an existing offline restoration of Jinju School Safety Simulation. The other projects and synthetic verification use separate project roots.

| View | Capture |
| --- | --- |
| Home with five opened projects and pinned simulation | `home-recent-en-dark-1536x960.png`, `home-pinned-en-dark-1536x960.png` |
| Project overview, study sites and activity | `project-overview-en-dark-1536x960.png`, `project-sites-en-dark-1536x960.png`, `project-activity-en-dark-1536x960.png` |
| Media grid and list | `media-grid-en-dark-1536x960.png`, `media-list-en-dark-1536x960.png` |
| Media information, location and analyses | `media-information-en-dark-1536x960.png`, `media-location-en-dark-1536x960.png`, `media-analyses-en-dark-1536x960.png` |
| Media provenance | `media-provenance-en-dark-1536x960.png` |
| Media batch preparation and synthetic warning | `media-selection-en-dark-1536x960.png`, `synthetic-warning-en-dark-1536x960.png` |
| French light Media and Korean dark Project | `media-fr-light-1280x720.png`, `project-ko-dark-1920x1080.png` |
| Empty and unavailable media, and missing project recovery | `media-empty-en-dark-1536x960.png`, `media-unavailable-en-dark-1536x960.png`, `home-recovery-en-dark-1536x960.png` |

**Home.** `home-reference-comparison.jpg` compares the actual project image, thumbnails and action row. The reference uses more permanent promotional imagery and an engine health card. Detailed diagnostics are secondary in the native app.

**Project.** `project-reference-comparison.jpg` compares the persisted overview. The native app shows source geography and separates completed jobs, distinct analyzed media, confirmed coverage and simulation. Its progression controls use saved counts. Activity follows the overview and also has a tab.

**Media.** `media-reference-comparison.jpg` compares the independently resizable filter, browser and inspector layout. The native app uses actual images, a selection footer and separate assignment and provenance tabs. Capture-date ordering uses inspected EXIF data. The reference shows richer persistent tags and notes.

Native file and folder dialogs were exercised through Windows. The run verified project creation, recent history removal for a moved project, backup, SHA-256 relinking and portable restoration. See `native-picker-resumed.log`, `native-checkpoint.log` and `native-evidence.log`. Explorer-to-app drop, physical DPI and assistive-technology behavior remain open. The [Media library guide](../user-guide/media-library.md) includes the exact manual drop verification.

## v0.12.6 Model Laboratory and Settings

Evidence is local under `artifacts/laboratory-v0.12.6/`. English dark captures use a 1536 × 960 WebView. The French light and Korean dark runs use 1280 × 720 and 1920 × 1080 respectively. The loaded project is the existing geographic simulation.

| Screen | PNG filename before the shared `-en-dark-1536x960.png` suffix |
| --- | --- |
| Model Lab overview and model inspector | `lab-overview`, `lab-model` |
| Training, evaluation and confusion | `lab-training`, `lab-evaluation`, `lab-confusion` |
| Comparison, datasets and experiment | `lab-comparison`, `lab-datasets`, `lab-experiment` |
| Scientific annotations | `lab-annotations` |
| Settings | `settings-general`, `settings-analysis`, `settings-performance`, `settings-storage`, `settings-about` |

Additional captures are `settings-fr-light-1280x720.png` and `lab-ko-dark-1920x1080.png`. The logs are `native.log` and `native-restart.log`.

`model-lab-reference-comparison.jpg` pairs the approved mockup and the native overview. The overview follows the reference's research summary, chart and prediction layout. Evaluation and comparison have their own modes. The preview uses a saved licensed photograph. The reference also shows a denser multi-series and model comparison overview.

`settings-reference-comparison.jpg` pairs the approved mockup and the native General panel. Search, vertically stacked categories and settings cards follow the reference. Settings persist on change. Backup scheduling, synthetic hardware utilization and other unsupported controls are absent. Physical display scaling and owner visual review remain open.

## v0.12.7 coordinated visual review

The local `artifacts/polish-v0.12.7/visual-index.md` links all ten full-resolution captures and three-column sheets. Each sheet shows the approved reference, the latest relevant prior native baseline, then the actual rebuilt Windows app. The approved reference mockups use illustrative values. The native views use saved public media, cached geographic context and recorded scientific results from an isolated simulation copy. Prior baselines vary by milestone and some inspector details differ.

| Capture numbers | Evidence inspected |
| --- | --- |
| 01–03 | Permanent attributed banner, project coverage and next actions, populated media browser. |
| 04–05 | Saved Shibuya scene with overlays and a separate image-plane aggregate. The source playback is independently seekable. |
| 06–08 | Segment assessment availability, offline labels from stored geographic context, explicit simulated placements, site-wide recommendation types and inspection evidence. |
| 09–10 | Scientific training and comparison panels and working Settings. |

The additional captures include empty Media, a marked synthetic recommendation fixture, observation-level risk, the historical comparison workspace, annotation keyboard editing and adjudication, and localized views. Native WebView emulation checked 1280 × 720, 1536 × 960, 1920 × 1080 and 2560 × 1440 with no horizontal document overflow in the selected states. The notes in `final-native.log` record the integrated journey. The corrected focused rerun in `annotations.log` records blind submissions, disagreement, adjudication, exports and reopening. The physical DPI and screen-reader checks remain open.
