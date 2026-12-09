# Model Lab

Use **Overview** to identify the checkpoints used by Analysis Studio. The three neural models remain experimental. ByteTrack is a classical tracker and uses the existing tracking configuration. The example photograph shows saved predictions from a rights-documented source. Use the overlay control to inspect the original image.

**Models** lets you search the catalogue and filter by architecture, task, operational role, training or evaluation status, and dataset. Select a record to see the checkpoint origin, available training configuration, license, limitations, and SHA-256. The inspector links related datasets and experiments.

**Experiments** shows the recorded configuration, epoch samples, and metrics. Select a training series and hover a point for its epoch and value. Gaps in epoch records remain visible. **Evaluation** shows the dataset and protocol where recorded. Structured data supports numerical tables and confusion matrices. Saved precision–recall figures retain their original pixels and filenames. The road and sidewalk confusion and the ByteTrack development and confirmation panels have separate evidence sections.

**Comparison** only calculates differences when two saved evaluations share their architecture, dataset, manifest, evaluation grid, and protocol. Absolute changes use right minus left. Relative changes divide by the left value and stay unavailable when it is zero. Review per-class changes and the associated research journal alongside any aggregate change. See the [scientific artifact inventory](../development/v012-scientific-artifacts.md) for evidence coverage and selection decisions.

Use **Matched historical evaluations** for the controlled comparisons archived separately from the registry. Choose a panel and two arms. Development and confirmation stay separate. Open the source disclosure for the exact local JSON record. Training charts let you show and hide related loss or performance series on the same epoch axis.

**Annotations** opens the existing project-based scientific annotation workflows. The annotation [verification procedure](annotations.md) governs review and evidence status. **Local engine** shows actual CUDA and local engine diagnostics.
