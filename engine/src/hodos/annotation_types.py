"""Versioned, source-anchored human annotation contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from hodos.tracking_types import Line, Unit

PROTOCOL = "hodos-human-road-scene-v1"
SCHEMA = "hodos-annotations-v1"

type Alias = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,39}$")]
type Key = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
type Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
type Split = Literal["pilot", "development", "confirmation"]
type Origin = Literal["independent_human", "synthetic_fixture"]
type Visibility = Literal["visible", "partial", "unobservable"]
type State = Literal["certain", "uncertain", "unknown", "unobservable"]
type Surface = Literal["sidewalk", "road", "other", "boundary", "unknown"]
type RoadUser = Literal["person", "bicycle", "motorcycle", "car", "bus", "truck", "unknown"]
type Direction = Literal["negative_to_positive", "positive_to_negative", "unknown"]
type FrameIndex = Annotated[int, Field(ge=0, le=17999, strict=True)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Provenance(Contract):
    source_url: HttpUrl
    creator: str = Field(min_length=1, max_length=160)
    license: str = Field(min_length=1, max_length=200)
    redistribution: str = Field(min_length=1, max_length=500)
    acquisition_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    camera_group: Alias
    sequence_group: Alias
    geographic_description: str = Field(default="", max_length=200)
    original_sha256: Digest | None = None
    source_start_seconds: float = Field(default=0, ge=0, allow_inf_nan=False)
    processing: str = Field(default="", max_length=200)


class PanelInput(Contract):
    media_id: Key
    title: str = Field(min_length=1, max_length=100)
    split: Split
    task: Literal["surface", "passage"]
    origin: Origin = "independent_human"
    annotators: tuple[Alias, Alias]
    reviewer: Alias
    provenance: Provenance
    start: FrameIndex
    end: FrameIndex
    sample_count: int = Field(default=8, ge=1, le=120, strict=True)
    line: Line | None = None
    stationary: bool = False

    @model_validator(mode="after")
    def valid_panel(self):
        if len({name.casefold() for name in (*self.annotators, self.reviewer)}) != 3:
            raise ValueError("Panel roles require distinct aliases")
        if self.start > self.end:
            raise ValueError("Invalid frame window")
        if self.task == "passage" and (
            not self.stationary or self.line is None or self.start == self.end
        ):
            raise ValueError("Passages require a fixed-camera window and a directed line")
        if self.task == "surface" and self.line is not None:
            raise ValueError("Surface panels do not use a counting line")
        if self.origin == "synthetic_fixture" and self.split != "pilot":
            raise ValueError("Synthetic fixtures belong in pilot panels")
        return self


class MediaIdentity(Contract):
    id: Key
    sha256: Digest
    name: str
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    frames: int = Field(ge=1, le=18000)
    fps: float | None = Field(default=None, gt=0, le=240)
    clock: Literal["still", "nominal_fps"]


class Contact(Contract):
    x1: Unit
    y1: Unit
    x2: Unit
    y2: Unit

    @model_validator(mode="after")
    def positive(self):
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("Support rectangle is empty")
        return self


class SurfaceMark(Contract):
    task: Literal["surface"]
    region: Contact
    label: Surface


class PassageMark(Contract):
    task: Literal["passage"]
    line_id: Alias
    direction: Direction
    road_user: RoadUser
    object_key: Alias | None = None


class MarkInput(Contract):
    annotator: Alias
    frame: FrameIndex
    state: State
    visibility: Visibility
    mark: Annotated[SurfaceMark | PassageMark, Field(discriminator="task")]
    comment: str = Field(default="", max_length=500)
    annotation_id: Key | None = None
    previous_revision: int | None = Field(default=None, ge=1)
    withdrawn: bool = False

    @model_validator(mode="after")
    def consistent_state(self):
        if (self.annotation_id is None) != (self.previous_revision is None):
            raise ValueError("A revision requires its previous version")
        if self.withdrawn and self.annotation_id is None:
            raise ValueError("A withdrawal requires an original annotation")
        if (self.visibility == "unobservable") != (self.state == "unobservable"):
            raise ValueError("Unobservable state and visibility must agree")
        if isinstance(self.mark, SurfaceMark):
            if self.state in {"unknown", "unobservable"} and self.mark.label != "unknown":
                raise ValueError("An unknown support surface requires the unknown label")
            if self.state == "certain" and self.mark.label == "unknown":
                raise ValueError("A certain observation requires a surface label")
        elif self.state == "certain" and "unknown" in (self.mark.direction, self.mark.road_user):
            raise ValueError("A certain passage requires a class and direction")
        return self


class FrameIdentity(Contract):
    index: FrameIndex
    seconds: float = Field(ge=0, allow_inf_nan=False)
    clock: Literal["still", "nominal_fps"]


class Revision(Contract):
    id: Key
    revision: int = Field(ge=1)
    source_sha256: Digest
    frame: FrameIdentity
    protocol: Literal["hodos-human-road-scene-v1"] = PROTOCOL
    origin: Origin
    created_at: str
    modified_at: str
    observation: MarkInput


class Submission(Contract):
    annotator: Alias
    submitted_at: str
    inspected_full_assignment: Literal[True] = True


class ResolutionInput(Contract):
    reviewer: Alias
    item: str = Field(pattern=r"^[a-f0-9]{64}$")
    choose: Literal["first", "second", "exclude"]
    reason: str = Field(min_length=1, max_length=500)


class Resolution(ResolutionInput):
    resolved_at: str


class Panel(PanelInput):
    schema_version: Literal["hodos-annotations-v1"] = SCHEMA
    protocol: Literal["hodos-human-road-scene-v1"] = PROTOCOL
    id: Key
    created_at: str
    media: MediaIdentity
    frames: list[FrameIndex] = Field(max_length=120)
    revisions: list[Revision] = Field(default_factory=list, max_length=2400)
    submissions: list[Submission] = Field(default_factory=list, max_length=2)
    resolutions: list[Resolution] = Field(default_factory=list, max_length=2400)
    sealed_at: str | None = None

    @model_validator(mode="after")
    def records_belong_to_panel(self):
        if (
            self.media.id != self.media_id
            or self.end >= self.media.frames
            or (self.media.fps is None) != (self.media.clock == "still")
            or any(not self.start <= index <= self.end for index in self.frames)
            or sorted(set(self.frames)) != self.frames
            or (bool(self.frames) != (self.task == "surface"))
        ):
            raise ValueError("Invalid panel timeline")
        submitted = {entry.annotator for entry in self.submissions}
        if (
            len(submitted) != len(self.submissions)
            or not submitted <= set(self.annotators)
            or ((self.resolutions or self.sealed_at) and len(submitted) != 2)
            or any(entry.reviewer != self.reviewer for entry in self.resolutions)
        ):
            raise ValueError("Invalid panel submission or review history")
        latest = {}
        for entry in self.revisions:
            previous = latest.get(entry.id)
            obs = entry.observation
            if (
                obs.annotator not in self.annotators
                or obs.mark.task != self.task
                or entry.origin != self.origin
                or entry.source_sha256 != self.media.sha256
                or entry.frame != self.frame_identity(obs.frame)
                or (
                    isinstance(obs.mark, PassageMark)
                    and (self.line is None or obs.mark.line_id != self.line.id)
                )
                or (previous is None and (entry.revision != 1 or obs.annotation_id is not None))
                or (
                    previous is not None
                    and (
                        entry.revision != previous.revision + 1
                        or obs.annotation_id != entry.id
                        or obs.previous_revision != previous.revision
                        or obs.annotator != previous.observation.annotator
                        or entry.created_at != previous.created_at
                    )
                )
            ):
                raise ValueError("Invalid annotation revision chain")
            latest[entry.id] = entry
        return self

    def frame_identity(self, index: int) -> FrameIdentity:
        if not self.start <= index <= self.end or (
            self.task == "surface" and index not in self.frames
        ):
            raise ValueError("Frame is outside the frozen assignment")
        return FrameIdentity(
            index=index,
            seconds=index / self.media.fps if self.media.fps else 0,
            clock=self.media.clock,
        )
