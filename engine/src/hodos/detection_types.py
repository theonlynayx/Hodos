"""Versioned contracts for local image and frame detections."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from hodos.scene_types import ModelRole, ModelSnapshot, SceneConfig, SceneFrame, SceneResult
from hodos.tracking_types import CameraMode, TrackingConfig, TrackingResult

type JobStatus = Literal[
    "pending", "running", "cancelling", "cancelled", "completed", "failed", "interrupted"
]
type Device = Literal["cuda", "cpu"]
type AnalysisTask = Literal["detect", "track", "instance", "track_instance", "semantic", "scene"]
type Pixel = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class DetectionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_id: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,79}$")
    kind: Literal["image", "video"]
    extension: Literal["jpg", "jpeg", "png", "webp", "mp4", "mov", "avi", "webm", "ogv"]
    confidence: float = Field(default=0.25, gt=0, le=1, allow_inf_nan=False)
    iou: float = Field(default=0.7, gt=0, le=1, allow_inf_nan=False)
    classes: list[int] = Field(default_factory=list, max_length=32)
    sample_hz: float = Field(default=1, ge=0.1, le=30, allow_inf_nan=False)
    device: Device = "cuda"
    allow_experimental: bool = False
    image_size: int = Field(default=640, ge=320, le=1280, multiple_of=32)
    task: AnalysisTask = "detect"
    camera_mode: CameraMode = "unknown"
    tracking: TrackingConfig = Field(default_factory=TrackingConfig)
    scene: SceneConfig | None = None

    @model_validator(mode="after")
    def consistent(self):
        if (self.kind == "image") != (self.extension in {"jpg", "jpeg", "png", "webp"}):
            raise ValueError("File extension and kind disagree")
        if any(value < 0 for value in self.classes) or len(set(self.classes)) != len(self.classes):
            raise ValueError("Class IDs must be unique and nonnegative")
        tracked = self.task in {"track", "track_instance"}
        if (self.task == "scene") != (self.scene is not None):
            raise ValueError("Scene analysis requires its model and synchronization settings")
        if tracked and self.kind != "video":
            raise ValueError("Object tracking requires video")
        if (self.tracking.lines or self.tracking.regions) and (
            not (tracked or (self.task == "scene" and self.kind == "video"))
            or self.camera_mode != "stationary"
        ):
            raise ValueError("Counting geometry requires stationary-camera tracking")
        return self


class MediaInfo(BaseModel):
    id: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    kind: Literal["image", "video"]
    format: str
    bytes: int = Field(gt=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    orientation: int | None = None
    fps: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    frame_count: int | None = Field(default=None, gt=0)
    duration_seconds: float | None = Field(default=None, gt=0, allow_inf_nan=False)


class Box(BaseModel):
    x1: float = Field(ge=0, allow_inf_nan=False)
    y1: float = Field(ge=0, allow_inf_nan=False)
    x2: float = Field(gt=0, allow_inf_nan=False)
    y2: float = Field(gt=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def positive_area(self):
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("Bounding box must have positive area")
        return self


class InstanceRaster(BaseModel):
    model_config = ConfigDict(extra="forbid")
    encoding: Literal["row-rle-v1"] = "row-rle-v1"
    width: int = Field(gt=0, le=1280, strict=True)
    height: int = Field(gt=0, le=1280, strict=True)
    counts: list[Annotated[int, Field(ge=0, strict=True)]] = Field(
        min_length=1, max_length=1280**2 + 1
    )

    @model_validator(mode="after")
    def complete_grid(self):
        if (
            any(count == 0 for count in self.counts[1:])
            or sum(self.counts) != self.width * self.height
        ):
            raise ValueError("Mask runs must exactly cover their grid")
        return self


class Detection(BaseModel):
    canonical_id: int = Field(ge=0)
    model_class_id: int = Field(ge=0)
    label: str
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    box: Box
    track_id: int | None = Field(default=None, ge=1)
    mask: list[list[tuple[Pixel, Pixel]]] | None = None
    mask_raster: InstanceRaster | None = Field(default=None, exclude_if=lambda value: value is None)


class SemanticLayer(BaseModel):
    encoding: Literal["indexed-png-base64"]
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    data: str = Field(min_length=1)
    observed_canonical_ids: list[int]


class FrameResult(BaseModel):
    frame_index: int = Field(ge=0)
    timestamp_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    timestamp_source: Literal["container", "nominal_fps"] | None = None
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    detections: list[Detection]
    semantic: SemanticLayer | None = None
    scene: SceneFrame | None = None

    @model_validator(mode="after")
    def coordinate_frame(self):
        if self.scene is not None:
            identity = self.scene.identity
            if (
                identity.index,
                identity.seconds,
                identity.clock,
                identity.width,
                identity.height,
            ) != (
                self.frame_index,
                self.timestamp_seconds,
                self.timestamp_source,
                self.width,
                self.height,
            ) or len(self.scene.objects) != len(self.detections):
                raise ValueError("Scene evidence is not aligned to this frame")
            validity = self.scene.semantic
            if (validity.status == "unavailable") != (self.semantic is None):
                raise ValueError("Scene semantic overlay and validity disagree")
            origin, age = validity.origin, validity.age_seconds
            if validity.status == "current" and origin != identity:
                raise ValueError("Current semantic mask belongs to another frame")
            if validity.status == "aged" and (
                origin is None
                or origin.index >= identity.index
                or (origin.source_sha256, origin.width, origin.height)
                != (identity.source_sha256, identity.width, identity.height)
                or origin.seconds is None
                or identity.seconds is None
                or age is None
                or abs(identity.seconds - origin.seconds - age) > 1e-6
            ):
                raise ValueError("Aged semantic mask has inconsistent provenance")
        if any(item.box.x2 > self.width or item.box.y2 > self.height for item in self.detections):
            raise ValueError("Detection exceeds its original displayed coordinate frame")
        if any(
            len(ring) < 3 or any(x > self.width or y > self.height for x, y in ring)
            for detection in self.detections
            for ring in detection.mask or []
        ):
            raise ValueError("Invalid mask polygon in original displayed coordinates")
        return self


class AnalysisResult(BaseModel):
    schema_version: Literal[1, 2, 3] = 1
    id: str
    source: MediaInfo | None = None
    model: ModelSnapshot
    configuration: DetectionConfig
    runtime: dict[str, str]
    started_at: str
    completed_at: str
    status: Literal["completed", "cancelled", "failed"]
    decoded_frames: int = Field(ge=0)
    frames: list[FrameResult]
    warnings: list[str]
    errors: list[str]
    tracking: TrackingResult | None = None
    semantic_taxonomy: dict | None = None
    scene: SceneResult | None = None

    @model_validator(mode="after")
    def scene_sources(self):
        if self.scene is not None and (
            self.schema_version != 3
            or any(
                f.scene is None
                or self.source is None
                or f.scene.identity.source_sha256 != self.source.sha256
                or (
                    f.scene.semantic.status == "aged"
                    and (
                        self.configuration.camera_mode != "stationary"
                        or self.configuration.scene is None
                        or (f.scene.semantic.age_seconds or 0)
                        > self.configuration.scene.semantic_max_age_seconds
                    )
                )
                for f in self.frames
            )
        ):
            raise ValueError("Scene output has incompatible source identities")
        return self


class Progress(BaseModel):
    sequence: int = Field(default=0, ge=0)
    decoded_frames: int = Field(default=0, ge=0)
    analyzed_frames: int = Field(default=0, ge=0)
    total_frames: int | None = Field(default=None, gt=0)
    detections: int = Field(default=0, ge=0)
    updated_at: str


class JobView(BaseModel):
    id: str
    status: JobStatus
    configuration: DetectionConfig
    model: ModelSnapshot
    progress: Progress
    result_available: bool = False
    error: str | None = None
    waiting_for_gpu: bool = False
    scene_models: dict[ModelRole, ModelSnapshot] = Field(default_factory=dict)
    batch_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    downstream: Literal["pending", "ready", "error", "skipped"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
