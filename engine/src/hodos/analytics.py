"""Recalculate Phase G indicators from persisted scene evidence."""

import argparse
import csv
import io
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import ceil, floor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from hodos.datasets import CANONICAL
from hodos.detection_types import AnalysisResult, FrameResult, MediaInfo
from hodos.scene_fusion import SurfaceGrid
from hodos.scene_types import EvidenceState, SceneModel
from hodos.semantic_data import SUPPORTED
from hodos.tracking import inside_polygon
from hodos.tracking_types import CameraMode, CountEvent, Point, TrackingConfig

METHOD = "hodos-analytics-v1"
PEOPLE = {"person", "pedestrian"}
VEHICLES = {"car", "bus", "truck", "motorcycle"}
HEAVY = {"bus", "truck"}
USERS = PEOPLE | VEHICLES | {"bicycle", "rider"}
type State = EvidenceState | Literal["insufficient_data"]


class Indicator(BaseModel):
    id: str
    definition: str
    unit: str
    state: State
    value: float | None
    numerator: float | None
    denominator: float | None
    eligible_seconds: float
    coverage: float | None
    evidence: list[str]
    limitations: list[str]


class TrajectorySegment(BaseModel):
    track_id: int
    label: str
    start: Point
    end: Point
    seconds: float


class Analytics(BaseModel):
    schema_version: Literal[1] = 1
    methodology: str = METHOD
    source_analysis_id: str
    source: MediaInfo | None
    camera_mode: CameraMode
    models: dict[str, SceneModel]
    tracking_reliability: dict[str, float]
    tracking_reliability_scope: str
    configuration: dict[str, float | int]
    geometry: TrackingConfig
    source_class_ids: list[int] | None = None
    limitations: list[str]
    coverage: dict[str, float | int | None]
    indicators: list[Indicator]
    passages: list[CountEvent]
    bins: list[dict]
    trajectories: list[TrajectorySegment]
    heatmap: list[list[float]]
    regions: dict[str, dict[str, float | int]]
    eligibility: dict[str, list[tuple[float, float]]]


@dataclass(frozen=True)
class Interval:
    left: FrameResult
    right: FrameResult
    start: float
    end: float

    @property
    def duration(self):
        return self.end - self.start


def definition(key: str) -> str:
    prefix = key.split(".")[0]
    descriptions = {
        "flow": (
            "Observed class passages divided by eligible tracking minutes, per line and direction."
        ),
        "directional": (
            "Observed road-user passages across a configured line in the specified direction."
        ),
        "passages": "Observed passages in the specified class, line and direction.",
        "heavy_share": "Bus and truck passages divided by all observed motor-vehicle passages.",
        "composition": "Class object-seconds divided by all visible road-user object-seconds.",
        "mean_occupancy": (
            "Visible road-user object-seconds divided by eligible object observation seconds."
        ),
        "unique_tracks": (
            "Distinct session track identifiers, subject to fragmentation and identity switches."
        ),
        "road_surface": (
            "Mean fraction of labelled image cells classified as road in fresh usable masks."
        ),
        "sidewalk_surface": (
            "Mean fraction of labelled image cells classified as sidewalk in fresh usable masks."
        ),
        "sidewalk_presence": (
            "Fraction of usable fresh masks with at least one predicted sidewalk cell."
        ),
        "sidewalk_continuity": (
            "Mean fraction of usable rows containing sidewalk, conditional on a sidewalk "
            "prediction."
        ),
        "surface_separation": (
            "Mean fraction of rows with both labels where no road cell interrupts the "
            "sidewalk span."
        ),
        "region_entry": "Observed tracked entries into the configured polygon.",
        "region_exit": "Observed tracked exits from the configured polygon.",
        "region_dwell": (
            "Sum of eligible continuous track durations with both endpoints inside the polygon."
        ),
    }
    if prefix in descriptions:
        return descriptions[prefix]
    if prefix.endswith("_time"):
        return "Eligible intervals with matching tracks and relationship at both endpoints."
    if prefix.endswith("_events"):
        return (
            "Number of persistent scene windows with source observation IDs for this relationship."
        )
    return "This evidence requires a supported taxonomy or calibrated measurement."


def intervals(result: AnalysisResult, gap: float) -> list[Interval]:
    rows = {}
    for frame in result.frames:
        if frame.timestamp_seconds is not None:
            rows.setdefault(frame.timestamp_seconds, []).append(frame)
    # Conflicting duplicate times cut continuity instead of manufacturing support.
    times = sorted(rows)
    return [
        Interval(rows[a][0], rows[b][0], a, b)
        for a, b in zip(times, times[1:], strict=False)
        if len(rows[a]) == len(rows[b]) == 1
        and rows[a][0].frame_index < rows[b][0].frame_index
        and b - a <= gap + 1e-8
    ]


def available(frame: FrameResult, stage: str) -> bool:
    if frame.scene is None:
        return False
    states = frame.scene.stages
    if stage == "objects":
        return any(
            states[role].status == "ok" for role in ("instance", "detector") if role in states
        ) and not any(
            states[role].status == "failed" for role in ("instance", "detector") if role in states
        )
    if stage == "semantic_available":
        return frame.scene.semantic.status in {"current", "aged"}
    if stage == "semantic":
        return frame.scene.semantic.status == "current"
    return stage in states and states[stage].status == "ok"


def surface(frame: FrameResult) -> tuple[dict[str, float], float | None, float | None]:
    if not frame.semantic or not frame.scene or not available(frame, "semantic"):
        return {}, None, None
    grid = SurfaceGrid(frame.semantic, frame.scene.semantic).grid
    width, height = grid.size
    labels = grid.tobytes()
    counts = Counter(value for value in labels if value < len(SUPPORTED))
    valid = sum(counts.values())
    if not valid or valid < width * height / 2:
        return {}, None, None
    fractions = {name: counts[i] / valid for i, name in enumerate(SUPPORTED)}
    road, sidewalk = SUPPORTED.index("road"), SUPPORTED.index("sidewalk")
    sidewalk_rows = []
    separate = []
    for offset in range(0, len(labels), width):
        row = labels[offset : offset + width]
        if sum(value < len(SUPPORTED) for value in row) < width / 2:
            continue
        has_walk = sidewalk in row
        sidewalk_rows.append(has_walk)
        if has_walk and road in row:
            separate.append(
                road not in row[row.index(sidewalk) : row.rindex(bytes([sidewalk])) + 1]
            )
    return (
        fractions,
        sum(sidewalk_rows) / len(sidewalk_rows) if sidewalk_rows and sidewalk in counts else None,
        sum(separate) / len(separate) if separate else None,
    )


def calculate(result: AnalysisResult, bin_seconds: int = 5) -> Analytics:
    if result.schema_version != 3 or result.scene is None or not 1 <= bin_seconds <= 3600:
        raise ValueError("analytics_scene_required")
    scene = result.scene
    fixed = result.configuration.camera_mode == "stationary"
    timed = result.configuration.kind == "video"
    track = result.tracking
    geo = result.configuration.tracking
    sampling_rate = result.configuration.sample_hz
    source_fps = result.source.fps if result.source else None
    gap = 1.6 / min(sampling_rate, source_fps or sampling_rate)
    pairs = intervals(result, gap)
    frame_times = [f.timestamp_seconds for f in result.frames if f.timestamp_seconds is not None]
    span = max(frame_times) - min(frame_times) if frame_times else 0
    nominal_duration = result.source.duration_seconds if result.source else None
    stages = {
        role: [p for p in pairs if all(available(f, role) for f in (p.left, p.right))]
        for role in ("objects", "tracking", "semantic_available")
    }
    processed = [f for f in result.frames if available(f, "objects")]
    # Valid masks retain their origin. Pixel summaries use each fresh mask once.
    surfaces = {f.frame_index: surface(f) for f in result.frames if available(f, "semantic")}
    valid_surfaces = {index: sample for index, sample in surfaces.items() if sample[0]}
    track_pairs = [
        p
        for p in stages["tracking"]
        if available(p.left, "objects") and available(p.right, "objects")
    ]
    interaction = [
        p
        for p in track_pairs
        if available(p.left, "semantic_available") and available(p.right, "semantic_available")
    ]
    supported = {(p.start, p.end): p.duration for p in track_pairs}
    known_tracks = {row.id: row for row in track.tracks} if track else {}
    continuous = {
        (row.id, b.seconds)
        for row in known_tracks.values()
        for a, b in zip(row.trajectory, row.trajectory[1:], strict=False)
        if b.continuous and (a.seconds, b.seconds) in supported
    }
    coverage: dict[str, float | int | None] = {
        "media_seconds_estimate": nominal_duration,
        "analyzed_seconds": span,
        "decoded_frames": result.decoded_frames,
        "sampled_frames": len(result.frames),
        "processed_frames": len(processed),
        "skipped_frames": max(0, result.decoded_frames - len(result.frames)),
        "failed_frames": sum(
            bool(f.scene and any(stage.status == "failed" for stage in f.scene.stages.values()))
            for f in result.frames
        ),
        "fresh_masks": len(surfaces),
        "valid_fresh_masks": len(valid_surfaces),
        "reused_masks": sum(
            bool(f.scene and f.scene.semantic.status == "aged") for f in result.frames
        ),
        "missing_masks": sum(not available(f, "semantic_available") for f in result.frames),
        "attributed_seconds": sum(p.duration for p in pairs),
        **{f"{key}_seconds": sum(p.duration for p in value) for key, value in stages.items()},
    }
    geometry_available = fixed and timed and bool(track and track.counting_enabled)
    seen = set()
    events = []
    for event in track.events if track and geometry_available else []:
        key = (event.track_id, event.geometry_id, event.kind, event.direction, event.seconds)
        if key not in seen and (event.track_id, event.seconds) in continuous:
            seen.add(key)
            events.append(event)
    classes = dict(enumerate(CANONICAL))
    selected = result.configuration.classes
    user_scope = USERS & {classes.get(i, "") for i in selected} if selected else USERS

    def label(event: CountEvent):
        return classes.get(event.canonical_id, "")

    indicators = []
    limits = sorted(set(scene.limits + ["experimental_models", "observed_tracks_only"]))

    def add(
        key,
        unit,
        numerator,
        denominator,
        eligible,
        evidence=(),
        state: State = "uncertain",
        limitation=(),
        coverage_override=None,
    ):
        seconds = sum(p.duration for p in eligible)
        value = numerator / denominator if numerator is not None and denominator else None
        if value is None and state in {"observed", "uncertain", "not_detected"}:
            state = "insufficient_data"
        indicators.append(
            Indicator(
                id=key,
                definition=definition(key),
                unit=unit,
                state=state,
                value=value,
                numerator=numerator,
                denominator=denominator,
                eligible_seconds=seconds,
                coverage=coverage_override
                if coverage_override is not None
                else seconds / span
                if span
                else None,
                evidence=list(dict.fromkeys(evidence)),
                limitations=[*limits, *limitation],
            )
        )

    for line in geo.lines:
        for direction in ("negative_to_positive", "positive_to_negative"):
            passages = [
                e
                for e in events
                if e.geometry_id == line.id
                and e.kind == "crossing"
                and e.direction == direction
                and label(e) in user_scope
            ]
            refs = [f"tracking:{e.track_id}:{e.geometry_id}:{e.kind}:{e.seconds}" for e in passages]
            line_scope = f"{line.id}.{direction}"
            seconds = sum(p.duration for p in track_pairs)
            add(
                f"directional.{line_scope}",
                "passages",
                len(passages) if seconds else None,
                1,
                track_pairs,
                refs,
            )
            for category, names in (
                ("vehicle", VEHICLES),
                ("pedestrian", PEOPLE),
                ("bicycle", {"bicycle"}),
            ):
                count = sum(label(e) in names for e in passages)
                enabled = bool(names & user_scope)
                add(
                    f"flow.{line_scope}.{category}",
                    "passages/min",
                    count if seconds and enabled else None,
                    seconds / 60 if enabled else None,
                    track_pairs if enabled else [],
                    refs,
                    state="uncertain" if enabled else "not_applicable",
                )
            for name in sorted(user_scope):
                add(
                    f"passages.{line_scope}.{name}",
                    "passages",
                    sum(label(e) == name for e in passages) if seconds else None,
                    1,
                    track_pairs,
                    refs,
                )
            vehicles = sum(label(e) in VEHICLES for e in passages)
            add(
                f"heavy_share.{line_scope}",
                "fraction",
                sum(label(e) in HEAVY for e in passages) if vehicles else None,
                vehicles,
                track_pairs if VEHICLES & user_scope else [],
                refs,
                state="uncertain" if VEHICLES & user_scope else "not_applicable",
            )
    if not geo.lines:
        for category in ("vehicle", "pedestrian", "bicycle"):
            add(
                f"flow.{category}",
                "passages/min",
                None,
                None,
                [],
                state="insufficient_data" if fixed and timed else "not_applicable",
                limitation=["configured_line_required"],
            )

    def users(frame: FrameResult):
        return [d for d in frame.detections if d.label in user_scope]

    object_time: dict[str, float] = defaultdict(float)
    for pair in stages["objects"]:
        for detection in users(pair.left):
            object_time[detection.label] += pair.duration
    object_seconds = sum(p.duration for p in stages["objects"])
    add(
        "mean_occupancy",
        "objects",
        sum(object_time.values()) if object_seconds else None,
        object_seconds,
        stages["objects"],
        [f"frame:{p.left.frame_index}" for p in stages["objects"]],
        state="not_applicable" if not timed else "uncertain",
    )
    for name, seconds in sorted(object_time.items()):
        add(
            f"composition.{name}",
            "fraction",
            seconds,
            sum(object_time.values()),
            stages["objects"],
            [
                f"frame:{p.left.frame_index}"
                for p in stages["objects"]
                if any(d.label == name for d in users(p.left))
            ],
        )
    add(
        "unique_tracks",
        "track_ids",
        len(known_tracks)
        if track and any(available(f, "tracking") for f in result.frames)
        else None,
        1,
        track_pairs,
        [f"track:{key}" for key in known_tracks],
        state="uncertain" if timed else "not_applicable",
    )

    for metric, index, name in (
        ("road_surface", 0, "road"),
        ("sidewalk_surface", 0, "sidewalk"),
        ("sidewalk_presence", 0, "sidewalk"),
        ("sidewalk_continuity", 1, ""),
        ("surface_separation", 2, ""),
    ):
        samples = {
            key: (
                float(sample[0].get(name, 0) > 0)
                if metric == "sidewalk_presence"
                else sample[0].get(name, 0)
            )
            if index == 0
            else sample[1]
            if index == 1
            else sample[2]
            for key, sample in valid_surfaces.items()
        }
        values = {key: val for key, val in samples.items() if val is not None}
        total = sum(values.values()) if values else None
        add(
            metric,
            "fraction",
            total,
            len(values),
            [],
            [f"frame:{key}" for key in values],
            state="not_detected" if total == 0 and metric == "sidewalk_presence" else "uncertain",
            limitation=["fresh_mask_snapshot_mean", "image_plane_only"],
            coverage_override=len(values) / len(result.frames) if result.frames else None,
        )
    for name in ("crosswalk", "curb", "barrier", "physical_speed", "physical_distance"):
        add(
            name,
            "unavailable",
            None,
            None,
            [],
            state="unsupported" if name in {"crosswalk", "curb", "barrier"} else "not_applicable",
        )

    def positive(frame, kind):
        return (
            [
                o
                for o in frame.scene.observations
                if o.kind == kind and o.state in {"observed", "uncertain"}
            ]
            if frame.scene
            else []
        )

    for kind in (
        "person_on_road",
        "person_on_sidewalk",
        "vehicle_on_road",
        "possible_path_obstruction",
        "shared_region",
        "pedestrian_vehicle_cohabitation",
        "stationary_vehicle",
    ):
        required = (
            track_pairs
            if kind in {"shared_region", "pedestrian_vehicle_cohabitation", "stationary_vehicle"}
            else interaction
        )
        applicable = timed and (
            kind not in {"shared_region", "pedestrian_vehicle_cohabitation", "stationary_vehicle"}
            or fixed
        )
        if kind in {"shared_region", "pedestrian_vehicle_cohabitation"} and not geo.regions:
            required = []
        support = []
        seconds = 0.0
        eligible = []
        for p in required if applicable else []:
            source_kind = "shared_region" if kind == "pedestrian_vehicle_cohabitation" else kind
            if source_kind in {
                "person_on_road",
                "person_on_sidewalk",
                "vehicle_on_road",
                "possible_path_obstruction",
            } and any(
                o.kind
                in (
                    {"vehicle_on_pedestrian_area"}
                    if kind == "possible_path_obstruction"
                    else {kind}
                )
                and o.state == "unknown"
                for f in (p.left, p.right)
                if f.scene
                for o in f.scene.observations
            ):
                continue
            eligible.append(p)
            right = {
                (tuple(o.track_ids), o.region): o
                for o in positive(p.right, source_kind)
                if o.track_ids and len(o.track_ids) == len(o.object_ids)
            }
            left = {
                (tuple(o.track_ids), o.region): o
                for o in positive(p.left, source_kind)
                if o.track_ids and len(o.track_ids) == len(o.object_ids)
            }
            for (ids, _), obs in left.items():
                participants = {known_tracks[i].label for i in ids if i in known_tracks}
                if kind == "pedestrian_vehicle_cohabitation" and not (
                    participants & PEOPLE and participants & VEHICLES
                ):
                    continue
                if (
                    ids
                    and len(ids) == len(obs.object_ids)
                    and all((key, p.end) in continuous for key in ids)
                    and (other := right.get((ids, obs.region)))
                ):
                    support.extend((obs.id, other.id))
                    seconds += p.duration
        add(
            f"{kind}_time",
            "group-seconds"
            if kind in {"shared_region", "pedestrian_vehicle_cohabitation"}
            else "object-seconds",
            seconds if eligible else None,
            1,
            eligible,
            support,
            state="uncertain" if applicable else "not_applicable",
        )
    for kind in ("possible_path_obstruction", "stationary_vehicle"):
        persist = [e for e in scene.events if e.kind == kind]
        support = (
            interaction if kind == "possible_path_obstruction" else track_pairs if fixed else []
        )
        add(
            f"{kind}_events",
            "events",
            len(persist) if support else None,
            1,
            support,
            [oid for e in persist for oid in e.observation_ids],
            state="not_applicable"
            if not timed or kind == "stationary_vehicle" and not fixed
            else "uncertain",
        )

    bins = defaultdict(
        lambda: {
            "passages": 0,
            "eligible_seconds": 0.0,
            "object_seconds": 0.0,
            "object_coverage_seconds": 0.0,
        }
    )
    for pair in stages["objects"]:
        for index in range(floor(pair.start / bin_seconds), ceil(pair.end / bin_seconds)):
            portion = min(pair.end, (index + 1) * bin_seconds) - max(
                pair.start, index * bin_seconds
            )
            bins[index]["object_seconds"] += portion * len(users(pair.left))
            bins[index]["object_coverage_seconds"] += portion
    for pair in track_pairs if geometry_available and geo.lines else []:
        for index in range(floor(pair.start / bin_seconds), ceil(pair.end / bin_seconds)):
            bins[index]["eligible_seconds"] += min(pair.end, (index + 1) * bin_seconds) - max(
                pair.start, index * bin_seconds
            )
    for event in events:
        if event.kind == "crossing" and label(event) in USERS:
            # An endpoint event belongs to the preceding support interval.
            bins[max(0, ceil(event.seconds / bin_seconds) - 1)]["passages"] += 1

    heatmap = [[0.0] * 16 for _ in range(12)]
    segments = []
    for row in known_tracks.values():
        for a, b in zip(row.trajectory, row.trajectory[1:], strict=False):
            duration = supported.get((a.seconds, b.seconds))
            if duration and b.continuous:
                if fixed:
                    x, y = a.anchor
                    heatmap[min(11, int(y * 12))][min(15, int(x * 16))] += duration
                segments.append(
                    TrajectorySegment(
                        track_id=row.id,
                        label=row.label,
                        start=a.anchor,
                        end=b.anchor,
                        seconds=a.seconds,
                    )
                )

    regions = {}
    for region in geo.regions:
        transitions = [e for e in events if e.geometry_id == region.id and label(e) in USERS]
        dwell = sum(
            supported.get((a.seconds, b.seconds), 0)
            for row in known_tracks.values()
            if row.label in USERS
            for a, b in zip(row.trajectory, row.trajectory[1:], strict=False)
            if b.continuous
            and inside_polygon(a.anchor, region.points)
            and inside_polygon(b.anchor, region.points)
        )
        regions[region.id] = (
            {
                "group_seconds": sum(
                    p.duration
                    for p in track_pairs
                    if any(o.region == region.id for o in positive(p.left, "shared_region"))
                    and any(o.region == region.id for o in positive(p.right, "shared_region"))
                )
            }
            if track_pairs
            else {}
        )
        refs = [f"tracking:{e.track_id}:{e.geometry_id}:{e.kind}:{e.seconds}" for e in transitions]
        for kind in ("entry", "exit"):
            add(
                f"region_{kind}.{region.id}",
                "events",
                sum(e.kind == kind for e in transitions) if track_pairs else None,
                1,
                track_pairs,
                refs,
            )
        add(
            f"region_dwell.{region.id}",
            "track-seconds",
            dwell if track_pairs else None,
            1,
            track_pairs,
            [f"track:{row.id}" for row in known_tracks.values() if region.id in row.dwell_seconds],
            limitation=["continuous_inside_endpoints"],
        )

    return Analytics(
        source_analysis_id=result.id,
        source=result.source,
        camera_mode=result.configuration.camera_mode,
        models={str(role): model for role, model in scene.models.items()},
        tracking_reliability=scene.tracking_reliability,
        tracking_reliability_scope=scene.tracking_reliability_scope,
        configuration={
            "bin_seconds": bin_seconds,
            "gap_seconds": gap,
            "heatmap_columns": 16,
            "heatmap_rows": 12,
            "sample_hz": result.configuration.sample_hz,
        },
        geometry=geo,
        source_class_ids=selected,
        limitations=limits,
        coverage=coverage,
        indicators=indicators,
        passages=events,
        bins=[
            dict(start_seconds=index * bin_seconds, **values)
            for index, values in sorted(bins.items())
        ],
        trajectories=segments,
        heatmap=heatmap if fixed and track_pairs else [],
        regions=regions,
        eligibility={
            k: [(p.start, p.end) for p in v]
            for k, v in dict(
                stages,
                passages=track_pairs if geometry_available and geo.lines else [],
                interaction=interaction,
            ).items()
        },
    )


def as_csv(report: Analytics) -> str:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    config = json.dumps(
        {
            **report.configuration,
            "geometry": report.geometry.model_dump(mode="json"),
            "source_class_ids": report.source_class_ids,
        },
        separators=(",", ":"),
    )
    models = json.dumps(
        {role: model.model_dump(mode="json") for role, model in report.models.items()},
        separators=(",", ":"),
    )
    writer.writerow(
        (
            "analysis_id",
            "methodology",
            "camera_mode",
            "id",
            "definition",
            "state",
            "value",
            "unit",
            "numerator",
            "denominator",
            "eligible_seconds",
            "coverage",
            "evidence",
            "limitations",
            "source_sha256",
            "models",
            "configuration",
        )
    )
    for row in report.indicators:
        writer.writerow(
            (
                report.source_analysis_id,
                report.methodology,
                report.camera_mode,
                row.id,
                row.definition,
                row.state,
                row.value,
                row.unit,
                row.numerator,
                row.denominator,
                row.eligible_seconds,
                row.coverage,
                " ".join(row.evidence),
                " ".join(row.limitations),
                report.source.sha256 if report.source else None,
                models,
                config,
            )
        )
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--bin-seconds", type=int, default=5)
    args = parser.parse_args()
    result = AnalysisResult.model_validate_json(args.scene.read_bytes())
    report = calculate(result, args.bin_seconds)
    with args.output.open("x", encoding="utf-8", newline="") as output:
        output.write(
            as_csv(report)
            if args.output.suffix.lower() == ".csv"
            else report.model_dump_json(indent=2)
        )


if __name__ == "__main__":
    main()
