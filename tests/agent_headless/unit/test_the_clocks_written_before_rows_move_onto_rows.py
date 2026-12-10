"""INI-090 S1 F4 — every clock written before the row was the registry moves onto a row, and no instant is lost.

A pending scheduler clock with no owner becomes a `say` row that adopts that very clock: N loose clocks before → N
rows after, each with the same next instant, cadence and fire count. An appointment's notice keeps its owner (its
appointment), including one written before `origin` existed that the appointment still names (the manifest's
declared `clock` field). The board's old `cron:<id>` copies are dropped. And the old doors are gone: a grep ratchet
holds the deleted names absent.
"""
from __future__ import annotations

import datetime as _dt
import pathlib
import re
import time

import pytest

from memory import db as memdb

ROOT = pathlib.Path(__file__).resolve().parents[3]
_AT = (_dt.datetime.now() + _dt.timedelta(days=5)).strftime("%Y-%m-%d 09:00")
_AT2 = (_dt.datetime.now() + _dt.timedelta(days=6)).strftime("%Y-%m-%d 18:30")


@pytest.fixture(autouse=True)
def _fresh(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "z.db"))
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "widgets")
    memdb.reset_db()
    yield
    memdb.reset_db()


def _wrapped(what: str, code: str) -> str:
    from i18n import langs
    return langs.words("agenda.notice_prompt", code).format(what=what)


def _legacy():
    """The shapes the old writers left: a wrapped agenda notice (ES and EN), a bare one, an interval, a cron, one
    that already fired twice, and one overdue. Returns their journal ids."""
    from memory import journal
    from nucleo.pulse import scheduler as S
    ids = [S.create(_wrapped("renovar el seguro", "es"), _AT, name="renovar el seguro")["id"],
           S.create(_wrapped("call the bank", "en"), _AT2, name="call the bank")["id"],
           S.create("mira el precio del monitor", "every 2h")["id"],
           S.create("resumen semanal", "0 9 * * 1", name="resumen semanal")["id"]]
    fired = journal.get(int(ids[2]))
    journal.update(int(ids[2]), detail={**fired["detail"], "fire_count": 2})
    late = S.create("regar las plantas", _AT, name="regar")["id"]
    e = journal.get(int(late))
    journal.update(int(late), detail={**e["detail"], "schedule": {**e["detail"]["schedule"],
                                                                   "next_run": time.time() - 120}})
    return [int(i) for i in ids + [late]]


def _clock(jid):
    from memory import journal
    return journal.get(int(jid))


def test_n_loose_clocks_become_n_rows_with_no_instant_lost():
    from nucleo.circuit import later, later_migrate, ledger
    ids = _legacy()
    before = {j: (_clock(j)["detail"]["schedule"]["next_run"], int(_clock(j)["detail"].get("fire_count") or 0))
              for j in ids}
    out = later_migrate.migrate()
    assert out == {"before": 5, "rows": 5, "held": 0, "kept": 0, "copies": 0}, out
    rows = later.live()
    assert len(rows) == 5
    by_job = {int(r["schedule"]["job"]): r for r in rows}
    assert set(by_job) == set(ids), "each row holds the very clock it came from"
    for jid, (nxt, fired) in before.items():
        d = _clock(jid)["detail"]
        assert d["schedule"]["next_run"] == nxt and int(d.get("fire_count") or 0) == fired, jid
        assert d["origin"] == later.ORIGIN and d["key"] == f"{later.ORIGIN}:{by_job[jid]['id']}"
        art = ledger.store().artifact_get(by_job[jid]["id"], later.SLOT)
        assert art["does"] == "say" and art["runs"]["fire_count"] == fired and art["runs"]["migrated_from"] == jid
    said = {ledger.store().artifact_get(r["id"], later.SLOT)["say"] for r in rows}
    assert {"renovar el seguro", "call the bank"} <= said, f"the agenda's instruction is unwrapped: {said}"
    assert {r["mode"] for r in rows} == {"scheduled", "recurring"}


def test_the_migration_is_idempotent():
    from nucleo.circuit import later, later_migrate
    _legacy()
    later_migrate.migrate()
    assert later_migrate.migrate() == {"before": 0, "rows": 0, "held": 0, "kept": 0, "copies": 0}
    assert len(later.live()) == 5


def test_an_appointments_notice_keeps_its_owner_even_one_written_before_origin():
    from nucleo.circuit import later, later_migrate
    from nucleo.pulse import scheduler as S
    from widgets import store
    owned = S.once("Recuérdale la cita", _AT, name="aviso: Dentista", key="aviso: dentista", origin="agenda")["id"]
    legacy = S.create("Recuérdale la otra cita", _AT2, name="aviso: Médico")["id"]
    store.save("agenda", {"meetings": [{"meetingId": "m1", "title": "Médico", "reminder_id": str(legacy)}]})
    out = later_migrate.migrate()
    assert out["held"] == 1 and out["rows"] == 0 and not later.live(), out
    assert _clock(owned)["detail"]["origin"] == "agenda" and _clock(legacy)["detail"]["origin"] == "agenda"


def test_the_boards_old_copies_are_dropped():
    from memory import tasks_store as ts
    from nucleo.circuit import later_migrate, ledger
    jid = _legacy()[0]
    ts.task_put({"id": ledger.scheduled_uid(jid), "goal": "copy", "state": "waiting", "kind": "reminder",
                 "mode": "scheduled", "created_at": int(time.time())})
    assert later_migrate.migrate()["copies"] == 1 and not ts.task_get(ledger.scheduled_uid(jid))


def test_add_reminder_writes_a_say_row_not_a_loose_clock():
    from nucleo.circuit import later, later_migrate
    from widgets.agenda import data
    out = data.apply_action("add_reminder", {"notice_at": _AT, "commitment": "renew the passport"})
    assert out.get("ok") and str(out["id"]).startswith(later.PREFIX), out
    assert not later_migrate.loose(), "nothing left for a migration to move"


def _pending_clocks() -> list[dict]:
    from nucleo.pulse import scheduler as S
    return [e for e in S._journal.list_entries(status="pending", limit=100000) if (e.get("detail") or {}).get("kind") == S._KIND]


@pytest.mark.parametrize("then_reconcile", [False, True], ids=["boot-migrates-first", "boot-reconciled-first"])
def test_a_cut_between_the_two_writes_leaves_one_row_and_one_clock(monkeypatch, then_reconcile):
    """The row is written, the boot dies before the clock is re-keyed to it. The next boot — whether its migration
    runs before the rows' reconcile or the reconcile ran alone because the migration failed — ends with ONE row
    holding ONE clock, never the notice twice under two #n."""
    from nucleo.circuit import later, later_migrate
    from nucleo.pulse import scheduler as S
    S.create("regar las plantas", _AT, name="regar")
    real = S._journal.update

    def cut(jid, **k):
        if "task:" in str((k.get("detail") or {}).get("key") or ""):
            raise RuntimeError("cut")
        return real(jid, **k)
    monkeypatch.setattr(S._journal, "update", cut)
    out = later_migrate.migrate()
    assert out["rows"] == 0 and len(later.live()) == 1, out          # the row was written, its clock was not re-keyed
    monkeypatch.setattr(S._journal, "update", real)
    if then_reconcile:
        later.reconcile()                                            # the row gets a clock of its own
    later_migrate.migrate()
    later.reconcile()
    rows, clocks = later.live(), _pending_clocks()
    assert len(rows) == 1 and len(clocks) == 1, (rows, clocks)
    assert clocks[0]["detail"]["key"] == f"{later.ORIGIN}:{rows[0]['id']}"
    assert later_migrate.migrate()["before"] == 0


def test_a_cut_in_the_same_process_rings_once_until_the_next_boot(monkeypatch):
    """The cut happens inside a running engine (the migration raised between the row and the re-key), and `reconcile`
    runs right after: the row's source clock is still pending, so no second clock is built for the row — until the
    next boot, its notice rings once, from its source clock."""
    from nucleo.circuit import later, later_migrate
    from nucleo.pulse import scheduler as S
    S.create("regar las plantas", _AT, name="regar")
    real = S._journal.update

    def cut(jid, **k):
        if "task:" in str((k.get("detail") or {}).get("key") or ""):
            raise RuntimeError("cut")
        return real(jid, **k)
    monkeypatch.setattr(S._journal, "update", cut)
    later_migrate.migrate()
    monkeypatch.setattr(S._journal, "update", real)
    later.reconcile()
    assert len(later.live()) == 1 and len(_pending_clocks()) == 1, _pending_clocks()


def test_a_migrated_row_lives_the_long_life_whatever_its_cadence():
    """It predates the lifetime rule and says a fixed sentence: it never ends silently after 2 h (INI-090 decision)."""
    from nucleo.circuit import later, later_migrate, later_rows
    from nucleo.pulse import scheduler as S
    S.create("bebe agua", "every 2m", name="agua")
    now = time.time()
    later_migrate.migrate(now=now)
    (row,) = later.live()
    assert abs(int(row["lives_until"]) - (now + later_rows.LONG_LIFE_S)) < 5, row["lives_until"]


# ── the deleted doors stay deleted ──────────────────────────────────────────────────────────────────────────────
#: The writers of a clock with no row, and the copy of a clock on the board (INI-090 S1 F4). A clock is born through
#: `scheduler.once` with its owner's key and origin; nothing else in the product calls `scheduler.create`.
DELETED = ("prompt_for", "create_unless_ringing", "supersede_loose_notices", "scheduled_mirrored", "cancel_scheduled",
           "reconcile_board")
_CREATE = re.compile(r"\b(?:scheduler|_sched|S)\.create\(")


def _product() -> list[pathlib.Path]:
    skip = ("tests", ".venv", "node_modules", "_user", ".claude")
    return [p for p in ROOT.rglob("*") if p.suffix in (".py", ".json") and p.is_file()
            and not any(part in skip for part in p.relative_to(ROOT).parts)]


def _hits(files) -> list[str]:
    out = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="ignore")
        out += [f"{p.relative_to(ROOT)}: {n}" for n in DELETED if re.search(rf"\b{n}\b", text)]
        if p.name != "scheduler.py" and _CREATE.search(text):
            out.append(f"{p.relative_to(ROOT)}: scheduler.create")
    return out


def test_the_deleted_doors_are_absent():
    assert _hits(_product()) == []


def test_the_turn_has_no_unschedule_door():
    """`stop_task #n` stops a timed row; the turn's job door by what it is (`cancel_scheduled` → `unschedule`) is gone."""
    import json

    from nucleo.conversation_host import acts_tasks
    declared = json.loads((ROOT / "nucleo/conversation_host/declared.json").read_text(encoding="utf-8"))
    ops = {str(v.get("op")) for v in (declared.get("acts") or declared).values() if isinstance(v, dict)}
    assert "unschedule" not in ops and "unschedule" not in acts_tasks.DOORS


def test_disarmed_a_deleted_door_is_seen():
    inside = ROOT / "nucleo" / "_f4_ratchet_probe.py"      # under ROOT: the ratchet names files by their repo path
    try:
        inside.write_text("def supersede_loose_notices():\n    return scheduler.create('x', 'every 1h')\n")
        hits = _hits([inside])
        assert any("supersede_loose_notices" in h for h in hits) and any("scheduler.create" in h for h in hits), hits
    finally:
        inside.unlink(missing_ok=True)
