# Roadmap

## Release closeout

The core product scope is frozen.

| Milestone | Actual status |
| --- | --- |
| v0.12 product redesign | Completed with reservations |
| v1.0.0-rc.1 | Accepted locally, December 10 |
| v1.0.0-rc.2 | Windows installation verified, December 10 |
| v1.0.0 | Pending publication preparation |
| University submission | December 17, 2026 |

Remaining work focuses on documentation, distribution preparation, the academic presentation and publication.

Independent human validation and actual Jinju field observations remain research limitations rather than completed release claims.

No post-semester feature development or maintenance commitment has been established.

## Historical development roadmap

The following section preserves the original planning targets. Consult STATUS.md for actual outcomes.

Dates are in December 2026, Korea time. Track actual outcomes in [STATUS.md](STATUS.md).

| Milestone | Target | Scope |
| --- | --- | --- |
| v0.0.0-dev | Dec 2 | Project definition |
| v0.1.0-dev | Dec 3 | Foundation |
| v0.2.0-dev | Dec 4 | Dataset and training pipeline, with COCO fallback and a measured CUDA pilot |
| v0.3.0-dev | Dec 5 | YOLO11 tuning, real main training and evaluation, independent public test data, and native desktop image and video detection |
| v0.4.0-dev | Dec 6 | ByteTrack, fixed-camera counts, trained YOLO11n-seg and SegFormer B0, and Windows overlays |
| v0.5.0-dev | Dec 7–8 | Scene fusion with source/time alignment, evidence coverage, and uncertainty propagation |
| v0.6.0-dev | Dec 9 | Traffic and infrastructure analytics with scene evidence and observation coverage |
| v0.7.0-dev | Dec 10 | Risk assessment |
| v0.8.0-dev | Dec 11 | GIS |
| v0.9.0-dev | Dec 12–13 | Full integration |
| v0.10.0-dev | Before refinement | Scientific audit and dataset preparation |
| v0.10.1-dev | After audit | YOLO11n object detection refinement |
| v0.10.2-dev | After detection | [Instance segmentation refinement accepted](docs/validation/phase-m.md) |
| v0.10.3-dev | After instance segmentation | [Infrastructure segmentation refinement accepted](docs/validation/phase-n.md) |
| v0.10.4-dev | Before release candidates | [ByteTrack refinement accepted](docs/validation/phase-o.md) |
| v0.11.0-dev | Before independent scoring | [Scientific annotation foundation accepted](docs/validation/phase-p.md) |
| v1.0.0-rc.1 | Dec 14 | Scientific validation using independent, rights-cleared public road scenes |
| v1.0.0-rc.2 | Dec 15 | Final acceptance |
| v1.0.0 | Dec 16 | Release and university deliverables |

Freeze features on Dec 13. Submit by Dec 17. Verify data and train in parallel with software work. If time or compute is insufficient, propose deferring extra architectures, secondary segmentation, or expanded mobile workflows while retaining trained-model and validation gates.

The v0.12 redesign follows the [execution ledger](docs/development/v012-ledger.md). The immediate deliverable is the native university demonstration. Independent confirmation and the scientific release remain separate evidence gates.

v0.9.0-dev integrated saved scenes, geographic evidence and assessment in portable projects. See the [Phase J acceptance](docs/validation/phase-j.md). The [controlled refinement plan](docs/experiments/refinement-plan.md) defines the next detection, segmentation and tracking experiments. Acquisition and confirmation stages depend on rights, annotation coverage and measured resource budgets.

The Jinju school-road case study follows the generic development milestones. Validate explicitly against study-area observations before reporting performance in Jinju.

For v0.10.3-dev, preserve the frozen KITTI holdout and test sidewalk-versus-road separation first. Compare sidewalk IoU and directional boundary error against the road IoU guardrail. Add thin curbs or markings only when compatible, independently annotated geometry supports a separate evaluation.

For v0.10.4-dev, hold both perception sources and the line geometry fixed during ByteTrack development. Use stationary MOT17-09 to examine ID switches and passage errors, preserve MOT17-04 for locked confirmation, and add independently reviewed, camera-separated road clips before broadening counting or pedestrian-surface claims.

For the release candidate, prioritize independently reviewed pedestrian-to-surface associations and camera-separated stationary passage validation. Keep the [final evidence protocol](docs/experiments/refinement-cycle.md) separate from the exploratory tracking and segmentation cohorts.

Before final confirmation, recruit the human reviewers, review the pilot, complete the minimum camera and event support, and seal the annotation references. The [annotation protocol](docs/scientific-methodology/annotation-validation.md) fixes the comparisons and acceptance margins before model scoring. The academic submission target remains Dec 17 in Korea time.
