from zipfile import ZipFile

import numpy as np

from hodos import tracking_refinement as study
from hodos.detection_types import Detection
from hodos.research import sha256
from hodos.tracking_refinement_metrics import assignment, identity_metrics


def test_public_annotation_boxes_project_into_the_decoded_frame(tmp_path, monkeypatch):
    source = tmp_path / "labels.zip"
    with ZipFile(source, "w") as archive:
        archive.writestr("clip/seqinfo.ini", "[Sequence]\nimWidth=1920\nimHeight=1080\n")
        archive.writestr("clip/gt/gt.txt", "1,42,1000,100,100,200,1,1,0.8\n")
    monkeypatch.setattr(study, "LABEL_ARCHIVE", source.relative_to(tmp_path))
    monkeypatch.setattr(study, "MOT_LABEL_SHA", sha256(source))
    labels, _ = study.mot_labels(tmp_path, "clip/gt/gt.txt", 960, 540, 0.5)
    assert labels[0][0] == [(9, 42, {"x1": 500, "y1": 50, "x2": 550, "y2": 150}, 0.8)]


def test_identity_metrics_separate_detection_and_association_misses():
    box = {"x1": 2, "y1": 2, "x2": 10, "y2": 10}
    target = [(9, 3, box, 0.7)]
    det = Detection.model_validate(
        {"canonical_id": 9, "model_class_id": 0, "label": "person", "box": box, "confidence": 0.9}
    )
    frames = [(0, [det], {0: 1}), (1, [det], {}), (2, [], {}), (3, [det], {0: 2})]
    score = identity_metrics(frames, {i: (target, []) for i in range(4)}, [9])["overall"]
    assert score["idf1"] == 1 / 3
    assert score["fragmentations"] == score["id_switches"] == 1
    assert score["detector_misses"] == score["assignment_misses"] == 1


def test_assignment_prioritizes_eligible_pairs_and_schedule_is_nested():
    assert assignment(np.array([[0.97, 0.51], [0.51, 0.0]])) == [(0, 1), (1, 0)]
    rows = [{"seconds": i / 30, "frame": i} for i in range(31)]
    at_10 = list(study.sample_rows(rows, 10))
    assert list(study.sample_rows(rows, 5)) == list(study.sample_rows(at_10, 5))
