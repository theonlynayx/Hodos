import json
from pathlib import Path

import pytest

from hodos.refinement_audit import confusion_errors, fingerprint


def test_confusion_orientations_and_background():
    detection = confusion_errors(
        ["person", "bicycle"], [[3, 1, 4], [2, 4, 1], [5, 1, 0]], background=True
    )
    assert detection["person"] == {
        "support": 10,
        "correct": 3,
        "classified_as": {"bicycle": 2},
        "unmatched_truth": 5,
        "unmatched_prediction": 4,
    }
    semantic = confusion_errors(["road", "sidewalk"], [[9, 2], [3, 4]], background=False)
    assert semantic["sidewalk"] == {"support": 7, "correct": 4, "classified_as": {"road": 3}}
    with pytest.raises(ValueError, match="invalid dimensions"):
        confusion_errors(["road", "sidewalk"], [[1, 2]], background=False)


def test_audit_fingerprints_keep_absent_or_changed_evidence_explicit(tmp_path):
    asset = tmp_path / "model.pt"
    assert fingerprint(tmp_path, asset)["state"] == "missing"
    asset.write_bytes(b"registered bytes")
    observed = fingerprint(tmp_path, asset)
    assert observed["state"] == "recorded"
    assert fingerprint(tmp_path, asset, observed["sha256"])["state"] == "verified"
    asset.write_bytes(b"changed bytes")
    assert fingerprint(tmp_path, asset, observed["sha256"])["state"] == "mismatch"


def test_infrastructure_mapping_separates_source_geometry_and_coverage():
    root = Path(__file__).resolve().parents[2]
    source = root / "configs/refinement/infrastructure-taxonomy-v1.json"
    taxonomy = json.loads(source.read_bytes())
    assert taxonomy["unmapped"] == "ignore"
    for provider in taxonomy["sources"].values():
        for raw_label, concept, geometry in provider["rules"]:
            assert raw_label not in provider.get("ignore", [])
            assert geometry in taxonomy["classes"][concept]["geometry"]
        if provider["state"] == "package_review_required":
            assert not provider["rules"]
    assert ["crosswalk", "crossing_paint", "polyline"] in taxonomy["sources"][
        "bdd100k-lane-categories"
    ]["rules"]
    assert taxonomy["classes"]["crossing_area"]["runtime"] == "unsupported"
