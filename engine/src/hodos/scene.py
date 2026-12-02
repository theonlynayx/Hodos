"""Conservative scene interpretation over one decoded media timeline."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from math import hypot
from typing import cast

from hodos.detection_types import Detection, DetectionConfig, FrameResult, SemanticLayer
from hodos.scene_fusion import (
    ObjectOutput,
    SurfaceGrid,
    associate,
    ground_contact,
    surface_evidence,
)
from hodos.scene_types import (
    EvidenceState,
    FrameIdentity,
    LinkedObject,
    MaskValidity,
    ModelRole,
    SceneConfig,
    SceneEvent,
    SceneFrame,
    SceneModel,
    SceneObservation,
    SceneResult,
    StageEvidence,
)
from hodos.tracking import TrackSession, inside_polygon

FAILURES = (OSError, RuntimeError, ValueError, ImportError, KeyError, IndexError)
VEHICLES = frozenset({"car", "truck", "bus", "motorcycle"})
PEOPLE = frozenset({"person", "pedestrian"})
REGION_USERS = PEOPLE | VEHICLES | {"bicycle", "rider"}
PERSISTENT = frozenset(
    {
        "person_on_sidewalk",
        "person_on_road",
        "vehicle_on_road",
        "vehicle_on_pedestrian_area",
        "possible_path_obstruction",
        "shared_region",
        "stationary_vehicle",
    }
)


@dataclass
class EventWindow:
    first: FrameIdentity
    last: FrameIdentity
    observations: list[str]
    uncertain: bool
    key: tuple[str, tuple[int, ...], str | None]


class Timeline:
    def __init__(self, min_seconds: float, max_gap: float):
        self.minimum, self.max_gap = min_seconds, max_gap
        self.open: dict[tuple[str, tuple[int, ...], str | None], EventWindow] = {}
        self.events: list[SceneEvent] = []

    def close(self, window: EventWindow, reason: str) -> None:
        start, end = window.first.seconds, window.last.seconds
        if start is None or end is None or end - start < self.minimum:
            return
        kind, tracks, region = window.key
        self.events.append(
            SceneEvent(
                id=len(self.events) + 1,
                kind=kind,
                track_ids=list(tracks),
                region=region,
                state="uncertain" if window.uncertain else "observed",
                first_frame=window.first.index,
                last_frame=window.last.index,
                start_seconds=start,
                end_seconds=end,
                duration_seconds=end - start,
                observation_ids=window.observations,
                closed_by=reason,
            )
        )

    def update(self, frame: FrameIdentity, observations: list[SceneObservation]) -> None:
        if frame.seconds is None:
            return
        current = {}
        for obs in observations:
            if (
                obs.kind in PERSISTENT
                and obs.track_ids
                and len(obs.track_ids) == len(obs.object_ids)
                and obs.state in {"observed", "uncertain"}
            ):
                key = (obs.kind, tuple(sorted(obs.track_ids)), obs.region)
                current[key] = obs
        for key, old in tuple(self.open.items()):
            if key not in current or (
                old.last.seconds is not None and frame.seconds - old.last.seconds > self.max_gap
            ):
                self.close(old, "evidence_gap")
                del self.open[key]
        for key, obs in current.items():
            window = self.open.get(key)
            if window is None:
                self.open[key] = EventWindow(frame, frame, [obs.id], obs.state == "uncertain", key)
            else:
                window.last = frame
                window.observations.append(obs.id)
                window.uncertain |= obs.state == "uncertain"

    def finish(self, status: str) -> list[SceneEvent]:
        for window in self.open.values():
            self.close(window, status)
        self.open.clear()
        return self.events


class SemanticSchedule:
    def __init__(self, settings: SceneConfig, stationary: bool):
        self.settings, self.stationary = settings, stationary
        self.last_attempt: float | None = None
        self.cached: tuple[FrameIdentity, SemanticLayer] | None = None

    def get(self, frame: FrameIdentity, predict, image):
        at = frame.seconds
        if (
            at is None
            or self.last_attempt is None
            or at - self.last_attempt + 1e-6 >= self.settings.semantic_interval_seconds
        ):
            self.last_attempt = at
            self.cached = None
            try:
                layer = SemanticLayer.model_validate(predict(image, frame.width, frame.height))
                validity = MaskValidity(status="current", origin=frame, age_seconds=0)
                grid = SurfaceGrid(layer, validity)
            except FAILURES as exc:
                return None, None, StageEvidence(status="failed", code=type(exc).__name__)
            self.cached = (frame, layer) if self.stationary and at is not None else None
            return layer, grid, StageEvidence(status="ok")
        if self.cached and self.stationary:
            origin, layer = self.cached
            age = at - cast(float, origin.seconds)
            if (
                (origin.source_sha256, origin.width, origin.height)
                == (
                    frame.source_sha256,
                    frame.width,
                    frame.height,
                )
                and origin.index < frame.index
                and 0 < age <= self.settings.semantic_max_age_seconds
            ):
                validity = MaskValidity(status="aged", origin=origin, age_seconds=age)
                return layer, SurfaceGrid(layer, validity), StageEvidence(status="reused")
        return None, None, StageEvidence(status="not_sampled")


class SceneSession:
    def __init__(
        self,
        config: DetectionConfig,
        predictors: dict[ModelRole, Callable],
        failures: dict[ModelRole, str],
        models: dict[ModelRole, SceneModel],
    ):
        assert config.scene is not None
        self.config, self.settings = config, config.scene
        self.predictors, self.failures, self.models = predictors, failures, models
        self.tracker: TrackSession | None = None
        self.tracker_error: str | None = None
        self.timed = config.kind == "video"
        fixed = config.camera_mode == "stationary" and self.timed
        self.stationary = fixed
        self.semantic = SemanticSchedule(self.settings, fixed)
        self.gap = 1.6 / config.sample_hz
        self.timeline = Timeline(self.settings.persistence_seconds, self.gap)
        self.stationary_windows: dict[int, tuple[float, float, float, float]] = {}
        self.last_identity: FrameIdentity | None = None
        self.stage_counts: dict[str, Counter[str]] = {}
        self.last_tracks: set[int] = set()
        self.seen_tracks: set[int] = set()
        self.track_gap = False

    def start_tracking(self, fps: float) -> None:
        self.gap = max(self.gap, 1.6 / fps)
        self.timeline.max_gap = self.gap
        try:
            self.tracker = TrackSession(
                self.config.tracking,
                self.config.camera_mode,
                min(
                    fps,
                    self.config.sample_hz,
                ),
            )
        except FAILURES as exc:
            self.tracker_error = type(exc).__name__

    def objects(self, role: ModelRole, frame: FrameIdentity, image):
        if role in self.failures:
            return None, StageEvidence(status="failed", code=self.failures[role])
        predict = self.predictors.get(role)
        if predict is None:
            return None, StageEvidence(status="not_requested")
        try:
            rows = predict(image, frame.width, frame.height)
            # Share the existing coordinate validation at the model boundary.
            FrameResult(
                frame_index=frame.index, width=frame.width, height=frame.height, detections=rows
            )
        except FAILURES as exc:
            return None, StageEvidence(status="failed", code=type(exc).__name__)
        return ObjectOutput(frame, rows), StageEvidence(status="ok")

    def _observations(
        self,
        frame: FrameIdentity,
        objects: list[tuple[Detection, LinkedObject]],
        stage: dict[str, StageEvidence],
        surfaces: SurfaceGrid | None,
        transitions: list,
    ) -> list[SceneObservation]:
        observations: list[SceneObservation] = []
        detections = [item for item, _ in objects]

        def add(kind: str, state: EvidenceState, members=(), **kwargs):
            roles = {link.primary for _, link in members}
            if any(link.linked_indices for _, link in members):
                roles.add("detector")
            if kwargs.get("surface") is not None and surfaces is not None:
                roles.add("semantic")
            if kind == "semantic_surface":
                roles.add("semantic")
            if kind == "road_users":
                roles.update(role for role in ("instance", "detector") if role in self.models)
            observations.append(
                SceneObservation(
                    id=f"{frame.index}.{len(observations) + 1}",
                    kind=kind,
                    state=state,
                    completeness=(
                        "unavailable"
                        if state in {"unknown", "unsupported", "not_applicable"}
                        else "partial"
                        if state == "uncertain"
                        else "complete"
                    ),
                    object_ids=[link.id for _, link in members],
                    track_ids=sorted(
                        {link.track_id for _, link in members if link.track_id is not None}
                    ),
                    models=sorted(roles),
                    **kwargs,
                )
            )

        if any(stage[role].status == "ok" for role in ("instance", "detector")):
            if not objects:
                incomplete = any(
                    stage[role].status == "failed" for role in ("instance", "detector")
                )
                add(
                    "road_users",
                    "unknown" if incomplete else "not_detected",
                    reasons=["partial_object_output" if incomplete else "empty_object_output"],
                )
        else:
            add("road_users", "unknown", reasons=["object_output_unavailable"])
        if surfaces is None:
            add("semantic_surface", "unknown", reasons=["semantic_missing"])

        previous_windows = self.stationary_windows
        self.stationary_windows = {}
        for item, link in objects:
            if item.label not in PEOPLE | VEHICLES:
                continue
            members = [(item, link)]
            patch = surface_evidence(frame, item, detections, surfaces)
            association_limits = []
            if link.association in {"ambiguous", "conflicting"}:
                association_limits.append("object_association_uncertain")
            if item.confidence < self.config.confidence:
                association_limits.append("track_only_detection")
            if stage["instance"].status == "failed" or stage["detector"].status == "failed":
                association_limits.append("partial_object_output")
            hypotheses = (
                (("person_on_sidewalk", "sidewalk"), ("person_on_road", "road"))
                if (item.label in PEOPLE)
                else (("vehicle_on_road", "road"), ("vehicle_on_pedestrian_area", "sidewalk"))
            )
            for kind, label in hypotheses:
                state: EvidenceState
                if patch.state == "unknown":
                    state = "unknown"
                elif patch.label == label:
                    state = (
                        "uncertain"
                        if association_limits or patch.state == "uncertain"
                        else "observed"
                    )
                elif patch.state == "uncertain":
                    state = "unknown"
                else:
                    state = "not_detected"
                add(
                    kind,
                    state,
                    members,
                    surface=patch,
                    reasons=[*patch.reasons, *association_limits],
                )
                if kind == "vehicle_on_pedestrian_area" and state in {"observed", "uncertain"}:
                    add(
                        "possible_path_obstruction",
                        "uncertain",
                        members,
                        surface=patch,
                        reasons=[*patch.reasons, "path_continuity_unverified"],
                    )
            if (
                not self.stationary
                or frame.seconds is None
                or link.track_id is None
                or item.label not in VEHICLES
            ):
                continue
            x, y = patch.anchor[0] / frame.width, patch.anchor[1] / frame.height
            at = frame.seconds
            start, ax, ay, prior = previous_windows.get(link.track_id, (at, x, y, at))
            deviation = hypot(x - ax, y - ay)
            if deviation > self.settings.stationary_displacement or at - prior > self.gap:
                start, ax, ay, deviation = at, x, y, 0.0
            self.stationary_windows[link.track_id] = (start, ax, ay, at)
            if at - start >= self.settings.stationary_seconds:
                add(
                    "stationary_vehicle",
                    "uncertain",
                    members,
                    reasons=["image_displacement_only"],
                    geometry={
                        "window_start_seconds": start,
                        "duration_seconds": at - start,
                        "normalized_displacement": deviation,
                    },
                )
        for region in self.config.tracking.regions:
            members = []
            for item, link in objects:
                if item.label not in REGION_USERS:
                    continue
                x, y, _ = ground_contact(item)
                if inside_polygon((x / frame.width, y / frame.height), region.points):
                    members.append((item, link))
            if len(members) >= 2:
                add(
                    "shared_region",
                    "uncertain",
                    members,
                    region=region.id,
                    reasons=["image_space_overlap_only"],
                )
        for event in transitions:
            if event.kind not in {"entry", "exit"}:
                continue
            members = [(det, link) for det, link in objects if link.track_id == event.track_id]
            if members:
                add(
                    f"region_{event.kind}",
                    "uncertain",
                    members,
                    region=event.geometry_id,
                    reasons=["track_and_boundary_uncertainty"],
                )
        return observations

    def frame(self, identity: FrameIdentity, image, heartbeat: Callable[[], None]) -> FrameResult:
        prior = self.last_identity
        if prior and (
            identity.source_sha256 != prior.source_sha256
            or identity.index <= prior.index
            or (
                prior.seconds is not None
                and (identity.seconds is None or identity.seconds <= prior.seconds)
            )
        ):
            raise ValueError("Scene source frames are out of order")
        self.last_identity = identity
        stages = {}
        instance, stages["instance"] = self.objects("instance", identity, image)
        heartbeat()
        detector, stages["detector"] = self.objects("detector", identity, image)
        heartbeat()
        if "semantic" in self.predictors:
            layer, grid, stages["semantic"] = self.semantic.get(
                identity,
                self.predictors["semantic"],
                image,
            )
        else:
            layer, grid = None, None
            stages["semantic"] = StageEvidence(status="failed", code=self.failures.get("semantic"))
        heartbeat()
        fused = associate(identity, instance, detector, self.settings)
        transitions = []
        if self.tracker is not None and self.tracker_error is None and identity.seconds is not None:
            start = len(self.tracker.counting.events)
            try:
                track_ids = self.tracker.update(
                    [det for det, _ in fused],
                    identity.width,
                    identity.height,
                    identity.index,
                    identity.seconds,
                )
                for index, track_id in track_ids.items():
                    fused[index][0].track_id = track_id
                    fused[index][1].track_id = track_id
                transitions = self.tracker.counting.events[start:]
                active_ids = set(track_ids.values())
                if (
                    self.last_tracks - active_ids
                    or (active_ids - self.last_tracks) & self.seen_tracks
                ):
                    self.track_gap = True
                self.seen_tracks.update(active_ids)
                self.last_tracks = active_ids
                stages["tracking"] = StageEvidence(status="ok")
            except FAILURES as exc:
                self.tracker_error = type(exc).__name__
                stages["tracking"] = StageEvidence(status="failed", code=self.tracker_error)
        else:
            stages["tracking"] = StageEvidence(
                status="failed" if self.tracker_error else "not_requested",
                code=self.tracker_error,
            )
        visible = [
            (det, link)
            for det, link in fused
            if det.confidence >= self.config.confidence or link.track_id
        ]
        observations = self._observations(identity, visible, stages, grid, transitions)
        self.timeline.update(identity, observations)
        for name, outcome in stages.items():
            self.stage_counts.setdefault(name, Counter())[outcome.status] += 1
        return FrameResult(
            frame_index=identity.index,
            timestamp_seconds=identity.seconds,
            timestamp_source=identity.clock,
            width=identity.width,
            height=identity.height,
            detections=[det for det, _ in visible],
            semantic=layer,
            scene=SceneFrame(
                identity=identity,
                stages=stages,
                semantic=grid.validity if grid else MaskValidity(status="unavailable"),
                objects=[link for _, link in visible],
                observations=observations,
            ),
        )

    def finish(self, status: str) -> SceneResult:
        limits = [
            "experimental_apparent_relationships",
            "stationary_counts_unverified",
            "calibration_unavailable",
            "semantic_crosswalk_and_curb_unsupported",
        ]
        if self.track_gap:
            limits.append("track_fragmentation_possible")
        if not self.stationary:
            limits.append("motion_metrics_unavailable")
        return SceneResult(
            models=self.models,
            tracking_reliability={"idf1": 0.2746, "id_switches": 8, "fragmentations": 9},
            tracking_reliability_scope=(
                "Prior KITTI identity panel with the v0.3 YOLO11n detector and ByteTrack"
            ),
            capabilities={
                "crosswalk": "unsupported",
                "curb": "unsupported",
                "physical_speed": "not_applicable",
                "physical_distance": "not_applicable",
                "stationary_vehicle": "uncertain" if self.stationary else "not_applicable",
                "traffic_flow": "uncertain" if self.stationary else "not_applicable",
            },
            events=self.timeline.finish(status),
            limits=limits,
            stage_counts={name: dict(count) for name, count in self.stage_counts.items()},
        )
