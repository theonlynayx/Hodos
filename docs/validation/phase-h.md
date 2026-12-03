# Phase H verification

| Gate | State | Evidence |
| --- | --- | --- |
| A · Methodology | PASS | Primary source review, versioned registry, provisional assumptions, normalization and aggregation documented. |
| B · SRRI | PASS | Controlled low, intermediate and high fixtures, explicit bounds, configurable weights, and real stored analytics scenarios. |
| C · DQI and sensitivity | PASS | Independent DQI, missing-data and coverage perturbations, contribution differences and a controlled rank reversal. |
| D · Windows desktop | PASS | Native Tauri/WebView2 selected a saved scene, changed T and I weights, inspected an unsupported input and a sensitivity scenario, and verified JSON and CSV downloads. |
| E · Engineering and documentation | PASS | 78 Python, six frontend and two Rust tests, static checks, application builds, strict MkDocs and protected local evidence. |

See the [literature and scoring methodology](../scientific-methodology/assessment.md) and [assessment contract](../architecture/assessment.md). Synthetic checks cover extremes and monotonicity of the normalization, complete and partial assessment, unavailable data, unsupported infrastructure, mobile rejection, comparable ranking, reproducibility, independent quality changes and JSON and CSV serialization. A balanced controlled case scores 50/100. Increasing the upper traffic scale by 25% changes it by −1.5 points. An uneven two-case synthetic panel reverses the order under the traffic-weight variant.

Saved licensed public scenes demonstrate application behavior. The MOT17-04 annotation pilot verified three selected crossings in Phase G. Its scope is insufficient for real-world risk calibration or broader road-user counting claims. No matched human-reviewed wider infrastructure panel was available. No Jinju field evidence or official rating is claimed.

| Saved analytics | Eligible SRRI weight | SRRI scenario bounds | Independent DQI scenario bounds |
| --- | ---: | ---: | ---: |
| Shibuya fixed, no line configured | 30% | 21.16–91.16 | 70.00–86.67 |
| MOT17-04, person-filtered | 40% | 18.83–78.83 | 73.33–90.00 |
| Moving video | 0% | 0–100 | 50.00–66.67 |
| Paris still | 0% | 0–100 | 33.33–83.33 |

No example provides a complete SRRI or DQI. The prior Shibuya export lacks class-scope metadata, so class-dependent inputs retain an explicit missing reason. MOT17 preserves a pedestrian-only observation scope. Its 5.17 passages per eligible minute are an observed short-clip estimate. Increasing the modeled coverage thresholds expands the MOT17 bounds to 3.45–93.45. Extreme missingness assumptions change its conditional scenario by ±30 points. These sensitivity differences show why a single point value would be misleading. The protected `artifacts/analysis/verification/v07-assessment/` directory retains full recalculation reports.

Run `node scripts/hodos.mjs check` and `node tests/desktop-runtime.mjs` to repeat the engineering and desktop gates. The native regression changed T from 0.25 to 0.30 and I from 0.30 to 0.25. It verified the revised weights and six scenarios in the exported assessment. The runtime summary, screen capture, and matching assessment and analytics exports are in `artifacts/analysis/verification/v07-native/`.
