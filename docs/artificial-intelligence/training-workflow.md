# YOLO11 research workflow

Hodos uses the optional locked training group on Windows and Linux x64. The development and CI environments can install the core engine without PyTorch. The completed milestone runs are described in the [experiment record](../experiments/yolo11n-pilot.md).

## Setup on Windows

From the repository root:

~~~powershell
node scripts/hodos.mjs environment
node scripts/hodos.mjs setup --training
node scripts/hodos.mjs gpu
node scripts/hodos.mjs research acquire
node scripts/hodos.mjs research prepare coco2017-road-pilot --train 256 --val 128 --seed 42
node scripts/hodos.mjs research validate coco2017-road-pilot
node scripts/hodos.mjs research prepare coco2017-road-main --train 5000 --val 1000 --seed 42
node scripts/hodos.mjs research validate coco2017-road-main
~~~

`prepare` reuses the official annotations and existing source images. It writes a deterministic selection, linked YOLO dataset, and summary. Add `--dry-run` to inspect a selection against already acquired annotation files. Choose a fresh dataset ID to change the source, seed or size. The CUDA and storage checks run before heavy work. Acquisition limits the persistent dataset collection to 15 GiB and checks a 40 GiB free-space floor.

### BDD100K when publisher archives become available

After obtaining the documented 100K stills ZIP and Detection 2020 labels ZIP through an authorized distribution source, supply their local paths:

~~~powershell
node scripts/hodos.mjs research import-bdd data/downloads/bdd100k_images_100k.zip data/downloads/bdd100k_det_20_labels_trainval.zip
node scripts/hodos.mjs research prepare bdd100k-road-pilot --source bdd100k --train 256 --val 128 --dry-run
node scripts/hodos.mjs research prepare bdd100k-road-pilot --source bdd100k --train 256 --val 128
~~~

Import checks the published MD5s and records local SHA-256s. It reads only the documented train and validation annotation files and corresponding image splits. It rejects escaping paths and verifies ZIP entries while extracting. The converter reads actual dimensions, clips supported boxes with a count, excludes unsafe frames with a reason, and retains annotated empty images. A missing label array has unknown coverage.

### Verify initialization and run the reference

Use the publisher checkpoint with the pinned hash:

~~~powershell
New-Item -ItemType Directory -Force artifacts/initialization | Out-Null
curl.exe --fail --location --output artifacts/initialization/yolo11n.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
node scripts/hodos.mjs research register-reference yolo11n 0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1
node scripts/hodos.mjs research evaluate configs/yolo11n-baseline.json yolo11n-upstream
node scripts/hodos.mjs research train configs/yolo11n-pilot.json
node scripts/hodos.mjs research evaluate configs/yolo11n-pilot-eval.json coco2017-yolo11n-pilot
~~~

Use a new experiment ID when recreating a completed run. Pass a separate JSON config with `"initialization": null` to initialize the YOLO11n or YOLO11s architecture randomly. The evaluation pipeline remaps known equivalent prediction classes before matching detections. It rejects a baseline mapping with unrepresented target classes. Run both sides with matching image size, batch and validation split. Exported precision and recall are the evaluator's reported operating point. F1 is derived from those values. Performance timings describe the measured hardware and run.

## Main run and resume

The [Phase D experiment](../experiments/yolo11n-main.md) records the throughput, stability and resume measurements that selected the main preset. The main preset uses the 5,000/857 COCO split, 640 px, batch 16, two workers, FP32 and no image cache. AdamW starts at 0.001 with one warmup epoch and zero bias warmup rate. Classifier transfer preserves the upstream branch weights and selects the output rows by class name.

~~~powershell
node scripts/hodos.mjs research train configs/yolo11n-main.json
~~~

Resume an interrupted main run after at least one complete saved epoch:

~~~powershell
node scripts/hodos.mjs research resume coco2017-yolo11n-main
~~~

Run one CUDA experiment per device at a time. Resume reads the latest recorded `train/weights/resume.pt` and verifies its SHA-256 and the dataset manifest. The per-epoch backup contains optimizer state even when the training framework strips finished weights. Completed runs keep verified best and last checkpoints. A positive `save_period` opts into periodic checkpoints.

Use the experiment registry record and `train/results.csv` to monitor elapsed time, epoch metrics and line-by-line progress in `console.log`. After training, run the comparison on the same COCO validation images and the independent KITTI panel.

~~~powershell
node scripts/hodos.mjs research evaluate configs/yolo11n-main-baseline.json yolo11n-upstream
node scripts/hodos.mjs research evaluate configs/yolo11n-main-eval.json coco2017-yolo11n-main
engine/.venv/Scripts/python.exe -m hodos.independent_eval coco2017-yolo11n-main --device cpu
~~~

## Local records and UI

~~~powershell
node scripts/hodos.mjs research list datasets
node scripts/hodos.mjs research list models
node scripts/hodos.mjs research list experiments
~~~

Portable metadata is under `artifacts/registry/`. Durable console logs, CSV metrics, model weights, confusion matrices, per-class results, resource samples and source snapshots are stored under the experiment output directory. Prepared images live in one canonical source store with hard links in YOLO split directories. Model Lab reads the public subset of those records through the existing authenticated loopback API. The API does not serve private paths, source images or checkpoints.

Ultralytics version and artifact licensing are documented in the [licensing decision](../decisions/0003-licensing.md). Use a registered checkpoint with a verified checksum. Production approval requires main training and separate independent evaluation, and this milestone has no promotion command.

## Tracking and segmentation experiments

Run from the repository root with the locked training environment. Use fresh IDs when repeating completed experiments.

```powershell
engine/.venv/Scripts/python.exe -m hodos.instance_data coco2017-road-mask-pilot --train 256 --val 128
engine/.venv/Scripts/python.exe -m hodos.instance_data coco2017-road-mask-main --train 2400 --val 480
curl.exe --fail --location --output artifacts/initialization/yolo11n-seg.pt https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n-seg.pt
node scripts/hodos.mjs research register-reference yolo11n-seg 55ed65c56c91713d23e8402371c6c49a6fd84f257f7dce452e8d70e41dcbe152
node scripts/hodos.mjs research train configs/yolo11n-seg-pilot.json
node scripts/hodos.mjs research train configs/yolo11n-seg-main.json
node scripts/hodos.mjs research evaluate configs/yolo11n-seg-baseline.json yolo11n-seg-upstream
node scripts/hodos.mjs research evaluate configs/yolo11n-seg-eval.json coco2017-yolo11n-seg-main
engine/.venv/Scripts/python.exe -m hodos.semantic_data
engine/.venv/Scripts/python.exe -m hodos.semantic_training configs/segformer-b0-pilot.json
engine/.venv/Scripts/python.exe -m hodos.semantic_training configs/segformer-b0-main.json
engine/.venv/Scripts/python.exe -m hodos.tracking_eval acquire
engine/.venv/Scripts/python.exe -m hodos.tracking_eval evaluate
```

For a random initialization YOLO11n-seg control, set `initialization` to null and `preserve_classifier` to false in a separate configuration. Use the existing YOLO `research resume <id>` workflow for interrupted instance training. Resume interrupted SegFormer training with `python -m hodos.semantic_training <original-config> --resume`. The last semantic checkpoint includes optimizer state and the best checkpoint includes only the model and identity metadata. Each resumed run checks the saved checksum and original data manifest. See the [measured tracking and segmentation experiments](../experiments/tracking-and-segmentation.md).

## Full-size detector rate control and scene checks

```powershell
node scripts/hodos.mjs research train configs/yolo11n-v05-lower-lr-main.json
node scripts/hodos.mjs research evaluate configs/yolo11n-v05-lower-lr-eval.json coco2017-yolo11n-v05-lower-lr
engine/.venv/Scripts/python.exe tests/scene-real.py --device cpu
```

The real-media check uses the recorded public demonstration checksums. Set `--device cuda` to verify the model adapters on the GPU and `--detector` to select the optional trained detector for the comparison scenes. Keep the CLI results and the native Windows test results as qualitative evidence. See the [detector rate-control report](../experiments/yolo11n-v05-rate-control.md).
