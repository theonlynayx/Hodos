# Project storage and portability

The activated project owns its analysis queue and geographic records. Without an active project, the earlier local scratch workspace remains available. The project catalog stores recent local paths and the last active project separately from project data. Reopening a moved project registers its new path. Creating, importing and duplicating projects always uses a fresh directory. Opening, closing or switching projects requires the current analysis queue to be idle.

## Project directory

| Path | Contents |
| --- | --- |
| `project.hodos` | UTF-8 JSON with format version 1, stable project ID, creation time and fixed database name |
| `project.db` | SQLite with foreign keys, canonical schema verification and `PRAGMA user_version` |
| `analyses/<id>/result.json` | Original scene result with source identity, frame evidence, checkpoint hashes and methodology |
| `media/<sha256>.<extension>` | Optional embedded file bytes |
| `backups/`, `exports/` | Locally generated archives and pre-migration snapshots |

SQLite stores metadata, links and hashes, the job ledger and recent progress events, geographic sites and network snapshots, associations, analytics, assessments with sensitivity scenarios, recommendations and export records. Analysis IDs, geographic IDs, and recorded result and configuration identities survive relocation, migration and restoration. Project duplication rekeys the project and its derived recommendation IDs while preserving the original observation, media, result and assessment references.

The v1 schema introduced metadata, media, scene jobs, analysis references and geographic records. Version 2 adds saved analytics, assessments, recommendations, export history and integrity checks for geographic references. The regression fixture executes the v1 schema and migrates an existing project. Milestones before portable projects used a separate scratch workspace. The Project workspace can explicitly reuse scratch network snapshots and saved scenes, with their original identifiers and result hashes.

SQLite performs its own online backup before the transactional upgrade. Hodos checks the schema and project ID before migration. Foreign-key and database consistency checks follow the schema upgrade. An unsupported version or integrity failure stops opening. The application preserves pre-migration snapshots in the project backup directory.

## Evidence and recovery

Scene JSON is published atomically before a transaction commits the result hash and final job status. A restart can reconcile an already-published scene from a running job under the interrupted state. Pending jobs without their input become interrupted, and scientific products retain their original bounds and missing values. A saved result is read from the project directory and verified against SQLite, so checkpoint availability affects new inference only. Geographic associations write their assessment, analytics and reference in one transaction. Each recommendation records the triggering inputs and source references.

Linked media are the default. Hodos hashes the selected bytes and rechecks the digest for relinking. A same-name or same-size replacement needs the original digest. Missing or changed external media can coexist with intact scene results. Portable archives clear external media paths. Local backup archives retain link paths so the same machine can find available media.

## Archive contract

A `.hodos.zip` contains a UTF-8 `archive.json` manifest, `project.hodos`, a consistent SQLite snapshot, and the committed scene artifacts declared by the snapshot. Analytics, assessments, geography, recommendation evidence and export history travel in SQLite. An explicit option includes embedded media whose redistribution is authorized. Linked file contents, inference spools, datasets, model weights and credentials stay outside the archive. Media records travel even when their bytes are excluded.

The manifest declares archive version, intended purpose, project identity, and each payload path, byte count and SHA-256 digest. Restore accepts only recognized regular-file entries. It applies a 512 MiB limit per payload, a 2 GiB total limit, and at most 2,000 payload entries. Restore rejects unknown paths, extra entries, duplicate entries, unsafe types, incompatible schema, and inconsistent scientific references. It verifies the staging directory before publishing a new project directory. SHA-256 detects changes to captured bytes, while scientific trust in an archive still depends on its source and provenance.

## Research exports

JSON contains the complete research inventory and results, including per-assessment model identifiers, SRRI and independent DQI components and bounds, site geometry, coverage, source references and retained recommendation records. CSV contains one row per media, analysis, analytics, assessment, recommendation or segment and carries structured evidence in the detail field. Unavailable scalar measurements remain empty. Markdown gives a readable evidence inventory, coverage and assessment summaries. All three contain a generation timestamp and a configuration identifier derived from the exported state before the timestamp is added.

Annotation panels use versioned project records in the same SQLite database. Each panel binds a media row by ID and SHA-256, and freezes its task, frame window, geometry and rater roles. Per-operation transactions append revisions or adjudication decisions. Project archive and restore carry this data automatically, including when linked media must be relinked. Model Lab provides dedicated submission and reference exports. The general project report retains its existing scope. The engine validates panel membership and media identities on open. [Annotation protocol](../scientific-methodology/annotation-validation.md)
