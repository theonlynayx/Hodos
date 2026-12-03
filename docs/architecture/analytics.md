# Analytics result schema

Analytics v1 reads a preserved v3 scene result through the authenticated local engine. The Analytics workspace uses the existing job index. Source identity, analysis ID, camera mode, model and checkpoint identities, prior tracking benchmark scope, configured geometry, calculation settings and units travel with the indicators. Recalculation needs the scene JSON and reads no media or neural weights. The API route is GET /v1/analysis/{id}/analytics with bin_seconds from 1 to 3600. CSV uses the same calculation and leaves numeric cells blank for unavailable results.

## Timestamp support

Sort recorded timestamps. Attribute the half-open interval from one sampled time to the next when their indices increase, both times are unambiguous, and their difference fits the gap cap. The cap is 1.6 times the sampling period, with the slower nominal source rate used when available. Elapsed time still comes from recorded timestamps. A duplicate timestamp cuts adjacent support. There is no extrapolation before the first or after the last sample. The analyzed span is the distance between the first and last timestamps. Media duration is the decoder's estimate. Coverage is eligible seconds divided by analyzed span for time indicators. Sample-based surface coverage instead divides usable fresh masks by sampled frames. The quality summary retains decoded, sampled, skipped and failed image counts.

Object eligibility requires successful object output and no requested object stage failure at both ends. Passage eligibility also requires successful tracking, stationary video, and configured geometry. Aged masks contribute to apparent relationships only while the scene contract validates their age, origin and camera mode. Grid proportions use fresh masks once. A mask needs at least half its cells in the supported taxonomy. Fractions use labelled cells. All measurements inherit experimental model errors.

## Indicators and units

| Family | Numerator and denominator | Limits |
| --- | --- | --- |
| Directional and class counts | Unique source crossing event records per line, direction and class | Right-endpoint timestamp must have eligible support. Track breaks and ID switches affect counts. One person may cross more than one line. |
| Vehicle, pedestrian and bicycle flow | Passage count divided by eligible minutes per line and direction | Counts use passages observed by the tracker. |
| Heavy share | Bus and truck passages divided by motor-vehicle passages | Undefined with zero vehicle passages. |
| Composition and visible occupancy | Object-seconds by class divided by all road-user object-seconds, or total object-seconds divided by eligible seconds | Hold the left frame count over eligible intervals. Unattributed time does not enter either sum. |
| Track IDs | Distinct session track IDs | This is a session identifier count. |
| Region entries, exits and dwell | Tracked transitions, and continuous track-seconds with both anchors inside | Boundary rules, gaps and partial tracks constrain the result. |
| Road and sidewalk proportions | Mean of per-mask valid-cell fractions | Image plane only. Each accepted mask receives equal weight. |
| Apparent sidewalk presence | Fresh usable masks with a predicted sidewalk cell divided by fresh usable masks | Non-detection leaves physical presence unresolved. |
| Apparent continuity | Mean share of usable image rows with sidewalk conditional on a sidewalk prediction | Image-row proxy affected by perspective. Physical path connectivity requires separate evidence. |
| Apparent separation | Mean fraction of usable rows containing both labels where predicted road does not interrupt the sidewalk span | Image-plane proxy. Protective separation stays unsupported. |
| Apparent relationships | Sum of pair durations with the same positive or uncertain observation and tracked participants at both ends | Object-seconds or group-seconds. Temporal and surface uncertainty is preserved. Co-occupancy uses a shared configured polygon and includes both pedestrian and vehicle. |
| Persistent candidates | Scene event windows with supporting observation IDs | A window describes a potential obstruction or apparent stationarity. |
| Unsupported and not applicable metrics | Null | Crosswalks, curbs and barriers need a supported trained taxonomy. Physical distances and speeds require calibration. |

Object and passage time bins split intervals at bin boundaries. Events that occur exactly on a boundary go in the preceding bin. Bins include eligible passage seconds and object observation seconds. The heatmap uses a 16 × 12 normalized image grid with origin at the top left. Each continuous tracked interval contributes its duration to its left anchor's cell. Mobile video can show track segments in image coordinates. The fixed-view heatmap and fixed-camera flow are unavailable for mobile video. The detail inspector exposes source evidence IDs, limitations, numerical units and denominators. Track, frame and observation references resolve against the saved scene or its export.
