# Project format design

A version 1 `project.hodos` JSON manifest identifies a project and references `project.db`. SQLite schema version 2 defines project scientific records. The version 1 archive index describes the payload paths, sizes and checksums. See the [project storage and portability contract](../docs/architecture/projects.md) for directory, migration and archive rules.

Analysis exports use the Pydantic `hodos.detection_types.AnalysisResult` contract. Version 3 adds the typed `hodos.scene_types.SceneResult` and `SceneFrame` evidence. Generate JSON Schema with `python -c "import json; from hodos.detection_types import AnalysisResult; print(json.dumps(AnalysisResult.model_json_schema(), indent=2))"`. See the [scene schemas and alignment rules](../docs/architecture/scene-fusion.md).
Analytics schema version 1 is defined in `engine/src/hodos/analytics.py`. It consumes preserved scene results v3 and exports the source analysis ID, model provenance, counting geometry, coverage, indicators and visual series. See the [analytics contract](../docs/architecture/analytics.md).
Assessment schema version 1 is defined by `hodos.assessment.Assessment` and consumes analytics v1. The [assessment contract](../docs/architecture/assessment.md) covers reproducible configurations, scores, bounds and support references.
Geographic schema version 1 includes sites, network revisions, segments, observation associations, segment assessments, comparisons and WGS84 exports. Definitions are in `hodos.geography` and `hodos.geo_assessment`. See the [geographic contract](../docs/architecture/geography.md).

Recommendation methodology version `hodos-recommendations-v1` uses `hodos.recommendations.Recommendation`. Records preserve scoped evidence references, SRRI bounds, independent DQI components and missingness. See the [rules](../docs/scientific-methodology/recommendations.md).
