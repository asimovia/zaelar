# Contacts (V2-541): a single isolated directory for people, places and companies.
# Groups, parent links and favorites belong to those rows, never parallel per-kind lists.
import re
import time

from .. import store
from . import gcontacts, gmerge
from . import channels, model
from . import groups as _groups

# A QUESTION about somebody is answered from the RECORD (`lookup.py`, V2-704), not from the digest; re-exported
# because `read_query` is the seam `widgets/read.py` looks for on every widget's `data.py`.
from .lookup import read_query  # noqa: F401,E402 — re-export

WIDGET_ID = "contactos"

# Store schema version (lazy migration on read — see store.load). Bump when the shape changes.
#   1 → 2 (V2-715): `phones` / `emails`, several per contact with a free label. `phone` / `email` stay as the
#   PRIMARY, kept in step by `model.normalize`, for the readers outside this widget.
#   2 → 3 (V2-849): `aliases` (his words for the person) and `relation` (who they are to him), via `normalize`.
#   3 → 4 (V2-854): the `groups` collection (rows with an id; the declared natives seeded, every label a contact
#   carries made a group of his) — `groups.sync`, idempotent, also run on every load.
#   4 → 5: one person is one row — the rows already stored that share a phone, an address or an account are folded
#   (`identity.unify`); the folded rows are kept in `merged` (an undo, and their ids keep answering).
#   5 → 6: imported rosters need an explicit complete read before their count is trustworthy.
DB_VERSION = 6


def _seed() -> dict:
    # Built fresh on every call: a shallow-copied module-level seed would be mutated by a later append (V2-366).
    return {"contacts": [], "next_id": 1}


def _migrate(db: dict, from_v: int) -> dict:
    """Migrate in memory. Individual normalization failures must not hide the rest of the directory."""
    if from_v < 3:
        for c in db.get("contacts") or []:
            try:
                model.normalize(c)
            except Exception:                              # noqa: BLE001 — see the warning above
                continue
    if from_v < 4:
        try:
            _groups.sync(db)
        except Exception as _e:                                  # noqa: BLE001 — see the warning above
            __import__("loguru").logger.debug(f"contactos: a group row could not be added — {type(_e).__name__}: {_e}")
            pass
    if from_v < 5:
        try:
            from . import identity
            got = identity.unify(db)
            if got["merged"]:
                __import__("loguru").logger.info(f"contactos: {got['merged']} row(s) folded into the person they already were")
        except Exception as _e:                                  # noqa: BLE001 — see the warning above
            __import__("loguru").logger.warning(f"contactos: the look back for one person in two rows failed — {type(_e).__name__}: {_e}")
    if from_v < 6:
        from . import sources
        for c in db.get("contacts") or []:
            sources.invalidate_roster(c)
    return db


def load_db() -> dict:
    if not store.exists(WIDGET_ID):
        store.save(WIDGET_ID, _seed())
    db = store.load(WIDGET_ID, _seed(), version=DB_VERSION, migrate=_migrate)
    try:
        # A label an import brought since the last read gets its row — written at once, so a door that reads the
        # store's `groups` collection directly (`widgets/rows.py`) sees it. Idempotent: nothing new, nothing written.
        before = len(db.get("groups") or [])
        if len(_groups.sync(db)) != before:
            store.save(WIDGET_ID, db)
    except Exception as _e:  # noqa: BLE001 — the directory reads without its group rows
        __import__("loguru").logger.debug(f"contactos: group rows unread, the directory reads without them — {type(_e).__name__}: {_e}")
        pass
    return db


def _touch(c: dict, now: str = "") -> None:
    """Mark a row as changed BY THE OPERATOR — the date he reads, and the clock the sync needs (V2-701).

    ⚠️ `updated` is a DATE, too coarse for «changed after we last sent it» with a sync every minute; `touchedAt`
    is the precise half. Only LOCAL writes set it — stamping an import would push Google's value back in a loop.
    """
    c["updated"] = now or time.strftime("%Y-%m-%d")
    c["touchedAt"] = time.time()


# ── the RECORD SHAPE lives in `model.py` (V2-715) ───────────────────────────────────────────────────────
# This file is the STORE and the action table; what a directory entry IS (kinds, labels, channels, phones,
# e-mails, the filter predicate) is the layer underneath. The private names are aliases callers and tests use.
_norm = model.norm
_kind = model.kind
_truthy = model.truthy
_groups_in = model.groups_in
_group_matches = model.group_matches
_matches = model.matches
_platform = model.platform
_PLATFORMS = model.PLATFORMS
_channel_row = channels.channel_row
_channels_in = channels.channels_in
_same_channel = channels.same_channel
_owner_of_channel = channels.owner_of_channel
_merge_channel = channels.merge_channel


# How long a pushed view stays worth OBEYING (the agenda's `show_day` contract, V2-540): `n` is a monotonic push
# counter the widget re-applies on; freshness is decided HERE, where the clock is, so a reopen next week does not
# land on last week's filter.
_VIEW_TTL_S = 600


def _fresh_view(db: dict) -> dict | None:
    v = db.get("view") or None
    if not v:
        return None
    at = float(v.get("at") or 0)
    return v if at and (time.time() - at) <= _VIEW_TTL_S else None


def _push_view(db: dict, sel: dict) -> None:
    db["view"] = {"sel": sel, "n": int((db.get("view") or {}).get("n", 0)) + 1, "at": time.time()}


def _reach(c: dict) -> list[dict]:
    """Every channel this contact is reachable by, including those derived from a stored address — asked of
    `widgets/directory.py` so the brain and the sending door never disagree. Falls back to the raw list."""
    try:
        from .. import directory
        return directory.channels(c)
    except Exception:
        return [ch for ch in (c.get("channels") or []) if ch.get("platform")]


def _a2a_status() -> dict:
    """{contact id: "accepted"|"pending"|…} of every A2A relationship; {} while A2A is off. Never raises."""
    try:
        import a2a
        agent = a2a.runtime()
        return {r.contact_id: r.status for r in agent.rels.all() if r.contact_id} if agent else {}
    except Exception as _e:                                 # noqa: BLE001 — a badge never breaks the card
        __import__("loguru").logger.debug(f"contactos: a2a badges unread — {type(_e).__name__}: {_e}")
        return {}


def _public(c: dict) -> dict:
    """The compact row an action RESULT carries back to the brain — enough to answer by voice, never the
    whole record (the full data travels in view_data, and a result is read inside a prompt)."""
    out = {"id": c.get("id"), "name": c.get("name"), "kind": c.get("kind")}
    for k in ("city", "phone", "groups"):
        if c.get(k):
            out[k] = c[k]
    if c.get("favorite"):
        out["favorite"] = True
    if c.get("flags"):
        out["flags"] = list(c["flags"])
    # The PLATFORMS only, never the handles: this row is read inside a prompt, and the sending door reads the
    # handle from the store itself.
    chans = [str(ch.get("platform")) for ch in _reach(c)]
    if chans:
        out["channels"] = chans
    if c.get("preferred"):
        out["preferred"] = c["preferred"]
    if c.get("aliases"):
        out["aliases"] = list(c["aliases"])
    if c.get("relation"):
        out["relation"] = c["relation"]
    if c.get("aliasSources"):
        out["aliasSources"] = dict(c["aliasSources"])
    if c.get("knownAs"):                     # the names other sources know the person by, each with its source
        out["knownAs"] = [dict(r) for r in c["knownAs"]]
    if c.get("agents"):
        out["agents"] = [dict(a) for a in c["agents"]]
    if model.unclassified(c):
        out["unclassified"] = True
    return out


def view_data(q: str = "") -> dict:
    """Everything the render needs: the full archive (the widget filters client-side), the derived group rail,
    the cities present, and the pushed view (if fresh)."""
    db = load_db()
    contacts = visible(db)
    labels: dict[str, dict] = {}
    cities: dict[str, str] = {}
    for c in contacts:
        for g in c.get("groups") or []:
            k = _norm(g)
            e = labels.setdefault(k, {"id": g, "count": 0})
            e["count"] += 1
        ct = str(c.get("city") or "").strip()
        if ct:
            cities.setdefault(_norm(ct), ct)
    # Two senses of «group», kept apart: `groups` is the LABEL rail; `circles` are real groups (a chat, a MeshKore
    # cluster) with members you can write to — rows of the directory, not tags (V2-714).
    circles = [{"id": c["id"], "name": c.get("name"), "platform": c.get("platform") or c.get("source") or "",
                "subtype": c.get("subtype") or "group", "members": (count := model.member_count(c)),
                "membersKnown": count is not None}
               for c in contacts if c.get("kind") == "group"]
    return {
        "contacts": contacts,
        "aliasHeldBy": _naming.held_words(db),      # a word of his that is another row's name: he decides
        "groups": sorted(labels.values(), key=lambda g: (-g["count"], _norm(g["id"]))),
        "circles": sorted(circles, key=lambda g: (-(g["members"] or 0), _norm(g["name"] or ""))),
        "cities": sorted(cities.values(), key=_norm),
        "favorites_count": sum(1 for c in contacts if c.get("favorite")),
        # V2-854 — the groups as rows (natives first, in their declared order), each with its id and how many are
        # in it; and how many entries have no way to reach them (derived, never stored).
        "groupRows": _group_rows(db, contacts),
        "unclassified_count": sum(1 for c in contacts if model.unclassified(c)),
        # V2-854 F5 — what the card's relation selector offers and which relation files a person in which native
        # group: the manifest's declarations, read here so the card never carries a list of its own.
        "relations": list(relations()),
        "native_groups": _groups.declared(),
        # The hidden ones travel TOO, so a hide is undoable from the same card (V2-715).
        # …his own hides only: a row the engine keeps back (`keptBy`) is a mapping, not something he put away.
        "hidden_rows": [c for c in (db.get("contacts") or []) if c.get("hidden") and not c.get("keptBy")],
        "hidden_count": sum(1 for c in (db.get("contacts") or []) if c.get("hidden") and not c.get("keptBy")),
        "count": len(contacts),
        "a2a": _a2a_status(),     # V2-866: contact id → connected/pending, empty while A2A is off (the card's badge)
        "view": _fresh_view(db),
        # The subheader strip and the connectors screen: which sources exist, are linked, and can sync (V2-699).
        "providers": gcontacts.providers(),
        "sync": gcontacts.sync_state(db),
    }


def _group_rows(db: dict, contacts: list[dict]) -> list[dict]:
    rows = _groups.sync(db)
    nats = _groups.declared()
    nat = {str(n["id"]): i for i, n in enumerate(nats)}
    out = []
    for r in rows:
        row = {**r, "count": sum(1 for c in contacts if _groups.is_member(r, c, nats))}
        m = None if r.get("native") else _groups.mirror_of(db, r)
        if m is not None:      # V2-854 F5 — the WhatsApp chat group that mirrors it, derived by name
            row["mirror"] = {"contactId": m.get("id"), "name": m.get("name"), "platform": "whatsapp"}
        out.append(row)
    return sorted(out, key=lambda r: (not r.get("native"), nat.get(str(r["groupId"]), 0), _norm(r.get("name"))))


def visible(db: dict) -> list[dict]:
    """The rows the operator is meant to SEE — one reader, so «hidden» means the same everywhere (V2-714).
    A hidden row keeps its `externalIds`, so the next import MATCHES it and leaves it hidden: why hiding beats
    deleting."""
    return [c for c in (db.get("contacts") or []) if not c.get("hidden")]


def _find(db: dict, cid) -> dict | None:
    """The row with this id — or, for the id of a row folded into another, the row that holds the person now."""
    for c in db.get("contacts", []):
        if c.get("id") == cid:
            return c
    if str(cid or "") in (db.get("merged") or {}):
        from . import fusion
        real = fusion.resolve_id(db, cid)
        return next((c for c in db.get("contacts", []) if str(c.get("id")) == real), None)
    return None


def spec_call(action, payload):
    """The visible row uses the current directory id even when a caller kept a folded id."""
    if action in ("show_contact", "show_contact_members"):
        row = _find(store.load(WIDGET_ID, {}), payload.get("contactId"))
        valid = row and (action == "show_contact" or row.get("kind") == "group")
        payload = {**payload, "contactId": row["id"] if valid else None}
    return action, payload


_FIELDS = ("name", "city", "address", "phone", "email", "notes")


def _clear_in(payload: dict) -> list[str]:
    """Which fields this call EMPTIES. A list, or one name, or a comma string — the card sends one, the
    voice never sends this at all (see the note at the call site)."""
    raw = payload.get("clear")
    if raw is None:
        return []
    parts = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
    return [str(p or "").strip().lower() for p in parts if str(p or "").strip()]


# What the brain reads (turn digest, rows a sentence names, voice index) lives in `digest.py`; looked up HERE.
from .digest import people_named, prompt_digest, ref_index  # noqa: E402,F401 — re-export


# The action handlers live in `actions.py` (which reads this module) (V2-778 F1-12).
from .actions import (  # noqa: E402,F401
    _a_add_contact, _a_update_contact, _a_set_channel, _a_add_channel, _a_remove_contact, _a_set_favorite,
    _a_hide_contact, _a_link_contact, _a_set_flag, _a_restore_contact)
from .naming_actions import _a_set_alias, relations  # noqa: E402,F401
from . import naming_actions as _naming  # noqa: E402
from .group_actions import (  # noqa: E402,F401
    _a_create_group, _a_rename_group, _a_delete_group, _a_add_to_group, _a_set_agent, _a_message_group,
    radius as _group_radius)


def radius(action: str, payload: dict | None = None) -> int | None:
    """What THIS call takes, for the consent rule — the seam `nucleo/acts` looks for; the count is the group's own."""
    return _group_radius(str(action or ""), dict(payload or {}), load_db())


from .person_actions import _a_merge_contacts, _a_split_contact  # noqa: E402,F401
from .views import (  # noqa: E402,F401
    _a_show_sources, _a_show_contact_members, _a_show_view, _a_show_contact, _a_sync_contacts)


# `apply_action` is a table lookup; the contract gate reads the table's keys (`widgets/validator._table_actions`).


from . import a2a_actions as _a2a  # noqa: E402 — V2-866 F3: the card's A2A buttons + the `contact.saved` publish

ACTIONS = {
    "add_contact": _a_add_contact,
    "update_contact": _a_update_contact,
    "set_channel": _a_set_channel,
    "add_phone": _a_add_channel,
    "add_email": _a_add_channel,
    "show_sources": _a_show_sources,
    "remove_contact": _a_remove_contact,
    "set_favorite": _a_set_favorite,
    "set_alias": _a_set_alias,
    "merge_contacts": _a_merge_contacts,
    "split_contact": _a_split_contact,
    "set_flag": _a_set_flag,
    "restore_contact": _a_restore_contact,
    "hide_contact": _a_hide_contact,
    "link_contact": _a_link_contact,
    "create_group": _a_create_group,
    "rename_group": _a_rename_group,
    "delete_group": _a_delete_group,
    "add_to_group": _a_add_to_group,
    "set_agent": _a_set_agent,
    "message_group": _a_message_group,
    "show_contact_members": _a_show_contact_members,
    "show_view": _a_show_view,
    "show_contact": _a_show_contact,
    "sync_contacts": _a_sync_contacts,
    "import_google": _a_sync_contacts,
    "a2a_request": _a2a.ACTIONS["a2a_request"],
    "a2a_accept": _a2a.ACTIONS["a2a_accept"],
    "a2a_decline": _a2a.ACTIONS["a2a_decline"],
    "a2a_grant": _a2a.ACTIONS["a2a_grant"],
    "a2a_revoke": _a2a.ACTIONS["a2a_revoke"],
}


def apply_action(action: str, payload: dict | None = None) -> dict:
    """Widget actions. Every payload may carry `q`, the instance the canvas stamps into every click (V2-540);
    single-instance here, so it is accepted and ignored — never crashed on."""
    payload = model.with_category(payload or {})       # a category is a label said in a field of its own
    q = str(payload.get("q") or "")
    db = load_db()
    contacts = db.setdefault("contacts", [])
    now = time.strftime("%Y-%m-%d")
    handler = ACTIONS.get(action) if isinstance(action, str) else None
    if handler is None:
        return {"ok": False, "error": f"acción desconocida: {action}"}
    return _a2a.after(action, payload, handler(action, payload, q, db, contacts, now))


#: The GOOGLE merge lives in `gcontacts.py`, beside the who-wins-a-conflict rule (V2-714); aliased for callers.
_merge_imported = gmerge.merge_imported
_match_imported = gmerge.match_imported
_drop_deleted = gmerge.drop_deleted


def on_start() -> dict:
    """The engine's start (`widgets/start_steps`, declared in the manifest): the rows that are one person are one
    row BEFORE his first word, and the store is written at its current version — the migration above is lazy (it
    upgrades what is read and writes nothing), so on an engine nobody wrote to it never reached the disk.
    Idempotent: a start that repeats it folds nothing and writes nothing."""
    from . import identity, sources
    with store.mutating(WIDGET_ID):
        db = load_db()                       # migrates a store of an older version in memory…
        got = identity.unify(db)             # …and looks back again: free when there is nothing to fold
        kept = sum(identity.keep_back(c, identity.NO_NAME) for c in db.get("contacts") or []
                   if model.kind(c.get("kind")) in identity.PEOPLE
                   and not any(ch.isalpha() for ch in str(c.get("name") or "")))
        owed = sources.owe_members(db)       # groups whose members became rows before members were kept back
        store.save(WIDGET_ID, db)            # change-gated: a store already folded and current is not rewritten
    people = [c for c in db.get("contacts") or [] if model.kind(c.get("kind")) in identity.PEOPLE]
    if (unread := sources.unread(db)):       # a book never read here (a fresh install, a reset, linked while off)
        sources.import_in_background(unread) # …is read from every linked source, agent running or not
    return {"people": sum(1 for c in people if not c.get("hidden")), "kept_back": sum(1 for c in people if c.get("keptBy")),
            "folded_now": got["merged"], "folded_in_all": len(db.get("merged") or {}),
            "numbers_kept_back_now": kept, "sources_owed_a_read": owed}


def tick(ctx) -> None:
    """Keep the linked account in step (V2-701). The scheduler needs this name in THIS file; body in `gcontacts.py`."""
    gcontacts.tick(ctx)
    from . import sources as _src           # V2-714: the import-only sources, on their own cadence
    _src.tick(ctx)
