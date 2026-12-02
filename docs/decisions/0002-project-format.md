# ADR 0002 · Portable project structure

Status: accepted design, implementation planned.

A project directory contains `project.hodos` JSON and `project.db` SQLite. Project-relative paths refer to project-owned files. Absolute external paths may refer to linked media by user choice with relinking when moved. JSON holds the format version and project identity. SQLite holds evolving research entities and migration state. Media embedding and portable archive export are planned. Backup and archival procedures must account for pending SQLite writes and external links.
