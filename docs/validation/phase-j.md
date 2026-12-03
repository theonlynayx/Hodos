# Phase J Â· Portable projects and integrated assessment

## Acceptance record

| Gate | Status | Evidence |
| --- | --- | --- |
| A · Project lifecycle | PASS | Native project creation, metadata save, close, relocation and reopening preserved the project and analysis identities. The v1 fixture migrated to v2 with a verified pre-migration SQLite snapshot. Integrity and orphaned-reference tests passed. |
| B · Portability and recovery | PASS | Native portable import retained the scene and flagged its external media as missing. Native backup restoration retained a verified link. A forcibly terminated worker fixture left a published scene that recovered as interrupted on startup. Archive path and checksum rejection tests passed. |
| C · Recommendations | PASS | Integrated fixtures exercised all eight rule families, evidence linkage, missing-data behavior and equivalent-media de-duplication. The native Jinju geometry demonstration generated a data-collection action on the selected unobserved segment. |
| D · Native integration | PASS | Two Windows Tauri/WebView2 processes verified the multilingual project context, licensed media import, analysis history, Analytics, Risk, MapLibre, recommendation screening, JSON/CSV/Markdown downloads, relinking, portability, backup restore and automatic reopening. |
| E · Engineering and documentation | PASS | 88 Python, eight frontend and two Rust tests. Static checks, native build and strict MkDocs passed. Protected runtime evidence includes the report exports and screenshots. |

## Observed in the native run

The reused 14-second Shibuya clip is a CC BY 2.0 excerpt by Emran Kassim. Its SHA-256 is `872210bb3bd71b9a332abcc48f374633c71ad77c3878ed026e2b3189999d24bf`. The native harness ran the trained Hodos scene pipeline and adopted the resulting CPU analysis `bc1084b3c16647d58296506ed7a7bcca` into the project. Its primary model was `coco2017-yolo11n-seg-main`, SHA-256 `89c0ba13e1fbc8f7e1142c014bbfb801168f449df3efa84062be4ec766dd90e2`. [Wikimedia Commons source](https://commons.wikimedia.org/wiki/File:Shibuya_Crossing.ogv)

The already verified network snapshot `316c4ed83e1239cea2b27c57f46e65f0` supplied 482 clipped road segments around Jinju Elementary School. The analysis produced a clip-level partial SRRI interval of 21.16–66.16 and a partial independent DQI. The project linked the clip as illustrative. The selected OSM way 277261563 retained null segment SRRI and generated `collect_observations` with `insufficient_evidence` and `no_confirmed_observation`. The report configuration ID was `0f4fa792d17fc15aa549faa4606a907aa2d47ff6054a2361311cad66ac29ba0c`.

Protected records are in `artifacts/projects/verification/native/`. The runtime and restart summaries identify the processes. The directory includes project history, media, recommendation, map and restarted analysis screenshots, the three report formats, and a SHA-256 inventory. Approximately 102 GiB remained free. There was no additional model training during this milestone.

## Reproduction

Run `engine/.venv/Scripts/python.exe -m pytest engine/tests/test_projects.py -q` for the focused persistence and science checks. Run `node scripts/hodos.mjs check` for the complete static checks, regressions, Windows build and strict documentation build. Run `node tests/desktop-runtime.mjs` in a Windows desktop session with the qualified local checkpoints, public demonstration media and cached geographic evidence. The native harness produces a restart input path under its runtime profile. Set `HODOS_NATIVE_PROJECT_RESTART` to that file and rerun the native harness to check project auto-reopen in a fresh desktop process.

The real public demonstration clip is explicitly illustrative when displayed with cached Jinju geometry. The demonstration exercises the application workflow and retention of missing geographic evidence. The automated rule fixtures are synthetic and provide reproducible coverage for supported, uncertain, incomplete and unsupported conditions.
