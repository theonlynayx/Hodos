# Local artifacts

Use protected, backed-up storage for irreplaceable scientific evidence. This directory's working contents are ignored by Git. See the [storage policy](../docs/project/storage-privacy.md).

YOLO11 runs preserve their source snapshots, configuration, metrics, logs, weights and evaluation evidence under `experiments/`, with index records under `registry/`. The analysis engine saves progress in `analysis/jobs.sqlite` and versioned results in `analysis/<job-id>/result.json`.
