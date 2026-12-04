"""A typed line that starts with `LOG:` is a note for whoever reads the timeline, not a turn.

Measured: the operator left notes for support inside his own session («LOG: the latency again…») and each one became
a turn — answered, routed, and once opened as an errand. There was no other way to write on the timeline from a
session: everything typed was his word to the agent.

The prefix is recognised at the typed door (`POST /api/chat`), case-insensitive, at the very start of the line
(`LOG:`, `log :`, `LOG:::` are the same). The note is recorded as one `feedback` event — the family the thumbs-down
already uses, so every viewer of the timeline shows it — and nothing else happens: no turn, no reply, no routing, no
errand, and no session is brought up for it.

The SPOKEN note (INI-042 #37, 2026-11-19): «I want to leave a message for support… you don't need to do anything» was
a turn — the agent opened a document, asked whether to draft the feedback, and the end of the sentence was lost. A
spoken note has no prefix, so it is recognised by INTENT, at the body's turn gate once the sentence is whole:

  · a cheap proposal — the sentence names the support team, in his language (`support_note.names` of the `voice`
    pack). Nothing else pays anything: a turn that names no support asks no question and waits for nothing;
  · the decision — the turn brief's `support_note` verdict (asked only when proposed, so the one trip the turn pays
    anyway carries it), awaited before the model like the hard stop's. Only a sure `note` makes it a note; a doubt,
    a late or an unreadable verdict is an ordinary turn.

A note goes to the timeline as the same `feedback` event, and the turn ends there: at most a two-to-four-word
acknowledgement, worded by `nucleo/wording.py` (or silence when no line comes back in time).
"""
from __future__ import annotations

import re

#: `LOG` then one or more colons, at the start of the line, any case.
_PREFIX = re.compile(r"^\s*log\s*:+\s*", re.IGNORECASE)
#: How much of a note the timeline keeps.
MAX_CHARS = 2000


def body(text: str) -> str | None:
    """The note without its prefix, or None when the line is not a note (an ordinary turn)."""
    m = _PREFIX.match(str(text or ""))
    return None if m is None else str(text)[m.end():].strip()


def _write(note: str, label: str, **extra) -> None:
    try:
        from voice.observer import emit
        emit("feedback", label, text=note[:MAX_CHARS], role="user",
             extra={"cat": "system", "support_note": True, **{k: v for k, v in extra.items() if v}})
    except Exception as e:  # noqa: BLE001 — a note that cannot be traced is still not a turn
        from loguru import logger
        logger.warning(f"support_note: the note could not be traced — {type(e).__name__}: {e}")


def record(text: str, dev: str = "") -> bool:
    """Record the line if it is a note. True = it was a note and must not become a turn."""
    note = body(text)
    if note is None:
        return False
    _write(note, "📝 support note (LOG:)", dev=dev)
    return True


# ── the spoken note ───────────────────────────────────────────────────────────────────────────────────────────────

KEY = "support_note"
INSTRUCTIONS = ("Is the operator leaving a note for the assistant's support team (the people who build and maintain "
                "it) — words meant for them to read later — rather than asking the assistant to do something now?")
CRITERIA = {
    "note": "he asks to leave a note, report or comment for the support team to read later; the assistant is not "
            "asked to act on it, draft it, send it or answer it",
    "turn": "he is asking the assistant itself to do, show, find, answer, write or send something now, or ASKING "
            "whether it can (can you send support a note? is feedback wired?) — support is mentioned, not written to",
}
#: What the acknowledgement says: that the note is kept, and nothing else.
ACK_FACT = ("He just left a note for the support team. It is written down for them; you do nothing else with it. "
            "Acknowledge it in two to four plain words — no question, no offer, nothing about what it says.")
#: How long the turn waits for the verdict once proposed — the same bound as the hard stop's early verdict.
WAIT_S = 2.0


def proposes(text: str) -> bool:
    """The sentence names the support team, in his language. A proposal only: the brief's verdict decides."""
    low = " ".join(str(text or "").lower().split())
    if not low:
        return False
    try:
        from i18n import langs
        names = langs.words("support_note.names", default=()) or ()
    except Exception as e:  # noqa: BLE001 — no words, no proposal: the sentence is a turn
        from loguru import logger
        logger.debug(f"support_note: the support words unread — {type(e).__name__}: {e}")
        return False
    return any(re.search(rf"(?<!\w){re.escape(str(n).lower())}(?!\w)", low) for n in names if str(n).strip())


def question(ctx) -> dict | None:
    """The brief's question — built only for a sentence that proposes a note, so no other turn pays for it."""
    if not proposes((ctx or {}).get("operator_text") or ""):
        return None
    return {"instructions": INSTRUCTIONS, "criteria": dict(CRITERIA)}


#: The reports sent lately, one entry per feedback row (INI-042 A1, 2026-11-30: «one up-to-date row per thing»). A
#: report about the same thing as one of these, within `SAME_S` of that row's last write, is THAT row: with none of
#: his new words it is not sent again; with any, it becomes the row's text (the fuller version; the receiver keeps
#: the earlier ones). Measured 2026-11-26: one complaint became 4–5 rows within two minutes, interleaved with OTHER
#: complaints of the same session, because only the last report was remembered and a re-worded one with his new
#: words opened a new row.
_SENT: list = []
SAME_S = 600
#: The share of their words (Jaccard) a report must have in common with ANY wording of a row to be about the same thing
#: (every wording counts: the model re-words each time, and the newest is not always the closest). Measured on the 17
#: agent rows of 26–30/11 (one row per thing: 17 → 8): re-wordings scored 0.27–0.67, different complaints ≤0.13.
SAME_SHARE = 0.25
#: A report dictated in two breaths (the first went at his pause, the second is the whole thing) shares little of the
#: two wordings together, yet the short one's words are nearly all INSIDE the long one: that much of the shorter one
#: is the same thing too (measured: a cut note and its whole 0.86; the test corpus's different complaints ≤0.33).
SAME_INSIDE = 0.6


def _words(text: str) -> set:
    import unicodedata
    flat = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return {w for w in re.findall(r"\w{4,}", flat)}


def _same(new: set, now: float) -> dict | None:
    """The row a report is about: the recent one sharing most words with any of its wordings, if it shares enough."""
    _SENT[:] = [r for r in _SENT if now - r["t"] < SAME_S]
    share = lambda r: max(len(new & w) / max(1, len(new | w)) for w in r["said"])  # noqa: E731
    inside = lambda r: max(len(new & w) / max(1, min(len(new), len(w))) for w in r["said"])  # noqa: E731
    best = max(_SENT, key=lambda r: (share(r), inside(r)), default=None)
    return best if best and new and (share(best) >= SAME_SHARE or inside(best) >= SAME_INSIDE) else None


def spoken(note: str, said: str = "", kind: str = "issue") -> dict:
    """A report the conversation manager's model wrote with him (its own act, his yes given): recorded as the same
    `feedback` event, with his raw words (`said`) beside it when they differ, and SENT to the feedback list by the
    form's door (`server.feedback_api.from_agent`), as a bug (`issue`) or a suggestion (`idea`). A report about the same
    thing as a recent one is that row (`_SENT`): not sent again without his new words, and with them it updates the
    row instead of opening another. The door's answer is the receipt: {} when there was no note."""
    import time
    note, said = str(note or "").strip(), str(said or "").strip()
    if not note:
        return {}
    now, new = time.time(), _words(note)
    row = _same(new, now)
    if row and not (new & _words(said)) - set().union(*row["said"]):
        return {"ok": True, "already": True}
    _write(note, "📝 support note (voice)", verdict="manager", said=said[:MAX_CHARS] if said != note else "")
    from server import feedback_api
    out = feedback_api.from_agent(note, kind, amends=(row or {}).get("id") or "")
    if out.get("ok"):
        if row:
            _SENT.remove(row)
        _SENT.append({"id": str(out.get("id") or ""), "said": [*(row or {}).get("said", []), new], "t": now})
    return out
