# v0.12.4 recommendation and lifecycle diagnostic

A read-only reevaluation of the original Jinju simulation reproduced 106 media, 106 analyses, 64 simulated placements, zero confirmed observations and 370 road segments. Forty-eight segments have partial assessment bounds. The other 322 are unobserved. The screen produced 377 records, with 372 further-study items, five inspections and zero intervention candidates.

| Rule | Input and threshold | Missing or insufficient evidence | Simulation outcome |
| --- | --- | --- | ---: |
| `collect_observations` | No policy-eligible association after source deduplication | Emits a collection request. An unlinked segment remains unavailable. | 322 |
| `sidewalk_continuity` | Observed or uncertain continuity, positive eligible seconds, recorded fraction below 0.65 | No inspection on missing, unsupported, zero eligible time or fraction at or above the boundary. | 0 |
| `path_obstruction` | Observed or uncertain possible-obstruction count above zero with positive eligible seconds | No inspection for missing, unsupported or zero count or exposure. | 3 |
| `cohabitation` | Observed or uncertain shared-region occupancy above zero with positive eligible seconds | No inspection for missing, unsupported or zero time. | 1 |
| `traffic_exposure` | Included normalized motor-flow input and raw flow at least 10 passages per eligible minute | If the assessment lacks a usable score or raw value, the rule skips the record. | 2 |
| `crossing_inspection` | Included normalized pedestrian-flow input and positive raw flow from the selected line | A missing contribution or a measured zero produces no inspection. | 1 |
| `visibility_review` | Included human-referenced ordinal visibility constraint of at least 1 | Manual evidence is required. Severity 2 for all triggers and complete compatible SRRI allow supported-candidate status. Simulation forces uncertain-candidate status. | 0 |
| `data_quality` | Segment assessment is incomplete, DQI is incomplete, or an observation carries the assessment's low-quality flag | Emits further study for available but limited evidence. Segments with no supported observation use the collection rule. | 48 |

The three analytics-driven inspections accept uncertainty and require a positive eligible denominator. The two flow rules use existing assessment coverage and counting-line safeguards. There is no separate DQI threshold for creating a visibility review record. The rules classify a reviewed visibility candidate as supported only when its segment evidence meets the defined completeness condition. Incompatible histories carry no pooled values or segment bounds and cannot yield supported-candidate status.

All 64 placements have an unknown visibility contribution and zero contain a reviewed visibility input. This explains the absence of intervention candidates. Simulation provenance affects the candidate state if a trigger exists. Thresholds and methodology remain as implemented.

Controlled recommendation regressions exercise all eight rules, positive triggers, exact numeric boundaries, missing inputs, low-quality evidence, incompatible evidence and simulation provenance. The separate synthetic project is marked in its title and source evidence. It is excluded from the simulation and research projects.

## Project switching

The authenticated engine counts scoped geography, analysis and current-project requests and releases each operation in a `finally` block. Recommendations initially reads geography and project records. A switch while those requests or an active analysis are in progress can safely return `project_busy`. The Home recent-project action now shows the existing localized busy message. Switching retains the old project until the engine accepts the new project. Regressions cover release on normal completion and raised exceptions.
