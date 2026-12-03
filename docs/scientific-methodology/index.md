# Scientific methodology

Measure road users and exposure, safety infrastructure, road environment, and traffic interactions. Keep observation unit, collection conditions, copy of relevant model and data IDs, and calibration status with every derived indicator.

## Independent validation

Use provider training and validation splits for model development. Freeze a separate licensed public test set, class crosswalk and evaluation protocol before scoring. Verify exact and perceptual image overlap and retain annotations, ignore rules, checkpoint hashes, per-class support and limits. Published labels or documented human-reviewed annotations qualify for quantitative scoring. Use unannotated demonstration scenes for functional and qualitative checks. The [public road-scene datasets](../datasets/public-road-scenes.md) document current evidence and geographic scope. A future Jinju study must collect its own appropriate evidence before making local performance claims.

## School Road Risk Index

SRRI ranges from 0 to 100 and describes relative intervention priority. The provisional formula uses normalized scores T, I, E, and C for traffic exposure, infrastructure insufficiency, environmental constraints, and potential conflicts.

`SRRI = 0.25T + 0.30I + 0.20E + 0.25C`

Inputs would use a documented 0–100 scale with higher values indicating higher priority. Record the algorithm and parameters behind each normalized dimension. Treat weights as configurable research choices. Define and version a missing-data policy before reporting comparable values. A conservative proposed default withholds the aggregate when any dimension is missing. Run sensitivity analyses over plausible weights and document changes in rankings. Accident probabilities are outside the index's scope.

## Data Quality Index

DQI separately describes completeness and quality. Potential inputs are duration, image quality, indicator coverage, acquisition conditions, model validation, and optional human verification. The formula, weights, minimum observation requirements, missingness rules, and uncertainty thresholds remain open scientific decisions.

Model non-detection is unknown infrastructure status. Physical distance and speed require calibrated imagery. Describe apparent conflicts as observed behaviors. Study buffers have research use and carry no official protection-zone designation.

Scene outputs report image-coordinate observations under the [scene evidence contract](../architecture/scene-fusion.md). Geometry and temporal heuristics retain model reliability and coverage separately. A visible overlap or a persistent candidate does not establish physical obstruction, hazard or legality. Unannotated demonstrations verify functionality. Quantitative spatial relationship and stationary counts require suitable independent ground truth.

Use indicator-specific eligible time or eligible mask snapshots as documented by the [analytics contract](../architecture/analytics.md). Count errors against human evidence with a frozen geometry and time tolerance. Keep observations outside eligible time in the human audit and publish coverage beside errors. See the [Phase G protocol](../validation/phase-g.md).
