"""Shared headless fixtures. `fixed_dates_to_come` (INI-083 H7): `past._clock`, which says whether a new instant has
passed, is frozen before the fixed dates a file writes (2026-…) — files written when those dates were to come and that
are about something else than the past take it with `pytestmark = pytest.mark.usefixtures("fixed_dates_to_come")`.
The past rule's own tests pass their `now`."""
import pytest


@pytest.fixture
def fixed_dates_to_come(monkeypatch):
    import datetime as _dt

    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: _dt.datetime(2020, 1, 1, 0, 0))


@pytest.fixture
def live_worker_row():
    from nucleo.circuit import ledger

    def register(rec):
        ledger.store().task_put({"id": rec.uid, "goal": getattr(rec, "goal", ""), "state": "running",
                                 "created_at": int(rec.started)})
        return rec
    return register


@pytest.fixture
def message_task(monkeypatch, tmp_path, live_worker_row):
    """Provide the live row and resolved address shared by the question and its delivery review."""
    from memory import db
    from nucleo import dispatch
    from nucleo.cli import worker_api
    from widgets.mensajeria import data

    def resolve(payload):
        who = payload.get("contact") or payload.get("to")
        return {"ok": bool(who), "name": who, "to": who, "platform": payload.get("platform") or "whatsapp"}

    def register(rec):
        rec.uid = "row-" + rec.task_id
        live_worker_row(rec)
        monkeypatch.setattr(dispatch, "get_record", lambda tid: rec if tid == rec.task_id else None)

    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "messages.db"))
    db.reset_db()
    monkeypatch.setattr(data._outbound, "resolve_target", resolve)
    monkeypatch.setattr(worker_api, "_ACTS", {})
    yield register
    db.reset_db()
