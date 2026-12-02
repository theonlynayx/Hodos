"""Tracking configuration and session-local result contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

type Unit = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
type Point = tuple[Unit, Unit]
type CameraMode = Literal["stationary", "mobile", "unknown"]


def side(a: Point, b: Point, p: Point) -> float:
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def crosses(a: Point, b: Point, c: Point, d: Point) -> bool:
    if any(max(a[i], b[i]) < min(c[i], d[i]) or max(c[i], d[i]) < min(a[i], b[i]) for i in (0, 1)):
        return False
    return side(a, b, c) * side(a, b, d) <= 0 and side(c, d, a) * side(c, d, b) <= 0


class Line(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    start: Point
    end: Point

    @model_validator(mode="after")
    def meaningful(self):
        if self.start == self.end:
            raise ValueError("Counting line requires two different points")
        return self


class Region(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    points: list[Point] = Field(min_length=3, max_length=24)

    @model_validator(mode="after")
    def simple_polygon(self):
        vertices = self.points
        if len(set(vertices)) != len(vertices):
            raise ValueError("Region vertices must be unique")
        edges = list(zip(vertices, vertices[1:] + vertices[:1], strict=True))
        signed_area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges)
        if abs(signed_area) <= 1e-6 or any(
            crosses(*edges[i], *edges[j])
            for i in range(len(edges))
            for j in range(i + 2, len(edges))
            if (i, j) != (0, len(edges) - 1)
        ):
            raise ValueError("Region must be a simple polygon with positive area")
        return self


class TrackingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    low_threshold: float = Field(default=0.10, gt=0, lt=1)
    high_threshold: float = Field(default=0.25, gt=0, le=1)
    new_threshold: float = Field(default=0.30, gt=0, le=1)
    match_threshold: float = Field(default=0.80, gt=0, le=1)
    lost_seconds: float = Field(default=1.0, gt=0, le=10)
    boundary_margin: float = Field(default=0.015, gt=0, le=0.10)
    cooldown_seconds: float = Field(default=1.0, ge=0, le=30)
    lines: list[Line] = Field(default_factory=list, max_length=8)
    regions: list[Region] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def consistent(self):
        if not self.low_threshold < self.high_threshold <= self.new_threshold:
            raise ValueError("Tracking confidence thresholds must be ordered")
        names = [item.id for item in self.lines + self.regions]
        if len(names) != len(set(names)):
            raise ValueError("Counting geometry identifiers must be unique")
        return self


class Observation(BaseModel):
    frame_index: int
    seconds: float
    anchor: Point
    confidence: float
    continuous: bool


class TrackStatus(BaseModel):
    state: Literal["created", "lost", "recovered", "terminated"]
    seconds: float
    reason: str | None = None


class Track(BaseModel):
    id: int
    canonical_id: int
    label: str
    trajectory: list[Observation] = Field(default_factory=list)
    lifecycle: list[TrackStatus] = Field(default_factory=list)
    duration_seconds: float = 0
    mean_confidence: float = 0
    dwell_seconds: dict[str, float] = Field(default_factory=dict)


class CountEvent(BaseModel):
    track_id: int
    canonical_id: int
    geometry_id: str
    kind: Literal["crossing", "entry", "exit"]
    seconds: float
    direction: Literal["negative_to_positive", "positive_to_negative"] | None = None


class TrackingResult(BaseModel):
    algorithm: Literal["ByteTrack"] = "ByteTrack"
    camera_mode: CameraMode
    counting_enabled: bool
    unique_tracks: dict[int, int]
    passage_counts: dict[str, dict[str, dict[int, int]]]
    tracks: list[Track]
    events: list[CountEvent]
