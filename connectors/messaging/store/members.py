"""A group's members on its chat-list row: the pages its platform answered, and a bound on how many are kept.

Members live on the chat's row of the one JSON the messaging cards load and save on every act, so what is kept is
bounded twice (V2-955 M5b): per chat (`members_kept_per_chat`) and over all chats (`members_kept_total`), the group
answered longest ago losing its rows first — it is asked again the next time it is opened. A platform that pages keeps
the pages it fetched, never «all». What an answer carries beside the rows (`members` on the event):
  · `offset`  — the page continues the rows held (0 or absent: it replaces them);
  · `q`       — the answer to a SEARCH the platform ran: kept apart (`membersFound`), never mixed with the pages;
  · `total`   — how many the group has, when the platform says it;
  · `cap`     — how many the platform lets anybody list, when fewer than the total;
  · `hidden`  — the platform does not let HIM see who is in it: a reported fact with its date, never an empty list.
A member list is never written anywhere else: not the directory, not the memory, not the archive.
"""
from __future__ import annotations

KEPT_PER_CHAT, KEPT_TOTAL = 1200, 2400


def _value(key: str, default: int) -> int:
    try:
        import rules
        return max(1, int(rules.value(rules.path(widget="mensajeria"), key, default) or default))
    except Exception:  # noqa: BLE001 — unread: the declared default
        return default


def fold(rows: dict, row: dict, page, info, now: float) -> None:
    """One chat-info answer folded into its row (`rows` is the platform's index: the total bound reads it)."""
    info = info if isinstance(info, dict) else {}
    q, offset = str(info.get("q") or "").strip(), int(info.get("offset") or 0)
    got = [m for m in page or [] if isinstance(m, dict)]
    per = _value("members_kept_per_chat", KEPT_PER_CHAT)
    if info.get("hidden"):
        row.update(membersHidden=now, members=[])
    elif page is not None:
        row.pop("membersHidden", None)
    for key, field in (("total", "membersTotal"), ("cap", "membersCap")):
        if isinstance(info.get(key), int) and not isinstance(info.get(key), bool):
            row[field] = info[key]
        elif page is not None and not q and not offset:
            row.pop(field, None)                     # a fresh first page that says nothing: nothing known
    if page is not None and not q and not offset and not info.get("hidden") and "membersTotal" not in row:
        row["membersTotal"] = len(got)               # a whole list in one answer: its size IS the group's, kept or not
    if q:
        row["membersFound"] = {"q": q, "rows": got[:per], "at": now}
    elif page is not None and not info.get("hidden"):
        held = [m for m in row.get("members") or [] if isinstance(m, dict)] if offset > 0 else []
        seen = {str(m.get("id")) for m in held}
        row["members"] = (held + [m for m in got if str(m.get("id")) not in seen])[:per]
    row["membersAt"] = now
    bound(rows)


def bound(rows: dict) -> int:
    """Keep at most `members_kept_total` member rows over every chat: the group answered longest ago goes first, and
    is asked again when it is opened. Returns how many groups lost their rows."""
    cap = _value("members_kept_total", KEPT_TOTAL)
    holders = sorted((r for r in rows.values() if isinstance(r, dict) and r.get("members")),
                     key=lambda r: float(r.get("membersAt") or 0))
    total, dropped = sum(len(r["members"]) for r in holders), 0
    for r in holders[:-1]:                           # the newest answer is never the one dropped
        if total <= cap:
            break
        total -= len(r["members"])
        for k in ("members", "membersFound", "membersAt", "membersAskedAt"):
            r.pop(k, None)
        dropped += 1
    return dropped
