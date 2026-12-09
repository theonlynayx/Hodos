# Engineering journal

## 2026-12-02 Â· Scene understanding

- Started from accepted `0bebc3c` on `dev`. Reuse the local analysis queue, authenticated transport, trained model registry, timestamp reader and display-coordinate conventions.
- Keep milestone acceptance and reproducible checks in the validation reports. This journal records decisions, implementation changes and recoveries that affect future engineering.

## 2026-12-03 Â· Fusion implementation

- Bound adapters to one decoded frame and recorded semantic mask age and failures. Reuse instance detections by default. Reject model, media and timestamp mismatches. Added state-aware overlays and scene export to Analysis Studio.
- Tested a missing instance adapter with a working supplementary detector. The remaining observation stays uncertain. A mobile sequence withheld masks between semantic samples. Rejected a proposed persistent event when a participant lacked a stable track ID.
- Verified Windows native scene inspection, exact-time playback overlays, three checkpoint identities, version 3 export, progress and cancellation on licensed media. Preserved the native export and an overlay screenshot in local verification storage.
- The RTX 5070 rerun checked the new detector's checkpoint in the three-model scene path. It preserved mask age and camera restrictions. The [Phase F report](../validation/phase-f.md) links the training comparison and records the verification commands and retained evidence.

## 2026-12-03 Â· Analytics workspace

- Reused the analysis job index and stored scene JSON. Added one bounded interval calculation for in-app inspection, standalone recalculation and both export formats.
- Coupled passage admission to a continuous tracked observation ending on eligible frame-pair support. Added typed trajectory segments after a serialization fixture exposed differing tuple representations.
- Verified rendering, indicator inspection and export in native Windows WebView2. Kept the screenshot and exports under local verification storage.
- Corrected the MOT17 image archive prefix after the initial alignment check found a different structure in the labels-only archive. Verified frame registration before inference.

## 2026-12-03 Â· Priority and evidence quality

- Reused authenticated result persistence to evaluate configurable SRRI and independent DQI. Created a separate Risk view with support inspection and deterministic export.
- An early analytics v1 artifact lacked explicit class scope. The reader now preserves this legacy state as unknown and withholds class-dependent contributions until the scope is documented. Verified the reading path with a regression fixture.
- The native harness initially tried to serialize a DOM node for a readiness condition. Changed the probe to return a boolean and reran the desktop check.
- The final native run verified revised weights, an unsupported curb indicator, a missing-evidence sensitivity variant, and both export formats. Archived the source-linked result outside temporary profiles.
- Replaced the default colored score meters with a common neutral color and withheld scale display for unsupported indicators.

## 2026-12-03 Â· Geographic studies

- Implemented local geographic persistence, configured provider access, metric area construction and deterministic OSM segmentation.
- Added offline vector display with bundled MapLibre. Verified Windows site confirmation, cached roads, segment and theme selection, illustrative links and geographic export.
- Preserved null segment assessments for unobserved and illustrative locations and retained separate source metadata.

## Phase J · Portable projects

Implemented project-local queue and geographic store selection, versioned SQLite records, checksummed archive packages, online backup and staged restoration. Retained the existing scratch workspace for explicit reuse. The failed first restart fixture exposed a mismatched scene frame identity in synthetic data. The fixture now binds every frame and its source to the same SHA-256 before exercising interrupted result reconciliation. The initial WebView2 test reached the project map before its asynchronous road list loaded. The harness now waits for the selected segment. A follow-up run exposed a race between project closing and read-only catalog requests. Catalog snapshots now synchronize with project activation without treating scratch discovery as active work. The native run and a fresh launch passed after that correction. Acceptance checks are recorded in [Phase J](../validation/phase-j.md).

## Phase K · Evidence inventory and development preparation

The audit reads the registry and preserved score outputs, verifies checkpoint hashes without deserialization, and validates existing dataset manifests. A first audit compared the MOT17 archive digest against its label member. The corrected check verifies the archive bytes and fingerprints the individual label entry for provenance. Prepared a small reproducible MOT17-09 development cohort using official endpoints and a verified annotation archive. See [Phase K](../validation/phase-k.md).

## Phase L · Controlled detector training and replay

The owner's power-mode correction restored the existing RTX 5070 environment. Verified a synchronized CUDA tensor and permitted-media inference before training. The equal-size replacement preserves validation membership and trained with the earlier fixed arguments. A reference NMS timing warning came from the dummy-input warmup. Both incumbent and reference validation scores reproduced the archived values and all 857 samples were captured. Verified the new candidate on CUDA in Windows Analysis Studio, then exercised the end-to-end project and restart regressions. [Acceptance](../validation/phase-l.md)

## Phase M · Instance raster and CUDA verification

Added a bounded row-run raster alongside instance contours and rendered it in Studio. Native WebView2 checked exported grid alignment, overlapping cells and project reopening, and the historical contour-only scene retained its original fingerprint. Four geometry and compatibility fixtures plus one KITTI encoding fixture cover the new paths. See the [acceptance report](../validation/phase-m.md).

## Phase N · Semantic refinement runtime verification

Added verified safetensors encoder transfer and a same-controls class-weighting contrast. Candidate held-out IoU is carried into scene provenance with its scope. Windows verified CUDA semantic rendering, export, scene alignment and project reopening. See the [acceptance report](../validation/phase-n.md).

## Phase O · Tracking replay and native acceptance

Added a frozen box replay and exact source-frame label projection. The native CUDA instance tracking check exported four crossings, two entries and three exits, then verified the preferred optional detector, statistics, Risk, the geographic workflow and project restart. See [Phase O](../validation/phase-o.md).

## Phase P · Annotation workspace

Model Lab now works with project-local, checksum-anchored annotation panels. Two independent submissions and a separate adjudication record preserve revision history. Project archives carry the existing annotation records. The test fixtures are marked synthetic. See the [human guide](../user-guide/annotations.md).

## Product experience · Preparation for v0.11.4-dev

Implemented the priority findings from the 50-capture native audit on the dedicated feature branch. Risk now separates available evidence and weighted contributions from a complete score. Studio keeps progress and cancellation visible and checks a saved media preview against its recorded SHA-256. The annotation canvas supports keyboard positioning and boundary adjustment alongside numeric coordinates. Results, methods and annotations retain their original scientific contracts. See the [remediation register](../validation/product-experience.md) for native comparison evidence, deferred items and acceptance checks.

Validated 126 automated tests and the native Windows workflows. The last full run reached keyboard adjudication before a fixture selected its label before Escape reset the draft form. A focused rerun selected the label after drawing and verified disagreement, adjudication, export and persistence after relaunch. The copied original audit project provided the comparison screenshots.

## v0.12.7 · Coordinated product polish

Read the structured refinement outputs directly to recover size and boundary metrics at their original precision. The lab exposes compact projections of the archived panels and preserves the separation between development and reserved data. Territorial Risk now uses persisted segment availability, recommendation categories and missing indicators. The shared map renders locally stored geographic names. The permanent Home frame comes from the previously acquired Shibuya source and carries visible attribution.
