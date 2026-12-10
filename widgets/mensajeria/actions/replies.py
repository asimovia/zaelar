"""A reply names its message by its stable id (V2-965, CRIT-K74/C23): one reading of every reply a call names
(`reply_parts`) for the act, its dry check, its one question (`replies_shown`) and the people it reaches (`who_of`).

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


def replies_shown(payload: dict) -> dict:
    """The blanks of a reply's ONE question (CRIT-T2b, V2-965): each person with the text that will reach them, and the
    channel — one line per reply, so a batch of three names three people and three texts. {} when a reply is not found
    (the door asks «which?» instead)."""
    from widgets.confirm_gate import SPOKEN_TEXT
    db = _d.load_db()
    parts, refused = reply_parts(db, payload)
    if refused is not None or not parts:
        return {}
    names = [who_of(db, t) for t, _x in parts]
    labels = list(dict.fromkeys(_d._outbound.label(str(t.get("platform") or "")) for t, _x in parts))
    one = [_say("reply_listed_one", "{who}: «{text}»", who=n, text=x[:SPOKEN_TEXT] + ("…" if len(x) > SPOKEN_TEXT else ""))
           for n, (_t, x) in zip(names, parts)]
    return {"who": ", ".join(dict.fromkeys(names)), "item": ", ".join(dict.fromkeys(names)),   # off screen too
            "channel": ", ".join(labels), "listed": "; ".join(one),
            "parts": str(len(parts)), **({"text": parts[0][1]} if len(parts) == 1 else {})}
