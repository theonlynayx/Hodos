"""Versioned rules for inspecting geographically supported road observations."""

from collections import defaultdict
from sqlite3 import Connection
from typing import Literal

from pydantic import BaseModel

from hodos.analytics import Analytics
from hodos.geo_assessment import Observation, SegmentAssessment, aggregate
from hodos.geo_store import GeographyStore
from hodos.geography import Network, Segment, Site, collection, feature, fingerprint
from hodos.projects import Project, ProjectError
from hodos.research import now

VERSION = "hodos-recommendations-v1"
LIMITS = (
    "descriptive_observation",
    "no_engineering_requirement",
    "no_infrastructure_absence_inference",
)
type Category = Literal["inspection", "further_study", "candidate_intervention"]
type State = Literal[
    "supported_candidate",
    "uncertain_candidate",
    "further_inspection_required",
    "insufficient_evidence",
]


class Recommendation(BaseModel):
    id: str
    rule: str
    version: str = VERSION
    project_id: str
    site_id: str
    segment_id: str
    snapshot_id: str
    category: Category
    state: State
    trigger: str
    indicators: list[dict]
    assessments: list[str]
    observations: list[dict]
    srri: dict
    dqi_components: dict
    geography: dict
    limitations: tuple[str, ...] = LIMITS
    missing: list[str]
    action: str
    simulated: bool = False


def identity(project_id: str, item: Recommendation | dict) -> str:
    row = item.model_dump() if isinstance(item, Recommendation) else item
    return fingerprint(
        [
            project_id,
            row["site_id"],
            row["snapshot_id"],
            row["segment_id"],
            row["version"],
            row["rule"],
            row["assessments"],
            [o["id"] for o in row["observations"]],
        ]
    )[:32]


def generate(
    project: Project, store: GeographyStore, site_id: str, snapshot_id: str, segment_id: str
):
    site = store.site(site_id)
    network = store.network(site, snapshot_id)
    segment = next((s for s in network.segments if s.id == segment_id), None) if network else None
    if not network or not segment:
        raise KeyError(segment_id)
    with project.connect() as db:
        _, records = evaluate_segment(db, project, site, network, segment, store.observations(site))
        persist(db, records, now())
    return records


def evaluate_segment(
    db: Connection,
    project: Project,
    site: Site,
    network: Network,
    segment: Segment,
    observations: list[Observation],
) -> tuple[SegmentAssessment, list[Recommendation]]:
    coverage = aggregate(segment, observations, simulated=project.manifest.kind == "simulation")
    by_id = {row.id: row for row in observations}
    supported = [
        by_id[key] for key in sorted(coverage.observations + coverage.simulated_observations)
    ]
    evidence = []
    for observation in supported:
        report = observation.assessment
        row = db.execute(
            "SELECT payload FROM analytics WHERE id=?", (report.source_analytics_sha256,)
        ).fetchone()
        if row:
            evidence.append((observation, Analytics.model_validate_json(row[0])))

    records = []

    def emit(rule: str, category: Category, state: State, indicators=None):
        report_ids = sorted({row.assessment.id for row in supported})
        payload = dict(
            id="",
            version=VERSION,
            rule=rule,
            project_id=project.manifest.id,
            site_id=site.id,
            segment_id=segment.id,
            snapshot_id=network.id,
            category=category,
            state=state,
            trigger=f"{rule}_trigger",
            indicators=indicators or [],
            assessments=report_ids,
            observations=[
                {
                    "id": o.id,
                    "analysis": o.assessment.source_analysis_id,
                    "method": o.method,
                    "reference": o.reference,
                    "media_sha256": o.source_sha256,
                    "captured_at": o.captured_at.isoformat() if o.captured_at else None,
                }
                for o in supported
            ],
            srri={
                "segment_state": coverage.state,
                "value": coverage.srri,
                "bounds": coverage.srri_bounds,
                "by_assessment": {
                    o.assessment.id: o.assessment.srri.model_dump() for o in supported
                },
            },
            dqi_components={
                o.assessment.id: {
                    key: value.model_dump() for key, value in o.assessment.quality.items()
                }
                for o in supported
            },
            geography={
                "source": network.source,
                "source_sha256": network.raw_sha256,
                "attribution": network.attribution,
                "license": network.license,
                "osm_way_id": segment.osm_way_id,
                "osm_version": segment.osm_version,
                "site_source": site.source,
                "segment_length_m": segment.length_m,
            },
            missing=sorted(set(coverage.missing_indicators + coverage.reasons)),
            action=f"{rule}_action",
            simulated=coverage.simulated,
        )
        if coverage.simulated:
            payload["limitations"] = [*LIMITS, "simulation_only"]
            if payload["state"] == "supported_candidate":
                payload["state"] = "uncertain_candidate"
        payload["id"] = identity(project.manifest.id, payload)
        records.append(Recommendation.model_validate(payload))

    def inputs(key: str, predicate):
        rows = []
        for observation, analytics in evidence:
            for indicator in analytics.indicators:
                if (
                    indicator.id == key
                    and indicator.state in {"observed", "uncertain"}
                    and indicator.value is not None
                    and indicator.eligible_seconds > 0
                    and predicate(indicator.value)
                ):
                    rows.append(
                        {"observation": observation.id, **indicator.model_dump(mode="json")}
                    )
        return rows

    if not supported:
        emit("collect_observations", "further_study", "insufficient_evidence")
    else:
        for rule, key, predicate in (
            ("sidewalk_continuity", "sidewalk_continuity", lambda value: value < 0.65),
            ("path_obstruction", "possible_path_obstruction_events", lambda value: value > 0),
            ("cohabitation", "pedestrian_vehicle_cohabitation_time", lambda value: value > 0),
        ):
            rows = inputs(key, predicate)
            if rows:
                emit(rule, "inspection", "further_inspection_required", rows)
        motor, pedestrians, visibility = [], [], []
        for observation in supported:
            for row in observation.assessment.contributions:
                if row.score is None or row.raw is None:
                    continue
                value = {"observation": observation.id, **row.model_dump(mode="json")}
                if row.id == "motor_flow" and row.raw >= 10:
                    motor.append(value)
                if row.id == "pedestrian_flow" and row.raw > 0:
                    pedestrians.append(value)
                if (
                    row.id == "visibility_constraint"
                    and row.raw >= 1
                    and observation.assessment.configuration.visibility
                ):
                    visibility.append(value)
        if motor:
            emit("traffic_exposure", "further_study", "uncertain_candidate", motor)
        if pedestrians:
            emit("crossing_inspection", "inspection", "further_inspection_required", pedestrians)
        if visibility:
            state = (
                "supported_candidate"
                if all(row["raw"] == 2 for row in visibility) and coverage.state == "complete"
                else "uncertain_candidate"
            )
            emit("visibility_review", "candidate_intervention", state, visibility)
        if coverage.state != "complete" or any(
            row.assessment.dqi.state != "complete" or row.assessment.low_quality
            for row in supported
        ):
            emit("data_quality", "further_study", "further_inspection_required")
    return coverage, records


def persist(db: Connection, records: list[Recommendation], timestamp: str):
    db.executemany(
        "INSERT OR IGNORE INTO recommendations VALUES (?,?,?,?,?)",
        (
            (row.id, row.site_id, row.segment_id, timestamp, row.model_dump_json())
            for row in records
        ),
    )


def assess_site(project: Project, store: GeographyStore, site_id: str, snapshot_id: str) -> dict:
    site = store.site(site_id)
    network = store.network(site, snapshot_id)
    if network is None:
        raise KeyError(snapshot_id)
    by_segment: dict[str, list[Observation]] = defaultdict(list)
    for observation in store.observations(site):
        if observation.snapshot_id == network.id:
            for segment_id in observation.segment_ids:
                by_segment[segment_id].append(observation)
    assessments: list[SegmentAssessment] = []
    records: list[Recommendation] = []
    features: list[dict] = []
    groups: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    timestamp = now()
    with project.connect() as db:
        for segment in network.segments:
            coverage, rows = evaluate_segment(
                db, project, site, network, segment, by_segment[segment.id]
            )
            assessments.append(coverage)
            records.extend(rows)
            features.append(
                feature(
                    "LineString",
                    segment.coordinates,
                    {
                        "name": segment.osm_tags.get("name"),
                        "osm_way_id": segment.osm_way_id,
                        "assessment_state": coverage.state,
                        "srri": coverage.srri,
                        "srri_bounds": coverage.srri_bounds,
                        "missing_indicators": coverage.missing_indicators,
                        "reasons": coverage.reasons,
                        "simulated": coverage.simulated,
                        "recommendation_ids": [row.id for row in rows],
                        "recommendation_rules": [row.rule for row in rows],
                    },
                    segment.id,
                )
            )
            for row in rows:
                groups[row.category, row.rule, row.state].append(row.segment_id)
        persist(db, records, timestamp)
    return {
        "schema_version": 1,
        "version": VERSION,
        "project_id": project.manifest.id,
        "project_kind": project.manifest.kind,
        "simulated": project.manifest.kind == "simulation",
        "site_id": site.id,
        "snapshot_id": network.id,
        "evaluated_at": timestamp,
        "network": {
            "source": network.source,
            "source_sha256": network.raw_sha256,
            "attribution": network.attribution,
            "license": network.license,
        },
        "coverage": {
            "total": len(assessments),
            "observed": sum(bool(row.observations) for row in assessments),
            "unobserved": sum(
                not row.observations and not row.simulated_observations for row in assessments
            ),
            "complete": sum(row.state == "complete" for row in assessments),
            "partial": sum(row.state == "partial" for row in assessments),
            "unavailable": sum(row.srri_bounds is None for row in assessments),
        }
        | (
            {"simulated": sum(bool(row.simulated_observations) for row in assessments)}
            if project.manifest.kind == "simulation"
            else {}
        ),
        "groups": [
            {"category": category, "rule": rule, "state": state, "segment_ids": segment_ids}
            for (category, rule, state), segment_ids in sorted(groups.items())
        ],
        "segments": assessments,
        "recommendations": records,
        "geography": collection(
            features,
            schema_version=1,
            site_id=site.id,
            snapshot_id=network.id,
            evaluated_at=timestamp,
            source=network.source,
            source_sha256=network.raw_sha256,
            attribution=network.attribution,
            license=network.license,
            project_kind=project.manifest.kind,
            simulated=project.manifest.kind == "simulation",
        ),
    }


def verify_recommendations(db, project_id: str, networks: dict, *, simulated: bool = False):
    for key, site, segment, payload in db.execute(
        "SELECT id,site_id,segment_id,payload FROM recommendations"
    ):
        row = Recommendation.model_validate_json(payload)
        if (
            row.simulated != simulated
            or simulated
            and ("simulation_only" not in row.limitations or row.state == "supported_candidate")
        ):
            raise ProjectError("project_integrity")
        if (row.id, row.project_id, row.site_id, row.segment_id) != (
            key,
            project_id,
            site,
            segment,
        ):
            raise ProjectError("project_integrity")
        network = networks.get(row.snapshot_id)
        if (
            key != identity(project_id, row)
            or not network
            or network[0] != site
            or segment not in network[1]
        ):
            raise ProjectError("project_integrity")
        assessments = set()
        for item in row.observations:
            found = db.execute(
                "SELECT payload FROM records WHERE kind='observation' AND id=? AND parent=?",
                (item["id"], site),
            ).fetchone()
            if not found:
                raise ProjectError("project_integrity")
            observation = Observation.model_validate_json(found[0])
            if (
                observation.snapshot_id != row.snapshot_id
                or segment not in observation.segment_ids
                or not (
                    observation.method == "simulated"
                    if simulated
                    else observation.confirmed and observation.method in {"manual", "metadata"}
                )
                or observation.assessment.source_analysis_id != item["analysis"]
                or observation.source_sha256 != item["media_sha256"]
            ):
                raise ProjectError("project_integrity")
            assessments.add(observation.assessment.id)
        if assessments != set(row.assessments) or assessments != set(row.dqi_components):
            raise ProjectError("project_integrity")
