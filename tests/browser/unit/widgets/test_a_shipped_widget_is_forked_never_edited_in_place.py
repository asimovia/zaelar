"""A SHIPPED widget's manifest is read, never rewritten (V2-515): a change to a shipped widget lands on a copy through
the install door (`test_a_draft_becomes_a_widget_only_through_the_install_door.py`), and the validator never stamps
repo source as the user's."""
from __future__ import annotations

import os

import pytest

from widgets import paths, runtime, validator


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    runtime.invalidate()
    yield tmp_path
    paths.forget_modules("clock")
    runtime.invalidate()


def _read(p: str) -> str:
    return open(p, encoding="utf-8").read()


def test_the_validator_never_stamps_a_shipped_manifest(lab):
    """`make test-widgets` runs this same validator over the whole catalog; with `stamp_origin=True` it once
    relabelled 15 shipped widgets as user-created. A manifest under repo source is read, never rewritten."""
    shipped_man = os.path.join(paths.BUILTIN_ROOT, "clock", "manifest.json")
    before = _read(shipped_man)
    validator._validate("clock", stamp_origin=True)
    assert _read(shipped_man) == before
