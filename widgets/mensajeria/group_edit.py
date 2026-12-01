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
        out["roles"] = [{"member": r.get("member"), "role": str(r.get("role") or "").strip().lower()}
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


def target(payload: dict) -> tuple[dict | None, dict, dict | None]:
    """`(his group, what changes — its people resolved —, None)`, or a refusal that names what is missing or what
    the platform does not do. Read before any question is asked and again when the act runs."""
    from widgets.messages import abilities
    from .actions.groups import _resolve_members
    from .actions.leave import _group_chats, resolve
    p = dict(payload or {})
    db = _d.load_db()
    if p.get("chatId"):                    # the group in front of him, by its id (the screen): never a twin by name
        found = [r for r in _group_chats(db, "") if str(r["chatId"]) == str(p["chatId"])]
        no = None if found else {"ok": False, "error": "edit_group: that chat is not one of his groups", "missing": "group"}
    else:
        found, no = resolve(db, {"groups": [p.get("group") or ""], "platform": p.get("platform") or p.get("channel") or ""})
    if not no and len(found) != 1:         # several groups bear that very name: ONE is edited, so which is asked
        from widgets.contract import ASKS_WHICH
        no = {"ok": False, **ASKS_WHICH, "error": f"{len(found)} of his groups are named «{found[0]['name']}»: which one?",
              "missing": "group", "candidates": [f"{r['name']} ({r['platform']})" for r in found[:6]]}
    if no:
        return None, {}, no
    group, want = found[0], _wanted(p)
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
        resolved, problems = _resolve_members(group["platform"], [r["member"] for r in want["roles"]], people)
        if problems or len(resolved) != len(want["roles"]):
            return None, {}, {"ok": False, "error": "the group is not changed until everyone is found: " + " | ".join(problems or ["?"])}
        want["roles"] = [{**m, "role": r["role"]} for m, r in zip(resolved, want["roles"])]
    since = not_admin_since(db, group["platform"], group["chatId"])
    if since is not None:                  # a known, dated fact: refused before it is queued, as that fact
        return None, {}, {"ok": False, "error": "not_admin", "since": since,
                          "message": _say("group_not_admin", "Only the admins of that group can change it, so nothing was changed.")}
    return group, want, None


def refusal(payload: dict) -> dict | None:
    """What `edit_group` would refuse, read before any question is asked."""
    return target(payload)[2]


def shown(payload: dict) -> dict:
    """The group as FOUND in his list, for the confirmation's blank."""
    group, _want, no = target(payload)
    return {} if no else {"group": group["name"]}


def _a_edit_group(action, payload) -> dict:
    group, want, no = target(payload)
    if no:
        return no
    db = _d.load_db()
    order = {"platform": group["platform"], "ref": _d._outbound.ref_for(payload) or _d._outbound.new_ref(), "op": "edit",
             "chatId": group["chatId"], "name": group["name"], "members": [], **{f"set_{k}": v for k, v in want.items()}}
    order["lane"] = _d._outbound.lane.passes("group", "", order)      # held → nothing is queued
    from widgets.messages import sent as _sent
    _sent.outbox_open(db, order["ref"], {"platform": group["platform"], "name": group["name"]}, "", kind="group")
    db.setdefault("pending_group", []).append(order)
    _d.store.save(_d.WIDGET_ID, db)
    return {"ok": True, "result": {"platform": group["platform"], "group": group["name"], "op": "edit",
                                   "changes": sorted(want), "ref": order["ref"], "detail": "asked of the app"},
            **_d.view_data()}
