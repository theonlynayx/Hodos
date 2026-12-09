"""Canonical SQLite schema and verified project database migrations."""

import contextlib
import sqlite3
from pathlib import Path
from typing import Literal
from uuid import uuid4

VERSION = 2
type ProjectKind = Literal["research", "benchmark", "simulation", "synthetic"]
V1 = (
    "CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """CREATE TABLE media(
        id TEXT PRIMARY KEY, sha256 TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
        size INTEGER NOT NULL CHECK(size > 0), extension TEXT NOT NULL,
        location TEXT, embedded INTEGER NOT NULL CHECK(embedded IN (0,1)),
        source TEXT NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE jobs(
        id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
        status TEXT NOT NULL, payload TEXT NOT NULL)""",
    """CREATE TABLE events(
        job_id TEXT NOT NULL REFERENCES jobs(id), sequence INTEGER NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(job_id,sequence))""",
    """CREATE TABLE analyses(
        id TEXT PRIMARY KEY REFERENCES jobs(id), media_id TEXT NOT NULL REFERENCES media(id),
        result_sha256 TEXT)""",
    """CREATE TABLE records(
        kind TEXT, id TEXT, parent TEXT, payload TEXT NOT NULL, PRIMARY KEY(kind,id))""",
)
V2 = (
    """CREATE TABLE analytics(
        id TEXT PRIMARY KEY, analysis_id TEXT NOT NULL REFERENCES analyses(id),
        bin_seconds INTEGER NOT NULL, payload TEXT NOT NULL,
        UNIQUE(analysis_id,bin_seconds,id))""",
    """CREATE TABLE assessments(
        id TEXT PRIMARY KEY, analytics_id TEXT NOT NULL REFERENCES analytics(id),
        payload TEXT NOT NULL)""",
    """CREATE TABLE recommendations(
        id TEXT PRIMARY KEY, site_id TEXT NOT NULL, segment_id TEXT NOT NULL,
        recorded_at TEXT NOT NULL, payload TEXT NOT NULL)""",
    """CREATE TABLE exports(
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, created_at TEXT NOT NULL, sha256 TEXT NOT NULL)""",
    """CREATE TRIGGER linked_network BEFORE INSERT ON records WHEN NEW.kind = 'network'
    BEGIN
        SELECT RAISE(ABORT,'network_site') WHERE
          NOT EXISTS(SELECT 1 FROM records WHERE kind='site' AND id=NEW.parent)
          OR json_extract(NEW.payload,'$.site_id') IS NOT NEW.parent
          OR json_extract(NEW.payload,'$.id') IS NOT NEW.id;
    END""",
    """CREATE TRIGGER linked_observation BEFORE INSERT ON records WHEN NEW.kind='observation'
    BEGIN
        SELECT RAISE(ABORT,'observation_reference') WHERE
          NOT EXISTS(SELECT 1 FROM records WHERE kind='site' AND id=NEW.parent)
          OR json_extract(NEW.payload,'$.site_id') IS NOT NEW.parent
          OR json_extract(NEW.payload,'$.id') IS NOT NEW.id
          OR NOT EXISTS(
            SELECT 1 FROM assessments AS a JOIN analytics AS b ON a.analytics_id=b.id
            JOIN analyses AS j ON j.id=b.analysis_id
            JOIN media AS m ON m.id=j.media_id
            WHERE a.id=json_extract(NEW.payload,'$.assessment.id')
            AND j.id=json_extract(NEW.payload,'$.assessment.source_analysis_id')
            AND m.sha256=json_extract(NEW.payload,'$.source_sha256')
            AND j.result_sha256 IS NOT NULL
          )
          OR (json_extract(NEW.payload,'$.snapshot_id') IS NOT NULL AND NOT EXISTS(
            SELECT 1 FROM records WHERE kind='network' AND parent=NEW.parent
            AND id=json_extract(NEW.payload,'$.snapshot_id')
          ))
          OR EXISTS(
            SELECT 1 FROM json_each(NEW.payload,'$.segment_ids') AS seg WHERE NOT EXISTS(
              SELECT 1 FROM records AS n, json_each(n.payload,'$.segments') AS s
              WHERE n.kind='network' AND n.parent=NEW.parent
              AND n.id=json_extract(NEW.payload,'$.snapshot_id')
              AND json_extract(s.value,'$.id')=seg.value
            )
          );
    END""",
)


class ProjectError(ValueError):
    """Stable project diagnostic."""


@contextlib.contextmanager
def database(path: Path, read_only: bool = False):
    location = path.as_uri() + "?mode=ro" if read_only else str(path)
    with contextlib.closing(sqlite3.connect(location, uri=read_only, timeout=8)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        yield db


def install(db: sqlite3.Connection, version: int):
    for statement in V1 if version == 1 else V2:
        db.execute(statement)
    db.execute(f"PRAGMA user_version={version}")


def shape(db: sqlite3.Connection):
    return [
        (kind, name, sql)
        for kind, name, sql in db.execute(
            "SELECT type,name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]


def schema_check(db: sqlite3.Connection, version: int):
    if version not in {1, VERSION}:
        raise ProjectError("project_version")
    with contextlib.closing(sqlite3.connect(":memory:")) as expected:
        install(expected, 1)
        if version == VERSION:
            install(expected, VERSION)
        if shape(db) != shape(expected):
            raise ProjectError("project_schema")


def integrity(db: sqlite3.Connection):
    if (
        db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ProjectError("project_integrity")


def validate_database(path: Path, identity: str) -> int:
    try:
        with database(path, read_only=True) as db:
            version = int(db.execute("PRAGMA user_version").fetchone()[0])
            schema_check(db, version)
            integrity(db)
            row = db.execute("SELECT value FROM metadata WHERE key='id'").fetchone()
            if row != (identity,):
                raise ProjectError("project_integrity")
            return version
    except sqlite3.Error as exc:
        raise ProjectError("project_integrity") from exc


def migrate(path: Path, identity: str) -> Path | None:
    version = validate_database(path, identity)
    if version == VERSION:
        return None
    directory = path.parent / "backups"
    if directory.is_symlink() or directory.is_junction():
        raise ProjectError("project_path")
    directory.mkdir(exist_ok=True)
    backup = directory / f"pre-v{version}-{uuid4().hex}.db"
    try:
        with database(path, read_only=True) as current, database(backup) as copy:
            current.backup(copy)
            integrity(copy)
        with database(path) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("PRAGMA user_version").fetchone()[0] == version:
                install(db, VERSION)
            schema_check(db, VERSION)
            integrity(db)
    except sqlite3.Error as exc:
        raise ProjectError("project_migration") from exc
    return backup
