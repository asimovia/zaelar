"""inbox_read.py — what the INBOX tells the brain: a summary that rides the prompt, and an answer to a question.

Two seams, both optional contracts the reader already looks for, and this widget published NEITHER. Measured
2026-09-15 with ten real messages sitting in the store: `refs.prompt_digest("mensajeria")` returned 0 characters
and so did `nucleo/flash/widget_read.read`. So «¿me ha escrito alguien?», «¿qué quería Marta?», «¿tengo algo
urgente?» reached the model with an EMPTY block — and an empty block answers "no", confidently, about messages
that are on screen. The agenda and the directory had a poor answer; this one had none at all, which is the same
failure with the volume turned up.

  · `prompt_digest()` — the always-on summary, for the turns where the card is open. Bounded and shallow: who
    wrote, on which platform, one line of what they said. It rides EVERY turn, so it carries no addresses and no
    identifiers, the same rule `contactos` follows.
  · `read_query(question)` — the messages the question is ABOUT, searched across the whole inbox. Fuller,
    because it was asked for.

Written as its own module because `data.py` is a hundred lines under the architecture ratchet's ceiling for an
unlisted file, and a seam is not a reason to spend that margin.
"""
from __future__ import annotations

import re
import time
import unicodedata as _ud
import logging

logger = logging.getLogger("zaelar.mensajeria.inbox")

_MAX_DIGEST_ROWS = 10        # the summary is a glance: who is waiting, not the inbox
_MAX_ANSWER_ROWS = 8
_MAX_BODY_DIGEST = 90
_MAX_BODY_ANSWER = 300

#: Scaffolding, not subject. A question is mostly this, and matching on it returns the whole inbox — which is
#: what the summary already is, and the reason this door exists.
_STOP = {
    "que", "qué", "quien", "quién", "cual", "cuál", "cuando", "cuándo", "donde", "dónde", "como", "cómo",
    "mensaje", "mensajes", "correo", "correos", "email", "emails", "chat", "chats", "bandeja", "escrito",
    "escribio", "escribió", "dijo", "dice", "dicho", "hay", "tengo", "tienes", "algo", "alguien", "algun",
    "algún", "alguna", "nuevo", "nueva", "nuevos", "nuevas", "sin", "leer", "leido", "leído", "ultimo",
    "último", "ultima", "última", "del", "de", "la", "el", "los", "las", "un", "una", "y", "o", "con", "para",
    "por", "en", "a", "al", "mi", "me", "se", "lo", "su", "sobre", "acerca", "dime", "dame", "muestra",
    "message", "messages", "mail", "inbox", "unread", "new", "any", "anyone", "anybody", "something",
    "what", "who", "whom", "when", "where", "which", "how", "the", "a", "an", "is", "are", "was", "were",
    "do", "does", "did", "have", "has", "had", "i", "my", "of", "on", "at", "in", "for", "with", "and", "or",
    "about", "tell", "show", "give", "said", "says", "say", "from", "there", "read", "latest", "last",
    # What the model asks the card ABOUT a message, never what the message is about. Every email body starts with
    # «[Asunto: …]», so «asunto» alone matched the whole inbox (demo pass 59, E1).
    "asunto", "remitente", "fecha", "cuantos", "cuántos", "total", "subject", "sender", "date", "many", "check",
    "send", "sent",
}


def _norm(s) -> str:
    s = _ud.normalize("NFKD", str(s or "").lower())
    return "".join(c for c in s if not _ud.combining(c))


def _terms(question: str) -> list[str]:
    words = [w for w in re.split(r"[^\wÁÉÍÓÚÜÑáéíóúüñ@.]+", _norm(question)) if len(w) > 2]
    return [w for w in dict.fromkeys(words) if w not in _STOP][:8]


def _items() -> list[dict]:
    """The same list the card shows — muted channels already dropped, `highlight` already computed. Asking
    `data` for it rather than reading the store is what keeps what the brain says and what the screen shows
    from being two different inboxes."""
    try:
        from . import data as _data
        items = list(_data._visible_items(_data.load_db()) or [])
    except Exception:                                    # noqa: BLE001 — a broken inbox tells nothing
        return []
    from widgets.chat_names import sender_of
    # His card's name for each sender, the one the card shows: the platform's name stays in `senderName` to be found by.
    return [{**it, "senderName": it.get("senderName") or it.get("from"), "from": sender_of(it)}
            if isinstance(it, dict) else it for it in items]


def _who(it: dict) -> str:
    from nucleo import untrusted as _u          # V2-778 F4-32: a sender's name and a group's are a stranger's strings
    who = _u.neutralize(str(it.get("from") or it.get("senderName") or it.get("senderId") or "alguien"))
    if it.get("isGroup") and it.get("group"):
        who += f" (grupo «{_u.neutralize(str(it['group'])[:40])}»)"
    return who


def _when(it: dict) -> str:
    try:
        ts = float(it.get("ts") or 0)
    except (TypeError, ValueError):
        return ""
    if not ts:
        return ""
    mins = max(0, int((time.time() - ts) / 60))
    if mins < 60:
        return f"hace {mins} min"
    if mins < 60 * 36:
        return f"hace {mins // 60} h"
    return time.strftime("%d/%m", time.localtime(ts))


def _row(it: dict, body_cap: int) -> str:
    bits = [str(it.get("platform") or "?"), _who(it)]
    when = _when(it)
    if when:
        bits.append(when)
    if str(it.get("urgencia") or "") in ("alta", "urgente"):
        bits.append("URGENTE")
    if it.get("mediaType"):
        bits.append(str(it["mediaType"]))
    head = " · ".join(bits)
    body = re.sub(r"\s+", " ", str(it.get("body") or "")).strip()[:body_cap]
    if not body:
        return f"· {head}"
    from nucleo import untrusted as _u          # V2-778 F4-32: what a stranger wrote is fenced as DATA
    return f"· {head}: {_u.inline(body)}"


_SENT_WINDOW_S = 30 * 60
_MAX_SENT_ROWS = 3


def _sent_lately() -> list[str]:
    """What this card SENT in the last half hour, newest first — and what is still waiting to leave.

    Demo pass 2026-09-28 (full18 C5b): the Telegram to Rowan went out, the next turn said «let me just send that
    to Rowan first»: nothing the model reads said it had been sent (the digest is the inbox, and the inbox is what
    came IN). A send is a fact of this card like any message waiting."""
    try:
        from . import data as _data
        db = _data.load_db()
    except Exception:  # noqa: BLE001
        return []
    now, rows = time.time(), []
    for k, th in (db.get("threads") or {}).items():
        if not isinstance(th, dict):
            continue
        plat = str(k).split("|", 1)[0]
        for m in th.get("msgs") or []:
            try:
                ts = float(m.get("ts") or 0)
            except (TypeError, ValueError):
                continue
            if m.get("dir") == "out" and now - ts <= _SENT_WINDOW_S:
                rows.append((ts, f"· ENVIADO por {plat} a {th.get('name') or '?'} ({_when({'ts': ts})}): "
                                 f"«{sent_excerpt(m.get('body'))}»"))
    out = [r for _ts, r in sorted(rows, key=lambda t: -t[0])[:_MAX_SENT_ROWS]]
    for o in [o for o in (db.get("pending_send") or []) if not o.get("scheduled")][:_MAX_SENT_ROWS]:
        out.append(f"· SALIENDO ahora por {o.get('platform')} a {o.get('name') or o.get('to')}: "
                   f"«{str(o.get('text') or '')[:_MAX_BODY_DIGEST]}» (en camino, AÚN NO ha salido: lo que lleve "
                   "al salir todavía no consta — no lo envíes otra vez)")
    return out


#: V2-807 T-12 — what a sent line carries of the body: its head AND its tail, because what is asked about what left
#: is as often its end (the signature, a phone, a link) as its start. Bounded: it rides every turn for half an hour.
_SENT_HEAD, _SENT_TAIL = 220, 200


def sent_excerpt(body) -> str:
    text = " ".join(str(body or "").split())
    if len(text) <= _SENT_HEAD + _SENT_TAIL + 5:
        return text
    return f"{text[:_SENT_HEAD]} … {text[-_SENT_TAIL:]}"


def sent_facts() -> list[str]:
    """V2-807 T-12 — what LEFT (the record: the body as the connector sent it, signature included) and what is still
    leaving, for every turn whichever cards are open (`data.recent_facts` → `nucleo/pending_work.fact_lines`). A
    statement about what was sent is read from here, not from the conversation that wrote it."""
    sent = _sent_lately()
    return ["LO QUE SALIÓ (registro del envío, tal cual):"] + sent if sent else []


def _held_lines() -> list[str]:
    """Drafts waiting for his word and sends scheduled for later (V2-800): rows of this card the brain must see,
    or «send it» resolves to nothing and «cancel the one for tonight» to nobody."""
    try:
        from . import data as _data
        from widgets.messages import held as _held
        return _held.prompt_lines(_data.load_db(), drafts=False)   # a held draft is a pending-work row (V2-807 T-10)
    except Exception as e:  # noqa: BLE001
        logger.info(f"held lines unreadable: {e}")
        return []


def _found_lately() -> list[str]:
    """The mail the last archive search found, as a line the model can act on (demo pass 62, E2: «open it» after
    «did inworld send me something?» came back as «nothing to open» — the receipt's conversation was on the card,
    just not in the inbox list)."""
    try:
        from . import data as _data
        lf = _data.last_found(_data.load_db())
    except Exception:  # noqa: BLE001
        return []
    if not lf:
        return []
    what = f"«{lf.get('subject')}» de {lf.get('name')}" if lf.get("subject") else f"el correo de {lf.get('name')}"
    return [f"LO ÚLTIMO QUE ENCONTRASTE EN EL ARCHIVO: {what} — está en este widget aunque no salga en la bandeja; "
            "«ábrelo» es `open` sin nada (abre ESE), y reenviarlo o marcarlo actúan sobre él."]


def prompt_digest() -> str:
    """Who is waiting, in one glance — and what the card just sent. "" when there is neither: an empty inbox has
    nothing to say, and saying «no tienes mensajes» from here would be this module asserting something the reader
    should infer."""
    items = _items()
    tail = _held_lines() + _found_lately()   # what left rides every turn (`sent_facts`, V2-807 T-12), not only here
    if not items:
        return "\n".join(tail)
    plats: dict = {}
    for it in items:
        plats[str(it.get("platform") or "?")] = plats.get(str(it.get("platform") or "?"), 0) + 1
    from nucleo import untrusted as _u
    head = (f"BANDEJA: {len(items)} mensaje{'s' if len(items) != 1 else ''} sin atender ("
            + ", ".join(f"{n} de {p}" for p, n in sorted(plats.items(), key=lambda t: -t[1])) + "). "
            "Es un RESUMEN de los más recientes: si preguntan por uno que no esté aquí, búscalo, no lo niegues. "
            + _u.NOTE)
    rows = [_row(it, _MAX_BODY_DIGEST) for it in items[:_MAX_DIGEST_ROWS]]
    if len(items) > _MAX_DIGEST_ROWS:
        rows.append(f"· … y {len(items) - _MAX_DIGEST_ROWS} más (el widget los enseña todos).")
    rows += tail
    return "\n".join([head] + rows)


def _follow_the_platforms() -> None:
    """A question about his messages refreshes the platforms' chat lists the way showing the card does
    (`chatlist.refresh`, bounded): this answer reads what is stored, the next one reads what the platform says."""
    from . import data as _d
    try:
        db = _d.load_db()
        if _d._chatlist.refresh(db):
            _d.store.save(_d.WIDGET_ID, db)
    except Exception as e:  # noqa: BLE001 — a read never fails for a refresh it could not queue
        logger.warning(f"chat list refresh on read: {type(e).__name__}")


def read_query(question: str) -> str:
    """The messages this question is about — and, when it is about a PERSON, how this card would reach him.

    The card SENDS through the contact directory (`outbound.py` → `widgets/directory.py`), so a question put to it
    about a recipient is answered from that same directory. Demo pass 2026-09-28, C5: «send rowan a telegram with
    the new time» → the model asked this card «is there a contact called Rowan? does he have Telegram?», got only
    the inbox, answered «I can't find any contact named Rowan», and a worker spent a minute sending what `send_to`
    would have sent at once. The card's reading and the card's action now see the same people.

    V2-807 T-13 — and it answers from what the SCREEN holds: with a draft or one mail open, that object is the answer
    and the inbox is not searched (a keyword hit on filler words answered about a stranger's mail, live)."""
    _follow_the_platforms()
    shown = on_screen(question)
    if shown:
        return shown
    inbox = _inbox_answer(question)
    listed = _list_answer(question)
    try:
        from widgets import directory as _directory       # the layer every outbound door asks — never a widget
        people = _directory.reachable(question)
    except Exception:  # noqa: BLE001
        people = ""
    # The inbox is the newest 30; the ARCHIVE is everything, and what it never indexed is asked of the real
    # mailbox (demo pass 30, E1: «did inworld send me something?» → the receipt was the 34th unread, and the
    # answer was «nothing from Inworld»). Asked when the inbox found nothing, AND when the question names a word no
    # message in the inbox carries: demo pass 59 (E1) matched four unrelated mails on a filler word, the archive was
    # never asked, and the answer was «nothing from Inworld» with the receipt sitting in it.
    past = ""
    if not inbox or _unexplained(question):
        try:
            from . import views as _views
            past = _views.read_query_answer(question)
        except Exception:  # noqa: BLE001
            past = ""
    return "\n\n".join(x for x in (listed, people, inbox, past) if x)


def _list_answer(question: str) -> str:
    """The open group (who is in it, what it holds) and the chats of his real LIST the question names — a group the
    app just created is there before any message is (measured 2026-11-22: a read that only saw the inbox concluded
    a created group had failed)."""
    try:
        from . import data as _data, chatlist as _cl, groups as _gr
        db = _data.load_db()
        active = db.get("active_chat")
        g = _gr.model(db, active, _data._thread_view(db, active, []), _data._thread_meta(db, active)) if active else None
        lines = _cl.answer(db, _terms(question), _norm)
    except Exception as e:  # noqa: BLE001 — an unreadable list falls back to the inbox
        logger.info(f"chat list unreadable for a read: {e}")
        return ""
    head = [_gr.describe(g)] if g else []
    from . import picker
    if (new := picker.describe(picker.face(db))):       # «Nuevo chat» open: that it is, how many — never its rows
        head.append(new)
    if lines:
        head.append("EN SU LISTA DE CHATS (lo que WhatsApp o Telegram dicen que tiene la cuenta):")
    return "\n".join(head + lines)


#: How much of the open object a read hands over: the whole of a normal mail, bounded.
_MAX_OPEN_BODY = 3000


def on_screen(question: str = "") -> str:
    """The object the card's screen holds — the open draft, or the one mail open — as the record, or "" when the
    screen holds a list. `question` is not read: what is on screen is the answer whatever words asked for it."""
    try:
        from . import data as _data, mailbox as _mbx
        db = _data.load_db()
        v = _mbx.view(db)
    except Exception as e:  # noqa: BLE001 — an unreadable screen falls back to the inbox search
        logger.info(f"on_screen unreadable: {e}")
        return ""
    from nucleo import untrusted as _u
    if v.get("draft"):
        d = (db.get("drafts") or {}).get(v["draft"]) or {}
        t = d.get("target") or {}
        from widgets.chat_names import name_of
        who = name_of(t.get("platform"), t.get("chatId") or t.get("to"), t.get("name") or "") or t.get("to") or "?"
        to = f" <{t.get('to')}>" if t.get("to") and t.get("to") != who else ""
        return (f"EN PANTALLA está el BORRADOR que él está revisando (esto es el registro; aún NO se ha enviado): "
                f"para {who}{to} por {t.get('platform') or '?'}" + (f", asunto «{t['subject']}»" if t.get("subject") else "")
                + f":\n{str(d.get('text') or '')[:_MAX_OPEN_BODY]}")
    msg = (v.get("open") or {}).get("msg") if isinstance(v.get("open"), dict) else None
    if isinstance(msg, dict) and not msg.get("error"):
        return (f"EN PANTALLA está ESTE correo (esto es el registro) {_u.NOTE}\nDe: {_u.neutralize(str(msg.get('fromName') or msg.get('from') or '?'))}"
                f" · Asunto: «{_u.neutralize(str(msg.get('subject') or ''))}»\n"
                f"{_u.inline(str(msg.get('body') or '')[:_MAX_OPEN_BODY])}")
    return ""


def _inbox_answer(question: str) -> str:
    """The messages this question is about. "" when it names nothing findable — which falls through to the
    digest, and `compose_system` then says out loud that a summary is not a record."""
    terms = _terms(question)
    if not terms:
        return ""
    items = _items()
    if not items:
        return ""
    scored = []
    for it in items:
        hay = _norm(" ".join(str(it.get(k) or "") for k in
                             ("from", "senderName", "group", "body", "platform", "motivo")))
        hits = sum(1 for t in terms if t in hay)
        if hits:
            scored.append((hits, -float(it.get("ts") or 0), it))
    if not scored:
        return ""
    scored.sort(key=lambda t: (-t[0], t[1]))
    rows = [_row(t[2], _MAX_BODY_ANSWER) for t in scored[:_MAX_ANSWER_ROWS]]
    head = ("El mensaje por el que se pregunta (esto SÍ es el registro):" if len(scored) == 1 else
            f"{len(scored)} mensajes de la bandeja encajan con lo que se pregunta"
            + (f" — los {len(rows)} más recientes:" if len(scored) > len(rows) else ":"))
    from nucleo import untrusted as _u
    return "\n".join([head + " " + _u.NOTE] + rows)


def _unexplained(question: str) -> list[str]:
    """The question's words that no message in the inbox carries — a sender or subject the inbox cannot speak to,
    so a hit on the other words is not an answer about it."""
    terms = _terms(question)
    if not terms:
        return []
    hay = [_norm(" ".join(str(it.get(k) or "") for k in ("from", "senderName", "group", "body", "platform", "motivo")))
           for it in _items()]
    return [t for t in terms if not any(t in h for h in hay)]
