"""Messaging actions that change HOW the card behaves or what it holds: create_group, hide/unhide, the
notification policy, the email signature and how long media stays on the device.

Every module-level name of `data` is read through it (`_d.<name>`), so a patch on `data` still governs every call.
"""
from __future__ import annotations

from .. import data as _d
from .replies import file_proof, fingerprint, mismatch
from ..words import say as _say


# CREATE A GROUP («crea un grupo con Ana y Luis que se llame Viaje»). Every member resolves through the same
# door a send does — one unresolved or ambiguous person and nothing is created, with the reason: a group with
# the wrong person in it is a message to the wrong person.
_GROUP_PLATFORMS = ("whatsapp", "telegram")


def _directory():
    from widgets import directory
    return directory


def _by_id(members: list, payload: dict) -> list:
    """The members as the directory holds them (V2-854 F4): an entry that IS a contact's id is that row, and a
    contacts GROUP's id (`kind: group`, or `group` in the payload) is its members' rows — a group mirrored from the
    contacts card names its people by id, and re-reading their names makes a namesake refuse the whole group. Any
    other entry stays the name he said, resolved by the send's door as before."""
    try:
        rows = {str(c.get("id") or ""): c for c in _directory()._contacts() if c.get("id")}
    except Exception:  # noqa: BLE001 — no directory: names only, as before
        rows = {}
    want = list(members) + ([payload["group"]] if payload.get("group") else [])
    out: list = []
    for who in want:
        c = rows.get(str(who).strip()) if not isinstance(who, dict) else None
        if c is None:
            out.append(who)
        elif str(c.get("kind") or "") == "group" and c.get("members"):
            out += [rows[str(m)] for m in c["members"] if str(m) in rows]
        else:
            out.append(c)
    seen, uniq = set(), []
    for w in out:
        k = str(w.get("id")) if isinstance(w, dict) else f"name:{w}"
        if k not in seen:
            seen.add(k)
            uniq.append(w)
    return uniq


def _members_said(payload: dict) -> list:
    """His people, one per item: a list, or a text naming several (his answer to «with whom?» is one item)."""
    members = payload.get("members") or payload.get("contacts") or []
    return [m.strip() if isinstance(m, str) else m for x in ([members] if isinstance(members, str) else members)
            for m in (x.replace(" y ", ",").replace(" and ", ",").split(",") if isinstance(x, str) else [x])
            if not isinstance(m, str) or m.strip()]


def _resolve_members(platform: str, members: list, payload: dict) -> tuple[list[dict], list[str]]:
    """Each person as this platform reaches them (`{to, chatId, name, contactId}`), by the one contact search — and
    the ones it cannot reach, named. The same for creating a group and for changing who is in one."""
    resolved, problems = [], []
    for who in _by_id(members, payload)[:50]:
        if isinstance(who, dict):         # a directory row named by its id: its own channel, never its name again
            ch = _directory().channel_for(who, platform)
            if ch:
                resolved.append({"to": str(ch.get("handle") or ch.get("chatId") or ""), "chatId": str(ch.get("chatId") or ""),
                                 "name": str(who.get("name") or ""), "contactId": str(who.get("id") or "")})
            else:
                problems.append(f"{who.get('name') or who.get('id')}: no tengo su {platform}")
            continue
        t = _d._outbound.resolve_target({"contact": who, "channel": platform, "text": "·"})
        if t.get("ok"):
            resolved.append({"to": t.get("to"), "chatId": t.get("chatId"), "name": t.get("name"),
                             "contactId": t.get("contactId") or ""})
        else:
            problems.append(f"{who}: {t.get('error')}")
    return resolved, problems


def creation(payload) -> dict:
    raw = str(payload.get("platform") or payload.get("channel") or "").strip().lower()
    platform = _d._PLAT_ALIASES.get(raw, raw)
    name = str(payload.get("name") or payload.get("title") or "").strip()
    members = _members_said(payload)
    if platform not in _GROUP_PLATFORMS:
        return {"ok": False, "error": "create_group necesita `platform`: 'whatsapp' o 'telegram'", "missing": "platform"}
    if not name or not (members or payload.get("group")):
        return {"ok": False, "error": "create_group necesita `name` (cómo se llama el grupo) y `members` "
                                      "(los nombres de las personas)", "missing": "name" if not name else "members"}
    resolved, problems = _resolve_members(platform, members, payload)
    if problems:
        return {"ok": False, "error": "no creo el grupo hasta tener a todos: " + " | ".join(problems)}
    from .. import groups as _model
    if (over := _model.over_limit(platform, len(resolved) + 1)):        # he is one of them
        return over
    return {"platform": platform, "name": name, "members": resolved, "text": str(payload.get("text") or "").strip(),
            "attachments": _d._media.local_paths(_d.store.data_dir(_d.WIDGET_ID), payload.get("files"))}


def _a_create_group(action, payload) -> dict:
    order = creation(payload)
    if order.get("ok") is False:
        return order
    if no := mismatch(payload, fingerprint, order, order["attachments"]):
        return no
    if proof := file_proof(payload, order["attachments"]):
        order["_file_ref"] = proof["file_ref"]
    platform, name, resolved = order["platform"], order["name"], order["members"]
    db = _d.load_db()
    order["ref"] = _d._outbound.ref_for(payload) or _d._outbound.new_ref()
    order["lane"] = _d._outbound.lane.passes("group", "", order)      # held → nothing is queued
    from widgets.messages import sent as _sent    # the order's receipt: its outbox row, settled by the connector (V2-919 M3)
    _sent.outbox_open(db, order["ref"], {"platform": platform, "name": name}, order["text"], kind="group")
    from .. import picker
    if payload.get("_open") and picker.state(db):     # ordered from «Nuevo grupo»: its echo lands him in the group
        db["picker"]["creating"] = order["ref"]
    db.setdefault("pending_group", []).append(order)
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"platform": platform, "name": name, "members": [m["name"] for m in resolved],
                                   "ref": order["ref"], "detail": "pedido a la app; aparecerá en la lista de chats"},
            **_d.view_data()}


def _members_target(payload: dict) -> tuple[dict | None, list[dict], dict | None]:
    """`(his group, its people as the platform reaches them, None)`, or a refusal naming what is missing: the group by
    the same search leaving one uses (one group, found in his list), the people by the same search creating one uses."""
    from ..group_edit import _held, his_group
    p = dict(payload or {})
    db = _d.load_db()
    group, no = his_group(db, {**p, "group": p.get("group") or p.get("name") or ""})
    if no:
        return None, [], no
    members, ids = _members_said(p), [str(i) for i in p.get("_member_ids") or []]     # the caller's own key
    if not members and not ids:
        return None, [], {"ok": False, "error": "necesito `members`: los nombres de las personas", "missing": "members"}
    people = {k: v for k, v in p.items() if k != "group"}   # here `group` is HIS group, never a directory group
    resolved, problems = _resolve_members(group["platform"], members, people) if members else ([], [])
    for i in ids:                          # rows of the group's own members page, by their id (the screen)
        got, no_one = _held(db, group, i)
        resolved, problems = resolved + got, problems + no_one
    if problems:
        return None, [], {"ok": False, "error": "no cambio el grupo hasta tener a todos: " + " | ".join(problems)}
    return group, resolved, None


def members_refusal(payload: dict) -> dict | None:
    """What `add_to_group` / `remove_from_group` would refuse, read before any question is asked."""
    return _members_target(payload)[2]


def members_shown(payload: dict) -> dict:
    """The group as FOUND in his list and the people as found, for the confirmation's blanks."""
    group, resolved, no = _members_target(payload)
    return {} if no else {"group": group["name"], "members": ", ".join(m["name"] for m in resolved if m.get("name"))}


def _a_group_members(action, payload) -> dict:
    """Add people to one of his groups, or remove them (as its administrator): the same order as creating one — the
    group's own queue and lane, one outbox row, the group's chat row echoed with the order's `ref` as its receipt."""
    group, resolved, no = _members_target(payload)
    if no or (no := mismatch(payload, fingerprint, (group, resolved))):
        return no
    db = _d.load_db()
    from .. import group_edit, groups as _model
    op = str(action).split("_", 1)[0]                  # add_to_group → add
    if (no := group_edit.refused_to_him(db, group, [op])) or (op == "add" and (no := _model.over_limit(
            group["platform"], ((_model._row(db, group["platform"], group["chatId"]) or {}).get("membersTotal") or 0) + len(resolved)))):
        return no
    order = {"platform": group["platform"], "ref": _d._outbound.ref_for(payload) or _d._outbound.new_ref(), "op": op,
             "chatId": group["chatId"], "name": group["name"], "members": resolved}
    order["lane"] = _d._outbound.lane.passes("group", "", order)      # held → nothing is queued
    from widgets.messages import sent as _sent
    _sent.outbox_open(db, order["ref"], {"platform": group["platform"], "chatId": group["chatId"], "name": group["name"]}, "", kind="group")
    db.setdefault("pending_group", []).append(order)
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"platform": group["platform"], "group": group["name"], "op": order["op"],
                                   "members": [m["name"] for m in resolved], "ref": order["ref"],
                                   "detail": "pedido a la app"}, **_d.view_data()}


# How long downloaded media stays on this device (media.py): «guarda las fotos 30 días», or Ajustes.
def _a_set_media_days(action, payload) -> dict:
    from widgets.messages import media as _media
    db = _d.load_db()
    raw = payload.get("days")
    if str(raw).strip().lower() in ("siempre", "always", "forever", "never"):
        raw = 0
    d = _media.set_days(db, raw)
    if d is None:
        return {"ok": False,
                "error": "days tiene que ser 7, 14, 30, 90 o 0 (0 = guardar siempre)", **_d.view_data()}
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"media_days": d}, **_d.view_data()}


# The EMAIL SIGNATURE (V2-611): only the config; the connector appends it once at real send time
# (`_drain_replies`). One more field on the same `config/connectors.py` "email" entry the connect wizard writes.
def _a_set_signature(action, payload) -> dict:
    lines = payload.get("lines")
    if not isinstance(lines, list):
        return {"ok": False, "error": "bad_lines", "message": _say("signature_lines", "Give me the signature's lines.")}
    lines = [str(x).strip()[:200] for x in lines[:10]]
    while lines and not lines[-1]:
        lines.pop()
    from config import connectors as _conn_store
    _conn_store.set("email", {"signature_lines": lines})
    return {"ok": True, "lines": lines}


def _a_set_signature_line(action, payload) -> dict:
    try:
        i = int(payload.get("line"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "bad_line", "message": _say("signature_which_line", "Tell me which line number (1, 2, 3…).")}
    if not 1 <= i <= 10:
        return {"ok": False, "error": "bad_line", "message": _say("signature_max", "A signature takes up to 10 lines.")}
    text = str(payload.get("text") or "").strip()[:200]
    from config import connectors as _conn_store
    # RAW positional read, never `connectors.email.config.signature_lines()`: that reader drops blank lines, so
    # addressing "line N" would collapse a blank middle line and the next dictated line would overwrite the wrong one.
    raw = _conn_store.get("email").get("signature_lines")
    lines = [str(x) for x in raw] if isinstance(raw, list) else []
    while len(lines) < i:
        lines.append("")
    lines[i - 1] = text
    while lines and not lines[-1]:
        lines.pop()
    _conn_store.set("email", {"signature_lines": lines})
    return {"ok": True, "line": i, "lines": lines}


def _a_clear_signature(action, payload) -> dict:
    from config import connectors as _conn_store
    _conn_store.set("email", {"signature_lines": []})
    return {"ok": True, "lines": []}


# Mute a channel (V2-965): the chat by its STABLE id — `platform` + `chatId` (as `read`, `rows.list` and the chat list
# return it) — or, with neither, the conversation OPEN. Never a position.
def hide_target(db: dict, payload: dict) -> tuple | None:
    """`(platform, chatId, name)` of the chat `hide`/`readchat` names (`platform` + `chatId`, a composite `platform|chatId`,
    or the one open); None when it names no single chat he has."""
    from widgets.messages import rowid
    got = rowid.chat_of(payload, db)
    if not got:
        return None
    plat, cid = got
    th = (db.get("threads") or {}).get(f"{plat}|{cid}")
    row = _d._chatlist.row(db, plat, cid)
    pending = next((it for it in db.get("items") or [] if (it.get("platform"), str(it.get("chatId"))) == (plat, cid)), None)
    active = db.get("active_chat") or {}
    if th is None and row is None and pending is None and (active.get("platform"), str(active.get("chatId"))) != (plat, cid):
        return None                    # an id that names no chat he has: never a write in his app on it
    return plat, cid, str((th or {}).get("name") or (row or {}).get("name") or (pending or {}).get("group")
                          or (pending or {}).get("from") or "")


def _a_hide(action, payload) -> dict:
    db = _d.load_db()
    target = hide_target(db, payload)
    if not target or not target[0] or target[1] is None:
        from widgets.contract import ASKS_WHICH
        return {"ok": False, **ASKS_WHICH, "error": "which chat: its platform and chatId", **_d.view_data()}
    platform, chat_id, group = target
    key = (platform, str(chat_id))
    muted = db.get("muted_channels", [])
    if not any((m.get("platform"), str(m.get("chatId"))) == key for m in muted):
        muted.append({"platform": platform, "chatId": chat_id, "group": group})
        db["muted_channels"] = muted
    db["items"] = [it for it in db.get("items", []) if (it.get("platform"), str(it.get("chatId"))) != key]
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"will": "hide", "chat": group, "platform": platform}, **_d.view_data()}


# Per-connector NOTIFICATION POLICY (V2-532): which messages surface proactively (never|direct|important|all) and
# whether a surfaced batch may be SPOKEN («Telegram solo mensajes directos»; muting a group is `hide`). The logic
# lives once in `.policy`, the same one notify.surface consults.
def _a_set_notify(action, payload) -> dict:
    platform = payload.get("platform")
    if platform not in _d._platforms():
        return {"ok": False, "error": f"platform must be one of {_d._platforms()}"}
    from widgets.messages.policy import set_policy
    db = _d.load_db()
    try:
        pol = set_policy(db, platform, notify=payload.get("notify"), speak=payload.get("speak"),
                         highlight=payload.get("highlight"), interrupt_min=payload.get("interrupt_min"))
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "platform": platform, "policy": pol, **_d.view_data()}


def _a_unhide(action, payload) -> dict:
    platform = payload.get("platform")
    chat_id = payload.get("chatId")
    if platform and chat_id is not None:
        db = _d.load_db()
        key = (platform, str(chat_id))
        db["muted_channels"] = [m for m in db.get("muted_channels", [])
                                 if (m.get("platform"), str(m.get("chatId"))) != key]
        _d.store.save(_d.WIDGET_ID, db)
    return _d.view_data()
