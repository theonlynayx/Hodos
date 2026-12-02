import base64
import io
from types import SimpleNamespace

import pytest
from PIL import Image
from pydantic import ValidationError

from hodos.detection import StopAnalysis
from hodos.detection_types import AnalysisResult, Box, Detection, DetectionConfig, FrameResult
from hodos.scene import SceneSession, SemanticSchedule, Timeline
from hodos.scene_fusion import ObjectOutput, SurfaceGrid, associate, surface_evidence
from hodos.scene_types import (
    FrameIdentity,
    MaskValidity,
    SceneConfig,
    SceneModel,
    SceneObservation,
)

SOURCE = "a" * 64
OPTIONS = SceneConfig(semantic_model_id="semantic", semantic_interval_seconds=2)


def identity(index: int = 0, seconds: float | None = 0, **changes):
    return FrameIdentity.model_validate(
        {
            "source_sha256": SOURCE,
            "index": index,
            "seconds": seconds,
            "clock": None if seconds is None else "container",
            "width": 120,
            "height": 80,
        }
        | changes
    )


def detection(label="person", category=9, dx=0, mask=None):
    return Detection(
        canonical_id=category,
        model_class_id=0,
        label=label,
        confidence=0.9,
        box=Box(x1=20 + dx, y1=12, x2=42 + dx, y2=55),
        mask=mask,
    )


def grid(label=0):
    mask = Image.new("P", (12, 8), label)
    mask.putpalette([value for i in range(256) for value in (i, i, i)])
    output = io.BytesIO()
    mask.save(output, format="PNG")
    return {
        "encoding": "indexed-png-base64",
        "width": 12,
        "height": 8,
        "data": base64.b64encode(output.getvalue()).decode(),
        "observed_canonical_ids": [0],
    }


def config(camera="stationary", with_detector=False):
    return DetectionConfig.model_validate(
        {
            "model_id": "instances",
            "task": "scene",
            "kind": "video",
            "extension": "mp4",
            "camera_mode": camera,
            "allow_experimental": True,
            "device": "cpu",
            "sample_hz": 2,
            "scene": OPTIONS.model_dump()
            | {"detector_model_id": "detector" if with_detector else None},
        }
    )


def model(name):
    return SceneModel(
        id=name,
        version="1",
        architecture=name,
        lifecycle="trained",
        checkpoint_sha256=SOURCE,
        limits=["fixture"],
        reliability={},
        reliability_scope="fixture",
    )


def test_object_association_checks_source_dimensions_and_time():
    frame = identity(4, 0.5)
    row = detection()
    for other in (
        identity(3, 0.5),
        identity(4, 0.4),
        identity(4, 0.5, width=121),
        identity(4, 0.5, source_sha256="b" * 64),
    ):
        with pytest.raises(ValueError, match="another frame"):
            associate(frame, ObjectOutput(frame, [row]), ObjectOutput(other, [row]), OPTIONS)


def test_association_is_deterministic_and_retains_conflicts_without_duplicate_counts():
    frame = identity()
    primary = ObjectOutput(
        frame,
        [
            detection(mask=[[(20, 12), (40, 13), (34, 50)]]),
            detection(dx=55),
        ],
    )
    secondary = ObjectOutput(
        frame,
        [
            detection(dx=1),
            detection(dx=2),
            detection("car", 4, dx=55),
            detection(dx=27),
        ],
    )
    result = associate(frame, primary, secondary, OPTIONS)
    assert result == associate(frame, primary, secondary, OPTIONS)
    assert len(result) == 3
    assert result[0][0].mask and result[0][1].association == "ambiguous"
    assert result[0][1].linked_indices == [0, 1]
    assert result[1][1].association == "conflicting" and result[1][1].detector_classes == [4]
    assert result[2][1].primary == "detector"


def test_semantic_grid_projection_and_out_of_frame_masks():
    frame = identity()
    schedule = SemanticSchedule(OPTIONS, True)
    layer, surface, _ = schedule.get(frame, lambda *_: grid(1), None)
    assert layer and surface
    row = detection(mask=[[(20, 10), (38, 10), (27, 49), (31, 50)]])
    support = surface_evidence(frame, row, [row], surface)
    assert support.label == "sidewalk" and support.state == "observed"
    assert support.anchor_method == "mask_base" and support.anchor == (29, 49.5)
    assert support.fraction == 1 and support.valid_fraction == 1
    stale = SurfaceGrid(layer, MaskValidity(status="aged", origin=frame, age_seconds=0.5))
    assert surface_evidence(frame, row, [row], stale).state == "uncertain"
    assert surface_evidence(frame, row, [row], None).state == "unknown"


def test_semantic_cache_requires_fixed_camera_same_source_and_valid_age():
    def predict(*_):
        return grid()

    fixed, mobile = SemanticSchedule(OPTIONS, True), SemanticSchedule(OPTIONS, False)
    assert fixed.get(identity(), predict, None)[2].status == "ok"
    layer, surface, state = fixed.get(identity(1, 0.5), predict, None)
    assert state.status == "reused" and layer and surface and surface.validity.origin == identity()
    assert surface.validity.age_seconds == 0.5
    assert fixed.get(identity(2, 0.6, width=121), predict, None)[0] is None
    assert fixed.get(identity(3, 1.5), predict, None)[0] is None
    assert mobile.get(identity(), predict, None)[0] is not None
    assert mobile.get(identity(1, 0.5), predict, None)[0] is None

    def fail(*_):
        raise RuntimeError("fixture")

    assert fixed.get(identity(4, 2), fail, None)[2].status == "failed"
    assert not fixed.get(identity(5, 2.1), predict, None)[0]


def test_temporal_events_use_elapsed_time_and_close_on_evidence_gaps():
    timeline = Timeline(1, 0.8)
    for frame, seconds, state in [(0, 0, "observed"), (3, 0.6, "uncertain"), (8, 1.2, "observed")]:
        timeline.update(
            identity(frame, seconds),
            [
                SceneObservation.model_validate(
                    {
                        "id": f"{frame}.1",
                        "kind": "person_on_road",
                        "state": state,
                        "completeness": "complete",
                        "object_ids": [1],
                        "track_ids": [9],
                    }
                )
            ],
        )
    timeline.update(identity(9, 2.0), [])
    events = timeline.finish("completed")
    assert len(events) == 1 and events[0].duration_seconds == pytest.approx(1.2)
    assert events[0].state == "uncertain" and events[0].closed_by == "evidence_gap"
    assert events[0].observation_ids == ["0.1", "3.1", "8.1"]

    incomplete = Timeline(1, 0.8)
    for index in range(5):
        incomplete.update(
            identity(index, index / 2),
            [
                SceneObservation(
                    id=f"{index}.2",
                    kind="shared_region",
                    state="uncertain",
                    completeness="partial",
                    object_ids=[1, 2],
                    track_ids=[9],
                    region="zone",
                )
            ],
        )
    assert not incomplete.finish("completed")


def test_scene_failure_degrades_and_checks_cancellation_between_adapters():
    semantic_calls = []

    def good(*_):
        semantic_calls.append(True)
        return grid()

    session = SceneSession(
        config(with_detector=True),
        {"semantic": good, "detector": lambda *_: [detection()]},
        {"instance": "fixture_failure"},
        {
            "instance": model("instance"),
            "semantic": model("semantic"),
            "detector": model("detector"),
        },
    )
    frame = session.frame(identity(), None, lambda: None)
    assert frame.scene and frame.scene.stages["instance"].status == "failed"
    assert frame.scene.observations[1].kind == "person_on_road"
    assert frame.scene.observations[1].state == "uncertain"
    assert set(frame.scene.observations[1].models) == {"detector", "semantic"}

    def cancel():
        raise StopAnalysis

    with pytest.raises(StopAnalysis):
        session.frame(identity(1, 2), None, cancel)
    assert len(semantic_calls) == 1
    with pytest.raises(ValueError, match="out of order"):
        session.frame(identity(1, 2), None, lambda: None)


def test_motion_candidates_only_in_fixed_view_and_result_roundtrips(monkeypatch):
    def run(camera):
        session = SceneSession(
            config(camera),
            {
                "instance": lambda *_: [detection("car", 4)],
                "semantic": lambda *_: grid(),
            },
            {},
            {"instance": model("instance"), "semantic": model("semantic")},
        )
        monkeypatch.setattr(
            session,
            "tracker",
            SimpleNamespace(
                counting=SimpleNamespace(events=[]),
                update=lambda *_: {0: 7},
            ),
        )
        frames = [session.frame(identity(i, i / 2), None, lambda: None) for i in range(8)]
        return session.finish("completed"), frames

    fixed, frames = run("stationary")
    mobile, phone = run("mobile")
    assert any(event.kind == "stationary_vehicle" for event in fixed.events)
    assert not any(event.kind == "stationary_vehicle" for event in mobile.events)
    assert mobile.capabilities["traffic_flow"] == "not_applicable"
    assert mobile.capabilities["curb"] == mobile.capabilities["crosswalk"] == "unsupported"
    assert phone[1].scene and phone[1].scene.semantic.status == "unavailable"
    result = AnalysisResult.model_validate(
        {
            "schema_version": 3,
            "id": "fixture",
            "source": {
                "id": SOURCE,
                "sha256": SOURCE,
                "kind": "video",
                "format": "mp4",
                "bytes": 20,
                "width": 120,
                "height": 80,
            },
            "model": model("instance").model_dump(),
            "configuration": config(),
            "runtime": {},
            "started_at": "start",
            "completed_at": "end",
            "status": "completed",
            "decoded_frames": 8,
            "frames": frames,
            "warnings": [],
            "errors": [],
            "scene": fixed,
        }
    )
    assert AnalysisResult.model_validate_json(result.model_dump_json()) == result
    with pytest.raises(ValidationError, match="not aligned"):
        FrameResult.model_validate(frames[0].model_dump() | {"width": 121})
