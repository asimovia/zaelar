"""Recreate deleted appointments with fresh ties. Undo series edits only on the original meetingId.
Validate every target before changing any live row."""
from __future__ import annotations

import copy
import re
import time
import unicodedata

TRASH_MAX = 20
_KEY = "meetingTrash"
_TIES = ("googleId", "googleSeriesId", "googleDays", "googleOriginal", "googlePopups", "remindInGoogle", "reminder_id", "remindAt", "remindFor", "source", "etag", "htmlLink")


def _norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s or ""))
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip().lower()


def put(db: dict, kind: str, rows: list, *, into: list | None = None, **extra) -> None:
    """Keep the post-cancellation rows. A repeated cut must not mask the real undo. `into`: a list gathering the
    parts of ONE order over several rows (`put_parts` keeps them as one entry, V2-980-T1)."""
    if not rows or (kind == "cut" and rows[0]["repeat"].get("until") == extra.get("until_before")):
        return
    entry = {"at": time.time(), "kind": kind, "label": str(rows[0].get("title") or ""),
             "rows": [copy.deepcopy(r) for r in rows], **extra}
    if into is not None:
        into.append(entry)
        return
    _keep(db, entry)


def put_parts(db: dict, parts: list[dict]) -> None:
    """ONE entry for one order that touched several rows (a window cleared): the undo brings all of it back."""
    if len(parts) == 1:
        _keep(db, parts[0])
    elif parts:
        _keep(db, {"at": time.time(), "kind": "parts", "label": " · ".join(dict.fromkeys(p["label"] for p in parts)),
                   "rows": [r for part in parts for r in part["rows"]], "parts": parts})


def _keep(db: dict, entry: dict) -> None:
    bin_ = db.setdefault(_KEY, [])
    bin_.append(entry)
    del bin_[:-TRASH_MAX]


def head(db: dict) -> dict | None:
    return dict(bin_[-1]) if (bin_ := db.get(_KEY)) else None


def _series_changes(db, entry):
    from . import recur

    def pattern(m):
        return m.get("date"), {k: v for k, v in (m.get("repeat") or {}).items() if k not in ("skip", "until")}

    changes = {}
    for row in entry["rows"]:
        mid = row.get("meetingId")
        hits = [m for m in db.get("meetings", []) if mid and m.get("meetingId") == mid]
        if mid in changes or len(hits) != 1 or not isinstance(hits[0].get("repeat"), dict):
            return []
        if not isinstance(row.get("repeat"), dict) or pattern(row) != pattern(hits[0]):
            return []
        live = hits[0]
        rule = live["repeat"].copy()
        if entry["kind"] == "skip":
            day = entry.get("day")
            skipped = rule.get("skip") or []
            rule["skip"] = [d for d in skipped if d != day]
            if day not in skipped or not recur.occurs_on({**live, "repeat": rule}, day):
                return []
        else:
            end = rule.pop("until", None)
            prior = entry.get("until_before")
            if not end or end != row["repeat"].get("until") or prior is None or prior == end:
                return []
            if prior:
                rule["until"] = prior
        changes[mid] = (live, rule)
    return changes.values()


def restore(db: dict, payload: dict) -> dict:
    """Restore the latest matching entry. Its label selects an undo, never a live appointment."""
    if not (bin_ := db.get(_KEY)):
        return {"ok": False, "error": "the appointments trash is empty — nothing was cancelled that I can bring back"}
    want = _norm(payload.get("title") or payload.get("what") or "")
    idx = next((i for i in reversed(range(len(bin_))) if want in _norm(bin_[i].get("label"))), None)
    if idx is None:
        return {"ok": False, "error": f"nothing called that in the trash; the last one cancelled was «{bin_[-1].get('label')}»"}
    entry = bin_[idx]
    kind, rows = entry.get("kind"), entry.get("rows") or []
    if kind == "parts":
        # Each part LEAVES the entry as it comes back (V2-980-T10): an undo that fails half way keeps only what is still
        # gone, so a second undo never puts back again what the first one did (in Google, a second copy).
        parts = entry.setdefault("parts", [])
        done = 0
        while parts:
            if not (back := _undo(db, parts[-1])).get("ok"):
                entry["rows"] = [r for part in parts for r in part["rows"]]
                return {**back, "restored_parts": done} if done else back
            parts.pop()
            done += 1
        bin_.pop(idx)
        return {"ok": True, "restored": len(rows), "what": "parts", "title": entry.get("label") or ""}
    if not (back := _undo(db, entry)).get("ok"):
        return back
    bin_.pop(idx)
    return {"ok": True, "restored": len(rows), "what": kind, "title": entry.get("label") or "",
            **({"day": entry["day"]} if entry.get("day") else {})}


def _undo(db: dict, entry: dict) -> dict:
    """Put back what ONE entry took."""
    from . import data as _d
    kind, rows = entry.get("kind"), entry.get("rows") or []
    if not rows or kind not in ("delete", "skip", "cut", "gday", "gcut"):
        return {"ok": False, "error": "incomplete cancellation"}
    from . import gseries
    if (back := gseries.restore(db, entry)) is not None:      # a day of, or a cut of, a series born in Google
        if not back.get("ok"):
            return back
    elif kind != "delete":
        changes = _series_changes(db, entry)
        if not changes:
            return {"ok": False, "error": "the original series or cancellation has changed"}
        for live, rule in changes:
            live["repeat"] = rule
            _d.gcal.patch_google(live)
    else:
        for row in rows:
            fresh = {k: v for k, v in row.items() if k not in _TIES}
            if not fresh.get("allDay") and fresh.get("startTime"):
                day = _d.recur.next_occurrence(fresh, _d._today()) or str(fresh.get("date") or "")
                jid, at = _d._schedule_reminder(str(fresh.get("title") or ""), day, fresh.get("startTime", ""))
                if jid:
                    fresh["reminder_id"], fresh["remindAt"] = jid, at
            _d.gcal.commit_meeting(db, fresh)
    return {"ok": True}
