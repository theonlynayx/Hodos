# Intervention recommendation screening

The `hodos-recommendations-v1` rules use saved analytics and SRRI/DQI assessments on a chosen site, network snapshot and road segment. Hodos uses the existing geographic eligibility policy for confirmed manual and reviewed metadata associations, de-duplicates equivalent source media, and reports comparability, coverage and missing evidence. Illustrative geographic links never contribute to a local recommendation trigger.

| Rule | Trigger | Action class |
| --- | --- | --- |
| `collect_observations` | No eligible confirmed observation | Further study |
| `sidewalk_continuity` | Apparent continuity below 0.65 during eligible intervals | Inspection |
| `path_obstruction` | Positive count of possible obstruction events | Inspection |
| `cohabitation` | Positive time during which tracked pedestrians and vehicles shared a configured region | Inspection |
| `traffic_exposure` | Supported motor flow of at least 10 passages per eligible minute | Further study |
| `crossing_inspection` | Positive pedestrian flow on the selected counting line | Inspection |
| `visibility_review` | Human-referenced ordinal visibility constraint of at least level 1 | Candidate intervention review |
| `data_quality` | Incomplete segment evidence, incomplete DQI or flagged quality limitations | Further study |

The 0.65 continuity and 10 passages/minute thresholds are experimental screening settings. They have no regulatory interpretation. Candidate support for visibility review requires severity level 2 among the triggering observations and complete compatible segment evidence. Other qualifying visibility cases remain uncertain candidates. Follow-up actions include observation, inspection, sight-distance measurement and professional review.

Every record carries the rule and version, immutable source assessment and observation references, contributing indicator values and states, SRRI bounds, independent DQI components, geographic provenance, limitations and the suggested action. The rules preserve missingness and do not infer physical absence from a missed detection or an absent map tag. The software never derives construction specifications or an obligation to intervene from an SRRI value.
