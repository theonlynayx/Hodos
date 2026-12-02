# AI strategy

Use YOLO11n detection first. Study YOLO11n-seg only for segmentation that improves a research indicator. Evaluate SegFormer B0 or another justified compact semantic model for static scene classes. YOLO11s is a later comparison if time and storage allow. ByteTrack may serve as an untrained tracking algorithm.

The implemented [YOLO11 research workflow](training-workflow.md) produced a [CUDA pilot checkpoint](yolo11n-pilot.md). It is eligible for engineering evaluation. Independent validation remains a production gate.

Production eligibility requires a Hodos-trained or fine-tuned checkpoint, a reproducible run record, data and weight provenance, documented licensing, and validation on an independent sample. Baselines use a separate designation. Load serialized weights only from sources the operator has explicitly trusted and verified.

Start with 640 px inputs, fixed seeds, early stopping and mixed precision after compatibility testing. Estimate run time from a measured smoke run. Plan real data and independent Jinju observations using the [acquisition guide](../datasets/index.md). Record model behavior in a [model card](model-card.md).
