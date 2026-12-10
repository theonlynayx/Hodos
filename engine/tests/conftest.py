"""Deterministic storage conditions for automated tests."""

from collections import namedtuple

import pytest


@pytest.fixture(autouse=True)
def sufficient_test_storage(monkeypatch):
    """Avoid depending on the host runner's available disk space."""
    usage = namedtuple("usage", ["total", "used", "free"])

    monkeypatch.setattr(
        "hodos.research.shutil.disk_usage",
        lambda _: usage(200 * 1024**3, 100 * 1024**3, 100 * 1024**3),
    )
