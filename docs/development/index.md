# Development

The project uses Python 3.12 and uv, Node and pnpm, and Rust with Cargo. See the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) for Windows Build Tools, WebView2, and Linux system packages.

## Documentation

From the repository root, run:

```text
uv venv cache/docs-venv --python 3.12
uv pip sync --python cache/docs-venv/Scripts/python.exe --require-hashes docs/requirements.lock
cache/docs-venv/Scripts/python.exe -m mkdocs build --strict
```

On Linux, use `cache/docs-venv/bin/python`. Run MkDocs from the repository root. Regenerate the documentation lock with `uv pip compile docs/requirements.in --universal --python-version 3.12 --generate-hashes -o docs/requirements.lock` when updating pins.
