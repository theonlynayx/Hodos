import csv
import io

import pytest
from test_scene import SOURCE, config, detection, grid, identity, model

from hodos.analytics import Analytics, as_csv, calculate
from hodos.analytics_eval import AnnotationPanel, score
from hodos.detection_types import AnalysisResult, FrameResult, MediaInfo, SemanticLayer
from hodos.scene_types import LinkedObject, MaskValidity, SceneFrame, SceneResult, StageEvidence
from hodos.tracking_types import CountEvent, Line, Observation, Track, TrackingResult


def frame(index, time, *, failed=False, fresh=False, people=True):
    ref = identity(index, time)
    layer = SemanticLayer.model_validate(grid()) if fresh else None
    return FrameResult(
        frame_index=index,
        timestamp_seconds=time,
        timestamp_source="container",
        width=120,
        height=80,
        detections=[detection()] if people else [],
        semantic=layer,
        scene=SceneFrame(
            identity=ref,
            stages={
                "instance": StageEvidence(status="failed" if failed else "ok"),
                "tracking": StageEvidence(status="ok"),
                "semantic": StageEvidence(status="ok" if fresh else "not_sampled"),
            },
            semantic=MaskValidity(status="current", origin=ref, age_seconds=0)
            if fresh
            else MaskValidity(status="unavailable"),
            objects=[
                LinkedObject(id=1, primary="instance", origin_index=0, association="single_source")
            ]
            if people
            else [],
            observations=[],
        ),
    )


def scene(*, fixed=True):
    frames = [
        frame(0, 0, fresh=True),
        frame(1, 0.5),
        frame(2, 1, failed=True),
        frame(3, 1.5, fresh=True),
        frame(4, 3, people=False),
        frame(5, 3.5, people=False),
    ]
    settings = config("stationary" if fixed else "mobile")
    line = Line(id="line", start=(0.5, 0), end=(0.5, 1))
    if fixed:
        settings.tracking.lines.append(line)
    event = CountEvent(
        track_id=1,
        canonical_id=9,
        geometry_id=line.id,
        kind="crossing",
        seconds=0.5,
        direction="negative_to_positive",
    )
    track = Track(
        id=1,
        label="person",
        canonical_id=9,
        trajectory=[
            Observation(frame_index=i, seconds=t, anchor=(0.25, 0.5), confidence=0.9, continuous=c)
            for i, t, c in [
                (0, 0, False),
                (1, 0.5, True),
                (3, 1.5, False),
                (4, 3, False),
                (5, 3.5, False),
            ]
        ],
    )
    return AnalysisResult(
        schema_version=3,
        id="fixture",
        source=MediaInfo(
            id="source",
            sha256=SOURCE,
            kind="video",
            format="mp4",
            bytes=10,
            width=120,
            height=80,
            duration_seconds=5,
        ),
        configuration=settings,
        runtime={},
        model=model("instance"),
        started_at="",
        completed_at="",
        status="completed",
        decoded_frames=12,
        frames=frames,
        warnings=[],
        errors=[],
        scene=SceneResult(
            models={"instance": model("instance")},
            tracking_reliability={},
            tracking_reliability_scope="fixture",
            capabilities={},
            events=[],
            limits=[],
            stage_counts={},
        ),
        tracking=TrackingResult(
            camera_mode=settings.camera_mode,
            counting_enabled=fixed,
            unique_tracks={9: 1},
            passage_counts={},
            tracks=[track],
            events=[event, event, event.model_copy(update={"seconds": 1})],
        ),
    )


def test_denominators_deduplication_and_exports():
    report = calculate(scene(), 1)
    rows = {row.id: row for row in report.indicators}
    assert report.coverage["attributed_seconds"] == 2
    assert report.coverage["objects_seconds"] == 1
    assert report.coverage["failed_frames"] == 1
    assert report.coverage["skipped_frames"] == 6
    assert report.eligibility["passages"] == [(0, 0.5), (3, 3.5)]
    assert len(report.passages) == 1
    flow = rows["flow.line.negative_to_positive.pedestrian"]
    assert flow.value == 60 and flow.denominator == pytest.approx(1 / 60)
    assert flow.coverage == pytest.approx(1 / 3.5)
    assert rows["flow.line.positive_to_negative.pedestrian"].value == 0
    assert rows["heavy_share.line.positive_to_negative"].value is None
    assert rows["mean_occupancy"].value == 0.5
    assert rows["composition.person"].value == 1
    assert rows["road_surface"].value == 1
    assert rows["sidewalk_presence"].state == "not_detected"
    assert rows["crosswalk"].state == "unsupported"
    assert report.heatmap[6][4] == 0.5
    assert len(report.trajectories) == 1
    assert sum(row["passages"] for row in report.bins) == 1
    assert Analytics.model_validate_json(report.model_dump_json()) == report
    csv_rows = {row["id"]: row for row in csv.DictReader(io.StringIO(as_csv(report)))}
    assert csv_rows["flow.line.positive_to_negative.pedestrian"]["value"] == "0.0"
    assert csv_rows["heavy_share.line.positive_to_negative"]["value"] == ""


def test_mobile_and_duplicate_times_do_not_create_exposure():
    source = scene(fixed=False)
    source.frames.append(source.frames[1])
    report = calculate(source)
    rows = {row.id: row for row in report.indicators}
    assert report.coverage["objects_seconds"] == 0.5
    assert rows["flow.pedestrian"].state == "not_applicable"
    assert rows["stationary_vehicle_time"].state == "not_applicable"
    assert report.heatmap == [] and report.passages == []
    source.frames.clear()
    rows = {row.id: row for row in calculate(source).indicators}
    assert rows["mean_occupancy"].value is None
    assert rows["mean_occupancy"].state == "insufficient_data"


def test_scoring_one_to_one_and_reports_truth_outside_coverage():
    report = calculate(scene())
    annotation = AnnotationPanel.model_validate(
        {
            "source_sha256": SOURCE,
            "source_url": "https://example.invalid",
            "license": "synthetic",
            "annotation_source": "synthetic fixture",
            "reviewer": "fixture",
            "reviewed_on": "2026-12-03",
            "lines": report.geometry.lines,
            "duration_seconds": 5,
            "events": [
                {
                    "line": "line",
                    "direction": "negative_to_positive",
                    "canonical_id": 9,
                    "seconds": t,
                }
                for t in [0.5, 2.0]
            ],
        }
    )
    evaluation = score(report, annotation, 0.3)
    assert evaluation["coverage"] == 0.2
    assert evaluation["rows"][0]["missed"] == 1
    assert evaluation["rows"][0]["human_count_in_eligible_time"] == 1
    assert evaluation["rows"][0]["relative_count_error"] == 0.5


def test_aged_semantics_support_duration_without_reweighting_surface_snapshots():
    source = scene()
    first, second = source.frames[:2]
    assert first.scene and second.scene
    second.semantic = first.semantic
    second.scene.semantic = MaskValidity(
        status="aged", origin=first.scene.identity, age_seconds=0.5
    )
    report = calculate(source)
    rows = {row.id: row for row in report.indicators}
    assert report.coverage["semantic_available_seconds"] == 0.5
    assert report.coverage["reused_masks"] == 1
    assert rows["road_surface"].denominator == 2
    assert rows["road_surface"].coverage == pytest.approx(2 / 6)
