"""nucleo/process_view.py — what a RUNNING process is doing, read for the processes panel (V2-822).

The operator (2026-10-27): the work of an errand happens in the background, the card he asked for is the only one
that opens, and its progress lives in ONE place — the running process's entry in the processes panel, collapsed
(three or four lines: the step it is on, its plan ✓ ▸ ·, its latest line) or expanded by him (the whole narration,
the page the browser is on, its capture, how much it has looked at). The results sheet's «Proceso» tab and the
document's process view, which told the same story inside the deliverable, are gone.

ONE source, not a copy: everything here is DERIVED from the dispatcher's live record on every read — the same record
the sheets read (`sheets.browser_for`, `sheets.harvest_for`) and the board merges (`tasks.board`). Nothing is
stored, so a finished errand answers `alive: False` and its entry leaves the «en curso» list with it.

Keyed by EITHER id a live row carries: the per-process `task_id` every SSE `task` event names, or the durable `uid`
of its row in `tasks` (a relayed errand serves the same uid).

A task outlives its session: a worker that asks him something PARKS — its session ends and its row waits — and when he
answers, a new session resumes it. What the panel showed must not vanish in between (2026-11-24, his engine: the entry
fell back to the bare question, every step it had done gone, while the task was still his). So a session that parks
leaves its story on its row (`keep`, slot `PROCESS_SLOT`); a row with no live session is read from there, and a
resumed one is read as that story followed by its own. His answer is a line of that story too (`add_line`).
"""
from __future__ import annotations

from nucleo import sheets


#: The row artefact slot of a parked session's story: {id, title, plan, done, phases}.
PROCESS_SLOT = "process"
#: A row whose task is still his (it waits, is queued or runs) is read from its kept story when no session is live.
_STILL_HIS = ("pending", "running", "waiting")


def _store():
    from nucleo.circuit import ledger
    return ledger.store()


def kept(uid: str) -> dict:
    """The story a parked session left on row `uid` ({} when none)."""
    try:
        got = _store().artifact_get(str(uid or ""), PROCESS_SLOT) if uid else None
        return got if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("process story of %s unread: %s", uid, e)
        return {}


def keep(rec) -> None:
    """A session that parks leaves its story on its row: the steps before it, then its own. Never raises."""
    uid = str(getattr(rec, "uid", "") or "")
    if not uid:
        return
    try:
        was = kept(uid)
        plan = [str(s) for s in (getattr(rec, "plan", None) or []) if str(s or "").strip()]
        _store().artifact_put(uid, PROCESS_SLOT, {
            "id": str(getattr(rec, "task_id", "") or ""), "title": sheets.title_of(rec),
            "plan": plan or list(was.get("plan") or []),
            "done": max(0, min(int(getattr(rec, "done", 0) or 0), len(plan))) if plan else int(was.get("done") or 0),
            "phases": _joined(was.get("phases"), sheets._phrases(rec))[-sheets.PHASES_KEPT:]})
    except Exception as e:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("process story of %s not kept: %s", uid, e)


def add_line(uid: str, line: str) -> None:
    """One line of his own in the task's story (his answer to its question), wherever the story is now: the live
    session's narration, else the story its parked session left. The panel is told. Never raises."""
    line = " ".join(str(line or "").split())
    if not (uid and line):
        return
    try:
        from nucleo import dispatch as _d
        import time
        for r in list(_d._SESSIONS.values()):
            if r.status in _d.LIVE_SESSION_STATES and str(getattr(r, "uid", "") or "") == str(uid):
                r.phases = list(getattr(r, "phases", None) or []) + [{"t": time.time(), "s": line}]
                sheets.notify_process(r)
                return
        was = kept(uid)
        _store().artifact_put(uid, PROCESS_SLOT, {**was, "phases": (list(was.get("phases") or []) + [line])[-sheets.PHASES_KEPT:]})
        from voice.observer import emit       # the panel re-reads on a `task` event (`store.processRev`)
        emit("task", "process", text="", role="system", extra={"id": str(was.get("id") or uid), "uid": str(uid)})
    except Exception as e:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("line not added to %s: %s", uid, e)


def _joined(before, after) -> list:
    """The kept story, then the live one — a resumed session that re-narrates the same last step is not doubled."""
    a = [str(x) for x in (before or []) if str(x or "").strip()]
    b = [str(x) for x in (after or []) if str(x or "").strip()]
    return a + (b[1:] if a and b and a[-1] == b[0] else b)


def _from_row(k: str) -> dict:
    """A task with no live session, read from the story it kept — while the task is still his."""
    try:
        row = _store().task_get(k)
    except Exception:  # noqa: BLE001
        row = None
    story = kept(k) if row and str(row.get("state") or "") in _STILL_HIS else {}
    if not story:
        return {"alive": False}
    plan = [str(s) for s in (story.get("plan") or [])]
    return {"alive": True, "parked": True, "id": str(story.get("id") or ""), "uid": k,
            "title": str(story.get("title") or row.get("title") or ""), "surface": "", "phase": str(row.get("phase") or ""),
            "plan": plan, "done": max(0, min(int(story.get("done") or 0), len(plan))),
            "phases": [str(x) for x in (story.get("phases") or [])][-sheets.PHASES_KEPT:],
            "waiting_on": "user" if row.get("waiting_for") == "user_answer" else "", "ask": str(row.get("ask") or "")[:200],
            "browser": {}, "harvest": {}}


def of(key: str) -> dict:
    """The process of the live errand named by `key` (with the story its parked sessions kept), else the story its row
    kept while the task is still his, else `{"alive": False}`."""
    k = str(key or "").strip()
    if not k:
        return {"alive": False}
    from nucleo import dispatch as _d
    for r in list(_d._SESSIONS.values()):
        if r.status not in _d.LIVE_SESSION_STATES:
            continue
        if k not in (str(getattr(r, "task_id", "") or ""), str(getattr(r, "uid", "") or "")):
            continue
        plan = [str(s) for s in (getattr(r, "plan", None) or []) if str(s or "").strip()]
        return {
            "alive": True,
            "id": str(getattr(r, "task_id", "") or ""),
            "uid": str(getattr(r, "uid", "") or ""),
            "title": sheets.title_of(r),
            "surface": str(getattr(r, "surface", "") or ""),
            "phase": str(getattr(r, "phase", "") or ""),
            "plan": plan,
            "done": max(0, min(int(getattr(r, "done", 0) or 0), len(plan))),
            "phases": _joined(kept(str(getattr(r, "uid", "") or "")).get("phases"), sheets._phrases(r))[-sheets.PHASES_KEPT:],
            "waiting_on": str(getattr(r, "waiting_on", "") or ""),
            "ask": str(getattr(r, "ask", "") or "")[:200],
            "browser": sheets.browser_for([r]),
            "harvest": sheets.harvest_for([r]),
        }
    return _from_row(k)


def notify_for_tab(nav_task: str) -> None:
    """A browser tab changed (its page, its capture, a wall): tell the panel, if an errand drives that tab.

    The tab is named after its browser task or after its errand (the same two-name rule as
    `sheets.sheet_for_nav_task`). Never raises — a missed notice costs one stale frame."""
    tid = str(nav_task or "").strip()
    if not tid:
        return
    try:
        from nucleo import dispatch as _d
        for r in list(_d._SESSIONS.values()):
            if r.status in _d.LIVE_SESSION_STATES and tid in (str(getattr(r, "nav_task", "") or ""),
                                                             str(getattr(r, "task_id", "") or "")):
                sheets.notify_process(r)
                return
    except Exception as e:  # noqa: BLE001
        __import__("logging").getLogger(__name__).debug("process notice for tab %s failed: %s", tid, e)
