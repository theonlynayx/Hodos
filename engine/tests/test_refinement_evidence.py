import json

from hodos.api.refinement_evidence import refinement_panels


def test_historical_panels_preserve_source_scope_and_missing_values(tmp_path):
    folder = tmp_path / "artifacts/refinement/v0.10.3"
    folder.mkdir(parents=True)
    for name, value in (("development", 0.0), ("confirmation", 0.41)):
        data = {
            "results": {
                "first": {"overall": {"per_class": {"sidewalk": {"boundary": {"f1": value}}}}},
                "second": {"overall": {"per_class": {"sidewalk": {"iou": 0.37}}}},
            },
            "unrelated": {"raw": "protected"},
        }
        (folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    panels = refinement_panels(tmp_path)
    assert [panel.id for panel in panels] == ["semanticDevelopment", "semanticConfirmation"]
    assert panels[0].source == "artifacts/refinement/v0.10.3/development.json"
    assert panels[0].rows["first"] == {"sidewalk_boundary_f1": 0.0}
    assert panels[1].rows["first"] == {"sidewalk_boundary_f1": 0.41}
    assert panels[1].rows["second"] == {"sidewalk_iou": 0.37}
