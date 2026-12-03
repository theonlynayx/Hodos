# ADR 0002 · Portable project structure

Status: implemented in Phase J.

A project directory contains `project.hodos` JSON and `project.db` SQLite. The marker contains a format version and stable project identity. SQLite transactionally stores evolving research records and their schema version. Project-relative paths identify owned evidence. Local media may be linked by absolute path and relinked after moving. Media identity is defined by file size and SHA-256.

The archive design uses a SQLite online backup and a bounded checksummed ZIP. Linked media bytes stay external. Project activation replaces the scratch queue and geographic store with project-local equivalents. Existing scratch evidence remains available for explicit adoption. The rejected alternatives were a single database shared by every project, which couples project identity to the original installation, and filesystem copies of an open SQLite database, which can omit committed pages.

See the [project storage and portability contract](../architecture/projects.md) for directory layout, migrations, backup and recovery.
