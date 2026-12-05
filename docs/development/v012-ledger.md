# v0.12 product redesign execution ledger

Started 4 December 2026. Latest verification 5 December 2026. Branch: `feature/v0.12-product-redesign`. Starting commit: `36780e9`. The integrated v0.11.0-dev development baseline has 126 passing tests. Feature freeze is 13 December and academic submission is 17 December, Korea time.

## Current work

Milestone 0 establishes a compact shell, component conventions and project context while preserving all ten workspaces. The initial implementation removes decorative Home artwork, adds a workspace skip link and common title, notice and empty states, and uses shared control dimensions. The shell owns media, scene and map selections. A lifecycle change clears them by project path. A refresh that began before a lifecycle change cannot reapply stale project state. Analytics and Risk revalidate the selected scene against the current project before using it.

The product already has reusable panels, icon actions, upload and progress states, verified media restoration, Tauri selection boundaries, MapLibre controls, preview overlays and scientific tables. There is no router or external state store to replace. Workspace-local data requests keep their existing responsibilities. The redesign uses those components and retains the loopback engine and result contracts.

## Milestones

| Milestone | Scope | State |
|---|---|---|
| 0 | Shell, design system and project context | Shell verified. Component coverage conditional |
| 1 | Home, recent history and project selection | Native manifest picker and history verified. Demonstration entry and remaining acceptance pending |
| 2 | Multimedia library and import | Native multi-file picker, image/video thumbnails and video preview passed. Folder and desktop drop round trips remain open |
| 3 | Studio, presets and workflow orchestration | Native project image/video selection and CUDA scene-to-assessment passed. Post-processing across redirects and batch inference are pending |
| 4 | Analytics and Risk | Initial observation summary, eligible-passage timeline and scenario bars implemented. Broader design and evidence navigation pending |
| 5 | Geocoding and GIS | Keyed legend implemented. Provider selection and surrounding/offline map data pending |
| 6 | Site-wide recommendations | Pending |
| 7 | Model Lab | Pending |
| 8 | Settings and diagnostics | Pending |
| 9 | Rights-cleared Jinju demonstration | Pending. Local-media identity, rights and coverage require evidence |
| 10 | Native product acceptance and demonstration package | Pending |

## Resumption

Keep original scientific output and evidence outside Git. Use `artifacts/v012-redesign/` for isolated native runs and screenshots. Resume with native folder and Explorer drag-and-drop acceptance, durable Stage orchestration across workspace changes, and complete project recovery/export coverage. Select an authorized geocoding and geographic context provider under its published terms before attempting live searches. Keep the study-area data and contextual basemap separate. Keep provider research and rights decisions tied to the later GIS and demonstration milestones.

## Milestone 0 evidence

- A, functional: conditional pass. Shell navigation, shared titles, notices, empty states, buttons, focus and project selections work. Shared thumbnail, resizable inspector, tab, dialog and context-menu coverage still needs representative implementations in the relevant workflows. A local milestone tag is withheld until the functional requirement is complete.
- B, native: pass for the exercised shell. The actual Windows executable opened the copied audit project, restored a saved preview and overlays, rendered Analytics, Risk and the map, and carried a road segment to Recommendations. The isolated run sampled dark English and light Korean, with French as the initial locale.
- C, scientific integrity: pass for the unchanged engine and saved-result comparison. The same audit scene reported 55% available SRRI weight, separate 83.33% DQI weight, and missing dimensions stayed unavailable. No model inference or training was needed for this comparison.
- D, engineering: 110 engine tests and 16 desktop tests passed. Prettier, ESLint, TypeScript, Vite and the embedded Windows build passed. Rust code was unchanged.
- E, documentation: strict MkDocs passed. Native evidence is in `artifacts/v012-redesign/native-shell-confirmed.log` and `artifacts/v012-redesign/screenshots/milestone-0/`. The persistent ledger lists the outstanding gates.

## Project and multimedia work

- The catalogue migration adds a persisted pin flag without changing project manifests or project databases. The main list filters missing locations and provides a separate recovery list. Clear unpinned history affects catalogue entries only.
- The Windows picker returns selected filesystem paths to the existing validated engine routes. It uses typed Common Item Dialog modes and the Windows shell without a generic executable or filesystem command. Native manifest selection opened the isolated project and pinning persisted in the catalogue. In `artifacts/v012-redesign/native-picker-1.log`, both checks passed. Folder creation, archive selection and report destination controls exist. Their complete native round trip remains pending. [Windows Common Item Dialog](https://learn.microsoft.com/en-us/windows/win32/shell/common-file-dialog)
- The Media library accepts native multi-file selection, folder enumeration and WebView drag events. It uses per-file progress with duplicate and error counts. Image and first-frame video thumbnails are cached under the disposable engine cache. Source notes can be edited after import. Available media metadata is recorded at inspection time without treating container or EXIF metadata as geographic validation.
- Studio has a searchable project media selector with previews and completion status. Its zoom controls maintain one coordinate space for the preview and overlays. The opt-in downstream step calls the existing assessment route to generate and persist its source analytics and SRRI/DQI with the established default configuration. This step is scoped to the running Studio instance. A durable orchestration queue, batch inference and site-wide geographic processing remain pending.
- The native Explorer drag-and-drop round trip and provenance-aware geographic association require further work. Batch removal rejects media referenced by analyses or annotations and keeps original and embedded files on disk. The demonstration entry remains pending until a verified project can be supplied. No redesign tag or commit has been created while mandatory gates remain open.

## Verification on 5 December

- Native project opening and pinning passed with the isolated copy. The multi-file dialog opened an existing licensed photo and video and both thumbnails loaded. Video preview played from the same verified project asset.
- The initial CUDA smoke timed out with an in-progress model cold start while other checks were running. A retry reached a project navigation race in the test fixture. The final rerun waited for the visible Project workspace, then verified photo selection, actual RTX 5070 scene inference and both saved downstream products. Its evidence is `artifacts/v012-redesign/native-studio-workflow-final.log` with captures under `screenshots/milestone-3/`. The demo media used here establishes application behavior only.
- The latest engine regression count is 113 and Rust count is 2. Frontend tests cover scene context, recent projects and passage timeline unavailable states. Strict docs continue to pass.
- The current checkout remains on the feature branch and `dev` remains at `36780e9`. Integration and local milestone tags remain pending full mandatory acceptance.

The latest aggregate result is **133 automated tests** (113 engine, 18 desktop, 2 Rust). Ruff, Pyright, TypeScript, ESLint, Prettier, Rust checks, the Vite and embedded Windows builds, and strict MkDocs passed. The latest native saved-project smoke also passed with the timeline, assessment and keyed map legend. See `artifacts/v012-redesign/native-final.log` and the local screenshot index. Sustained CUDA loads, actual screen-reader operation and physical per-monitor DPI remain unverified.

Geocoding remains on the existing explicit configuration path. Provider selection must satisfy attribution, privacy, rate limits, endpoint switching and caching. The shared public Nominatim instance has use restrictions and was not selected as a default. [Nominatim policy](https://operations.osmfoundation.org/policies/nominatim/)
