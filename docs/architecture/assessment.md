# Assessment result schema

The Risk workspace posts a bounded configuration and optional saved job IDs to POST /v1/analysis/{id}/assessment. The authenticated loopback API loads the existing stored scene result and recalculates analytics. It invokes no inference. Pass csv=true for a CSV representation of the same deterministic assessment. GET /v1/assessment-method supplies the default configuration and versioned registry.

Schema version 1 includes hashes of canonical analytics inputs, methodology and configuration, source IDs, camera mode, counting line, numeric or partial SRRI and DQI, contributing weights and points, input states, raw values, evidence IDs, eligible coverage, model versions and checkpoint hashes, supporting notes, assumptions, and scenario comparisons. The assessment ID derives from source and configuration fingerprints. CSV includes JSON detail cells for aggregate, indicator, quality, scenario and provenance rows. Preserve the analytics and scene exports to resolve observation references. Compare actual numeric SRRI values only under the same applicable source and methodology conventions.

For offline recalculation use the locked environment.

```powershell
engine/.venv/Scripts/python.exe -m hodos.assessment saved-analytics.json assessment.json
engine/.venv/Scripts/python.exe -m hodos.assessment saved-analytics.json assessment.csv --config configuration.json
```

The optional repeatable --compare parameter accepts another saved analytics file. Configuration may provide scene-specific comparison visibility evidence. The method records limited scope and leaves GIS, geographic layouts and recommendations for future milestones. See the [score methodology and registry](../scientific-methodology/assessment.md).
