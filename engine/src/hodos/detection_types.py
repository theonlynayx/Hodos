"""Versioned contracts for local image and frame detections."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from hodos.tracking_types import CameraMode, TrackingConfig, TrackingResult

type JobStatus = Literal[
    "pending", "running", "cancelling", "cancelled", "completed", "failed", "interrupted"
]
type Device = Literal["cuda", "cpu"]
type AnalysisTask = Literal["detect", "track", "instance", "track_instance", "semantic"]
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

    @model_validator(mode="after")
    def consistent(self):
        if (self.kind == "image") != (self.extension in {"jpg", "jpeg", "png", "webp"}):
            raise ValueError("File extension and kind disagree")
        if any(value < 0 for value in self.classes) or len(set(self.classes)) != len(self.classes):
            raise ValueError("Class IDs must be unique and nonnegative")
        tracked = self.task in {"track", "track_instance"}
        if tracked and self.kind != "video":
            raise ValueError("Object tracking requires video")
        if (self.tracking.lines or self.tracking.regions) and (
            not tracked or self.camera_mode != "stationary"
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


class Detection(BaseModel):
    canonical_id: int = Field(ge=0)
    model_class_id: int = Field(ge=0)
    label: str
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    box: Box
    track_id: int | None = Field(default=None, ge=1)
    mask: list[list[tuple[Pixel, Pixel]]] | None = None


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

    @model_validator(mode="after")
    def coordinate_frame(self):
        if any(item.box.x2 > self.width or item.box.y2 > self.height for item in self.detections):
            raise ValueError("Detection exceeds its original displayed coordinate frame")
        if any(
            len(ring) < 3 or any(x > self.width or y > self.height for x, y in ring)
            for detection in self.detections
            for ring in detection.mask or []
        ):
            raise ValueError("Invalid mask polygon in original displayed coordinates")
        return self


class ModelSnapshot(BaseModel):
    id: str
    version: str
    architecture: str
    lifecycle: str
    checkpoint_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class AnalysisResult(BaseModel):
    schema_version: Literal[1, 2] = 1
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
