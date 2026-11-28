"""widgets/mensajeria/held.py — a send held for the operator's word is a ROW of this card, and so is a send for later.

The class this closes: a message he asked to review before it leaves («write it, show it to me, wait for my "send
it"») had no durable place to wait. It was shown in a document, the draft box of this card knew nothing about it,
and the later «send it» resolved to whatever reply draft happened to be the most recent — or to nothing — while the
voice said it had gone. A send he wants LATER («in ten hours») had no place either.

Both are rows here now, with the shapes this card already had:

  · a HELD draft is a draft (`drafts.py`), keyed by who it goes to when it opens a new conversation; it is what
    `send_draft` sends, named by its recipient (`contact`) or, unnamed, the most recent one;
  · a SCHEDULED send is an order in the outbound queue with `not_before` (`outbound.enqueue`), which the owner's
    own beat already holds until its time — visible in `sent` with `scheduled_for`, and removable with
    `cancel_send` until it leaves.

`held_row` is the hook the consent rule reads: a draft he has SEEN —
one that has been in front of him across at least one turn of his — is the row his explicit order to send it
confirms. Stdlib only, like everything this widget runs server-side.
"""
from __future__ import annotations

import logging
import re
import time
import unicodedata
from datetime import datetime

from .words import say as _say

logger = logging.getLogger("zaelar.mensajeria.held")

#: The furthest ahead a send may be scheduled. A bound on a consequence, not a judgement: an order parked for
#: months is a forgotten order.
MAX_AHEAD_S = 30 * 86400


def _fold(v) -> str:
    t = unicodedata.normalize("NFKD", str(v or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip()


def when(payload: dict, now: float | None = None) -> tuple[float, str]:
    """`(epoch, "")` for a send asked for later, `(0.0, "")` for now, `(0.0, error)` when the time cannot be read.

    Two declared keys, both read as data: `at` (an ISO local date-time, «2026-10-26T11:30») and `in_minutes` (a
    number — «dentro de 10 horas» is 600). The model turns his words into one of them; nothing here reads words."""
    now = float(now if now is not None else time.time())
    at, mins = payload.get("at"), payload.get("in_minutes")
    if at in (None, "") and mins in (None, ""):
        return 0.0, ""
    try:
        ts = now + float(mins) * 60.0 if mins not in (None, "") else datetime.fromisoformat(str(at).strip()).timestamp()
    except (TypeError, ValueError):
        return 0.0, "bad_time"
    if ts <= now + 5:
        return 0.0, ""                      # a time already here is «now»
    if ts - now > MAX_AHEAD_S:
        return 0.0, "too_far"
    return ts, ""


def said_when(payload: dict, now: float | None = None) -> str:
    """When a send asked for later leaves, in his language — « mañana a las 10:12», « el jueves 4 a las 10:12» (the
    pack's `send_when`/`send_when_date` and day words); "" for a send that leaves now."""
    ts, _bad = when(payload, now)
    if not ts:
        return ""
    from i18n import langs
    L = langs.current_language()
    d, n = datetime.fromtimestamp(ts), (datetime.fromtimestamp(ts).date() - datetime.fromtimestamp(now or time.time()).date()).days
    if n < 3:
        return str(L.send_when or "").format(day=(L.day_today, L.day_tomorrow, L.day_after_tomorrow)[n], hm=d.strftime("%H:%M"))
    wd = tuple(L.weekdays or ())
    return str(L.send_when_date or "").format(date=f"{wd[d.weekday()]} {d.day}" if len(wd) == 7 else d.strftime("%d/%m"),
                                              hm=d.strftime("%H:%M"))


def _shown(t: dict) -> str:
    """Who a held message goes to, by his card's name when one holds that chat."""
    from widgets.chat_names import name_of
    return name_of(t.get("platform"), t.get("chatId") or t.get("to"), t.get("name") or t.get("to") or "")


def draft_for(db: dict, contact: str) -> str | None:
    """The key of the held draft that goes to `contact` (a name or an address he gave), or None."""
    want = _fold(contact)
    if not want:
        return None
    for k, d in sorted((db.get("drafts") or {}).items(), key=lambda kv: -(kv[1].get("at") or 0)):
        t = d.get("target") or {}
        names = [_fold(t.get("name")), _fold(_shown(t)), _fold(t.get("to")), _fold(t.get("chatId"))]
        if any(n and (want in n or n in want) for n in names):
            return k
    return None


def held(db: dict) -> list[dict]:
    """Every draft waiting for his word, newest first: `{key, to, subject, text, at}`."""
    out = []
    for k, d in (db.get("drafts") or {}).items():
        t = d.get("target") or {}
        out.append({"key": k, "to": _shown(t), "chatId": str(t.get("chatId") or t.get("to") or ""),
                    "platform": str(t.get("platform") or ""), "subject": str(t.get("subject") or ""),
                    "text": str(d.get("text") or ""), "at": float(d.get("at") or 0), "new": bool(t.get("new"))})
    return sorted(out, key=lambda r: -r["at"])


#: How a row of OPEN names a held draft (`pending_work`: `<widget>:<key>`): the model copies it back as the key.
_ROW_PREFIX = "mensajeria:"


def to_discard(db: dict, *, contact: str = "", key: str = "") -> tuple[str | None, dict | None]:
    """`(key, None)` of the held draft a discard names, or `(None, refusal)`. Named by its key (as the card's button
    and his OPEN row give it) or by whom it goes to; unnamed, only when exactly ONE is held — two would be a guess
    about which of his messages to throw away."""
    drafts = db.get("drafts") or {}
    key = str(key or "").strip()
    key = key[len(_ROW_PREFIX):] if key.startswith(_ROW_PREFIX) and key not in drafts else key
    if key:
        found = key if key in drafts else None
    elif str(contact or "").strip():
        found = draft_for(db, str(contact))
    else:
        rows = held(db)
        if len(rows) > 1:
            return None, {"ok": False, "error": "which_draft", "asks": "which",
                          "message": _say("several_drafts", "Several drafts are waiting: tell me whose to discard."),
                          "held": [r["to"] for r in rows]}
        found = rows[0]["key"] if rows else None
    if found is None:
        return None, {"ok": False, "error": "no_draft",
                      "message": _say("no_draft_to_discard", "There is no draft to discard.")}
    return found, None


def scheduled(db: dict, now: float | None = None) -> list[dict]:
    """The queued sends whose time has not come yet, soonest first."""
    now = float(now if now is not None else time.time())
    rows = [o for q in ("pending_send", "pending_reply") for o in (db.get(q) or [])
            if isinstance(o, dict) and o.get("scheduled") and float(o.get("not_before") or 0) > now]
    return sorted(rows, key=lambda o: float(o.get("not_before") or 0))


def board_rows(db: dict, now: float | None = None) -> list[dict]:
    """His scheduled sends as rows of the «Scheduled» list (V2-953): who, by which platform, when, and the text. The
    list READS this queue, it never copies it; its delete is `cancel_send` by `ref` (the id after `send:`)."""
    from .outbound.targets import label
    return [{"id": f"send:{o.get('ref')}", "title": f"{_shown(o)} · {label(o.get('platform'))}",
             "goal": str(o.get("text") or ""), "kind": "send", "state": "pending", "mode": "scheduled", "visible": True,
             "schedule": {"type": "once", "next_run": float(o.get("not_before") or 0)}, "platform": o.get("platform"),
             "contactId": o.get("contactId") or ""} for o in scheduled(db, now) if o.get("ref")]


def cancel(db: dict, *, ref: str = "", contact: str = "", now: float | None = None) -> dict:
    """Take a scheduled send out of the queue before it leaves. Named by `ref` or by recipient; with neither, only
    when exactly ONE is scheduled — two would be a guess about which of his sends to stop."""
    rows = scheduled(db, now)
    if ref:
        rows = [o for o in rows if str(o.get("ref") or "") == str(ref)]
    elif contact:
        want = _fold(contact)
        rows = [o for o in rows if any(want and (want in _fold(o.get(f)) or _fold(o.get(f)) in want)
                                       for f in ("name", "to", "chatId") if _fold(o.get(f)))]
    elif len(rows) > 1:
        return {"ok": False, "error": "which_scheduled",
                "message": _say("several_scheduled", "There are several scheduled sends: tell me which one to cancel."),
                "scheduled": [str(o.get("name") or o.get("to") or "") for o in rows]}
    if not rows:
        if (contact or not ref) and to_discard(db, contact=contact)[0]:
            # what he named is a HELD draft, never scheduled: this act would find nothing and say nothing — the
            # draft is dropped by `discard_draft`, the one act for it
            return {"ok": False, "error": "is_a_draft", "use": "discard_draft",
                    "message": _say("a_draft_not_a_scheduled_send", "That is a draft, not a scheduled send.")}
        return {"ok": False, "error": "nothing_scheduled", "message": _say("nothing_scheduled", "There is no scheduled send to cancel.")}
    gone = {id(o) for o in rows}
    for q in ("pending_send", "pending_reply"):
        db[q] = [o for o in (db.get(q) or []) if id(o) not in gone]
    from widgets.messages import sent as _sent
    for o in rows:                                       # its outbox row ends too: nobody waits on a cancelled send
        _sent.outbox_settle(db, o.get("ref"), False, "cancelled")
    return {"ok": True, "cancelled": [str(o.get("name") or o.get("to") or "") for o in rows]}


def seen(draft: dict, his_turns_since) -> bool:
    """Has he had this draft in front of him? Structurally: a turn of his arrived AFTER it was written.

    `his_turns_since(ts)` returns his turns since `ts`. The turn that wrote the draft is not one of them (it came
    before the draft existed), so a «write it and send it» in one breath is never confirmed by itself."""
    at = float((draft or {}).get("at") or 0)
    if not at:
        return False
    try:
        return len(his_turns_since(at + 0.5) or []) > 0
    except Exception as e:  # noqa: BLE001 — unreadable turns: not seen, so the question stays
        logger.info(f"held: his turns unreadable ({e}) — the draft counts as not seen")
        return False


def prompt_lines(db: dict, now: float | None = None, *, drafts: bool = True) -> list[str]:
    """What the brain reads about held and scheduled sends (product prompt data, in the agent's working language).

    `drafts=False` leaves the held drafts out: the card's digest asks for that, because a held draft already reaches
    every turn as a pending-work row (`data.pending_rows`, V2-807 T-10) whichever cards are open."""
    now = float(now if now is not None else time.time())
    out = []
    for d in (held(db)[:3] if drafts else []):
        subj = f" «{d['subject']}»" if d["subject"] else ""
        out.append(f"· BORRADOR esperando su OK para {d['to']}{subj}: «{d['text'][:120]}» — ya está escrito y lo ha "
                   f"visto en el widget; se envía con send_draft (contact: {d['to']!r}), ahora o con `at`/`in_minutes` "
                   "para más tarde. Su orden explícita de mandarlo ES su confirmación. «Ábrelo / enséñamelo» = "
                   f"open_draft (contact: {d['to']!r}): ocupa el widget entero para revisarlo.")
    for o in scheduled(db, now)[:3]:
        hhmm = datetime.fromtimestamp(float(o.get("not_before") or 0)).strftime("%d/%m %H:%M")
        out.append(f"· PROGRAMADO para el {hhmm} a {_shown(o)}: «{str(o.get('text') or '')[:80]}» "
                   "(aún no ha salido; cancel_send lo cancela).")
    return out


def held_row(action: str, payload: dict, db: dict, his_turns_since) -> dict | None:
    """The consent hook: the held draft this call SENDS, when he has already seen it — else None."""
    if action != "send_draft":
        return None
    p = payload if isinstance(payload, dict) else {}
    k = draft_for(db, str(p.get("contact") or "")) if p.get("contact") else None
    if str(p.get("key") or "") in (db.get("drafts") or {}):
        k = str(p["key"])
    d = ((db.get("drafts") or {}).get(k) if k else None) or db.get("draft") or None
    return d if d and seen(d, his_turns_since) else None


# ── V2-807 T-09 · one outbound message has ONE body: a version of a held draft written anywhere lands on its row ────

#: How much of the shorter text the other must carry for the two to be versions of ONE message, and how much when
#: the text also names the draft's own recipient address. A bound on overlap, in any language and any wording — no
#: word in it is read for what it means.
SAME_MESSAGE = 0.5
SAME_MESSAGE_ADDRESSED = 0.3
#: Below this many content words a text is too short to be recognised as a version of anything.
MIN_WORDS = 6


def _words(text) -> set[str]:
    return {w for w in re.findall(r"\w+", _fold(text)) if len(w) >= 4}


def _overlap(a: set, b: set) -> float:
    if min(len(a), len(b)) < MIN_WORDS:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def claim(db: dict, text: str, title: str = "") -> dict | None:
    """The held draft `text` is a version of, as the action that writes it there — or None.

    Measured (V2-807 T-09): a held email was copied into a document sheet, every spoken correction rewrote the COPY,
    and «send it» sent the untouched row. A text is that draft's when it carries most of the draft's content, or a
    good part of it while naming the draft's own recipient address. The row then holds the new text (`save_draft`,
    which also puts the draft screen up), so what is sent is what he last corrected."""
    body = str(text or "")
    mine = _words(body)
    whole = _fold(f"{title} {body}")
    for k, d in sorted((db.get("drafts") or {}).items(), key=lambda kv: -(kv[1].get("at") or 0)):
        t = d.get("target") or {}
        addrs = [_fold(t.get(f)) for f in ("to", "chatId", "senderId") if len(_fold(t.get(f))) >= 6]
        named = any(a in whole for a in addrs)
        score = _overlap(mine, _words(d.get("text")))
        if score >= SAME_MESSAGE or (named and score >= SAME_MESSAGE_ADDRESSED):
            return {"action": "save_draft", "payload": {"key": k, "text": body},
                    "to": _shown(t),
                    "why": f"overlap {score:.2f}" + (" + recipient named" if named else "")}
    return None
