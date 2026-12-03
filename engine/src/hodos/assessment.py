"""Experimental intervention priority and independent evidence quality."""

import argparse
import csv
import hashlib
import io
import json
from math import isclose
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from hodos.analytics import METHOD as ANALYTICS_METHOD
from hodos.analytics import Analytics, Indicator, State
from hodos.scene_types import SceneModel
from hodos.tracking_types import CameraMode

METHOD = "hodos-assessment-v1"
STATE_ORDER: tuple[State, ...] = (
    "unsupported",
    "not_applicable",
    "unknown",
    "insufficient_data",
    "not_detected",
    "uncertain",
    "observed",
)
type Share = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
type Finite = Annotated[float, Field(ge=-1e9, le=1e9, allow_inf_nan=False)]
type ID = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
type Dimension = Literal["T", "I", "E", "C"]


class Normalizer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["linear", "reference", "piecewise", "categorical"] = "linear"
    low: Finite = 0
    high: Finite = 1
    points: list[tuple[Finite, Share]] = Field(default_factory=list, max_length=12)
    origin: Literal["provisional", "user_configured", "literature_supported"] = "provisional"
    reference: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def valid_parameters(self):
        if self.origin == "literature_supported" and not self.reference.strip():
            raise ValueError("Literature-derived parameters need a reference")
        if self.method == "linear" and self.high <= self.low:
            raise ValueError("Linear bounds must increase")
        if self.method == "reference" and self.high <= 0:
            raise ValueError("Reference must be positive")
        if self.method in {"piecewise", "categorical"} and (
            len(self.points) < 2
            or any(
                b[0] <= a[0] or b[1] < a[1]
                for a, b in zip(self.points, self.points[1:], strict=False)
            )
        ):
            raise ValueError("Mapping needs increasing breakpoints and monotonic values")
        return self

    def score(self, value: float, decreasing: bool = False) -> float | None:
        if self.method == "categorical":
            mapped = dict(self.points).get(value)
            if mapped is None:
                return None
        elif self.method == "piecewise":
            mapped = self.points[0][1]
            for (x, low), (y, high) in zip(self.points, self.points[1:], strict=False):
                if value <= x:
                    break
                mapped = low + min(1, (value - x) / (y - x)) * (high - low)
        else:
            origin = self.low if self.method == "linear" else 0
            mapped = min(1, max(0, (value - origin) / (self.high - origin)))
        return 100 * (1 - mapped if decreasing else mapped)


class Definition(BaseModel):
    dimension: Dimension
    unit: str
    source: Literal["analytics", "manual", "unsupported"]
    input: str
    models: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    minimum_seconds: float = 0
    minimum_coverage: float = 0
    minimum_samples: int = 0
    decreasing: bool = False
    stationary: bool = True
    baseline: Normalizer = Field(default_factory=Normalizer)
    rationale: str
    limits: str


REGISTRY: dict[str, Definition] = {
    "motor_flow": Definition(
        dimension="T",
        unit="passages/min",
        source="analytics",
        input="flow.*.vehicle",
        models=("instance",),
        classes=("car", "bus", "truck", "motorcycle"),
        minimum_seconds=10,
        minimum_coverage=0.5,
        baseline=Normalizer(high=30),
        rationale="Motor traffic is an exposure context.",
        limits="Bidirectional passages on one configured line; ByteTrack identity errors remain.",
    ),
    "pedestrian_flow": Definition(
        dimension="T",
        unit="passages/min",
        source="analytics",
        input="flow.*.pedestrian",
        models=("instance",),
        classes=("person",),
        minimum_seconds=10,
        minimum_coverage=0.5,
        baseline=Normalizer(high=15),
        rationale="Pedestrian activity affects intervention relevance.",
        limits="Observed passages rather than unique pedestrians or population exposure.",
    ),
    "sidewalk_continuity": Definition(
        dimension="I",
        unit="fraction",
        source="analytics",
        input="sidewalk_continuity",
        models=("semantic",),
        classes=("sidewalk",),
        minimum_coverage=0.1,
        minimum_samples=3,
        decreasing=True,
        rationale="Apparent continuity can flag a need for sidewalk inspection.",
        limits="Image-row proxy conditional on positive sidewalk evidence.",
    ),
    "visibility_constraint": Definition(
        dimension="E",
        unit="ordinal",
        source="manual",
        input="visibility",
        stationary=False,
        baseline=Normalizer(method="categorical", points=[(0, 0), (1, 0.5), (2, 1)]),
        rationale="A documented review can flag visibility constraints.",
        limits="Manual observed approach conditions without calibrated sight distances.",
    ),
    "pedestrian_road_occupancy": Definition(
        dimension="C",
        unit="objects",
        source="analytics",
        input="person_on_road_time",
        models=("instance", "semantic"),
        classes=("person", "road"),
        minimum_seconds=5,
        minimum_coverage=0.5,
        baseline=Normalizer(method="piecewise", points=[(0, 0), (0.25, 0.5), (1, 1)]),
        rationale="Apparent pedestrian road exposure can indicate a need to inspect interactions.",
        limits="Object-seconds per eligible second, without TTC or PET measurement.",
    ),
    **{
        name: Definition(
            dimension="I",
            unit="unavailable",
            source="unsupported",
            input=name,
            rationale="Infrastructure context for future field or trained-model evidence.",
            limits="The current scene taxonomy provides no supported class.",
        )
        for name in ("crosswalk", "curb", "barrier")
    },
}
DIMENSION_WEIGHTS: dict[Dimension, float] = {"T": 0.25, "I": 0.30, "E": 0.20, "C": 0.25}
INDICATOR_WEIGHTS = {
    "motor_flow": 0.6,
    "pedestrian_flow": 0.4,
    "sidewalk_continuity": 1.0,
    "visibility_constraint": 1.0,
    "pedestrian_road_occupancy": 1.0,
}
QUALITY_WEIGHTS: dict[str, float] = dict.fromkeys(
    ("coverage", "completeness", "model_applicability", "validation", "viewpoint", "provenance"),
    1 / 6,
)


class Visibility(BaseModel):
    model_config = ConfigDict(extra="forbid")
    level: Literal[0, 1, 2]
    reference: str = Field(min_length=1, max_length=500, pattern=r"\S")


class AssessmentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dimension_weights: dict[Dimension, Share] = Field(
        default_factory=lambda: DIMENSION_WEIGHTS.copy()
    )
    indicator_weights: dict[str, Share] = Field(default_factory=lambda: INDICATOR_WEIGHTS.copy())
    quality_weights: dict[str, Share] = Field(default_factory=lambda: QUALITY_WEIGHTS.copy())
    normalizers: dict[str, Normalizer] = Field(default_factory=dict, max_length=5)
    minimum_coverage: dict[str, Share] = Field(default_factory=dict, max_length=5)
    missing_scenario: Share = 0.5
    counting_line: ID | None = None
    visibility: Visibility | None = None
    comparison_visibility: dict[str, Visibility] = Field(default_factory=dict, max_length=4)
    validation_reference: str | None = Field(
        default=None, min_length=1, max_length=500, pattern=r"\S"
    )

    @model_validator(mode="after")
    def valid_weights(self):
        for actual, expected in (
            (self.dimension_weights, DIMENSION_WEIGHTS),
            (self.indicator_weights, INDICATOR_WEIGHTS),
            (self.quality_weights, QUALITY_WEIGHTS),
        ):
            if actual.keys() != expected.keys():
                raise ValueError("Weights must cover the registered identifiers")
        for weights in (self.dimension_weights, self.quality_weights):
            if not isclose(sum(weights.values()), 1, abs_tol=1e-8):
                raise ValueError("Weights must sum to one")
        for dim in DIMENSION_WEIGHTS:
            if not isclose(
                sum(w for k, w in self.indicator_weights.items() if REGISTRY[k].dimension == dim),
                1,
                abs_tol=1e-8,
            ):
                raise ValueError("Within-dimension indicator weights must sum to one")
        if (
            set(self.normalizers) - INDICATOR_WEIGHTS.keys()
            or set(self.minimum_coverage) - INDICATOR_WEIGHTS.keys()
        ):
            raise ValueError("Unknown configurable indicator")
        for key, normalizer in self.normalizers.items():
            if key == "visibility_constraint" and normalizer.method != "categorical":
                raise ValueError("Manual visibility requires an ordinal mapping")
        return self


class Score(BaseModel):
    state: Literal["complete", "partial", "unavailable"]
    value: float | None
    available_weight: float
    known_points: float
    lower: float
    upper: float
    scenario_value: float


class Contribution(BaseModel):
    id: str
    dimension: Dimension
    source: str
    input_state: State
    state: State
    raw: float | None
    unit: str
    score: float | None
    weight: float
    points: float | None
    coverage: float | None
    eligible_seconds: float | None
    reason: str | None
    evidence: list[str]
    inputs: list[Indicator]
    normalizer: Normalizer


class QualityComponent(BaseModel):
    state: State
    score: float | None
    weight: float
    reason: str
    evidence: list[str] = Field(default_factory=list)


class Scenario(BaseModel):
    id: str
    configuration: AssessmentConfig
    srri: Score
    dqi: Score
    delta_if_complete: float | None
    conditional_delta: float
    dimension_deltas: dict[Dimension, float]
    indicator_deltas: dict[str, float]
    baseline_ranks: dict[str, int]
    ranks: dict[str, int]


class Assessment(BaseModel):
    schema_version: Literal[1] = 1
    methodology: str = METHOD
    id: str
    source_analysis_id: str
    source_analytics_sha256: str
    source_media_sha256: str | None
    camera_mode: CameraMode
    counting_line: str | None
    configuration: AssessmentConfig
    srri: Score
    dimensions: dict[Dimension, Score]
    dimension_contributions: dict[Dimension, float]
    contributions: list[Contribution]
    dqi: Score
    quality: dict[str, QualityComponent]
    missing_indicators: list[str]
    priority_drivers: list[str]
    low_quality: list[str]
    source_coverage: dict[str, float | int | None]
    models: dict[str, SceneModel]
    limitations: list[str]
    sensitivity: list[Scenario]
    comparison_sources: dict[str, str]


def digest(item: BaseModel) -> str:
    payload = json.dumps(
        item.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def combine(items: list[tuple[float, float | None]], assumption: float) -> Score:
    available = sum(weight for weight, value in items if weight > 0 and value is not None)
    missing = sum(weight for weight, value in items if weight > 0 and value is None)
    total = min(100, sum(weight * value for weight, value in items if value is not None))
    state = "complete" if missing == 0 else "partial" if available else "unavailable"
    return Score.model_validate(
        {
            "state": state,
            "value": total if state == "complete" else None,
            "available_weight": min(1, available),
            "known_points": total,
            "lower": total,
            "upper": min(100, total + 100 * missing),
            "scenario_value": min(100, total + 100 * missing * assumption),
        }
    )


def inputs_for(analytics: Analytics, definition: Definition, line: str | None) -> list[Indicator]:
    if "*" in definition.input:
        if line is None:
            return []
        _, _, kind = definition.input.split(".")
        wanted = {
            f"flow.{line}.{direction}.{kind}"
            for direction in ("negative_to_positive", "positive_to_negative")
        }
    else:
        wanted = {definition.input}
    return sorted((row for row in analytics.indicators if row.id in wanted), key=lambda row: row.id)


def evaluate_indicator(
    key: str,
    definition: Definition,
    analytics: Analytics,
    config: AssessmentConfig,
    line: str | None,
) -> Contribution:
    normalizer = config.normalizers.get(key, definition.baseline)
    rows = inputs_for(analytics, definition, line)
    states = {row.state for row in rows}
    input_state: State = "unknown"
    for candidate in STATE_ORDER:
        if candidate in states:
            input_state = candidate
            break
    state: State = "unknown"
    evidence = list(dict.fromkeys(reference for row in rows for reference in row.evidence))
    raw = None
    reason = None
    coverage = min((row.coverage for row in rows if row.coverage is not None), default=None)
    eligible = min((row.eligible_seconds for row in rows), default=None)
    class_scope = analytics.source_class_ids
    if definition.source == "unsupported":
        input_state = state = "unsupported"
        coverage = eligible = None
        reason = "unsupported"
    elif definition.source == "manual":
        if config.visibility:
            state = input_state = "observed"
            raw = float(config.visibility.level)
            evidence = [config.visibility.reference]
        else:
            reason = "manual_evidence_required"
    elif definition.stationary and analytics.camera_mode != "stationary":
        state = "not_applicable"
        reason = "stationary_required"
    elif "*" in definition.input and (line is None or len(rows) != 2):
        state = "insufficient_data"
        reason = "counting_line_required"
    elif any(role not in analytics.models for role in definition.models):
        state = "insufficient_data"
        reason = "model_provenance_missing"
    elif (
        key in {"motor_flow", "pedestrian_flow", "pedestrian_road_occupancy"}
        and class_scope is None
    ):
        state = "insufficient_data"
        reason = "class_scope_incomplete"
    elif class_scope and (
        key == "motor_flow"
        and not {3, 4, 5, 6}.issubset(class_scope)
        or key in {"pedestrian_flow", "pedestrian_road_occupancy"}
        and not {0, 9}.intersection(class_scope)
    ):
        state = "not_applicable"
        reason = "class_scope_incomplete"
    elif not rows or input_state not in {"observed", "uncertain"}:
        state = input_state
        reason = "source_state"
    elif (
        coverage is None
        or any(row.coverage is None for row in rows)
        or coverage < config.minimum_coverage.get(key, definition.minimum_coverage)
        or eligible is None
        or eligible < definition.minimum_seconds
        or any(
            row.state not in {"observed", "uncertain"}
            or row.value is None
            or row.unit
            != ("object-seconds" if key == "pedestrian_road_occupancy" else definition.unit)
            for row in rows
        )
        or (definition.minimum_samples and (rows[0].denominator or 0) < definition.minimum_samples)
    ):
        state = "insufficient_data"
        reason = "coverage_or_input"
    else:
        raw = sum(row.value for row in rows if row.value is not None)
        if key == "pedestrian_road_occupancy" and eligible:
            raw /= eligible
        state = "uncertain"
    normalized = normalizer.score(raw, definition.decreasing) if raw is not None else None
    if raw is not None and normalized is None:
        state = "insufficient_data"
        reason = "normalization_unavailable"
    weight = config.indicator_weights.get(key, 0) * config.dimension_weights[definition.dimension]
    return Contribution.model_validate(
        {
            "id": key,
            "dimension": definition.dimension,
            "source": definition.source,
            "input_state": input_state,
            "state": state,
            "raw": raw,
            "unit": definition.unit,
            "score": normalized,
            "weight": weight,
            "points": normalized * weight if normalized is not None else None,
            "coverage": coverage,
            "eligible_seconds": eligible,
            "reason": reason,
            "evidence": evidence,
            "inputs": rows,
            "normalizer": normalizer,
        }
    )


def priority(analytics: Analytics, config: AssessmentConfig):
    lines = [line.id for line in analytics.geometry.lines]
    line = config.counting_line or (lines[0] if len(lines) == 1 else None)
    if line not in lines:
        line = None
    rows = [
        evaluate_indicator(key, definition, analytics, config, line)
        for key, definition in REGISTRY.items()
    ]
    dimensions: dict[Dimension, Score] = {
        dim: combine(
            [
                (config.indicator_weights.get(row.id, 0), row.score)
                for row in rows
                if row.dimension == dim
            ],
            config.missing_scenario,
        )
        for dim in DIMENSION_WEIGHTS
    }
    return (
        combine([(row.weight, row.score) for row in rows], config.missing_scenario),
        dimensions,
        rows,
        line,
    )


def quality(analytics: Analytics, rows: list[Contribution], config: AssessmentConfig):
    active = [row for row in rows if row.weight > 0]
    modeled = [row for row in active if row.source == "analytics"]
    coverage = [
        row.coverage
        for row in modeled
        if row.coverage is not None and row.state != "not_applicable"
    ]
    temporal = analytics.coverage.get("objects_seconds")
    span = analytics.coverage.get("analyzed_seconds")
    temporal_fraction = min(1, temporal / span) if temporal is not None and span else None
    # Equal weighting across distinct quality properties, independent of measured model scores.
    valid_models = all(
        role in analytics.models for row in modeled for role in REGISTRY[row.id].models
    )
    available_inputs = [row for row in active if row.score is not None]
    provenance = (
        analytics.source is not None
        and bool(analytics.source_analysis_id)
        and all(
            row.evidence or (row.inputs and all(item.id for item in row.inputs))
            for row in available_inputs
        )
    )
    values = {
        "coverage": (
            100 * temporal_fraction if temporal_fraction is not None else None,
            "object_time_over_span",
        ),
        "completeness": (100 * len(available_inputs) / len(active), "eligible_indicator_fraction"),
        "model_applicability": (
            (100.0 if valid_models else 0.0) if modeled else None,
            "expected_roles_present",
        ),
        "validation": (100.0 if config.validation_reference else None, "documented_scope_review"),
        "viewpoint": (
            100.0
            if analytics.camera_mode == "stationary"
            else 0.0
            if analytics.camera_mode == "mobile"
            else None,
            "fixed_view_applicability",
        ),
        "provenance": (100.0 if provenance else 0.0, "traceable_input_sources"),
    }
    # Keep indicator support inspectable alongside the independent time coverage layer.
    components = {
        key: QualityComponent(
            state="uncertain"
            if value is None or key in {"validation", "model_applicability"}
            else "observed",
            score=value,
            weight=config.quality_weights[key],
            reason=reason,
            evidence=[config.validation_reference]
            if key == "validation" and config.validation_reference
            else [f"{row.id}={row.coverage}" for row in modeled if row.coverage is not None]
            if key == "coverage" and coverage
            else [],
        )
        for key, (value, reason) in values.items()
    }
    return combine([(c.weight, c.score) for c in components.values()], 0.5), components


def scenarios(config: AssessmentConfig):
    def change(field, value):
        return AssessmentConfig.model_validate(config.model_dump() | {field: value})

    dimensions = {
        key: 0.8 * value + (0.2 if key == "T" else 0)
        for key, value in config.dimension_weights.items()
    }
    indicators = config.indicator_weights | {
        "motor_flow": 0.8 * config.indicator_weights["motor_flow"],
        "pedestrian_flow": 0.8 * config.indicator_weights["pedestrian_flow"] + 0.2,
    }
    motor = config.normalizers.get("motor_flow", REGISTRY["motor_flow"].baseline)
    if motor.method in {"linear", "reference"}:
        normalization = motor.model_copy(
            update={
                "high": motor.high
                + (motor.high - (motor.low if motor.method == "linear" else 0)) * 0.25
            }
        )
    elif motor.method == "piecewise":
        start = motor.points[0][0]
        normalization = motor.model_copy(
            update={"points": [(start + (x - start) * 1.25, y) for x, y in motor.points]}
        )
    else:
        normalization = motor.model_copy(update={"points": [(x, y * 0.8) for x, y in motor.points]})
    normalization = normalization.model_copy(
        update={"origin": "provisional", "reference": "Hodos sensitivity perturbation"}
    )
    coverage = {
        key: min(1, config.minimum_coverage.get(key, rule.minimum_coverage) + 0.2)
        for key, rule in REGISTRY.items()
        if rule.source == "analytics"
    }
    return [
        ("traffic_weight", change("dimension_weights", dimensions)),
        ("pedestrian_weight", change("indicator_weights", indicators)),
        (
            "normalization",
            change("normalizers", config.normalizers | {"motor_flow": normalization}),
        ),
        ("stricter_coverage", change("minimum_coverage", coverage)),
        ("missing_low", change("missing_scenario", 0)),
        ("missing_high", change("missing_scenario", 1)),
    ]


def ranking(reports: list[Analytics], config: AssessmentConfig) -> dict[str, int]:
    if len(reports) < 2 or any(row.camera_mode != "stationary" for row in reports):
        return {}
    outcomes = [
        (
            row,
            priority(
                row,
                config
                if index == 0
                else config.model_copy(
                    update={"visibility": config.comparison_visibility.get(row.source_analysis_id)}
                ),
            ),
        )
        for index, row in enumerate(reports)
    ]

    # Compare only complete, stationary assessments with compatible acquisition and model scopes.
    def signature(row: Analytics):
        return (
            sorted(row.source_class_ids) if row.source_class_ids is not None else None,
            row.configuration.get("sample_hz"),
            {key: model.checkpoint_sha256 for key, model in row.models.items()},
        )

    if any(
        outcome[0].value is None or signature(row) != signature(reports[0])
        for row, outcome in outcomes
    ):
        return {}
    values = {row.source_analysis_id: outcome[0].known_points for row, outcome in outcomes}
    return {
        key: 1 + sum(v > value + 1e-8 for v in values.values()) for key, value in values.items()
    }


def assess(
    analytics: Analytics, config: AssessmentConfig, comparators: tuple[Analytics, ...] = ()
) -> Assessment:
    if analytics.methodology != ANALYTICS_METHOD or any(
        row.methodology != ANALYTICS_METHOD for row in comparators
    ):
        raise ValueError("Unsupported analytics methodology")
    srri, dimensions, rows, line = priority(analytics, config)
    dqi, components = quality(analytics, rows, config)
    metrics = {row.id: row.points or 0 for row in rows}
    distinct = {analytics.source_analysis_id: analytics}
    for comparator in comparators:
        distinct.setdefault(comparator.source_analysis_id, comparator)
    populations = list(distinct.values())
    comparator_hashes = {
        row.source_analysis_id: digest(row)
        for row in populations
        if row.source_analysis_id != analytics.source_analysis_id
    }
    baseline_ranks = ranking(populations, config)
    changes = []
    for key, scenario in scenarios(config):
        alt, dims, alternative, _ = priority(analytics, scenario)
        points = {row.id: row.points or 0 for row in alternative}
        changes.append(
            Scenario(
                id=key,
                configuration=scenario,
                srri=alt,
                dqi=quality(analytics, alternative, scenario)[0],
                delta_if_complete=alt.value - srri.value
                if alt.value is not None and srri.value is not None
                else None,
                conditional_delta=alt.scenario_value - srri.scenario_value,
                dimension_deltas={
                    dim: dims[dim].known_points * scenario.dimension_weights[dim]
                    - dimensions[dim].known_points * config.dimension_weights[dim]
                    for dim in DIMENSION_WEIGHTS
                },
                indicator_deltas={name: points[name] - value for name, value in metrics.items()},
                baseline_ranks=baseline_ranks,
                ranks=ranking(populations, scenario),
            )
        )
    fingerprint = digest(analytics)
    identifier = hashlib.sha256(
        json.dumps(
            [METHOD, fingerprint, digest(config), comparator_hashes], sort_keys=True
        ).encode()
    ).hexdigest()
    return Assessment(
        id=identifier,
        source_analysis_id=analytics.source_analysis_id,
        source_analytics_sha256=fingerprint,
        source_media_sha256=analytics.source.sha256 if analytics.source else None,
        camera_mode=analytics.camera_mode,
        counting_line=line,
        configuration=config,
        srri=srri,
        dimensions=dimensions,
        dimension_contributions={
            dim: dimensions[dim].known_points * config.dimension_weights[dim]
            for dim in DIMENSION_WEIGHTS
        },
        contributions=rows,
        dqi=dqi,
        quality=components,
        missing_indicators=[row.id for row in rows if row.weight > 0 and row.score is None],
        priority_drivers=[
            row.id for row in sorted(rows, key=lambda row: -(row.points or 0)) if row.points
        ],
        low_quality=[key for key, row in components.items() if row.score is None or row.score < 50],
        source_coverage=analytics.coverage,
        models=analytics.models,
        limitations=[
            *analytics.limitations,
            "experimental_relative_priority",
            "compensatory_aggregation",
            "scenario_bounds_not_confidence_intervals",
            "unsupported_infrastructure",
        ],
        sensitivity=changes,
        comparison_sources=comparator_hashes,
    )


def as_csv(report: Assessment) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        (
            "assessment_id",
            "source_analysis_id",
            "methodology",
            "kind",
            "id",
            "state",
            "value",
            "weight",
            "points",
            "coverage",
            "detail_json",
        )
    )
    prefix = (report.id, report.source_analysis_id, report.methodology)
    for key, score in [("SRRI", report.srri), ("DQI", report.dqi), *report.dimensions.items()]:
        writer.writerow(
            (
                *prefix,
                "aggregate",
                key,
                score.state,
                score.value,
                score.available_weight,
                score.known_points,
                "",
                score.model_dump_json(),
            )
        )
    for row in report.contributions:
        writer.writerow(
            (
                *prefix,
                "indicator",
                row.id,
                row.state,
                row.score,
                row.weight,
                row.points,
                row.coverage,
                row.model_dump_json(),
            )
        )
    for key, row in report.quality.items():
        writer.writerow(
            (
                *prefix,
                "quality",
                key,
                row.state,
                row.score,
                row.weight,
                "",
                "",
                row.model_dump_json(),
            )
        )
    for row in report.sensitivity:
        writer.writerow(
            (
                *prefix,
                "scenario",
                row.id,
                row.srri.state,
                row.srri.value,
                "",
                row.conditional_delta,
                "",
                row.model_dump_json(),
            )
        )
    writer.writerow(
        (
            *prefix,
            "provenance",
            METHOD,
            "",
            "",
            "",
            "",
            "",
            json.dumps(
                {
                    "configuration": report.configuration.model_dump(mode="json"),
                    "models": {
                        key: value.model_dump(mode="json") for key, value in report.models.items()
                    },
                    "source_analytics_sha256": report.source_analytics_sha256,
                    "limitations": report.limitations,
                }
            ),
        )
    )
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("analytics", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--compare", action="append", type=Path, default=[])
    args = parser.parse_args()
    analytics = Analytics.model_validate_json(args.analytics.read_bytes())
    config = (
        AssessmentConfig.model_validate_json(args.config.read_bytes())
        if args.config
        else AssessmentConfig()
    )
    report = assess(
        analytics,
        config,
        tuple(Analytics.model_validate_json(path.read_bytes()) for path in args.compare),
    )
    with args.output.open("x", encoding="utf-8", newline="") as output:
        output.write(
            as_csv(report) if args.output.suffix == ".csv" else report.model_dump_json(indent=2)
        )


if __name__ == "__main__":
    main()
