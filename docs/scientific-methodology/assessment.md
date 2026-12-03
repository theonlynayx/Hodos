# Experimental intervention priority and evidence quality

SRRI orders investigation priorities within comparable assessments. It does not estimate accident probability or frequency, establish legal status, certify a safety audit, or replace professional inspection. DQI separately summarizes evidence properties. Neither index establishes real-world safety.

## Literature review

| Primary source | Methodological relevance and Hodos use |
| --- | --- |
| [OECD, EU and EC-JRC, Handbook on Constructing Composite Indicators, 22 August 2008](https://doi.org/10.1787/9789264043466-en) | Reviewed the construction sequence and sections on missingness, normalization, weighting, compensability, uncertainty and rank sensitivity. Adopt the sequence of documenting choices and testing alternatives. Adapt sensitivity analysis to deterministic one-factor scenarios. Do not infer uncertainty distributions from the demonstration clips. |
| [World Health Organization, Pedestrian Safety, second edition, 2023](https://www.who.int/publications/b/65858) | Road access, pedestrian exposure, sidewalks and separation motivate examining traffic exposure separately from infrastructure. Its engineering guidance does not calibrate Hodos image proxies. |
| [iRAP, Star Rating for Schools, methodology overview, undated](https://starratingforschools.org/how-to/) | The framework motivates inspection around school routes and illustrates the need for a structured inventory of safety features. Hodos uses different inputs, assumptions and outputs. No iRAP rating or accreditation is conveyed. |
| [FHWA, Systemwide Safety Risk Assessment How-To Guide, report FHWA-SA-24-042](https://highways.fhwa.dot.gov/sites/fhwa.dot.gov/files/2024-10/Systemwide%20Risk%20Assessment%20How-To%20Guide.pdf) | Separates systemic factors and potential prioritization. Notes how high-volume weighting and scarce bicycle or pedestrian volume can bias treatment. Supports explicit exposure and a conservative missingness policy. |
| [Douglas Gettman, Lili Pu, Tarek Sayed and Steve Shelby, FHWA SSAM final report, June 2008](https://www.fhwa.dot.gov/publications/research/safety/08051/) | TTC and PET are trajectory-based surrogate measures with distinct definitions. Hodos uses apparent simultaneous scene observations and withholds TTC, PET and predicted crashes. |
| [Vatsalya Sohu and Xiaotong Zhang, ITF/OECD, Using Safety Performance Indicators to Improve Road Safety: The Case of Korea, December 2023](https://itf-oecd.org/using-safety-performance-indicators-improve-road-safety-case-korea) and [KoROAD, TAAS, undated](https://taas.koroad.or.kr/) | Distinguish exposure and performance monitoring from reported crash records. These sources define a future context for Korean research. |
| [Hong Jin Ku, Jin-Hwan Kim, Young June Choe, Seung Ah Choe and Mark R Zonfrillo, Korean school-zone interrupted time-series study, 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11099565/) | Uses population-level observed outcomes from national police data for a different question. Its study design emphasizes that a causal or local effectiveness claim requires separate evidence. |

The five operational inputs, thresholds, weights, manual categories, DQI mapping and scenario magnitudes are original Hodos research assumptions. They are intended to make the experiment inspectable and were not fitted to the demo clips. We considered mean imputation and weight renormalization but both could hide missing infrastructure. We considered geometric means and noncompensatory vetoes. A geometric mean behaves poorly with meaningful zero values, and veto rules would need strength-of-evidence and field thresholds that remain unvalidated. Weighted addition keeps contributions explicit. It is compensatory, so strong performance in one dimension can offset a weak dimension. Inspect component scores as well as a total.

## Registry and default normalization

The API exposes the machine-readable registry and default configuration at GET /v1/assessment-method. All modeled inputs below use the v1 analytics contract. Coverage means the input indicator's eligible fraction and is separate from the minimum duration or mask count. Time gates use the reported eligible seconds. The tests verify dimensions and totals on 0–100 scales.

| ID and dimension | Input, support and default scale | Eligibility and scope |
| --- | --- | --- |
| motor_flow · T | Sum both vehicle rates on one line, passages/min, increasing linear 0–30 | Fixed view, at least 10 eligible seconds and coverage 0.50 in both directions. Complete car, bus, truck and motorcycle scope. Uses the instance object source and ByteTrack. |
| pedestrian_flow · T | Sum both pedestrian rates on the same line, passages/min, increasing linear 0–15 | Same time and tracking rules, with person or pedestrian class. Exposure context, not a population rate. |
| sidewalk_continuity · I | Mean fraction of usable rows conditional on visible predicted sidewalk, decreasing linear 0–1 | Fixed view, coverage 0.10 and at least three eligible fresh masks. Uses semantic sidewalk pixels. Apparent image continuity is sensitive to perspective. Non-detection preserves missingness. |
| visibility_constraint · E | Human review ordinal 0, 1, 2 maps to 0, 50, 100 | Reviewed approach and source reference required. Categories mean no apparent constraint in the reviewed view, intermittent constraint, persistent constraint. A saved clip with no review leaves E missing. Physical sight distance requires field evidence. |
| pedestrian_road_occupancy · C | Apparent pedestrian road object-seconds / eligible second, increasing knots (0,0), (0.25,50), (1,100) | Fixed view, at least 5 eligible seconds and coverage 0.50. Requires person, apparent road, tracking and semantic evidence. A value measures supported image relationships. |
| crosswalk, curb, barrier · I | Unsupported class, no score or aggregation weight | Separate inventory required. An unsupported class never counts as absent. |

Use one explicitly selected counting line, or select the only configured line automatically. Retain the original indicator states, evidence IDs, numerator and denominator. Weight only inputs with numeric observed or uncertain evidence and enough support. Early v1 analytics without class filter metadata can be read, but class-dependent estimates lack verified scope. The line rates indicate traffic exposure; C measures a specific relationship rather than a second pedestrian flow. Keep heavy-vehicle share, bicycle flows, co-occupancy, obstruction and sidewalk separation as contextual analytics. Adding several related measures without testing redundancy could double-count the same scene evidence. E uses a documented review rather than recycling mean occupancy.

Bounded linear maps an interval to 0–100 with endpoint clipping. Reference-based maps zero to zero and the declared positive reference to 100. Piecewise linear interpolates monotone knots with clipped endpoints. Categorical maps exact codes only; an unknown category remains unavailable. An inverse scale applies only when the registry defines a decreasing contribution. Overrides record origin and require a citation string for literature-backed inputs. They remain the analyst's configuration.

## Aggregation, missingness and sensitivity

T combines motor and pedestrian scores with weights 0.60 and 0.40. This scenario gives slight emphasis to motor-vehicle traffic as the source of exposure while retaining pedestrian activity. I, E and C each use one scored indicator. Default SRRI is 0.25T + 0.30I + 0.20E + 0.25C, the project baseline with slightly higher weight on infrastructure and lower weight on environmental review. Require both the dimension weights and the weights within each dimension to sum to one. An explicit zero weight excludes an input. Missing inputs retain their original weights. Let K be the sum of supported weighted points and A the supported weight. The lower bound is K and the upper bound is K + 100(1 − A). The complete value is available only when all positive-weight inputs are eligible. With partial support report K, A and both bounds. With no support retain the full 0–100 scenario range. A conditional scenario adds 100(1 − A)q with an explicit q, 0.5 by default. These are assumption bounds, with no sampling or statistical confidence interpretation.

One-factor variants shift 20% of dimension weight toward traffic or 20% of T weight toward pedestrian flow, expand the motor reference by 25% (or contract categorical scores by 20%), raise each modeled coverage threshold by 0.20 with clipping, and evaluate q at zero and one. They preserve scenario settings, conditional deltas, complete deltas where available, and dimension and indicator contribution changes. Comparisons require complete stationary outputs with equivalent model checkpoints, sampling and class scope. Where visibility carries weight, each scene requires its own reference. The ranks use shared settings and competition ranks for ties. Confirm comparability of observation periods and geometry before interpretation. Stability across these perturbations does not establish empirical correctness.

## Independent DQI

DQI uses six configurable component weights, equal by default. Apply the same explicit missing bound arithmetic to quality alone using q = 0.5 for illustration. Preserve null DQI when a component with positive weight is unavailable.

| Component | 0–100 definition |
| --- | --- |
| Temporal coverage | 100 × usable object seconds / analyzed span. Inspect each model-derived input's coverage separately. |
| Completeness | 100 × eligible scored input count / active input count. Uses counts, not SRRI weights or scores. |
| Model applicability | Expected roles have registered provenance (100) or are absent (0). Unknown when the method requires no model. Role presence is not benchmark accuracy. |
| Validation evidence | A source-specific review reference is supplied (100 evidence-presence points), otherwise unavailable. Analysts must verify scope. The engine cannot judge its scientific adequacy. |
| Viewpoint | Fixed (100) or mobile (0) for this fixed-view methodology. Undeclared mode is unavailable. |
| Provenance | Media identity and traceable eligible inputs (100), otherwise 0. |

DQI metrics are checklists and descriptive fractions. They neither pool mAP, IoU or IDF1 nor rescale SRRI. A high completeness or validation-evidence point count can coexist with experimental model error. Preserve each component and the evidence reference.
