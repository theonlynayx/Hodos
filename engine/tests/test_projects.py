import csv
import io
import json
import secrets
import sqlite3
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image, TiffImagePlugin
from test_analytics import scene
from test_assessment import complete, example
from test_geography import STAMP, network_for, options

from hodos import analysis_jobs
from hodos.analysis_jobs import AnalysisJobs
from hodos.api.app import create_app
from hodos.assessment import Assessment, AssessmentConfig, assess
from hodos.core.config import EngineSettings
from hodos.detection_types import JobView, Progress
from hodos.geo_assessment import AssociationInput, Observation, check_association
from hodos.geo_store import GeographyStore
from hodos.geography import GeographicError
from hodos.media_previews import thumbnail
from hodos.project_archive import restore_archive, write_archive
from hodos.project_reports import export_report
from hodos.project_schema import VERSION, database, install
from hodos.projects import Manifest, Metadata, Project, ProjectError, ProjectSessions
from hodos.recommendations import assess_site, evaluate_segment, generate

PROJECT_NAME = "Road study"
KEY = "a" * 32
CONTENT = b"media-fake"
CHECKSUM = sha256(CONTENT).hexdigest()


def new_project(path):
    return Project.create(path, Metadata(name=PROJECT_NAME))


def test_startup_preference_protects_saved_project_and_can_restore_reopening(tmp_path):
    sessions = ProjectSessions(tmp_path)
    project = new_project(tmp_path / "startup-project")
    sessions.activate(project)
    assert sessions.startup_reopen() is True
    assert sessions.set_startup_reopen(False) is False
    sessions.jobs.close()
    next_session = ProjectSessions(tmp_path)
    assert next_session.project is None
    assert next_session.state()["recent"][0]["path"] == str(project.path)
    assert next_session.set_startup_reopen(True) is True
    reopened = ProjectSessions(tmp_path)
    assert reopened.require().manifest.id == project.manifest.id


def test_synthetic_project_exports_and_recovery_keep_explicit_kind(tmp_path):
    project = Project.create(tmp_path / "same-name", Metadata(name=PROJECT_NAME), "synthetic")
    research = new_project(tmp_path / "research")
    sessions = ProjectSessions(tmp_path)
    sessions.activate(project)
    sessions.activate(research)
    history = sessions.state()["recent"]
    assert {row["kind"] for row in history} == {"synthetic", "research"}
    assert len(history) == 2
    assert sessions.recent_project(project.path).manifest.kind == "synthetic"
    sessions.remove_recent(project.path)
    assert project.path.is_dir() and Project.open(project.path).manifest.kind == "synthetic"
    with pytest.raises(KeyError):
        sessions.recent_project(project.path)
    archive = restore_archive(write_archive(project), tmp_path)
    assert archive.manifest.kind == "synthetic"
    report, _ = export_report(
        archive, GeographyStore(tmp_path, archive.db, kind="synthetic"), "json"
    )
    payload = json.loads(report)
    assert payload["project"]["kind"] == "synthetic"
    assert any("Exclude from field research" in line for line in payload["limitations"])
    replacement = archive.manifest.model_copy(update={"kind": "research"})
    (archive.path / "project.hodos").write_text(replacement.model_dump_json(), encoding="utf-8")
    with pytest.raises(ProjectError, match="project_integrity"):
        Project.open(archive.path).verify()
    sessions.jobs.close()


@pytest.mark.parametrize(
    ("sidewalk", "events", "shared", "motor", "pedestrian", "visibility", "rule_set"),
    [
        (
            0.649,
            1,
            0.01,
            10,
            0.01,
            2,
            {
                "sidewalk_continuity",
                "path_obstruction",
                "cohabitation",
                "traffic_exposure",
                "crossing_inspection",
                "visibility_review",
                "data_quality",
            },
        ),
        (0.65, 0, 0, 9.999, 0, 0, {"data_quality"}),
        (None, None, None, 0, 0, None, {"data_quality"}),
    ],
)
@pytest.mark.parametrize("simulated", [False, True])
def test_synthetic_recommendation_trigger_boundaries(
    tmp_path, sidewalk, events, shared, motor, pedestrian, visibility, rule_set, simulated
):
    project = Project.create(
        tmp_path / "synthetic",
        Metadata(name="Synthetic recommendation verification"),
        "simulation" if simulated else "research",
    )
    store = GeographyStore(tmp_path, project.db, kind=project.manifest.kind)
    site = store.new_site(options())
    network = network_for(site)
    first, second = network.segments[:2]
    data = example(motor=motor, pedestrian=pedestrian, sidewalk=sidewalk, coverage=0.5)
    data.indicators.extend(
        data.indicators[0].model_copy(update={"id": identifier, "value": value})
        for identifier, value in (
            ("possible_path_obstruction_events", events),
            ("pedestrian_vehicle_cohabitation_time", shared),
        )
    )
    report = assess(data, complete(visibility) if visibility is not None else AssessmentConfig())
    observation = Observation(
        id="a" * 32,
        site_id=site.id,
        snapshot_id=network.id,
        segment_ids=[first.id],
        method="simulated" if simulated else "manual",
        point=site.coordinates,
        reference="Synthetic verification only",
        confirmed=not simulated,
        location_quality="simulated" if simulated else "reviewed",
        context="synthetic",
        captured_at=None,
        recorded_at=STAMP,
        source_sha256=CHECKSUM,
        media_seconds=5,
        assessment=report,
    )
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE analytics(id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute(
            "INSERT INTO analytics VALUES (?,?)",
            (report.source_analytics_sha256, data.model_dump_json()),
        )
        _, rows = evaluate_segment(db, project, site, network, first, [observation])
        _, absent = evaluate_segment(db, project, site, network, second, [observation])
        assert {row.rule for row in rows} == rule_set
        assert [row.rule for row in absent] == ["collect_observations"]
        assert all(row.simulated == simulated for row in [*rows, *absent])
        if visibility == 2:
            candidate = next(row for row in rows if row.category == "candidate_intervention")
            assert candidate.state == (
                "uncertain_candidate" if simulated else "supported_candidate"
            )
            assert ("simulation_only" in candidate.limitations) == simulated
            if not simulated:
                incompatible = observation.model_copy(
                    update={
                        "id": "b" * 32,
                        "source_sha256": "b" * 64,
                        "context": "different method",
                    }
                )
                coverage, records = evaluate_segment(
                    db, project, site, network, first, [observation, incompatible]
                )
                assert coverage.state == "incomparable" and coverage.eligible_seconds is None
                assert coverage.srri_bounds is None and not coverage.pooled
                assert all(row.state != "supported_candidate" for row in records)


@pytest.mark.parametrize("raises", [False, True])
def test_project_switch_retains_active_project_until_operation_releases(tmp_path, raises):
    sessions = ProjectSessions(tmp_path)
    first = new_project(tmp_path / "first")
    second = new_project(tmp_path / "second")
    sessions.activate(first)
    try:
        with sessions.operation():
            with pytest.raises(ProjectError, match="project_busy"):
                sessions.activate(second)
            assert sessions.require().path == first.path
            if raises:
                raise RuntimeError("request interrupted")
    except RuntimeError:
        assert raises
    assert sessions.requests == 0
    sessions.activate(second)
    assert sessions.require().path == second.path
    sessions.jobs.close()


def test_simulation_mode_survives_restore_and_cannot_supply_research_evidence(tmp_path):
    project = Project.create(tmp_path / "simulation", Metadata(name=PROJECT_NAME), "simulation")
    research = new_project(tmp_path / "research")
    result = result_fixture()
    queue, artifact = write_job(project, result)
    queue.change(
        KEY,
        {"running"},
        status="completed",
        result_available=True,
        evidence=(result, sha256(artifact.read_bytes()).hexdigest()),
    )
    geo = GeographyStore(tmp_path, project.db, kind=project.manifest.kind)
    site = geo.new_site(options())
    network = network_for(site)
    geo.put("network", network.id, site.id, network)
    first, second = network.segments[:2]
    request = AssociationInput(
        analysis_id=KEY,
        method="simulated",
        point=site.coordinates,
        snapshot_id=network.id,
        segment_ids=[first.id],
        reference="test fixture",
    )
    with pytest.raises(GeographicError, match="simulation_observation"):
        check_association(request, site, network, None)
    with pytest.raises(GeographicError, match="simulation_observation"):
        check_association(
            request.model_copy(update={"confirmed": True}), site, network, None, simulated=True
        )
    with pytest.raises(GeographicError, match="simulation_observation"):
        check_association(
            request.model_copy(update={"method": "manual", "confirmed": True}),
            site,
            network,
            None,
            simulated=True,
        )
    point = check_association(request, site, network, None, simulated=True)
    data = example().model_copy(update={"source_analysis_id": KEY, "source": result.source})
    assessment = assess(data, AssessmentConfig())
    observation = Observation(
        id="b" * 32,
        method="simulated",
        point=point,
        site_id=site.id,
        snapshot_id=network.id,
        segment_ids=[first.id],
        reference="test fixture",
        confirmed=False,
        location_quality="simulated",
        context=None,
        captured_at=None,
        recorded_at=STAMP,
        source_sha256=CHECKSUM,
        assessment=assessment,
    )
    with pytest.raises(ProjectError, match="simulation_observation"):
        research.save_products(data, assessment, observation)
    project.save_products(data, assessment, observation)
    territory = assess_site(project, geo, site.id, network.id)
    assert territory["coverage"]["observed"] == 0 and territory["coverage"]["simulated"] == 1
    assert territory["geography"]["simulated"]
    rows = {row.segment_id: row for row in territory["segments"]}
    assert rows[first.id].simulated_observations == [observation.id]
    assert not rows[first.id].observations and not rows[first.id].pooled
    assert rows[second.id].srri_bounds is None
    assert all(
        row.simulated and "simulation_only" in row.limitations
        for row in territory["recommendations"]
    )
    restored = restore_archive(write_archive(project), tmp_path, duplicate=True)
    restored.verify()
    assert restored.manifest.kind == "simulation" and restored.manifest.id != project.manifest.id
    restored_geo = GeographyStore(tmp_path, restored.db, kind=restored.manifest.kind)
    report = json.loads(export_report(restored, restored_geo, "json")[0])
    assert report["project"]["kind"] == "simulation"
    assert report["sites"][0]["observations"][0]["confirmed"] is False


def result_fixture():
    result = scene()
    assert result.source is not None
    payload = json.loads(result.model_dump_json().replace(result.source.sha256, CHECKSUM))
    payload["id"] = KEY
    return type(result).model_validate(payload)


def test_batch_survives_queue_recreation_and_saves_downstream(tmp_path, monkeypatch):
    project = new_project(tmp_path / "project")
    original = result_fixture()
    paths = [tmp_path / name for name in ("road-1.mp4", "road-2.mp4")]
    paths[0].write_bytes(CONTENT)
    paths[1].write_bytes(CONTENT + b"2")
    media_ids = [project.import_media(path, False, "test fixture")[0].id for path in paths]
    monkeypatch.setattr(analysis_jobs, "resolve_model", lambda *_: (original.model, None, None))
    monkeypatch.setattr(analysis_jobs, "model_snapshot", lambda model: model)
    monkeypatch.setattr(analysis_jobs, "scene_sources", lambda *_: {})
    queue = AnalysisJobs(tmp_path, project)
    queue.base.mkdir()
    source_config = original.configuration
    jobs = queue.submit_batch(KEY, media_ids, source_config, True)
    restarted = AnalysisJobs(tmp_path, project)
    assert restarted.submit_batch(KEY, media_ids, source_config, True) == jobs
    assert [item.id for item in restarted.listing(True)] == [item.id for item in jobs]
    assert restarted.input_path(jobs[0]).read_bytes() == CONTENT
    first, second = jobs
    result = original.model_copy(update={"id": first.id})
    path = restarted.job_directory(first.id) / "result.json"
    path.write_text(result.model_dump_json(), encoding="utf-8")
    restarted.change(first.id, {"pending"}, status="running")
    complete_job = restarted.change(
        first.id,
        {"running"},
        status="completed",
        result_available=True,
        evidence=(result, sha256(path.read_bytes()).hexdigest()),
    )
    assert complete_job and complete_job.downstream == "ready"
    assert restarted.cancel(second.id).downstream == "skipped"
    with project.connect(True) as db:
        assert db.execute("SELECT COUNT(*) FROM analytics").fetchone() == (1,)
        assert db.execute("SELECT COUNT(*) FROM assessments").fetchone() == (1,)
    project.verify()


def write_job(project, result):
    queue = AnalysisJobs(project.path.parent, project)
    artifact = project.result_path(KEY)
    artifact.parent.mkdir(parents=True)
    job = JobView(
        id=KEY,
        configuration=result.configuration,
        model=result.model,
        status="pending",
        progress=Progress(updated_at=STAMP),
    )
    queue.input_path(job).write_bytes(CONTENT)
    queue.submit(job, "sample.mp4")
    queue.change(KEY, {"pending"}, status="running")
    artifact.write_text(result.model_dump_json(), encoding="utf-8")
    return queue, artifact


def test_project_photo_gps_requires_verified_analysis_media(tmp_path, monkeypatch):
    monkeypatch.setenv("HODOS_WORKSPACE", str(tmp_path))
    project = new_project(tmp_path / "field-study")
    photo = tmp_path / "approach.jpg"
    exif = Image.Exif()
    rational = TiffImagePlugin.IFDRational
    exif[34853] = {
        1: "N",
        2: (rational(35), rational(12), rational(0)),
        3: "E",
        4: (rational(128), rational(6), rational(0)),
    }
    Image.new("RGB", (8, 8)).save(photo, format="JPEG", exif=exif)
    media, _ = project.import_media(photo, False, "test fixture")
    queue = AnalysisJobs(tmp_path, project)
    spool = queue.job_directory(KEY)
    spool.mkdir(parents=True)
    sample = result_fixture()
    job = JobView(
        id=KEY,
        configuration=sample.configuration.model_copy(
            update={
                "kind": "image",
                "extension": "jpg",
                "tracking": type(sample.configuration.tracking)(),
            }
        ),
        model=sample.model,
        status="pending",
        progress=Progress(updated_at=STAMP),
    )
    queue.input_path(job).write_bytes(photo.read_bytes())
    queue.submit(job, media.name, media.id)
    queue.cancel(KEY)

    token = secrets.token_urlsafe(32)
    settings = EngineSettings.model_validate({"origin": "http://127.0.0.1:1420", "token": token})
    auth = {"Authorization": f"Bearer {token}"}
    url = f"/v1/geography/analyses/{KEY}/photo-gps"
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
        response = client.post(
            "/v1/projects/lifecycle/open", json={"path": str(project.path)}, headers=auth
        )
        assert response.status_code == 200
        assert client.post(url).status_code == 401
        response = client.post(url, headers=auth)
        assert response.json() == {
            "sha256": media.sha256,
            "point": [128.1, 35.2],
            "state": "metadata",
        }
        assert GeographyStore(tmp_path, project.db).gps(media.sha256) == (128.1, 35.2)
        photo.write_bytes(b"replacement")
        assert client.post(url, headers=auth).status_code == 409


def test_project_manifest_relocation_and_media_identity(tmp_path):
    project = new_project(tmp_path / "source")
    file = tmp_path / "outside.mp4"
    file.write_bytes(CONTENT)
    recorded, duplicate = project.import_media(file, False, "local fixture")
    assert recorded.id == CHECKSUM[:32] and not duplicate
    assert project.import_media(file, False, "other fixture") == (recorded, True)
    project.save(Metadata(name="Updated study"))
    moved_path = tmp_path / "moved"
    project.path.rename(moved_path)
    moved = Project.open(moved_path / "project.hodos")
    moved.verify()
    assert moved.manifest == project.manifest and moved.metadata().name == "Updated study"
    file.unlink()
    assert moved.media_state(recorded) == "missing"
    file.write_bytes(b"bad-bytes!")
    assert moved.media_state(recorded) == "changed"
    with pytest.raises(ProjectError, match="media_changed"):
        moved.relink(recorded.id, file)
    new_path = tmp_path / "moved.mp4"
    new_path.write_bytes(CONTENT)
    assert moved.media_state(moved.relink(recorded.id, new_path)) == "verified"
    marker = moved_path / "project.hodos"
    marker.write_text('{"format_version":99}')
    with pytest.raises(ProjectError, match="project_manifest"):
        Project.open(marker)


@pytest.mark.parametrize("embedded", [False, True])
def test_analysis_media_tracks_verified_identity_across_reopen(tmp_path, embedded):
    project = new_project(tmp_path / "project")
    original = tmp_path / "sample.mp4"
    original.write_bytes(CONTENT)
    media, _ = project.import_media(original, embedded, "engineering fixture")
    write_job(project, result_fixture())
    reopened = Project.open(project.path)
    assert reopened.analysis_media("b" * 32) is None
    bound = reopened.analysis_media(KEY)
    assert bound is not None and bound.id == media.id
    assert reopened.media_state(bound) == "verified"
    path = reopened.media_path(bound)
    assert path is not None
    moved = tmp_path / "relocated.mp4"
    path.rename(moved)
    assert reopened.media_state(bound) == "missing"
    path.write_bytes(b"x" * len(CONTENT))
    assert reopened.media_state(bound) == "changed"
    if not embedded:
        assert reopened.media_state(reopened.relink(bound.id, moved)) == "verified"
        assert reopened.analysis_media(KEY) == reopened.media(bound.id)[0]
    with pytest.raises(ProjectError, match="media_missing"):
        reopened.import_media(tmp_path / "missing.mp4", False, "")
    bad = tmp_path / "unsupported.txt"
    bad.write_bytes(CONTENT)
    with pytest.raises(ProjectError, match="media_format"):
        reopened.import_media(bad, False, "")


def test_catalog_manages_history_without_removing_projects(tmp_path):
    sessions = ProjectSessions(tmp_path)
    external_parent = tmp_path / "selected"
    external_parent.mkdir()
    first = sessions.create(Metadata(name="Stationary example"), external_parent)
    second = sessions.create(Metadata(name="Moving example"))
    assert first.path.parent == external_parent
    sessions.set_recent_pin(first.path, True)
    sessions.activate(first)
    sessions.activate(None)
    restarted = ProjectSessions(tmp_path)
    assert restarted.state()["recent"][0]["pinned"]
    restarted.remove_recent()
    assert [item["path"] for item in restarted.state()["recent"]] == [str(first.path)]
    assert second.manifest == Project.open(second.path).manifest
    first.path.rename(first.path.with_name("moved"))
    assert restarted.state()["recent"][0]["available"] is False
    restarted.remove_recent(first.path)
    assert not restarted.state()["recent"]
    assert first.manifest == Project.open(first.path.with_name("moved")).manifest


def test_thumbnail_and_source_preserve_verified_media(tmp_path):
    project = new_project(tmp_path / "project")
    original = tmp_path / "local.jpg"
    Image.new("RGB", (640, 400), (20, 40, 80)).save(original)
    item, _ = project.import_media(original, False, "")
    cache = tmp_path / "cache"
    rendered = thumbnail(project, item, cache)
    with Image.open(io.BytesIO(rendered)) as result:
        assert result.size == (320, 200)
    assert thumbnail(project, item, cache) == rendered
    project.update_media_source(item.id, "Engineering fixture, local only")
    verified = project.media(item.id)[0]
    assert verified.sha256 == item.sha256
    assert verified.source == "Engineering fixture, local only"
    original.write_bytes(b"0" * item.size)
    with pytest.raises(ProjectError, match="media_changed"):
        thumbnail(project, verified, cache)


def test_batch_removal_keeps_bound_media_records_and_all_files(tmp_path):
    project = new_project(tmp_path / "project")
    original = tmp_path / "original.mp4"
    original.write_bytes(CONTENT)
    unused = tmp_path / "unused.jpg"
    unused.write_bytes(b"unused test fixture")
    bound, _ = project.import_media(original, False, "")
    selected, _ = project.import_media(unused, False, "")
    write_job(project, result_fixture())
    with pytest.raises(ProjectError, match="project_media_in_use"):
        project.remove_unused_media([selected.id, bound.id])
    assert project.media(selected.id)
    project.remove_unused_media([selected.id])
    assert not project.media(selected.id)
    assert original.read_bytes() == CONTENT and unused.is_file()


def test_historical_schema_transaction_and_backup(tmp_path):
    path = tmp_path / "historical"
    path.mkdir()
    manifest = Manifest(id=KEY, created_at=STAMP)
    (path / "project.hodos").write_text(manifest.model_dump_json())
    with database(path / "project.db") as db:
        install(db, 1)
        db.executemany(
            "INSERT INTO metadata VALUES (?,?)",
            [
                ("id", KEY),
                ("name", PROJECT_NAME),
                ("description", ""),
            ],
        )
        db.execute(
            "INSERT INTO media VALUES (?,?,?,?,?,?,?,?,?)",
            (
                CHECKSUM[:32],
                CHECKSUM,
                "fixture.mp4",
                10,
                "mp4",
                None,
                0,
                "fixture",
                STAMP,
            ),
        )
    project = Project.open(path)
    backup = project.verify()
    assert backup is not None
    with database(backup, True) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (1,)
        assert db.execute("SELECT id FROM media").fetchone() == (CHECKSUM[:32],)
    with project.connect() as db:
        assert db.execute("PRAGMA user_version").fetchone() == (VERSION,)
        assert db.execute("SELECT id FROM media").fetchone() == (CHECKSUM[:32],)
        db.execute("PRAGMA user_version=999")
    with pytest.raises(ProjectError, match="project_version"):
        project.verify()


def test_archive_modes_and_unsafe_entries(tmp_path):
    project = new_project(tmp_path / "live")
    linked_path = tmp_path / "linked.jpg"
    linked_path.write_bytes(b"linked")
    linked, _ = project.import_media(linked_path, False, "fixture")
    file = tmp_path / "embedded.jpg"
    file.write_bytes(b"embedded")
    embedded, _ = project.import_media(file, True, "fixture")
    portable_path = write_archive(project)
    restored = restore_archive(portable_path, tmp_path)
    assert restored.manifest == project.manifest and restored.path != project.path
    assert {item.id: restored.media_state(item) for item in restored.media()} == {
        linked.id: "missing",
        embedded.id: "missing",
    }
    backup = restore_archive(write_archive(project, include_embedded=True, backup=True), tmp_path)
    assert all(backup.media_state(item) == "verified" for item in backup.media())
    copy = restore_archive(
        write_archive(project, include_embedded=True, backup=True), tmp_path, duplicate=True
    )
    assert copy.manifest.id != project.manifest.id
    assert {row.id for row in copy.media()} == {linked.id, embedded.id}
    embedded_path = backup.media_path(backup.media(embedded.id)[0])
    assert embedded_path is not None
    embedded_path.write_bytes(b"modified")
    backup.verify()
    assert backup.media_state(backup.media(embedded.id)[0]) == "changed"
    with pytest.raises(ProjectError, match="project_integrity"):
        backup.verify(archive=True)
    with ZipFile(portable_path) as packed:
        entries = {name: packed.read(name) for name in packed.namelist()}
    for name in ("../project.db", "C:/bad", "media/very-long-invalid.jpg"):
        unsafe = tmp_path / "unsafe.zip"
        with ZipFile(unsafe, "w") as archive:
            for key, payload in entries.items():
                archive.writestr(key, payload)
            archive.writestr(name, b"bad")
        with pytest.raises(ProjectError, match="archive_unsafe"):
            restore_archive(unsafe, tmp_path)
    altered = tmp_path / "altered.zip"
    with ZipFile(altered, "w") as archive:
        for name, payload in entries.items():
            archive.writestr(name, bytes(len(payload)) if name == "project.db" else payload)
    with pytest.raises(ProjectError, match="archive_integrity"):
        restore_archive(altered, tmp_path)


def test_restart_reconciles_file_and_atomic_status(tmp_path, monkeypatch):
    monkeypatch.setenv("HODOS_WORKSPACE", str(tmp_path))
    sessions = ProjectSessions(tmp_path)
    sessions.jobs.start()
    project = sessions.create(Metadata(name=PROJECT_NAME))
    sessions.jobs.close()
    result = result_fixture()
    fixture = tmp_path / "prepared-scene.json"
    fixture.write_text(result.model_dump_json(), encoding="utf-8")
    ready = tmp_path / "crash-ready"
    worker = subprocess.Popen(
        [
            sys.executable,
            "-c",
            """
from pathlib import Path
from sys import argv
from threading import Event

from hodos.detection_types import AnalysisResult
from hodos.projects import Project
from test_projects import write_job

project = Project.open(Path(argv[1]))
result = AnalysisResult.model_validate_json(Path(argv[2]).read_bytes())
write_job(project, result)
Path(argv[3]).touch()
Event().wait()
""",
            str(project.path),
            str(fixture),
            str(ready),
        ],
        cwd=Path(__file__).parent,
    )
    try:
        until = time.monotonic() + 10
        while not ready.is_file() and worker.poll() is None and time.monotonic() < until:
            time.sleep(0.03)
        assert ready.is_file()
    finally:
        if worker.poll() is None:
            worker.kill()
        worker.wait(timeout=5)
    queue = AnalysisJobs(tmp_path, project)
    artifact = project.result_path(KEY)
    with pytest.raises(ProjectError, match="project_integrity"):
        queue.change(
            KEY,
            {"running"},
            status="completed",
            result_available=True,
            evidence=(
                result.model_copy(update={"id": "bad"}),
                sha256(artifact.read_bytes()).hexdigest(),
            ),
        )
    assert queue.get(KEY).status == "running"
    assert not project.result_entries()
    restart = ProjectSessions(tmp_path)
    assert restart.project is not None and restart.project.manifest == project.manifest
    restart.jobs.start()
    try:
        until = time.monotonic() + 5
        while restart.jobs.get(KEY).status == "running" and time.monotonic() < until:
            time.sleep(0.03)
        job = restart.jobs.get(KEY)
        assert job.status == "interrupted" and job.result_available
        assert restart.jobs.result(KEY) == artifact
        project.verify()
    finally:
        restart.jobs.close()


def test_recommendations_and_export_preserve_scientific_evidence(tmp_path):
    project = new_project(tmp_path / "live")
    result = result_fixture()
    queue, artifact = write_job(project, result)
    queue.change(
        KEY,
        {"running"},
        status="completed",
        result_available=True,
        evidence=(result, sha256(artifact.read_bytes()).hexdigest()),
    )
    geo = GeographyStore(tmp_path, project.db)
    site = geo.new_site(options())
    network = network_for(site)
    geo.put("network", network.id, site.id, network)
    with project.connect() as db:
        db.execute(
            "INSERT INTO records VALUES (?,?,?,?)",
            ("network-current", site.id, "", json.dumps(network.id)),
        )
    first, second = network.segments[:2]
    (unobserved,) = generate(project, geo, site.id, network.id, second.id)
    assert unobserved.rule == "collect_observations"
    assert unobserved.srri["value"] is None and not unobserved.assessments
    data = example().model_copy(update={"source_analysis_id": KEY, "source": result.source})
    data.indicators.extend(
        [
            data.indicators[0].model_copy(
                update={"id": "possible_path_obstruction_events", "value": 1}
            ),
            data.indicators[0].model_copy(
                update={"id": "pedestrian_vehicle_cohabitation_time", "value": 2}
            ),
        ]
    )
    report = assess(data, complete(2))
    partial = assess(data, AssessmentConfig())
    project.save_products(data, partial)
    unavailable_data = data.model_copy(update={"camera_mode": "mobile"})
    unavailable = assess(unavailable_data, AssessmentConfig())
    project.save_products(unavailable_data, unavailable)
    orphan = Observation(
        id="b" * 32,
        site_id="b" * 32,
        snapshot_id=network.id,
        segment_ids=[first.id],
        method="manual",
        point=site.coordinates,
        reference="verified fixture",
        confirmed=True,
        location_quality="reviewed",
        context="fixture",
        captured_at=None,
        recorded_at=STAMP,
        source_sha256=CHECKSUM,
        media_seconds=5,
        assessment=report,
    )
    with pytest.raises(sqlite3.IntegrityError, match="observation_reference"):
        project.save_products(data, report, orphan)
    with project.connect(True) as db:
        assert not db.execute("SELECT id FROM assessments WHERE id=?", (report.id,)).fetchone()
    observation = orphan.model_copy(update={"site_id": site.id})
    project.save_products(data, report, observation)
    repeated = observation.model_copy(
        update={"id": "c" * 32, "recorded_at": "2026-12-02T00:00:00+00:00"}
    )
    project.save_products(data, report, repeated)
    rows = generate(project, geo, site.id, network.id, first.id)
    assert rows == generate(project, geo, site.id, network.id, first.id)
    assert {row.rule for row in rows} >= {
        "sidewalk_continuity",
        "path_obstruction",
        "cohabitation",
        "crossing_inspection",
        "visibility_review",
        "traffic_exposure",
    }
    assert all(row.assessments == [report.id] and len(row.observations) == 1 for row in rows)
    site_report = assess_site(project, geo, site.id, network.id)
    assert site_report["coverage"] == {
        "total": len(network.segments),
        "observed": 1,
        "unobserved": len(network.segments) - 1,
        "complete": 1,
        "partial": 0,
        "unavailable": len(network.segments) - 1,
    }
    (missing,) = [
        group for group in site_report["groups"] if group["rule"] == "collect_observations"
    ]
    assert second.id in missing["segment_ids"] and first.id not in missing["segment_ids"]
    assert {row.id for row in rows} <= {row.id for row in site_report["recommendations"]}
    layer = site_report["geography"]
    assert layer["snapshot_id"] == network.id and layer["attribution"] == network.attribution
    assert {feature["id"] for feature in layer["features"]} == {row.id for row in network.segments}
    unknown = next(feature for feature in layer["features"] if feature["id"] == second.id)
    assert unknown["properties"]["srri"] is None
    assert unknown["properties"]["recommendation_rules"] == ["collect_observations"]
    rescored = assess_site(project, geo, site.id, network.id)
    assert rescored["groups"] == site_report["groups"]
    restored = restore_archive(write_archive(project), tmp_path)
    restored.verify()
    with restored.connect(True) as db:
        reports = [
            Assessment.model_validate_json(payload)
            for (payload,) in db.execute("SELECT payload FROM assessments")
        ]
        assert {item.srri.state for item in reports} == {"complete", "partial", "unavailable"}
        assert all(
            any(row.id == "crosswalk" and row.state == "unsupported" for row in item.contributions)
            for item in reports
        )
    restored_geo = GeographyStore(tmp_path, restored.db)
    raw, config = export_report(restored, restored_geo, "json")
    export = json.loads(raw)
    assert export["configuration_id"] == config
    assert export_report(restored, restored_geo, "json")[1] == config
    assert export["analyses"][0]["model"]["checkpoint_sha256"] == result.model.checkpoint_sha256
    assert {row["id"] for row in export["recommendations"]} == {
        row.id for row in site_report["recommendations"]
    }
    fields = list(
        csv.DictReader(io.StringIO(export_report(restored, restored_geo, "csv")[0].decode()))
    )
    assert any(row["state"] == "unobserved" and row["srri"] == "" for row in fields)
    assert b"# Hodos research summary" in export_report(restored, restored_geo, "md")[0]
