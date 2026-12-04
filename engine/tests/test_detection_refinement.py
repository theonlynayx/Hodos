"""Regression checks for size-specific matching and frozen thresholds."""

from hodos.detection_refinement_data import rank, size_group
from hodos.detection_refinement_eval import ImageClass, average_precision, tally
from hodos.independent_eval import metrics


def test_rank_and_size_boundaries():
    assert rank("1") == rank("1") and rank("1") != rank("2")
    assert size_group(32**2 - 1) == "small"
    assert size_group(32**2) == "medium"
    assert size_group(96**2) == "large"


def test_size_scoring_prefers_eligible_and_ignores_outside_area():
    scene = ImageClass(
        [[0, 0, 10, 10], [100, 100, 220, 220]],
        [
            [0.9, 100, 100, 220, 220],  # large matched target outside this slice
            [0.8, 0, 0, 10, 10],  # small target
            [0.7, 0, 0, 10, 10],  # duplicate small prediction
            [0.6, 20, 20, 100, 100],  # unmatched large prediction outside this slice
        ],
    )
    count, scores = scene.match(0, 32**2, 0.5)
    assert count == 1
    assert [row.ignored for row in scores] == [True, False, False, True]
    assert tally(scores, count, 0.25)["fp"] == 1
    assert tally(scores, count, 0.75)["precision"] == 1.0
    assert average_precision(scores, count) == 1.0


def test_operating_point_filters_score_without_rematching_earlier_boxes():
    scene = ImageClass([[0, 0, 20, 20]], [[0.12, 0, 0, 20, 20]])
    count, matches = scene.match(0, 32**2, 0.5)
    assert tally(matches, count, 0.25)["fn"] == 1
    assert tally(matches, count, 0.10)["tp"] == 1
    assert average_precision(matches, count) == 1.0
    legacy = metrics([], 0.25)["per_class"]["car"]
    custom = metrics([], 0.35)["per_class"]["car"]
    assert "confusion_at_iou_50_conf_25" in legacy
    assert "confusion_at_operating_point" in custom
