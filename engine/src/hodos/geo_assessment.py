"""Associate local assessments and summarize compatible geographic evidence."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from hodos.assessment import Assessment, AssessmentConfig
from hodos.geography import (
    METHOD,
    Coordinate,
    GeographicError,
    Network,
    Segment,
    Site,
    UserText,
    fingerprint,
)

type Key = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
type ObservationMethod = Literal[
    "manual", "metadata", "approximate", "unknown", "illustrative", "simulated"
]
type SegmentState = Literal["complete", "partial", "incomparable", "unobserved"]


class AssociationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis_id: Key
    snapshot_id: Key | None = None
    segment_ids: list[Key] = Field(default_factory=list, max_length=8)
    method: ObservationMethod = "unknown"
    point: Coordinate | None = None
    reference: UserText
    context: UserText | None = None
    captured_at: AwareDatetime | None = None
    confirmed: bool = False
    configuration: AssessmentConfig = Field(default_factory=AssessmentConfig)


class Observation(BaseModel):
    schema_version: Literal[1] = 1
    methodology: str = METHOD
    id: str
    site_id: str
    snapshot_id: str | None
    segment_ids: list[str]
    method: ObservationMethod
    point: Coordinate | None
    reference: str
    confirmed: bool
    location_quality: Literal[
        "reviewed", "unverified", "approximate", "unknown", "illustrative", "simulated"
    ]
    context: str | None
    captured_at: AwareDatetime | None
    recorded_at: str
    source_sha256: str
    media_seconds: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    class_scope: list[int] | None = None
    sample_hz: float | int | None = None
    assessment: Assessment

    @model_validator(mode="after")
    def simulation_consistency(self):
        if self.method == "simulated":
            if (
                self.confirmed
                or self.captured_at
                or not self.snapshot_id
                or len(self.segment_ids) != 1
                or self.point is None
                or self.location_quality != "simulated"
            ):
                raise ValueError("simulation_observation")
        elif self.location_quality == "simulated":
            raise ValueError("simulation_observation")
        return self


class PooledMetric(BaseModel):
    value: float
    numerator: float
    denominator: float
    unit: str


class SegmentAssessment(BaseModel):
    schema_version: Literal[1] = 1
    methodology: str = METHOD
    segment_id: str
    site_id: str
    snapshot_id: str
    state: SegmentState
    observations: list[str]
    illustrative_observations: list[str]
    simulated_observations: list[str] = Field(default_factory=list)
    simulated: bool = False
    source_analyses: list[str]
    source_media_hashes: list[str]
    excluded_observations: list[str]
    reasons: list[str]
    capture_dates: list[str]
    camera_modes: list[str]
    missing_indicators: list[str]
    eligible_seconds: float | None = None
    indicator_coverage: dict[str, float] = Field(default_factory=dict)
    coverage: float | None = None
    completeness: float | None = None
    srri: float | None = None
    srri_bounds: tuple[float, float] | None = None
    dqi: float | None = None
    dqi_bounds: tuple[float, float] | None = None
    pooled: dict[str, PooledMetric] = Field(default_factory=dict)
    cohort: str | None = None


class Comparison(BaseModel):
    schema_version: Literal[1] = 1
    methodology: str = METHOD
    left: SegmentAssessment
    right: SegmentAssessment
    outcome: Literal[
        "unobserved", "incomparable", "overlapping", "scenario_only", "left_higher", "right_higher"
    ]


def check_association(
    options: AssociationInput,
    site: Site,
    network: Network | None,
    gps: Coordinate | None,
    *,
    simulated: bool = False,
):
    from shapely.geometry import Point

    from hodos.geography import metric_buffer

    segment_ids = options.segment_ids
    method = options.method
    if (
        method == "simulated"
        and (
            not simulated
            or options.confirmed
            or options.captured_at is not None
            or len(segment_ids) != 1
        )
        or simulated
        and method in {"manual", "metadata"}
    ):
        raise GeographicError("simulation_observation")
    if len(set(segment_ids)) != len(segment_ids):
        raise GeographicError("duplicate_segment")
    if network and options.snapshot_id != network.id:
        raise GeographicError("network_mismatch")
    if segment_ids and (
        network is None or set(segment_ids) - {item.id for item in network.segments}
    ):
        raise GeographicError("segment_unknown")
    point = gps if method == "metadata" else options.point
    if method == "unknown":
        if point is not None or segment_ids or options.confirmed:
            raise GeographicError("unknown_location_fields")
    elif point is None:
        raise GeographicError("observation_point_required")
    elif method == "manual" and not options.confirmed:
        raise GeographicError("confirm_location")
    elif method in {"approximate", "illustrative"} and options.confirmed:
        raise GeographicError("illustrative_confirmation")
    if point is not None:
        polygon, forward, _ = metric_buffer(site)
        if not polygon.buffer(0.02).covers(Point(*forward.transform(*point, errcheck=True))):
            raise GeographicError("observation_outside")
    return point


def comparable_signature(observation: Observation) -> str:
    assessment = observation.assessment
    config = assessment.configuration
    # Audit notes, comparison options and missing-scenario midpoint are descriptive.
    scoring = config.model_dump(
        mode="json",
        exclude={
            "comparison_visibility",
            "missing_scenario",
            "validation_reference",
            "visibility",
            "counting_line",
        },
    )
    return fingerprint(
        {
            "methodology": assessment.methodology,
            "configuration": scoring,
            "context": observation.context,
            "camera": assessment.camera_mode,
            "models": {role: item.checkpoint_sha256 for role, item in assessment.models.items()},
            "source_scope": sorted(observation.class_scope)
            if observation.class_scope is not None
            else None,
            "sample_hz": observation.sample_hz,
            "capture_date": observation.captured_at.date().isoformat()
            if observation.captured_at
            else None,
        }
    )


def pool_compatible(observations: list[Observation]) -> dict[str, PooledMetric]:
    """Pool only traceable rates; clip-level SRRI/DQI retain their own bounds."""
    keys = ("motor_flow", "pedestrian_flow", "pedestrian_road_occupancy")
    totals = {}
    for key in keys:
        numerator = denominator = 0.0
        unit = "objects" if key == "pedestrian_road_occupancy" else "passages/min"
        for item in observations:
            row = next((value for value in item.assessment.contributions if value.id == key), None)
            if row is None or row.score is None or not row.inputs:
                break
            if key == "pedestrian_road_occupancy":
                amount = row.inputs[0].value
                duration = row.eligible_seconds
                if amount is None or duration is None or duration <= 0:
                    break
            else:
                rates = row.inputs
                if len(rates) != 2 or any(
                    source.numerator is None or not source.denominator for source in rates
                ):
                    break
                duration = rates[0].denominator
                if duration is None or duration != rates[1].denominator:
                    break
                amount = sum(source.numerator for source in rates if source.numerator is not None)
            numerator += amount
            denominator += duration
        else:
            if denominator:
                totals[key] = PooledMetric(
                    value=numerator / denominator,
                    numerator=numerator,
                    denominator=denominator,
                    unit=unit,
                )
    return totals


def conflicting_intervals(observations: list[Observation]) -> bool:
    prior_end = None
    for row in sorted(
        observations, key=lambda row: row.captured_at or datetime.min.replace(tzinfo=UTC)
    ):
        if row.captured_at is None or row.media_seconds is None:
            return True
        if prior_end is not None and row.captured_at < prior_end:
            return True
        prior_end = row.captured_at + timedelta(seconds=row.media_seconds)
    return False


def aggregate(
    segment: Segment, all_observations: list[Observation], *, simulated: bool = False
) -> SegmentAssessment:
    related = [
        row
        for row in all_observations
        if row.snapshot_id == segment.snapshot_id and segment.id in row.segment_ids
    ]
    illustrative = [row.id for row in related if row.method == "illustrative"]
    eligible = (
        [row for row in related if row.method == "simulated"]
        if simulated
        else [row for row in related if row.confirmed and row.method in {"manual", "metadata"}]
    )
    by_media = {}
    duplicates = []
    for row in sorted(eligible, key=lambda row: (row.recorded_at, row.id), reverse=True):
        if row.source_sha256 in by_media:
            duplicates.append(row.id)
        else:
            by_media[row.source_sha256] = row
    observations = list(by_media.values())
    assessments = [row.assessment for row in observations]
    signatures = {comparable_signature(row) for row in observations}
    reasons = []
    if not observations:
        reasons.append("no_simulated_observation" if simulated else "no_confirmed_observation")
    elif not simulated and len(signatures) != 1:
        reasons.append("different_method_context_or_models")
    if (
        not simulated
        and len(observations) > 1
        and (any(not row.context for row in observations) or conflicting_intervals(observations))
    ):
        reasons.append("overlap_or_time_unknown")
    measures = {
        "segment_id": segment.id,
        "snapshot_id": segment.snapshot_id,
        "site_id": segment.site_id,
        "observations": [] if simulated else [row.id for row in observations],
        "simulated_observations": [row.id for row in observations] if simulated else [],
        "simulated": simulated,
        "illustrative_observations": illustrative,
        "source_analyses": [row.assessment.source_analysis_id for row in observations],
        "source_media_hashes": [row.source_sha256 for row in observations],
        "excluded_observations": duplicates + [row.id for row in related if row not in eligible],
        "capture_dates": sorted(
            {row.captured_at.isoformat() for row in observations if row.captured_at}
        ),
        "camera_modes": sorted({assessment.camera_mode for assessment in assessments}),
        "missing_indicators": sorted(
            {key for assessment in assessments for key in assessment.missing_indicators}
        ),
        "reasons": reasons,
    }
    if reasons:
        return SegmentAssessment.model_validate(
            measures | {"state": "incomparable" if observations else "unobserved"}
        )
    srri_bounds = (min(a.srri.lower for a in assessments), max(a.srri.upper for a in assessments))
    dqi_bounds = (min(a.dqi.lower for a in assessments), max(a.dqi.upper for a in assessments))
    # A range retains heterogeneous conditions and the unchanged bounds of each assessment.
    complete = all(a.srri.state == "complete" for a in assessments)
    seconds = sum(a.source_coverage.get("objects_seconds") or 0 for a in assessments)
    span = sum(a.source_coverage.get("analyzed_seconds") or 0 for a in assessments)
    per_indicator = {
        key: min(
            row.coverage
            for a in assessments
            for row in a.contributions
            if row.id == key and row.coverage is not None
        )
        for key in {
            row.id for a in assessments for row in a.contributions if row.coverage is not None
        }
        if all(
            any(row.id == key and row.coverage is not None for row in a.contributions)
            for a in assessments
        )
    }
    comparable = all(
        row.context and row.captured_at and row.assessment.camera_mode == "stationary"
        for row in observations
    )
    return SegmentAssessment.model_validate(
        measures
        | {
            "state": "complete" if complete else "partial",
            "srri": assessments[0].srri.value if srri_bounds[0] == srri_bounds[1] else None,
            "dqi": assessments[0].dqi.value if dqi_bounds[0] == dqi_bounds[1] else None,
            "srri_bounds": srri_bounds,
            "dqi_bounds": dqi_bounds,
            "eligible_seconds": None if simulated else seconds,
            "coverage": min(1, seconds / span) if span and not simulated else None,
            "indicator_coverage": per_indicator,
            "completeness": min(a.srri.available_weight for a in assessments),
            "pooled": {} if simulated else pool_compatible(observations),
            "cohort": next(iter(signatures)) if comparable and not simulated else None,
        }
    )


def compare(left: SegmentAssessment, right: SegmentAssessment) -> Comparison:
    if "unobserved" in {left.state, right.state}:
        outcome = "unobserved"
    elif (
        left.cohort is None
        or left.cohort != right.cohort
        or left.segment_id == right.segment_id
        or set(left.source_analyses) & set(right.source_analyses)
        or set(left.source_media_hashes) & set(right.source_media_hashes)
        or left.srri_bounds is None
        or right.srri_bounds is None
    ):
        outcome = "incomparable"
    elif (
        left.srri_bounds[0] <= right.srri_bounds[1] and right.srri_bounds[0] <= left.srri_bounds[1]
    ):
        outcome = "overlapping"
    elif left.state != "complete" or right.state != "complete":
        outcome = "scenario_only"
    else:
        outcome = "left_higher" if left.srri_bounds[0] > right.srri_bounds[1] else "right_higher"
    return Comparison.model_validate({"left": left, "right": right, "outcome": outcome})
