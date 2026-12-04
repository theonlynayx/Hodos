# Phase L · YOLO11 object detection refinement

| Gate | State | Evidence |
| --- | --- | --- |
| A · CUDA readiness | PASS | PyTorch 2.8.0+cu128 on Python 3.12.14 synchronized a tensor operation on the RTX 5070 Laptop GPU. The incumbent completed a real CUDA image analysis with seven detections. |
| B · Dataset refinement | PASS | The deterministic 450-image replacement preserves 5,000 training and 857 identical validation images. Verified manifests, rights, class and size statistics, exact identity and perceptual separation. |
| C · Controlled training | PASS | Actual FP32 CUDA run completed at the prescribed early stopping limit. 27 epochs, 2,187 optimizer updates, changed parameters, verified best/last checkpoints, and a successful reload. |
| D · Scientific evaluation | PASS | Three comparable COCO runs, per-class and size diagnostics, operating-point and failure analysis, and a sealed KITTI comparison. Negative selection result. The previous preference was retained. |
| E · Engineering | PASS | 94 Python, eight frontend and two Rust tests, static checks, build and MkDocs strict. Native candidate CUDA inference, CPU video, tracking, scene fusion, Analytics, Risk and project portability passed. A fresh WebView2 process reopened the restored project. |

The dedicated GPU was visible after the owner changed the laptop power mode. Windows reported NVIDIA driver 621.47 and 7,891 MiB free of 8,151 MiB before the run. PyTorch 2.8.0+cu128 and Ultralytics 8.3.252 match the locked training environment. A synchronized tensor check returned 14. The CUDA inference record is protected under `artifacts/refinement/v0.10.1/cuda-smoke.json`.

Run `python -m hodos.detection_refinement_data` to verify or prepare the authorized subset. The training command is `python -m hodos research train configs/yolo11n-v0101-enriched.json`. Run the individual frozen captures with `python -m hodos.detection_refinement_eval run --model MODEL_ID`, then the `baseline` and `compare` modes. The separate `python -m hodos.detection_refinement_confirm` command consumes the sealed development decision for KITTI. See the [controlled contrast](../experiments/yolo11n-v0101-enrichment.md).

Protected evidence includes the candidate and incumbent standalone captures, fixed-point intervals, the immutable confirmation lock, checksums and the native WebView2 captures. The desktop exported nine detections on the licensed Paris still using the candidate on CUDA.
