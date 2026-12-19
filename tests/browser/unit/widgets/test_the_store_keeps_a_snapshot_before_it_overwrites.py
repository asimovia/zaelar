"""V2-705 · The widget store keeps what it is about to overwrite.

2026-09-15: one `cancel_meeting {}` emptied the agenda store and «what was there?» had no answer — the store
kept nothing but its latest state, and the local-only appointments were gone for good. Every `save` now
copies the file it replaces under `<widget>/history/`, bounded, and `restore` puts one back (snapshotting
the current state first, so a restore is itself undoable). An idempotent save — the change gate that kills
the poll flood — never snapshots.
"""
from __future__ import annotations

import os

import pytest


@pytest.fixture
def store(tmp_path, monkeypatch):
    from widgets import store as st
    monkeypatch.setattr(st, "DATA_DIR", str(tmp_path))
    st.forget("agenda-snap")
    return st


def test_the_first_save_has_nothing_to_keep(store):
    store.save("agenda-snap", {"n": 1})
    assert store.history("agenda-snap") == []


def test_a_change_keeps_the_previous_state(store):
    store.save("agenda-snap", {"n": 1})
    store.save("agenda-snap", {"n": 2})
    h = store.history("agenda-snap")
    assert len(h) == 1
    import json
    kept = json.load(open(os.path.join(store.data_dir("agenda-snap"), "history", h[0] + ".json")))
    assert kept == {"n": 1}


def test_an_identical_save_does_not_snapshot(store):
    store.save("agenda-snap", {"n": 1})
    store.save("agenda-snap", {"n": 1})
    store.save("agenda-snap", {"n": 1})
    assert store.history("agenda-snap") == []


def test_the_history_is_bounded(store):
    for i in range(store.HISTORY_KEEP + 4):
        store.save("agenda-snap", {"n": i})
    assert len(store.history("agenda-snap")) == store.HISTORY_KEEP


def test_two_saves_inside_one_millisecond_are_two_snapshots(store):
    store.save("agenda-snap", {"n": 0})
    for i in range(1, 6):
        store.save("agenda-snap", {"n": i})
    assert len(store.history("agenda-snap")) == 5


def test_restore_puts_a_snapshot_back_and_is_itself_undoable(store):
    store.save("agenda-snap", {"n": 1})
    store.save("agenda-snap", {"n": 2})
    stamp = store.history("agenda-snap")[0]
    assert store.restore("agenda-snap", stamp) == {"n": 1}
    assert store.load("agenda-snap") == {"n": 1}
    assert len(store.history("agenda-snap")) == 2, "the state replaced by the restore was kept too"
    assert store.restore("agenda-snap", "nope") is None


def test_a_failed_snapshot_never_costs_the_write(store, monkeypatch):
    store.save("agenda-snap", {"n": 1})
    monkeypatch.setattr(store, "_history_dir", lambda wid: "/dev/null/impossible")
    assert store.save("agenda-snap", {"n": 2}) == {"n": 2}
    assert store.load("agenda-snap") == {"n": 2}


@pytest.mark.parametrize("version", [1, 4])
def test_an_unreadable_schema_cannot_be_overwritten_even_by_a_later_save(store, version):
    from pathlib import Path
    wid = "agenda-snap"
    original = {"_v": version, "items": [{"code": "0007", "amount": "0.010"}]}
    store.save(wid, original)
    path = Path(store.data_dir(wid)) / "state.json"
    before = path.read_bytes()
    calls = []

    def broken(db, old):
        calls.append(old)
        db["items"].clear()
        raise RuntimeError("unavailable migration")

    with pytest.raises(ValueError):
        store.load(wid, {"items": []}, version=2, migrate=broken)
    assert calls == ([1] if version == 1 else [])
    assert store.load(wid) == original
    with pytest.raises(ValueError):
        store.load(wid, version=2)
    for replacement in ({"items": []}, {"_v": 2, "items": []}):
        with pytest.raises(ValueError):
            store.save(wid, replacement)
    assert path.read_bytes() == before and not store.history(wid)
    recovered = store.load(wid, version=4, migrate=lambda db, old: {**db, "from": old})
    recovered["note"] = "ماء"
    store.save(wid, recovered)
    assert store.load(wid) == {**recovered, "_v": 4, "items": original["items"]}
    assert len(store.history(wid)) == 1


def test_a_migration_must_return_a_record_before_the_version_advances(store):
    store.save("agenda-snap", {"_v": 1, "id": "0007"})
    with pytest.raises(ValueError):
        store.load("agenda-snap", version=2, migrate=lambda db, old: None)
    assert store.load("agenda-snap") == {"_v": 1, "id": "0007"}


def test_explicit_restore_can_replace_a_future_schema_and_undo_it(store):
    wid = "agenda-snap"
    old, future = {"_v": 1, "id": "0001"}, {"_v": 4, "amount": "7.00"}
    store.save(wid, old)
    store.save(wid, future)
    stamp, = store.history(wid)
    with pytest.raises(ValueError):
        store.load(wid, version=2)
    assert store.restore(wid, stamp) == old
    assert store.load(wid) == old
    undo = store.history(wid)[-1]
    store.save(wid, {**old, "note": "ok"})
    assert store.restore(wid, undo) == future
    assert store.load(wid, version=4) == future


@pytest.mark.parametrize("stale", [{"_v": 2}, {}])
def test_a_compatible_read_does_not_authorize_an_older_writer(store, stale, monkeypatch):
    from pathlib import Path
    wid = "agenda-snap"
    live = {"_v": 4, "id": "0004"}
    store.save(wid, live)
    with pytest.raises(ValueError):
        store.load(wid, version=2)
    assert store.load(wid, version=4) == live
    with pytest.raises(ValueError):
        store.save(wid, stale)
    assert store.load(wid) == live and not store.history(wid)
    store.forget(wid)
    with pytest.raises(ValueError):
        store.save(wid, stale)
    reads, read = [], Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda p, **kw: reads.append(p.name) or read(p, **kw))
    updated = {**live, "note": "ok"}
    store.save(wid, updated)
    store.save(wid, updated)
    assert reads.count("state.json") == 1  # Only the existing snapshot read.


def test_restore_needs_a_backup_and_keeps_the_block_on_failure(store, monkeypatch):
    wid = "agenda-snap"
    store.save(wid, {"_v": 1})
    store.save(wid, {"_v": 4})
    stamp, = store.history(wid)
    with pytest.raises(ValueError):
        store.load(wid, version=2)
    original = store._publish

    def fail_history(path, body):
        if "history" in str(path):
            raise OSError("no space")
        original(path, body)

    monkeypatch.setattr(store, "_publish", fail_history)
    with pytest.raises(OSError):
        store.restore(wid, stamp)
    assert store.load(wid) == {"_v": 4}
    with pytest.raises(ValueError):
        store.save(wid, {"_v": 4, "items": []})
