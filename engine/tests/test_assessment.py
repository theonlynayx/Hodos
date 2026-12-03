import csv
import io
from typing import Literal

import pytest
from pydantic import ValidationError
from test_analytics import scene
from test_scene import model

from hodos.analytics import Indicator, calculate
from hodos.assessment import Assessment, AssessmentConfig, Normalizer, Visibility, as_csv, assess


def example(*, motor=15.0, pedestrian=7.5, sidewalk=0.5, interaction=0.25, coverage=1.0):
    source = calculate(scene())
    source.models["semantic"] = model("semantic")
    source.coverage.update(analyzed_seconds=30, objects_seconds=30 * coverage)

    def row(ident, value, unit, denominator=1):
        return Indicator(
            id=ident,
            definition="synthetic",
            state="uncertain",
            value=value,
            unit=unit,
            numerator=value,
            denominator=denominator,
            eligible_seconds=30,
            coverage=coverage,
            evidence=["frame:1"],
            limitations=[],
        )

    source.indicators = [
        row(f"flow.line.{direction}.{name}", value / 2, "passages/min")
        for direction in ["negative_to_positive", "positive_to_negative"]
        for name, value in [("vehicle", motor), ("pedestrian", pedestrian)]
    ] + [
        row("sidewalk_continuity", sidewalk, "fraction", 6),
        row("person_on_road_time", interaction * 30, "object-seconds"),
    ]
    return source


def complete(level: Literal[0, 1, 2] = 1, **kwargs):
    return AssessmentConfig(
        visibility=Visibility(level=level, reference="synthetic-reviewed"), **kwargs
    )


def test_normalization_methods_and_weight_validation():
    assert [Normalizer(high=10).score(x) for x in (-2, 0, 5, 12)] == [0, 0, 50, 100]
    assert Normalizer(method="reference", high=20).score(5, True) == 75
    assert Normalizer(method="piecewise", points=[(0, 0), (2, 0.8), (4, 1)]).score(
        3
    ) == pytest.approx(90)
    assert Normalizer(method="categorical", points=[(0, 0), (2, 1)]).score(1) is None
    with pytest.raises(ValidationError):
        Normalizer(method="piecewise", points=[(0, 1), (1, 0)])
    with pytest.raises(ValidationError):
        AssessmentConfig(dimension_weights={"T": 1})
    with pytest.raises(ValidationError):
        complete(indicator_weights={"motor_flow": 1})


def test_complete_bounded_monotone_and_deterministic():
    low = assess(example(motor=0, pedestrian=0, sidewalk=1, interaction=0), complete(0))
    mid = assess(example(), complete())
    high = assess(example(motor=60, pedestrian=25, sidewalk=0, interaction=2), complete(2))
    assert [r.srri.value for r in (low, mid, high)] == [0, 50, 100]
    assert sum(row.points or 0 for row in mid.contributions) == pytest.approx(50)
    assert all(score.value == 50 for score in mid.dimensions.values())
    assert Assessment.model_validate_json(mid.model_dump_json()) == mid
    assert assess(example(), complete()) == mid
    assert all(0 <= s.srri.lower <= s.srri.upper <= 100 for s in mid.sensitivity)
    assert next(
        s for s in mid.sensitivity if s.id == "normalization"
    ).delta_if_complete == pytest.approx(-1.5)


def test_missing_coverage_mobile_and_unsupported_are_explicit():
    data = example()
    data.indicators[-2].state = "not_detected"
    result = assess(data, AssessmentConfig())
    assert result.srri.value is None
    assert result.srri.available_weight == pytest.approx(0.5)
    assert (result.srri.lower, result.srri.upper) == pytest.approx((25, 75))
    assert {"sidewalk_continuity", "visibility_constraint"} == set(result.missing_indicators)
    assert (
        next(r for r in result.contributions if r.id == "sidewalk_continuity").state
        == "not_detected"
    )
    assert next(r for r in result.contributions if r.id == "crosswalk").state == "unsupported"
    assert next(s for s in result.sensitivity if s.id == "missing_high").srri.scenario_value == 75
    low = assess(example(coverage=0.4), complete())
    assert low.quality["coverage"].score == 40
    assert "motor_flow" in low.missing_indicators
    data.camera_mode = "mobile"
    mobile = assess(data, AssessmentConfig())
    assert mobile.srri.state == "unavailable"
    assert mobile.quality["viewpoint"].score == 0
    legacy = example().model_dump(exclude={"source_class_ids"})
    assessed = assess(type(data).model_validate(legacy), complete())
    assert set(assessed.missing_indicators) == {
        "motor_flow",
        "pedestrian_flow",
        "pedestrian_road_occupancy",
    }


def test_quality_is_independent_and_rank_can_reverse():
    first = example(motor=0, pedestrian=0, sidewalk=0, interaction=0)
    second = example(motor=30, pedestrian=15, sidewalk=1, interaction=0)
    second.source_analysis_id = "second"
    contexts = {"second": Visibility(level=1, reference="synthetic-comparator-review")}
    observed = assess(
        first,
        complete(
            validation_reference="synthetic scoped validation", comparison_visibility=contexts
        ),
        (second,),
    )
    unreviewed = assess(first, complete(comparison_visibility=contexts), (second,))
    assert observed.srri == unreviewed.srri
    assert observed.dqi.value == pytest.approx(100)
    assert unreviewed.dqi.value is None
    scenario = observed.sensitivity[0]
    assert scenario.baseline_ranks[first.source_analysis_id] == 1
    assert scenario.ranks[first.source_analysis_id] == 2
    extreme = assess(first, complete(dimension_weights={"T": 0, "I": 1, "E": 0, "C": 0}))
    assert extreme.srri.value == 100
    rows = list(csv.DictReader(io.StringIO(as_csv(unreviewed))))
    assert next(row for row in rows if row["id"] == "DQI")["value"] == ""
    assert any(row["kind"] == "scenario" for row in rows)
