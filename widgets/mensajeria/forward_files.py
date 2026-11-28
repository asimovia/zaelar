"""forward_files.py — the files a forwarded message carries, asked of the real mailbox when the card does not hold them
(moved out of the shared send queue, V2-955 M2a-2: forwarding is a mail act; it goes to the mail card in M2b).
"""
from __future__ import annotations

import os
import re

from widgets.messages.outbound.targets import _message_ref


#: (chatId, UID) → the local paths one read-only mailbox fetch brought this session. The pre-check and the send
#: both ask; the mailbox is read once.
_MAILBOX_FILES: dict[tuple[str, str], list[str]] = {}
_MAILBOX_MAX_ASKS = 2


def _mailbox_files(chat_id: str, uid: str) -> list[str]:
    """The files of ONE mail, asked of the real mailbox by its UID and saved where the card's assets live.

    A mail brought back as an archive row has no bytes; `fetch_older` with the UID just above it returns exactly
    that mail (UIDs are monotonic), BODY.PEEK, attachments saved by `parse_message`. [] when email is not
    connected, the UID is not one, or the fetch brings nothing."""
    import os
    key = (str(chat_id or "").strip(), str(uid or "").strip())
    if not key[0] or not key[1].isdigit():
        return []
    if key in _MAILBOX_FILES:
        return [p for p in _MAILBOX_FILES[key] if os.path.isfile(p)]
    paths: list[str] = []
    try:
        from connectors.email import config as _ecfg
        mb = _ecfg.mailbox()
        if mb is None:
            return []
        from widgets import store
        msgs, _complete = mb.fetch_older(key[0], str(int(key[1]) + 1), 1, store.data_dir("mensajeria"))
        for m in msgs or []:
            if str((m or {}).get("messageId") or "") == key[1]:
                paths = [str(p) for p in (m.get("mediaUrls") or []) if os.path.isfile(str(p))]
    except Exception:  # noqa: BLE001 — a fetch that fails is the refusal the caller already knew how to give
        paths = []
    _MAILBOX_FILES[key] = paths
    return paths


def _mail_identities(m: dict | None, ref: dict) -> list[tuple[str, str]]:
    """Where the mail he points at lives in the mailbox — (chatId, UID) pairs, the message found on the card first,
    then what the ARCHIVE holds for the sender or description he gave. Never a mail of another sender: the archive
    is asked by sender, and the free-text search only over inbound mail that matches his words."""
    out: list[tuple[str, str]] = []
    if m and str(m.get("platform") or "email") == "email":
        out.append((str(m.get("chatId") or ""), str(m.get("messageId") or m.get("id") or "")))
    who = str((ref or {}).get("from") or "").strip()
    if who and len(out) < _MAILBOX_MAX_ASKS:
        try:
            from connectors.messaging import archive
            rows = archive.search(None, sender=who, platform="email", direction="in", limit=2)
            if not rows:
                rows = archive.search(who, platform="email", direction="in", limit=2)
            core = " ".join(re.sub(r"\([^)]*\)|#\S+", " ", who).split())   # «X (recibo #N)» → «X»
            if not rows and core and core != who:
                rows = archive.search(None, sender=core, platform="email", direction="in", limit=2)
            for r in rows:
                out.append((str(r.get("chat_id") or ""), str(r.get("msg_id") or "")))
        except Exception:  # noqa: BLE001
            pass
    seen: set[tuple[str, str]] = set()
    keep = []
    for pair in out:
        if pair[0] and pair[1].isdigit() and pair not in seen:
            seen.add(pair)
            keep.append(pair)
    return keep[:_MAILBOX_MAX_ASKS]


def attachments_of(db: dict, ref: dict) -> list[str]:
    """The files of the message he points at, as local paths inside this widget's own data dir — the only
    place they can be (the connector saved them there on ingestion, and the asset route serves nothing else).
    A mail the card holds WITHOUT them (brought back as an archive row) gets them from the mailbox, in the turn."""
    import os
    from widgets import store
    m = _message_ref(db, ref)
    base = store.data_dir("mensajeria")
    out = []
    for med in (m or {}).get("media") or []:
        name = os.path.basename(str((med or {}).get("name") or ""))
        path = os.path.join(base, name)
        if name and os.path.isfile(path):
            out.append(path)
    if out:
        return out
    for chat_id, uid in _mail_identities(m, ref):
        got = _mailbox_files(chat_id, uid)
        if got:
            return got
    return []


def forward_without_files(db: dict, payload: dict) -> dict | None:
    """The refusal a `forward` would get from the owner for pointing at a message with no files, computed BEFORE
    the order is queued so it reaches the turn (the owner's refusal is out of sight). None when it has files."""
    src = {k: payload[k] for k in ("n", "messageId", "from") if payload.get(k) not in (None, "")}
    if attachments_of(db, src):
        return None
    # What is forwarded is what HE pointed at, never a stand-in from another sender that has files.
    return {"ok": False, "error": "el mensaje que él señaló no está en el widget con sus adjuntos todavía — ábrelo "
                                  "(open con su remitente) y vuelve a intentarlo, o dile que aún no lo tienes a mano; "
                                  "NUNCA reenvíes el mensaje de otro remitente en su lugar"}
