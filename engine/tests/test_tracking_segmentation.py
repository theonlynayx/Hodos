from collections import Counter
from importlib.util import find_spec

import pytest
from PIL import Image
from pydantic import ValidationError

from hodos.detection_types import Box, Detection, DetectionConfig, FrameResult
from hodos.instance_data import mask_polygon
from hodos.semantic_data import IGNORE, UNSUPPORTED, assign_splits, semantic_mask
from hodos.tracking import Counting, TrackSession
from hodos.tracking_types import Line, Observation, Region, Track, TrackingConfig


def config(**kwargs):
    return DetectionConfig(
        model_id="fixture", kind="video", extension="mp4", task="track", **kwargs
    )


def test_camera_modes_scope_physical_counting():
    line = Line(id="line", start=(0.5, 0.2), end=(0.5, 0.8))
    for mode in ("unknown", "mobile"):
        assert config(camera_mode=mode).camera_mode == mode
        with pytest.raises(ValidationError, match="stationary"):
            config(camera_mode=mode, tracking=TrackingConfig(lines=[line]))
    assert config(camera_mode="stationary", tracking=TrackingConfig(lines=[line])).tracking.lines
    with pytest.raises(ValidationError, match="video"):
        DetectionConfig(model_id="fixture", kind="image", extension="jpg", task="track")


def timeline(counting, track, points):
    previous = None
    for frame, (x, y, seconds) in enumerate(points):
        point = Observation(
            frame_index=frame,
            seconds=seconds,
            anchor=(x, y),
            confidence=0.8,
            continuous=previous is not None,
        )
        counting.observe(track, point, previous)
        previous = point


def test_directional_line_has_finite_extent_and_uses_hysteresis():
    line = Line(id="line", start=(0.5, 0.2), end=(0.5, 0.8))
    counting = Counting(TrackingConfig(lines=[line], cooldown_seconds=1))
    track = Track(id=1, canonical_id=4, label="car")
    timeline(
        counting,
        track,
        [
            (0.3, 0.5, 0),
            (0.493, 0.5, 0.1),
            (0.507, 0.5, 0.2),
            (0.57, 0.5, 0.3),
            (0.46, 0.5, 0.4),
            (0.54, 0.5, 0.5),
            (0.40, 0.5, 1.7),
        ],
    )
    assert [event.direction for event in counting.events] == [
        "positive_to_negative",
        "negative_to_positive",
    ]
    outside = Track(id=2, canonical_id=4, label="car")
    timeline(counting, outside, [(0.3, 1, 0), (0.7, 1, 2)])
    assert len(counting.events) == 2


def test_polygon_entry_exit_and_dwell_exclude_tracking_gaps():
    region = Region(id="square", points=[(0.3, 0.3), (0.7, 0.3), (0.7, 0.7), (0.3, 0.7)])
    counting = Counting(TrackingConfig(regions=[region]))
    track = Track(id=1, canonical_id=4, label="car")
    timeline(counting, track, [(0.2, 0.5, 0), (0.4, 0.5, 1), (0.55, 0.5, 2)])
    counting.gap(1)
    timeline(counting, track, [(0.5, 0.55, 10), (0.6, 0.55, 11), (0.8, 0.55, 12)])
    assert track.dwell_seconds == {"square": 2}
    assert [event.kind for event in counting.events] == ["entry", "exit"]
    with pytest.raises(ValidationError, match="simple polygon"):
        Region(id="loop", points=[(0.1, 0.1), (0.9, 0.9), (0.9, 0.1), (0.1, 0.9)])


@pytest.mark.skipif(
    find_spec("lap") is None or find_spec("ultralytics") is None,
    reason="real ByteTrack dependency group is optional",
)
def test_actual_bytetrack_preserves_associations_and_resets_session_ids(tmp_path, monkeypatch):
    monkeypatch.setenv("YOLO_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("YOLO_AUTOINSTALL", "false")
    car = Detection(
        canonical_id=4,
        model_class_id=2,
        label="car",
        confidence=0.95,
        box=Box(x1=4, y1=4, x2=20, y2=20),
    )
    person = car.model_copy(update={"canonical_id": 9, "model_class_id": 6, "label": "person"})
    low = car.model_copy(update={"confidence": 0.15})
    session = TrackSession(TrackingConfig(lost_seconds=0.3), "unknown", 10)
    assert session.update([car, person], 40, 30, 0, 0) == {0: 1, 1: 2}
    assert session.update([person, low], 40, 30, 1, 0.1) == {0: 2, 1: 1}
    assert session.update([person], 40, 30, 2, 0.2) == {0: 2}
    assert session.update([car], 40, 30, 3, 0.3) == {0: 1}
    result = session.finish("fixture_end")
    assert result.unique_tracks == {4: 1, 9: 1}
    assert [entry.state for entry in result.tracks[0].lifecycle] == [
        "created",
        "lost",
        "recovered",
        "terminated",
    ]
    assert not result.tracks[0].trajectory[-1].continuous
    assert not result.counting_enabled and not result.events
    other = TrackSession(TrackingConfig(), "mobile", 10)
    assert other.update([car], 40, 30, 0, 0) == {0: 1}


def test_instance_polygons_keep_largest_valid_component_and_source_frame():
    issues = Counter()
    raw = [[1, 1, 7, 1, 7, 7, 1, 7], [1, 1, 2, 1, 2, 2], [float("nan"), 1]]
    assert mask_polygon(raw, 10, 10, issues) == [0.1, 0.1, 0.7, 0.1, 0.7, 0.7, 0.1, 0.7]
    assert issues["discarded_smaller_components"] == 0
    assert issues["invalid_component"] == 1 and issues["degenerate_component"] == 1
    assert mask_polygon({"counts": "rle"}, 10, 10, issues) is None
    detection = Detection(
        canonical_id=4,
        model_class_id=2,
        label="car",
        confidence=0.8,
        box=Box(x1=1, y1=0, x2=9, y2=8),
        mask=[[(1, 0), (9, 0), (9, 8)]],
    )
    frame = FrameResult(frame_index=0, width=10, height=10, detections=[detection])
    assert FrameResult.model_validate_json(frame.model_dump_json()) == frame
    detection.mask = [[(1, 0), (11, 0), (9, 8)]]
    with pytest.raises(ValidationError, match="mask polygon"):
        FrameResult(frame_index=0, width=10, height=10, detections=[detection])


def test_semantic_void_unavailable_classes_and_perceptual_grouping():
    labels = Image.frombytes("L", (4, 1), bytes([7, 8, 9, 255]))
    assert semantic_mask(labels, (4, 1)).tobytes() == bytes([0, 1, IGNORE, IGNORE])
    with pytest.raises(ValueError, match="aligned"):
        semantic_mask(labels, (1, 4))
    with pytest.raises(ValueError, match="aligned"):
        semantic_mask(labels.convert("RGB"), labels.size)
    assert "crosswalk" in UNSUPPORTED and "curb" in UNSUPPORTED
    rows = [{"id": str(i), "dhash": i * 0xD6E8FEB86659FD93} for i in range(65)]
    rows += [{"id": "repeat", "dhash": 1}]
    split = assign_splits(rows)
    assert split["0"] == split["repeat"] and set(split.values()) == {"train", "val", "test"}
