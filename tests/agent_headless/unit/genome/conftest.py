"""Shared fixtures for the genome tests (V2-859): a private memory file and workspace per test."""
from __future__ import annotations

import pytest

from memory import db as memdb


@pytest.fixture
def mem(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    memdb.reset_db()
    db = memdb.get_db()
    yield db
    memdb.reset_db()

