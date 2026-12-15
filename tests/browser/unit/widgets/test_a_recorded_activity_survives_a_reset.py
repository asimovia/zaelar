"""What a person recorded with their own phone and strap is their record, not a job's output (V2-961): the cycling and
activity cards declare `data.durable`, so a reset keeps their rows AND the track files beside them, the way it keeps the
agenda and the contacts. Class: a widget holding the operator's own record that does not declare it is blanked by a
reset (local and self-host), every ride gone."""
from __future__ import annotations

import json
import os

import pytest

from widgets import reset as wreset
from widgets import store

RECORDS = ("cycling", "activity")


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Isolate `widgets/_data/` — these tests DELETE widget state; never touch the operator's real data."""
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    store._last_hash.clear()
    yield tmp_path
    store._last_hash.clear()


def _seed(wid: str) -> str:
    store.save(wid, {"sessions": [{"id": 1, "name": "Sunday loop", "status": "done"}]})
    track = os.path.join(store.data_dir(wid), "rides", "1.jsonl")
    os.makedirs(os.path.dirname(track), exist_ok=True)
    with open(track, "w", encoding="utf-8") as f:
        f.write(json.dumps({"lat": 41.4, "lng": 2.1, "ts": "2026-12-14T09:00:00Z"}) + "\n")
    return track


def _rows(wid: str) -> list:
    p = os.path.join(store.data_dir(wid), "state.json")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return json.load(f).get("sessions") or []


@pytest.mark.parametrize("wid", RECORDS)
def test_a_recorded_activity_is_kept_rows_and_tracks(data_dir, wid):
    assert wreset.is_durable(wid), f"{wid} must declare data.durable in its manifest, with why"
    track = _seed(wid)
    out = wreset.blank_all()
    assert wid in out["kept"] and wid not in out["blanked"], out
    assert _rows(wid)[0]["name"] == "Sunday loop" and os.path.exists(track)


def test_disarm_an_undeclared_record_is_blanked(data_dir, monkeypatch):
    """Disarmed: the declaration not read — the reset blanks the rides; the guard above would see it."""
    monkeypatch.setattr(wreset, "is_durable", lambda wid: False)
    _seed("cycling")
    out = wreset.blank_all()
    assert "cycling" in out["blanked"] and not _rows("cycling")
