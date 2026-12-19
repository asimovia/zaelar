"""EDIT A GROUP OF HIS (V2-955 M5c): its name, its description, a member's role, its invite link revoked — ONE act,
`edit_group`, the same for the screen and for the voice, on the road every group act uses: an order on the group's
queue and lane, one outbox row, and the group's chat row echoed with the order's `ref` as its receipt.

What is offered is what the platform DECLARES (`connectors/catalog/<p>.json` → `abilities.group`: rename, describe,
link, and its list of roles), read by the one reader: no platform is named here, and a change the platform does not
declare is refused as a fact, never tried. A role is data (`roles: [{member, role}]`): the next role a platform gains is
a value in its list, not a field of this act. Who asks is decided by what cannot be taken back: only `revoke_link`
does (the old link dies) — a name, a description and a role are undone by the same act.

«He is not an admin» refuses only on a KNOWN, dated fact — his own row of the members page, read within the same
window as `can_write`. Unknown (the page not loaded, the list hidden, a platform that does not say which member he
is) never refuses: the order is sent and the platform's refusal comes back as a declared reason.

"""
from __future__ import annotations

import time



class _Data:
    """The card's data module, read when used: this file imports on its own, and a patch on `data` still governs."""
    def __getattr__(self, name):
        from . import data
        return getattr(data, name)


_d = _Data()

#: How many role changes one call may carry when the card's rule says nothing (`prefs.group_roles_max`): a slip of
#: the voice never fires fifty admin changes at a platform.
ROLES_MAX = 5
_NEEDS = {"name": "rename", "description": "describe", "revoke_link": "link"}


def _say(key: str, default: str, **kw) -> str:
    from widgets.say import say
    return say("mensajeria", key, default, **kw)


def _roles_max() -> int:
    try:
        import rules
        return max(1, int(rules.value(rules.path(widget="mensajeria"), "group_roles_max", ROLES_MAX) or ROLES_MAX))
    except Exception:  # noqa: BLE001 — unread: the declared default
        return ROLES_MAX


def _wanted(p: dict) -> dict:
    """What this call changes: only the keys it carries (an empty description clears it; an empty name is none)."""
    out = {}
    if str(p.get("name") or "").strip():
        out["name"] = " ".join(str(p["name"]).split())
    if "description" in p and p["description"] is not None:
        out["description"] = str(p["description"]).strip()
    roles = p.get("roles")
    if isinstance(roles, dict):
        roles = [roles]
    if isinstance(roles, list) and roles:
        out["roles"] = [{"member": r.get("member"), "id": str(r.get("id") or ""), "role": str(r.get("role") or "").strip().lower()}
                        for r in roles if isinstance(r, dict)]
    if p.get("revoke_link") is True:
        out["revoke_link"] = True
    return out


def not_admin_since(db: dict, platform: str, chat_id) -> float | None:
    """When the platform's page of this group's members last said that HE is in it and is not one of its admins —
    None when that is not known (no row of his held, or one older than the «may he write» window)."""
    row = (((db.get("chat_index") or {}).get(platform) or {}).get("rows") or {}).get(str(chat_id)) or {}
    mine = next((m for m in row.get("members") or [] if isinstance(m, dict) and m.get("me")), None)
    at = row.get("membersAt")
    if mine is None or mine.get("admin") or not isinstance(at, (int, float)):
        return None
    return float(at) if time.time() - float(at) <= _d._outbound.can_write_s() else None


def his_group(db: dict, p: dict) -> tuple[dict | None, dict | None]:
    """`(ONE group of his, None)` or `(None, refusal)` — the one way every group act names its group: by the name he
    said, and several groups bearing that very name are asked «which», never guessed. A caller that holds the row
    (the screen) pins WHICH with its own key `_chatId` beside the declared `group`: it must be one of HIS groups and
    agree with that name — an underscore key is outside the contract, so this is where a wrong one is refused."""
    from .actions.leave import _group_chats, _match, resolve
    said = str(p.get("group") or "").strip()
    if p.get("_chatId"):
        found = [r for r in _group_chats(db, "") if str(r["chatId"]) == str(p["_chatId"])]
        if not found or (said and not _match(found, said)):
            return None, {"ok": False, "error": "that chat is not the group named: nothing was changed", "missing": "group"}
        return found[0], None
    found, no = resolve(db, {"groups": [said], "platform": p.get("platform") or p.get("channel") or ""})
    if not no and len(found) != 1:
        from widgets.contract import ASKS_WHICH
        no = {"ok": False, **ASKS_WHICH, "error": f"{len(found)} of his groups are named «{found[0]['name']}»: which one?",
              "missing": "group", "candidates": [f"{r['name']} ({r['platform']})" for r in found[:6]]}
    return (None, no) if no else (found[0], None)


def _held(db: dict, group: dict, member_id: str) -> tuple[list[dict], list[str]]:
    """A member of THIS group as its members page holds them — never an id the page did not carry."""
    row = (((db.get("chat_index") or {}).get(group["platform"]) or {}).get("rows") or {}).get(str(group["chatId"])) or {}
    rows = [m for m in (row.get("members") or []) + ((row.get("membersFound") or {}).get("rows") or [])
            if isinstance(m, dict) and str(m.get("id")) == member_id]
    return ([{"to": str(m.get("phone") or m.get("handle") or member_id), "chatId": member_id,
              "name": str(m.get("name") or ""), "contactId": ""} for m in rows[:1]],
            [] if rows else [f"{member_id}: not on this group's members page"])


def refused_to_him(db: dict, group: dict, changes) -> dict | None:
    """The refusal when one of `changes` is what the platform DECLARES admin-only (`abilities.group.admin_only`) and
    he is KNOWN, by a dated fact, not to be an admin of that group. None otherwise: the platform answers."""
    from widgets.messages import abilities
    can = abilities.of(group["platform"]).get("group")
    only = (can.get("admin_only") if isinstance(can, dict) else None) or []
    since = not_admin_since(db, group["platform"], group["chatId"]) if set(changes) & set(only) else None
    if since is None:
        return None
    return {"ok": False, "error": "not_admin", "since": since,
            "message": _say("group_not_admin", "Only the admins of that group can change it, so nothing was changed.")}


def target(payload: dict) -> tuple[dict | None, dict, dict | None]:
    """`(his group, what changes — its people resolved —, None)`, or a refusal that names what is missing or what
    the platform does not do. Read before any question is asked and again when the act runs."""
    from widgets.messages import abilities
    from .actions.groups import _resolve_members
    p = dict(payload or {})
    db = _d.load_db()
    group, no = his_group(db, p)
    if no:
        return None, {}, no
    want = _wanted(p)
    if not want:
        return None, {}, {"ok": False, "error": "edit_group needs what to change: `name`, `description`, `roles` or "
                                                "`revoke_link`", "missing": "name"}
    can = abilities.of(group["platform"]).get("group")
    can = can if isinstance(can, dict) else {}
    lacks = [k for k in want if k != "roles" and not can.get(_NEEDS[k])]
    declared = [str(r) for r in can.get("roles") or []]
    if "roles" in want and (not declared or any(r["role"] not in declared for r in want["roles"])):
        lacks.append("roles")
    if lacks:
        return None, {}, {"ok": False, "error": "not_declared", "what": lacks, "roles": declared,
                          "message": _say("group_edit_not_possible", "That cannot be changed in a group there, so nothing was changed.")}
    if "roles" in want:
        if len(want["roles"]) > _roles_max():
            return None, {}, {"ok": False, "error": "too_many_roles", "max": _roles_max(),
                              "message": _say("group_roles_too_many", "That is too many role changes at once: at most {n}.", n=_roles_max())}
        people = {k: v for k, v in p.items() if k not in ("group", "name")}   # `group`/`name` are the GROUP's here
        resolved, problems = [], []
        for r in want["roles"]:            # a row of the group's own members page by its id (the screen), else by name
            got, no_one = _held(db, group, r["id"]) if r["id"] else _resolve_members(group["platform"], [r["member"]], people)
            resolved += got[:1]
            problems += no_one or ([] if got else [str(r["member"] or r["id"])])
        if problems:
            return None, {}, {"ok": False, "error": "the group is not changed until everyone is found: " + " | ".join(problems)}
        want["roles"] = [{**m, "role": r["role"]} for m, r in zip(resolved, want["roles"])]
    # Only what the platform declares admin-only is refused on HIS role (a name or a description is every member's
    # by default: the platform answers where a group restricts it) — and only on a known, dated fact.
    if (no := refused_to_him(db, group, want)):
        return None, {}, no
    return group, want, None


def refusal(payload: dict) -> dict | None:
    """What `edit_group` would refuse, read before any question is asked."""
    return target(payload)[2]


def shown(payload: dict) -> dict:
    """The group as FOUND in his list, for the confirmation's blank."""
    group, _want, no = target(payload)
    return {} if no else {"group": group["name"]}


def _a_edit_group(action, payload) -> dict:
    from .actions.replies import fingerprint, mismatch
    group, want, no = target(payload)
    if no or (no := mismatch(payload, fingerprint, (group, want))):
        return no
    db = _d.load_db()
    # ONE order per change, each with its own receipt: what the platform took is confirmed and what it refused is
    # said as exactly that, never «the group was not changed» over a name that did change.
    changes = [(k, v) for k, v in want.items() if k != "roles"] + [("roles", [r]) for r in want.get("roles") or []]
    first, orders = _d._outbound.ref_for(payload), []
    for k, v in changes:
        order = {"platform": group["platform"], "ref": (first if not orders and first else _d._outbound.new_ref()), "op": "edit",
                 "chatId": group["chatId"], "name": group["name"], "members": [], "change": k, f"set_{k}": v}
        order["lane"] = _d._outbound.lane.passes("group", "", order)      # held → nothing is queued
        orders.append(order)
    from widgets.messages import sent as _sent
    for order in orders:
        _sent.outbox_open(db, order["ref"], {"platform": group["platform"], "chatId": group["chatId"], "name": group["name"]}, "", kind="group")
        db.setdefault("pending_group", []).append(order)
    if want.get("revoke_link"):            # the link he was shown is dead from his order on: it leaves the screen now
        from connectors.messaging import link_box
        link_box.drop(group["platform"], group["chatId"])
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"platform": group["platform"], "group": group["name"], "op": "edit",
                                   "changes": [o["change"] for o in orders], "ref": orders[0]["ref"],
                                   "refs": [o["ref"] for o in orders], "detail": "asked of the app, one order per change"},
            **_d.view_data()}
