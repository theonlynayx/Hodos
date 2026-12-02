"""Versioned scene evidence shared by jobs, exports and later analytics."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

type EvidenceState = Literal[
    "observed", "uncertain", "not_detected", "unknown", "unsupported", "not_applicable"
]
type ModelRole = Literal["instance", "detector", "semantic"]


class SceneConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    semantic_model_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,79}$")
    detector_model_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9._-]{0,79}$")
    semantic_interval_seconds: float = Field(default=1, ge=0, le=30, allow_inf_nan=False)
    semantic_max_age_seconds: float = Field(default=1, ge=0, le=5, allow_inf_nan=False)
    association_iou: float = Field(default=0.45, ge=0.2, le=0.9, allow_inf_nan=False)
    ambiguity_margin: float = Field(default=0.08, ge=0, le=0.3, allow_inf_nan=False)
    persistence_seconds: float = Field(default=1, gt=0, le=10, allow_inf_nan=False)
    stationary_seconds: float = Field(default=2, ge=1, le=60, allow_inf_nan=False)
    stationary_displacement: float = Field(default=0.015, gt=0, le=0.1, allow_inf_nan=False)


class FrameIdentity(BaseModel):
    model_config = ConfigDict(frozen=True)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    index: int = Field(ge=0)
    seconds: float | None = Field(ge=0, allow_inf_nan=False)
    clock: Literal["container", "nominal_fps"] | None
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class ModelSnapshot(BaseModel):
    id: str
    version: str
    architecture: str
    lifecycle: str
    checkpoint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SceneModel(ModelSnapshot):
    limits: list[str]
    reliability: dict[str, float]
    reliability_scope: str


class StageEvidence(BaseModel):
    status: Literal["ok", "failed", "not_requested", "not_sampled", "reused"]
    code: str | None = None


class MaskValidity(BaseModel):
    status: Literal["current", "aged", "unavailable"]
    origin: FrameIdentity | None = None
    age_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def origin_and_age(self):
        if self.status == "unavailable":
            if self.origin is not None or self.age_seconds is not None:
                raise ValueError("Unavailable masks cannot carry an origin")
        elif self.origin is None or (
            self.age_seconds != 0 if self.status == "current" else not self.age_seconds
        ):
            raise ValueError("Semantic mask requires a matching origin and age")
        return self


class LinkedObject(BaseModel):
    id: int
    primary: ModelRole
    origin_index: int
    association: Literal["single_source", "matched", "ambiguous", "conflicting"]
    linked_indices: list[int] = Field(default_factory=list)
    detector_scores: list[float] = Field(default_factory=list)
    detector_classes: list[int] = Field(default_factory=list)
    overlaps: list[float] = Field(default_factory=list)
    track_id: int | None = None


class SurfaceEvidence(BaseModel):
    state: EvidenceState
    label: str | None = None
    fraction: float | None = None
    second_fraction: float | None = None
    valid_fraction: float = 0
    sample_box: tuple[float, float, float, float]
    anchor: tuple[float, float]
    anchor_method: Literal["mask_base", "box_base"]
    semantic: MaskValidity
    reasons: list[str] = Field(default_factory=list)


class SceneObservation(BaseModel):
    id: str
    kind: str
    state: EvidenceState
    completeness: Literal["complete", "partial", "unavailable"]
    object_ids: list[int] = Field(default_factory=list)
    track_ids: list[int] = Field(default_factory=list)
    models: list[ModelRole] = Field(default_factory=list)
    region: str | None = None
    surface: SurfaceEvidence | None = None
    reasons: list[str] = Field(default_factory=list)
    geometry: dict[str, float | str] = Field(default_factory=dict)


class SceneFrame(BaseModel):
    identity: FrameIdentity
    stages: dict[str, StageEvidence]
    semantic: MaskValidity
    objects: list[LinkedObject]
    observations: list[SceneObservation]


class SceneEvent(BaseModel):
    id: int
    kind: str
    state: EvidenceState
    track_ids: list[int]
    region: str | None
    first_frame: int
    last_frame: int
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    observation_ids: list[str]
    closed_by: str


class SceneResult(BaseModel):
    rule_version: Literal["hodos-scene-v1"] = "hodos-scene-v1"
    models: dict[ModelRole, SceneModel]
    tracking_reliability: dict[str, float]
    tracking_reliability_scope: str
    capabilities: dict[str, EvidenceState]
    events: list[SceneEvent]
    limits: list[str]
    stage_counts: dict[str, dict[str, int]]
