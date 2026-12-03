# Roadmap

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
| v1.0.0-rc.1 | Dec 14 | Scientific validation using independent, rights-cleared public road scenes |
| v1.0.0-rc.2 | Dec 15 | Final acceptance |
| v1.0.0 | Dec 16 | Release and university deliverables |

Freeze features on Dec 13. Submit by Dec 17. Verify data and train in parallel with software work. If time or compute is insufficient, propose deferring extra architectures, secondary segmentation, or expanded mobile workflows while retaining trained-model and validation gates.

For v0.8.0-dev, join inspections to explicit road segments and metric school buffers. Store coordinate reference systems, source dates and observation provenance. Preserve partial scores and scenario bounds when displaying results or comparing comparable locations. Continue independently annotated stationary counting and sidewalk relationship verification.

The Jinju school-road case study follows the generic development milestones. Validate explicitly against study-area observations before reporting performance in Jinju.
