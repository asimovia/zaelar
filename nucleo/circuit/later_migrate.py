"""nucleo/circuit/later_migrate.py — the clocks written before the row was the registry, moved onto rows (INI-090 S1 F4).

A pending scheduler clock with no owner (written before F1 by the turn, a worker or the agenda's `add_reminder`) becomes
a `say` row that ADOPTS that very clock: the same journal entry, re-keyed `task:<row>`, so its next instant, cadence
and fire count carry over and no instant is lost or rung twice. `say`, because speaking its text was all such a clock
ever did (`goal` rows did not exist before F2). A notice the agenda wrapped in its instruction to the agent is unwrapped
to what he asked to be told, read against the language packs' own template — never his words.

An appointment's own notice keeps its owner, the appointment: it is rolled by its series and drawn on its card, so a
row of its own would be a second copy. Which clocks a widget holds is declared once in its manifest — a collection's
`clock` names the field of its rows that stores a clock id — and its clocks carry the widget's id as `origin`. A clock
a widget's row still names but written before `origin` existed is HELD, not loose: it gets its holder as origin. The board's old copies of every clock (`cron:<id>` rows) are
dropped: they were copies, and the row or the appointment is now the one place each lives.

Run at boot before `reconcile`; idempotent (an adopted clock is the row's). `{before, rows, kept, copies}` is logged
and emitted, so the count is read, never assumed.
"""
from __future__ import annotations

import time

from loguru import logger

from nucleo.circuit import later as _l

#: The packs' template the agenda wrapped a notice in before F4 (its `{what}` is what he asked to be told).
_WRAP = "agenda.notice_prompt"


def _sch():
    from nucleo.pulse import scheduler
    return scheduler


def holders() -> dict[str, str]:
    """Every widget that holds clocks on its rows → the field naming them (a collection's declared `clock`)."""
    from widgets import runtime
    out = {}
    for w in runtime.catalog():
        for name, col in (w.get("collections") or {}).items():
            if isinstance(col, dict) and col.get("clock"):
                out[str(w["id"])] = (name, str(col["clock"]))
    return out


def held() -> dict[int, str]:
    """The clock ids a widget's rows still name → that widget. Read from each holder's own data, never guessed."""
    from widgets import store
    out = {}
    for wid, (name, field) in holders().items():
        if not store.exists(wid):
            continue
        for row in (store.load(wid, {}) or {}).get(name) or []:
            v = str((row or {}).get(field) or "").strip() if isinstance(row, dict) else ""
            if v.isdigit():
                out[int(v)] = wid
    return out


def loose() -> list[dict]:
    """The pending clocks no owner holds — raw journal entries, oldest first. An owner is the row door (`task`) or a
    widget that declares clocks (its id is the clock's origin)."""
    journal = _sch()._journal            # the clocks' store, reached through their one owner (the scheduler)
    owned = {_l.ORIGIN, *holders()}
    return [e for e in journal.list_entries(status="pending", limit=100000)
            if (e.get("detail") or {}).get("kind") == _sch()._KIND
            and str((e.get("detail") or {}).get("origin") or "cron") not in owned]


def claim(entry: dict, wid: str) -> None:
    """A held clock written before `origin`: stamped with its holder, so it is its widget's from now on."""
    journal = _sch()._journal            # the clocks' store, reached through their one owner (the scheduler)
    journal.update(int(entry["id"]), status="pending", detail={**(entry.get("detail") or {}), "origin": wid})


def unwrapped(text: str) -> str:
    """What a clock says, without the agenda's old instruction around it (the packs' `{what}` template, any language)."""
    from i18n import langs
    t = str(text or "").strip()
    for code in langs.LANGUAGES:
        head, cut, tail = str(langs.words(_WRAP, code) or "").partition("{what}")
        head, tail = head.strip(), tail.strip()
        if cut and head and t.startswith(head) and t.endswith(tail) and len(t) > len(head) + len(tail):
            return t[len(head):len(t) - len(tail)].strip()
    return t


def _spec(sch: dict) -> str:
    """The spec a row stores, rebuilt from the clock's parsed schedule (the form `parse_schedule` reads back)."""
    if sch.get("type") == "interval":
        n = int(sch.get("interval_s") or 0)
        return f"every {n // 60}m" if n and n % 60 == 0 else f"every {n}s"
    if sch.get("type") == "cron":
        return str(sch.get("cron") or "")
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(sch.get("next_run") or 0)))


def _moved(jid: int) -> str:
    """The live row a migration already opened for clock `jid` (`runs.migrated_from`), or "" — so a cut between the
    row's write and the clock's re-key never opens a second row for the same clock."""
    for r in _l.live():
        if int(((_l._ts().artifact_get(str(r["id"]), _l.SLOT) or {}).get("runs") or {}).get("migrated_from") or 0) == jid:
            return str(r["id"])
    return ""


def adopt(entry: dict, now: float) -> str:
    """One loose clock → its `say` row, holding the same clock. The row's uid, or "" when it cannot be moved (it then
    stays a clock that still rings, never lost).

    Two writes (the row, then the clock re-keyed to it), so a cut between them is resumed, never repeated: a row this
    clock already opened is reused; if a boot's `reconcile` meanwhile gave that row a clock of its own, the loose one
    is the duplicate and is cancelled — one row, one clock, either way. A migrated row lives the LONG life whatever its
    cadence (`later_rows.LONG_LIFE_S`): it predates the lifetime rule, it says a fixed sentence with no model, and it
    must not end silently — it is seen and stopped by its `#n` like any other."""
    from nucleo.circuit import later_rows, waits
    journal = _sch()._journal            # the clocks' store, reached through their one owner (the scheduler)
    d, jid = dict(entry.get("detail") or {}), int(entry["id"])
    sch = dict(d.get("schedule") or {})
    what = unwrapped(d.get("prompt") or d.get("name") or entry.get("title") or "")
    if not what or not sch.get("next_run") or sch.get("type") not in ("once", "interval", "cron"):
        return ""
    at = float(sch["next_run"])
    title = str(d.get("name") or "").strip() or what
    uid = _moved(jid)
    if uid and any(int(e["id"]) != jid for e in _sch().pending_carrying("key")
                   if (e.get("detail") or {}).get("key") == f"{_l.ORIGIN}:{uid}"):
        journal.update(jid, status="done", detail=d)   # the row has its own clock: this one would ring it twice
                                                       # (by id: `scheduler.cancel` also matches a same-named clock)
        return uid
    num = (_l._ts().task_get(uid) or {}).get("num") if uid else None
    if not uid:
        uid, _name, num = later_rows.opened("say", what, sch, _spec(sch), now + later_rows.LONG_LIFE_S, title=title,
                                            now=now, runs={"fire_count": int(d.get("fire_count") or 0), "rev": 1,
                                                           "migrated_from": jid})
    journal.update(jid, status="pending", detail={**d, "key": f"{_l.ORIGIN}:{uid}", "origin": _l.ORIGIN,
                                                  "prompt": "", "name": title[:120]})
    waits.parked(uid, {**(_l._ts().task_get(uid) or {}).get("schedule", {}), "job": jid})
    _l._event("⏰ a scheduled task moved onto its row", f"{title[:80]} — {sch.get('display') or ''}", uid, job=jid,
              num=num, next_run=int(at), mode=later_rows._mode(sch))
    return uid


def _one(entry: dict, now: float) -> str:
    """`adopt`, its failure confined to its own clock (logged; that clock still rings and the next boot resumes it)."""
    try:
        return adopt(entry, now)
    except Exception as e:  # noqa: BLE001 — one clock that cannot move never stops the others moving
        logger.warning(f"later: clock {entry.get('id')} not moved onto a row: {e!r}")
        return ""


def copies() -> list[str]:
    """The board's old copies of the scheduler's clocks (`cron:<journal id>` rows), for every clock the journal holds."""
    journal = _sch()._journal            # the clocks' store, reached through their one owner (the scheduler)
    from nucleo.circuit import ledger
    ids = [ledger.scheduled_uid(e["id"]) for e in journal.list_entries(limit=100000)
           if (e.get("detail") or {}).get("kind") == _sch()._KIND]
    return [u for u in ids if _l._ts().task_get(u)]


def migrate(now: float | None = None) -> dict:
    """Every loose clock onto its row, and the old copies dropped. Counted: `before` loose clocks → `rows` written,
    `held` given to the widget whose row names them, `kept` left as clocks (unreadable ones, which still ring),
    `copies` dropped. `before == rows + held + kept`: no clock is lost."""
    now = time.time() if now is None else now
    found, holds = loose(), held()
    for e in found:
        if int(e["id"]) in holds:
            claim(e, holds[int(e["id"])])
    moved = [u for u in (_one(e, now) for e in found if int(e["id"]) not in holds) if u]
    gone = copies()
    for uid in gone:
        _l._ts().task_forget(uid)
    out = {"before": len(found), "rows": len(moved), "held": len([e for e in found if int(e["id"]) in holds]),
           "kept": len(loose()), "copies": len(gone)}
    if out["before"] or out["copies"]:
        logger.info(f"later: clocks moved onto rows {out}")
        _l._event("⏰ the scheduled tasks were moved onto rows", f"{out}", "", **out)
    return out
