"""The agenda's acts by their former names (V2-980-T11): the one table of what each act was called.

An act's name says its object and its effect, and is not mistaken for another in the catalogue the core's «did he
ask?» reader picks from (`add_event`, not `add_meeting`: «the Lisbon trip» is no meeting, and the reader did not pick
it). The table is read by the store's own migration (`migrate`), both ways, and by nothing else: the agenda refuses
every former name, at every door, so an old name can never run without the class and the rules of the new one.

What keeps the former word: the record of what landed (`writes.note`, and the manifest's `done_when` that reads it)
is the name of the RECORD, not of the act — a task born before the rename and finished after still closes."""
from __future__ import annotations

#: former name → name. One line each; the migration and its way back read it.
RENAMED = {
    "add_meeting": "add_event",
    "cancel_meeting": "delete_event",
    "move_meeting": "move_event",
    "update_meeting": "update_event",
    "restore_meeting": "restore_event",
    "restore": "restore_task",
    "dedupe_meetings": "dedupe_events",
    "rsvp_meeting": "reply_to_invite",
    "open_meeting": "open_event",
    "close_meeting": "close_event",
}


def current(action):
    """The act's name today: a former name (`RENAMED`) becomes its new one, anything else is kept. Only for the
    agenda's Python callers, which call `apply_action` straight; the door refuses a former name before it gets here."""
    return RENAMED.get(action, action) if isinstance(action, str) else action


def table(back: bool = False) -> dict[str, str]:
    """The renames forward (former → name), or back (name → former) for an older image."""
    return {v: k for k, v in RENAMED.items()} if back else dict(RENAMED)


# ── the one-time rewrite of what is stored under a former name ─────────────────────────────────────────────────────
#
# Rewritten: his rules (scope and exceptions) and the acts kept for later (also a row that fell due and waits for
# him). NOT rewritten: a question waiting for his yes — it holds two copies that must agree, and a yes on a former
# name is refused and said by the agenda's own door (`unknown_action`). Every store is reached through its public API.

#: The mark in the agenda's own store: its names are the current ones everywhere they are kept.
MARK_KEY = "actNames"
MARK = "v1"
_WIDGET = "widget:agenda"


def _scope(scope: str, t: dict) -> str:
    """`widget:agenda/<act>` (or an instance of it) under its other name; any other scope as it was."""
    head, sep, act = str(scope or "").partition("/")
    if not sep or head.split("::", 1)[0] != _WIDGET or act not in t:
        return scope
    return f"{head}/{t[act]}"


def _rules(t: dict) -> int:
    from rules import store as rules_store
    n = 0
    for r in rules_store.rows():
        scope, exc = _scope(r["scope"], t), [_scope(s, t) for s in (r.get("except") or [])]
        if scope != r["scope"] or exc != list(r.get("except") or []):
            rules_store.put({**r, "scope": scope, "except": exc})
            n += 1
    return n


def _call(payload: dict, t: dict) -> dict | None:
    """A kept `widget_data` call on the agenda under its other name, or None when it is not one."""
    wid = str(payload.get("widget_id") or payload.get("id") or "").split("::", 1)[0].strip().lower()
    act = str(payload.get("action") or "")
    return {**payload, "action": t[act]} if wid == "agenda" and act in t else None


def _kept(t: dict) -> int:
    from memory import tasks_store as ts
    from nucleo.circuit import later
    n = 0
    for row in ts.tasks_where(states=ts.LIVE_STATES, modes=("scheduled", "recurring"), visible_only=False,
                              limit=5000, strict=True):
        art = ts.artifact_get(str(row["id"]), later.SLOT)
        ret = art.get("retained") if isinstance(art, dict) else None
        if not (isinstance(ret, dict) and ret.get("action") == "widget_data" and isinstance(ret.get("payload"), dict)):
            continue
        if (call := _call(ret["payload"], t)) is not None:
            ts.artifact_put(str(row["id"]), later.SLOT, {**art, "retained": {**ret, "payload": call}})
            n += 1
    return n


def migrate(back: bool = False) -> dict:
    """Rewrite every kept name, forward (or `back`, before an older image runs). Idempotent: a second pass finds
    nothing. Raises when a store cannot be read or written — the caller keeps the agenda closed."""
    t = table(back)
    return {"rules": _rules(t), "kept": _kept(t)}


def marked(db: dict) -> bool:
    return isinstance(db, dict) and db.get(MARK_KEY) == MARK


def _set_mark(on: bool) -> None:
    from widgets import store
    from . import data
    with store.mutating(data.WIDGET_ID):
        db = data.load_db()
        if on:
            db[MARK_KEY] = MARK
        else:
            db.pop(MARK_KEY, None)
        store.save(data.WIDGET_ID, db)


def on_start() -> dict:
    """The agenda's start step: rewrite, then mark. A failure leaves it unmarked (closed) and is raised: said."""
    from . import data
    if marked(data.load_db()):
        return {"marked": True}
    got = migrate()
    _set_mark(True)
    return {**got, "marked": True}


def back() -> dict:
    """The way back, run before an older image starts: every kept name to its former one, and the mark removed."""
    got = migrate(back=True)
    _set_mark(False)
    return got


def closed(db: dict) -> str:
    """Why an act that changes something cannot run now — "" when the agenda's names are current.

    Unmarked, the rewrite is tried again here. When it found nothing to rewrite, the doors already read his rules
    under the current names: the agenda is marked and the act runs. When it rewrote something, the act was judged
    against rules that did not name it yet, so it does not run (`starting`: he asks again, and the door reads the
    rewritten rule). When it fails, the agenda only reads (`read_only`) and the error is logged."""
    if marked(db):
        return ""
    try:
        got = migrate()
        _set_mark(True)                        # under the agenda's own write lock, which the act already holds
    except Exception as e:  # noqa: BLE001 — fails closed: nothing changes, and it is said
        from loguru import logger
        logger.error(f"agenda: its act names could not be brought up to date: {e!r}")
        return "read_only"
    return "starting" if any(got.values()) else ""


def gate(action: str) -> dict | None:
    """The agenda's door while it is closed: an act that changes something does not run, said in his language (None:
    it runs). An act that changes nothing — `view` in its manifest, or the recompute — always runs."""
    from widgets import runtime
    from . import data
    spec = ((runtime.get(data.WIDGET_ID) or {}).get("actions") or {}).get(action)
    if action == "replan" or (isinstance(spec, dict) and spec.get("view") is True):
        return None
    if not (why := closed(data.load_db())):
        return None
    from i18n import langs
    return {"ok": False, "error": f"agenda_{why}", "action": action, "outcome": "not_run",
            "message": str(langs.words(f"agenda.{why}", default="") or ""), "detail": "nothing was done"}
