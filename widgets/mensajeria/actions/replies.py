"""A reply names its message by its stable id (V2-965, CRIT-K74/C23): one reading of every reply a call names
(`reply_parts`) for the act, its dry check, its one question (`replies_shown`) and the people it reaches (`who_of`).
New sends take the same shape (`send_parts`): N messages of one errand are ONE `send_to` (`sends: [{contact, text}]`),
one question naming each person with her text, one outbox row of N parts.

Every module-level name of `data` is read through it (`_d.<name>`), so a patch on `data` still governs every call.
"""
from __future__ import annotations

from .. import data as _d
from ..words import say as _say


def reply_parts(db: dict, payload: dict) -> tuple[list, dict | None]:
    """`([(target, text), …], None)` — every reply this call names, each by its message's id — or `([], refusal)`. ONE
    reading for the act, its dry check, its question and the people it reaches. One id that names nothing refuses the
    whole call: a batch is one act. With no id and a conversation OPEN, «contéstale que sí» answers the person on screen
    (`resolve_reply_target`, the compose box's own resolution)."""
    from widgets.messages import rowid
    p = dict(payload or {})
    asked = [(str(r.get("messageId") or "").strip(), str(r.get("text") or "").strip())
             for r in (p.get("replies") or []) if isinstance(r, dict)]
    text = str(p.get("text") or "").strip()
    asked += [(mid, text) for mid in rowid.ids_of(p)]
    if not asked:
        if not text:
            return [], None
        target = _d._outbound.resolve_reply_target(db) if db.get("active_chat") is not None else None
        if target is None:
            return [], {"ok": False, "error": _NO_TARGET_FOR_THE_MODEL, "message": _no_reply_target(db),
                        "say": _no_reply_say(db)}
        return [(target, text)], None
    out = []
    for mid, said in asked:
        if not mid or not said:
            return [], {"ok": False, "error": "no_text" if mid else "no_target",
                        "message": _say("reply_needs_both", "Each reply names its message's id and its text.")}
        target = _d._outbound.resolve_reply_target(db, mid)
        if target is None:
            return [], {**rowid.find(db, mid)[1], "messageId": mid}
        out.append((target, said))
    return out, None


_NO_TARGET_FOR_THE_MODEL = ("no_target: no hay ningún mensaje con ese id al que contestar. Para escribir a alguien que no "
                            "ha escrito, llama a send_to con `contact` y `channel`; si el canal no está conectado, "
                            "díselo al operador y no afirmes ningún envío.")


def _no_reply_say(db: dict) -> str:
    """The same sentence as an i18n key, so a session in any language hears it (`refusal_line.speakable`)."""
    plats = db.get("platforms") or {}
    offline = all(str((plats.get(p) or {}).get("status") or "off") in ("off", "disconnected")
                  for p in _d._outbound.platforms())
    return "widgets.mensajeria.refusal_no_conversation" + ("_offline" if offline else "")


def _no_reply_target(db: dict) -> str:
    """The sentence a reply that had no message to answer comes back with: what is missing, and the way out."""
    plats = db.get("platforms") or {}
    off = [_d._outbound.label(p) for p in _d._outbound.platforms()
           if str((plats.get(p) or {}).get("status") or "off") in ("off", "disconnected")]
    tail = (f" {', '.join(off)} no {'está conectado' if len(off) == 1 else 'están conectados'} — se conectan en "
            f"⚙ Conectores.") if off else ""
    return "No tengo esa conversación para contestarla, así que no se ha enviado nada." + tail


def who_of(db: dict, t: dict) -> str:
    """How a reply's person is named to him: the contact holding the conversation, else the platform's name for it."""
    plat, cid = str(t.get("platform") or ""), str(t.get("chatId") or "")
    thread = (db.get("threads") or {}).get(f"{plat}|{cid}") or {}
    try:
        from widgets import directory
        name = directory.namer()(plat, cid, fallback=str(thread.get("name") or t.get("from") or t.get("who") or ""))["name"]
    except Exception:  # noqa: BLE001 — unread directory: the platform's own name
        name = str(thread.get("name") or t.get("from") or t.get("who") or "")
    return name or cid


def send_parts(payload: dict) -> tuple[list, dict | None]:
    """`([(target, part), …], None)` — every new send a `send_to` call names (each of `sends`, over the call's other
    keys; else the call itself) resolved to WHO and HOW — or `([], refusal)`. One person that does not resolve refuses
    the whole batch, naming that part; its «which?» is not a slot of the call (the batch has no one `contact`)."""
    p = dict(payload or {})
    rows = [r for r in (p.get("sends") or []) if isinstance(r, dict)]
    base = {k: v for k, v in p.items() if k != "sends"}
    out = []
    for i, part in enumerate([{**base, **r} for r in rows] or [base]):
        t = _d._outbound.resolve_target(part)
        if not t.get("ok"):
            return [], ({k: v for k, v in t.items() if k not in ("slot", "needs")} | {"part": i} if rows else t)
        out.append((t, part))
    return out, None


def shown(parts: list) -> dict:
    """The blanks of a batch's ONE question (CRIT-T2b, V2-965): `[(name, channel label, text), …]` — each person with
    the text that will reach them, one line each; the one text when it is one."""
    from widgets.confirm_gate import SPOKEN_TEXT
    one = [_say("reply_listed_one", "{who}: «{text}»", who=n, text=x[:SPOKEN_TEXT] + ("…" if len(x) > SPOKEN_TEXT else ""))
           for n, _l, x in parts]
    names = ", ".join(dict.fromkeys(n for n, _l, _x in parts))
    return {"who": names, "item": names, "channel": ", ".join(dict.fromkeys(lb for _n, lb, _x in parts)),
            "listed": "; ".join(one), "parts": str(len(parts)), **({"text": parts[0][2]} if len(parts) == 1 else {})}


def sends_shown(payload: dict) -> dict:
    """`shown` for a `send_to` batch: each person it resolves to, by which channel, with which text. {} when one does
    not resolve (the act refuses before any question)."""
    parts, refused = send_parts(payload)
    return {} if refused is not None else shown(
        [(str(t.get("name") or ""), _d._outbound.label(str(t.get("platform") or "")), str(p.get("text") or "").strip())
         for t, p in parts])


def replies_shown(payload: dict) -> dict:
    """The blanks of a reply's ONE question (CRIT-T2b, V2-965): each person with the text that will reach them, and the
    channel — one line per reply, so a batch of three names three people and three texts. {} when a reply is not found
    (the door asks «which?» instead)."""
    db = _d.load_db()
    parts, refused = reply_parts(db, payload)
    if refused is not None or not parts:
        return {}
    return shown([(who_of(db, t), _d._outbound.label(str(t.get("platform") or "")), x) for t, x in parts])


def attachments(db, payload, *, review=False):
    """The same files for the whole order, resolved before any part enters the queue."""
    paths = []
    if "attach_from" in payload:
        ref = payload.get("attach_from")
        ref = ref if isinstance(ref, dict) else ({"messageId": ref} if str(ref or "").strip() else {})
        paths = _d._forward_files.attachments_of(db, ref)
        if not paths:
            return [], {"ok": False, "error": "no_attachment",
                        "message": _say("no_attachments", "That message has no attachments I can send — open it or tell me which one.")}
    if payload.get("files"):
        local = _d._media.local_paths(_d.store.data_dir(_d.WIDGET_ID), payload["files"])
        if review and len(local) != len(payload["files"]):
            raise ValueError("unresolved attachment")
        paths += [p for p in local if p not in paths]
    return paths, None


def draft_part(target, text, cc, first, draft=None):
    """Include the selected draft revision and the actual reply recipients."""
    return target, {"text": text, "subject": target.get("subject"), "cc": cc, "first": first,
                    "draft": ((draft or {}).get("key"), (draft or {}).get("at"))}


FILES = "_files"                 # in the call his yes runs: the files as they were when he was asked, or one of the two below
NO_FILES, UNREAD = "none", "unread"


def files_asked(paths, named: int) -> str:
    """The files he is asked about, as `connectors/exit` will compare them. One that cannot be read now is written as such: it matches
    nothing later, so what he was not shown does not leave."""
    from connectors.messaging.store.media import attachment_ref
    if len(paths) < named:
        return UNREAD
    try:
        return attachment_ref(paths) if paths else NO_FILES
    except (OSError, ValueError):
        return UNREAD


def file_proof(payload, files) -> dict:
    """What the exit door compares the files of the order with. Nothing when he was not asked: he pressed Send himself."""
    asked = payload.get(FILES) or (payload.get("_delivery") or {}).get("files") or ""      # the first of them: when he was asked
    return {"file_ref": asked} if asked and (files or asked != NO_FILES) else {}


def delivery(parts, paths):
    """Fingerprint exactly what will be queued, including file names and bytes. Never put these values in a trace."""
    items = []
    for target, part in parts:
        if not target.get("platform") or not (target.get("to") or target.get("chatId")):
            raise ValueError("unresolved destination")
        address = {k: target.get(k) for k in ("platform", "to", "chatId", "contactId", "senderId", "messageId", "msgid")}
        address.update({k: target[k] for k in ("accountId", "references") if target.get(k)})
        body = part if isinstance(part, dict) else {"text": part, "subject": target.get("subject")}
        items.append((address, body.get("text"), body.get("subject"), body.get("cc"), body.get("first"), body.get("draft")))
    return fingerprint(items, paths)


def fingerprint(items, paths=()):
    """Bind the resolved order before adding volatile receipt and lane fields."""
    import hashlib
    import json
    from connectors.messaging.store.media import attachment_ref
    return {"order": hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest(),
            "files": attachment_ref(paths) if paths else ""}


def changed(payload, parts, paths):
    return mismatch(payload, delivery, parts, paths)


def mismatch(payload, proof, *args):
    if "_delivery" in payload and payload["_delivery"] != proof(*args):
        return {"ok": False, "error": "delivery_changed", "outcome": "not_run"}
    return None
