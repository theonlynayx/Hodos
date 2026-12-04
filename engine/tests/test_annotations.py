import json
import secrets

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

from hodos import annotations
from hodos.annotation_types import MarkInput, MediaIdentity, PanelInput, ResolutionInput
from hodos.api.app import create_app
from hodos.core.config import EngineSettings
from hodos.project_archive import restore_archive, write_archive
from hodos.projects import Metadata, Project, ProjectError

ORIGIN = "http://127.0.0.1:1420"
ROLE_IDS = {"annotators": ["fixture-a", "fixture-b"], "reviewer": "fixture-review"}
SOURCE = {
    "source_url": "https://example.org/fixture",
    "creator": "Synthetic fixture",
    "license": "Fixture only",
    "redistribution": "Test only",
    "acquisition_date": "2026-12-04",
    "camera_group": "fixture-camera",
    "sequence_group": "fixture-sequence",
}


@pytest.fixture
def project_media(tmp_path):
    project = Project.create(tmp_path / "project", Metadata(name="Synthetic annotation test"))
    source = tmp_path / "fixture.png"
    Image.new("RGB", (160, 90), (35, 60, 55)).save(source)
    media, _ = project.import_media(source, True, "Synthetic fixture for engineering")
    return project, source, media


def settings(media, **overrides):
    return {
        "media_id": media.id,
        "title": "Fixture",
        "split": "pilot",
        "task": "surface",
        "origin": "synthetic_fixture",
        "start": 0,
        "end": 0,
        "provenance": SOURCE,
        **ROLE_IDS,
    } | overrides


def mark(actor, label="sidewalk", **changes):
    return MarkInput.model_validate(
        {
            "annotator": actor,
            "frame": 0,
            "state": "certain",
            "visibility": "visible",
            "mark": {
                "task": "surface",
                "label": label,
                "region": {"x1": 0.2, "y1": 0.4, "x2": 0.23, "y2": 0.5},
            },
        }
        | changes
    )


def test_blind_independent_history_adjudication_export_and_portable(project_media, tmp_path):
    project, _, media = project_media
    panel = annotations.create(project, PanelInput.model_validate(settings(media)))
    a = annotations.save_mark(project, panel.id, mark("fixture-a", "road"))
    revised = annotations.save_mark(
        project, panel.id, mark("fixture-a", annotation_id=a.id, previous_revision=1)
    )
    with pytest.raises(ProjectError, match="annotation_revision_conflict"):
        annotations.save_mark(
            project, panel.id, mark("fixture-a", annotation_id=a.id, previous_revision=1)
        )
    assert revised.id == a.id and revised.created_at == a.created_at and revised.revision == 2
    blank = annotations.view(annotations.get(project, panel.id), "fixture-b")
    assert blank == {"records": [], "submitted": False}
    with pytest.raises(ProjectError, match="annotation_not_ready"):
        annotations.view(annotations.get(project, panel.id), "fixture-review")
    annotations.submit(project, panel.id, "fixture-a")
    with pytest.raises(ProjectError, match="annotation_not_editable"):
        annotations.save_mark(project, panel.id, mark("fixture-a"))
    annotations.save_mark(project, panel.id, mark("fixture-b", "road"))
    annotations.submit(project, panel.id, "fixture-b")
    result = annotations.view(annotations.get(project, panel.id), "fixture-review")
    assert result["agreements"]["raw_agreement"] == 0
    assert result["agreements"]["cohen_kappa"] == 0
    case = result["items"][0]["id"]
    with pytest.raises(ProjectError, match="annotation_not_ready"):
        annotations.seal(project, panel.id, "fixture-review")
    for select in ("second", "first"):
        annotations.resolve(
            project,
            panel.id,
            ResolutionInput(
                reviewer="fixture-review", item=case, choose=select, reason="Synthetic choice"
            ),
        )
    annotations.seal(project, panel.id, "fixture-review")
    restored = restore_archive(write_archive(project, True), tmp_path / "restored")
    saved = annotations.get(restored, panel.id)
    exported = annotations.export(saved, "fixture-review")
    assert len(exported["reference"]) == 1
    assert [row.revision for row in exported["revisions"]] == [1, 2, 1]
    assert len(exported["adjudication_history"]) == 2
    assert exported["reference"][0]["revision"].observation.mark == revised.observation.mark
    assert saved.media.sha256 == media.sha256
    assert len(annotations.export(saved, "fixture-a")["revisions"]) == 2
    assert annotations.frame_image(restored, saved, 0).startswith(b"\xff\xd8")


def test_schema_media_and_split_guards(project_media):
    project, _, media = project_media
    with pytest.raises(ValidationError):
        PanelInput.model_validate(settings(media, annotators=["fixture-a", "Fixture-A"]))
    with pytest.raises(ValidationError):
        PanelInput.model_validate(settings(media, split="confirmation"))
    with pytest.raises(ValidationError):
        mark("fixture-a", "unknown")
    with pytest.raises(ValidationError):
        mark("fixture-a", state="unobservable")
    panel = annotations.create(
        project, PanelInput.model_validate(settings(media, origin="independent_human"))
    )
    with pytest.raises(ValueError, match="another research split"):
        annotations.create(
            project,
            PanelInput.model_validate(
                settings(media, origin="independent_human", split="confirmation")
            ),
        )
    with pytest.raises(ValueError, match="outside"):
        annotations.save_mark(project, panel.id, mark("fixture-a", frame=1))
    stored = project.media_path(media)
    assert stored is not None
    stored.write_bytes(b"changed")
    with pytest.raises(ProjectError, match="media_changed"):
        annotations.frame_image(project, panel, 0)


def test_directional_matching_and_uncertainty(project_media, monkeypatch):
    project, _, media = project_media
    monkeypatch.setattr(
        annotations,
        "decoded_metadata",
        lambda *_: MediaIdentity(
            id=media.id,
            sha256=media.sha256,
            name=media.name,
            width=160,
            height=90,
            frames=51,
            fps=10,
            clock="nominal_fps",
        ),
    )
    panel = annotations.create(
        project,
        PanelInput.model_validate(
            settings(
                media,
                task="passage",
                end=50,
                stationary=True,
                line={"id": "gate", "start": [0.5, 0.1], "end": [0.5, 0.9]},
            )
        ),
    )

    def event(actor, index, direction, state="certain"):
        return MarkInput.model_validate(
            {
                "annotator": actor,
                "frame": index,
                "state": state,
                "visibility": "partial",
                "mark": {
                    "task": "passage",
                    "line_id": "gate",
                    "direction": direction,
                    "road_user": "person",
                },
            }
        )

    plus, minus = "negative_to_positive", "positive_to_negative"
    for row in [
        event("fixture-a", 2, plus),
        event("fixture-b", 12, plus),
        event("fixture-a", 30, minus),
        event("fixture-b", 32, plus),
        event("fixture-b", 48, "unknown", "uncertain"),
    ]:
        annotations.save_mark(project, panel.id, row)
    for actor in panel.annotators:
        annotations.submit(project, panel.id, actor)
    comparison = annotations.view(annotations.get(project, panel.id), "fixture-review")
    assert comparison["agreements"]["event_f1"] == 0.5
    assert comparison["agreements"]["strict_matches"] == 1
    assert comparison["agreements"]["nearby_disagreements"] == 1
    assert comparison["agreements"]["second_unpaired"] == 1


def test_actual_api_routes_and_frozen_frame(tmp_path, monkeypatch):
    monkeypatch.setenv("HODOS_WORKSPACE", str(tmp_path))
    source = tmp_path / "synthetic.png"
    Image.new("RGB", (100, 50)).save(source)
    token = secrets.token_urlsafe(32)
    auth = {"Authorization": f"Bearer {token}"}
    cfg = EngineSettings.model_validate({"origin": ORIGIN, "token": token})
    with TestClient(create_app(cfg), base_url="http://127.0.0.1") as http:
        base = "/v1/projects/current"
        created = http.post(
            "/v1/projects/lifecycle/create", json={"name": "Annotation fixture"}, headers=auth
        )
        assert created.status_code == 201
        media = http.post(base + "/media", json={"path": str(source)}, headers=auth).json()["media"]
        options = settings(
            type("Fixture", (), {"id": media["id"]})(), project_id=created.json()["current"]["id"]
        )
        panel = http.post(base + "/annotations", json=options, headers=auth)
        assert panel.status_code == 201, panel.text
        route = base + "/annotations/" + panel.json()["id"]
        assert http.get(route + "/frame/0").status_code == 401
        assert http.get(route + "/frame/1", headers=auth).status_code == 422
        image = http.get(route + "/frame/0", headers=auth)
        assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
        assert (
            http.post(
                route + "/submit", json={"actor": "fixture-a", "inspected": False}, headers=auth
            ).status_code
            == 422
        )
        assert (
            http.post(
                route + "/submit", json={"actor": "fixture-a", "inspected": True}, headers=auth
            ).status_code
            == 204
        )
        own = http.get(route + "/export?actor=fixture-a", headers=auth)
        assert own.status_code == 200
        assert json.loads(own.content)["kind"] == "independent_submission"
