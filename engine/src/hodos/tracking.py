"""ByteTrack session adapters, image-space trajectories and conservative counts."""

from collections import Counter
from importlib import import_module
from math import ceil, hypot
from types import SimpleNamespace
from typing import TYPE_CHECKING

from hodos.tracking_types import (
    CameraMode,
    CountEvent,
    Observation,
    Point,
    Track,
    TrackingConfig,
    TrackingResult,
    TrackStatus,
    crosses,
    side,
)

if TYPE_CHECKING:
    from hodos.detection_types import Detection


class CandidateBoxes:
    def __init__(self, xs, conf, labels, indices):
        self.xywh, self.conf, self.cls, self.indices = xs, conf, labels, indices

    def __getitem__(self, mask):
        return CandidateBoxes(self.xywh[mask], self.conf[mask], self.cls[mask], self.indices[mask])

    def __len__(self):
        return len(self.conf)


def point_distance(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    at = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return hypot(p[0] - a[0] - dx * at, p[1] - a[1] - dy * at)


def inside_polygon(point: Point, vertices: list[Point]) -> bool:
    x, y = point
    return (
        sum(
            (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay)
            for (ax, ay), (bx, by) in zip(vertices, vertices[1:] + vertices[:1], strict=True)
        )
        % 2
        == 1
    )


class Counting:
    def __init__(self, config: TrackingConfig):
        self.config = config
        self.events: list[CountEvent] = []
        self.sides: dict[tuple[int, str], tuple[int, Point, float]] = {}
        self.regions: dict[tuple[int, str], bool] = {}

    def gap(self, track: int):
        for line in self.config.lines:
            self.sides.pop((track, line.id), None)
        for region in self.config.regions:
            self.regions.pop((track, region.id), None)

    def observe(self, track: Track, observation: Observation, previous: Observation | None):
        point, at = observation.anchor, observation.seconds
        for line in self.config.lines:
            distance = side(line.start, line.end, point) / hypot(
                line.end[0] - line.start[0], line.end[1] - line.start[1]
            )
            if abs(distance) < self.config.boundary_margin:
                continue
            key = track.id, line.id
            sign = 1 if distance > 0 else -1
            prior, anchor, last = self.sides.get(key, (sign, point, -float("inf")))
            if (
                prior != sign
                and crosses(anchor, point, line.start, line.end)
                and (at - last >= self.config.cooldown_seconds)
            ):
                self.events.append(
                    CountEvent(
                        track_id=track.id,
                        canonical_id=track.canonical_id,
                        geometry_id=line.id,
                        kind="crossing",
                        seconds=at,
                        direction="negative_to_positive" if sign > 0 else "positive_to_negative",
                    )
                )
                last = at
            self.sides[key] = sign, point, last
        for region in self.config.regions:
            key = track.id, region.id
            edges = zip(region.points, region.points[1:] + region.points[:1], strict=True)
            if min(point_distance(point, *edge) for edge in edges) < self.config.boundary_margin:
                continue
            inside = inside_polygon(point, region.points)
            previous_state = self.regions.get(key)
            if previous_state is not None and previous_state != inside:
                self.events.append(
                    CountEvent(
                        track_id=track.id,
                        canonical_id=track.canonical_id,
                        geometry_id=region.id,
                        kind="entry" if inside else "exit",
                        seconds=at,
                    )
                )
            if (
                inside
                and previous_state
                and previous
                and observation.continuous
                and inside_polygon(previous.anchor, region.points)
            ):
                track.dwell_seconds[region.id] = (
                    track.dwell_seconds.get(region.id, 0) + at - previous.seconds
                )
            self.regions[key] = inside


class TrackSession:
    def __init__(self, config: TrackingConfig, camera: CameraMode, hz: float):
        if config.lines or config.regions:
            if camera != "stationary":
                raise ValueError("Counting geometry requires a stationary camera")
        self.np = import_module("numpy")
        vendor = import_module("ultralytics.trackers.byte_tracker")
        np = self.np

        class SessionByteTrack(vendor.BYTETracker):
            @staticmethod
            def reset_id():
                # The vendor counter is process-wide. The export uses per-session IDs.
                return

            def init_track(self, results, img=None):
                return [
                    vendor.STrack(np.append(box, index), score, category)
                    for box, index, score, category in zip(
                        results.xywh, results.indices, results.conf, results.cls, strict=True
                    )
                ]

        args = SimpleNamespace(
            track_high_thresh=config.high_threshold,
            track_low_thresh=config.low_threshold,
            new_track_thresh=config.new_threshold,
            match_thresh=config.match_threshold,
            track_buffer=max(1, ceil(30 * config.lost_seconds)),
            fuse_score=True,
        )
        self.create_tracker = lambda: SessionByteTrack(args, 30)
        self.lost_state = vendor.TrackState.Lost
        self.lost_updates = max(1, ceil(hz * config.lost_seconds))
        self.trackers: dict = {}
        self.tracks: dict[tuple[int, int], Track] = {}
        self.camera: CameraMode = camera
        self.counting = Counting(config)
        self.at = 0.0
        self.finished = False

    def update(
        self, detections: list["Detection"], width: int, height: int, frame: int, seconds: float
    ) -> dict[int, int]:
        if self.finished or seconds < self.at:
            raise ValueError("Tracking received an out-of-order or finalized frame")
        self.at = seconds
        groups: dict[int, list[int]] = {category: [] for category in self.trackers}
        for index, det in enumerate(detections):
            groups.setdefault(det.canonical_id, []).append(index)
        assigned = {}
        for category, indices in groups.items():
            if category not in self.trackers:
                tracker = self.create_tracker()
                tracker.max_time_lost = self.lost_updates
                self.trackers[category] = tracker
            tracker = self.trackers[category]
            rows, confidences = [], []
            for index in indices:
                a = detections[index]
                b = a.box
                rows.append([(b.x1 + b.x2) / 2, (b.y1 + b.y2) / 2, b.x2 - b.x1, b.y2 - b.y1])
                confidences.append(a.confidence)
            results = tracker.update(
                CandidateBoxes(
                    self.np.asarray(rows, dtype="float32").reshape(-1, 4),
                    self.np.asarray(confidences, dtype="float32"),
                    self.np.full(len(indices), category),
                    self.np.asarray(indices, dtype="int32"),
                )
            )
            active = set()
            for result in results:
                internal, index = int(result[4]), int(result[-1])
                active.add(internal)
                key = category, internal
                det = detections[index]
                if key not in self.tracks:
                    self.tracks[key] = Track(
                        id=len(self.tracks) + 1,
                        canonical_id=category,
                        label=det.label,
                        lifecycle=[TrackStatus(state="created", seconds=seconds)],
                    )
                track = self.tracks[key]
                b = det.box
                recovered = track.lifecycle[-1].state == "lost"
                if recovered:
                    track.lifecycle.append(TrackStatus(state="recovered", seconds=seconds))
                previous = track.trajectory[-1] if track.trajectory else None
                anchor = (min(1.0, (b.x1 + b.x2) / (width * 2)), min(1.0, b.y2 / height))
                point = Observation(
                    frame_index=frame,
                    seconds=seconds,
                    anchor=anchor,
                    confidence=det.confidence,
                    continuous=previous is not None and not recovered,
                )
                if self.camera == "stationary":
                    self.counting.observe(track, point, previous)
                track.trajectory.append(point)
                assigned[index] = track.id
            lost = {
                track.track_id for track in tracker.lost_stracks if track.state == self.lost_state
            }
            for (track_class, internal), track in self.tracks.items():
                if (
                    track_class != category
                    or internal in active
                    or track.lifecycle[-1].state == "terminated"
                ):
                    continue
                if internal in lost:
                    if track.lifecycle[-1].state != "lost":
                        track.lifecycle.append(TrackStatus(state="lost", seconds=seconds))
                        self.counting.gap(track.id)
                else:
                    track.lifecycle.append(
                        TrackStatus(
                            state="terminated",
                            seconds=seconds,
                            reason="association_ended",
                        )
                    )
                    self.counting.gap(track.id)
        return assigned

    def finish(self, reason: str) -> TrackingResult:
        self.finished = True
        counts: Counter = Counter()
        passages: dict[str, dict[str, dict[int, int]]] = {}
        for track in self.tracks.values():
            if track.lifecycle[-1].state != "terminated":
                track.lifecycle.append(
                    TrackStatus(state="terminated", seconds=self.at, reason=reason)
                )
            points = track.trajectory
            track.duration_seconds = points[-1].seconds - points[0].seconds
            track.mean_confidence = sum(point.confidence for point in points) / len(points)
            counts[track.canonical_id] += 1
        for event in self.counting.events:
            if event.direction:
                by_class = passages.setdefault(event.geometry_id, {}).setdefault(
                    event.direction, {}
                )
                by_class[event.canonical_id] = by_class.get(event.canonical_id, 0) + 1
        return TrackingResult(
            camera_mode=self.camera,
            counting_enabled=self.camera == "stationary",
            unique_tracks=dict(counts),
            passage_counts=passages,
            tracks=list(self.tracks.values()),
            events=self.counting.events,
        )
