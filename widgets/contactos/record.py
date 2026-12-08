"""What a person of his book is in his memory: the card's `record` hook (INI-084 step 1).

The manifest declares `contacts` a record of kind `contact` written by this module; the engine's one record sync
(`nucleo/memory_agent/records.py`) asks `entries(rows)` and keeps one entry per person, slot `contact:<id>`, in its own
lane and without a vector. The line carries the names she is known by (his words for her among them), kind,
relation, groups, who she is linked to, city, the PLATFORMS she is reachable on and notes — the sync's floor keeps
numbers and addresses out. Closest people come first, so the first index of a large book reaches the people he talks
to before the rest.
"""
from __future__ import annotations

KIND = "contact"


def _floor(s) -> str:
    from nucleo.memory_agent.records import floor
    return floor(s)


def names(c: dict) -> list[str]:
    """Every name a row is known by: its own, his words for her, and the name each of her chats shows."""
    from widgets.textmatch import fold
    out: list[str] = []
    for n in [c.get("name")] + list(c.get("aliases") or []) + [ch.get("name") for ch in c.get("channels") or []
                                                                if isinstance(ch, dict)]:
        n = str(n or "").strip()
        if n and fold(n) not in {fold(x) for x in out}:
            out.append(n)
    return out


def _platforms(c: dict) -> list[str]:
    plats = [str(ch.get("platform") or "") for ch in c.get("channels") or [] if isinstance(ch, dict)]
    plats += ["email"] if c.get("email") or c.get("emails") else []
    plats += ["phone"] if c.get("phone") or c.get("phones") else []
    return sorted({p for p in plats if p})


def _closeness(c: dict) -> tuple:
    seen = max([float(ch.get("last_seen") or 0) for ch in c.get("channels") or [] if isinstance(ch, dict)] or [0.0])
    return (bool(c.get("favorite")), bool(c.get("aliases") or c.get("relation")), seen)


def _entry(c: dict, by_id: dict) -> dict | None:
    """One person's entry, or None when no name is left once numbers and addresses are out (a row only a number names
    is the name resolver's, never a line)."""
    known = [n for n in (_floor(x) for x in names(c)) if n]
    if not known:
        return None
    kind = c.get("kind") or "person"
    parent = _floor((by_id.get(str(c.get("parentId") or "")) or {}).get("name"))
    plats = _platforms(c)
    parts = [f"{known[0]} [{KIND}:{c['id']}] — {kind}"] + (["also: " + ", ".join(known[1:])] if known[1:] else [])
    parts += [str(c["relation"])] if c.get("relation") else []
    parts += ["groups: " + ", ".join(_floor(g) for g in c["groups"])] if c.get("groups") else []
    parts += [f"linked to: {parent}"] if parent else []
    parts += [_floor(c["city"])] if _floor(c.get("city")) else []
    parts += ["reachable on: " + ", ".join(plats)] if plats else []
    parts += ["favorite"] if c.get("favorite") else []
    parts += ["notes: " + _floor(c["notes"])[:240]] if _floor(c.get("notes")) else []
    meta = {"source": "contacts", "entity": known[0], "contact_id": str(c["id"]), "contact_kind": kind,
            "names": known, "relation": c.get("relation") or "", "groups": [_floor(g) for g in c.get("groups") or []],
            "channels": plats, "parent_id": str(c.get("parentId") or "")}
    return {"id": str(c["id"]), "text": " · ".join(parts), "meta": meta}


def entries(rows: list[dict]) -> list[dict]:
    """The book's entries, closest people first."""
    by_id = {str(c["id"]): c for c in rows if c.get("id")}
    out = (_entry(c, by_id) for c in sorted(by_id.values(), key=_closeness, reverse=True))
    return [e for e in out if e]


_ACCOUNTS: dict = {}


def _accounts() -> dict:
    """Every account key that proves who a row is (`identity.keys`: an email, a phone) → the rows that carry it; built
    once per version of the store (a sync resolves one name per attendee, against every row)."""
    from .. import store
    from . import identity, who
    ver = store.version("contactos")
    if ver is not None and _ACCOUNTS.get("v") == ver:
        return _ACCOUNTS["index"]
    index: dict = {}
    for c in who.findable():              # a first read writes a missing store: from then on it has a version
        for k in identity.keys(c):
            index.setdefault(k, []).append(c)
    after = store.version("contactos")    # kept only when no write moved it during the read
    _ACCOUNTS.update(v=after if ver in (None, after) else None, index=index)
    return index


def _by_account(value: str) -> dict | None:
    """A value that IS an account (an email, a phone) is that account's row: `one` vouched by our door, `several`
    when rows share it; None for a value that is no account, so the name is read as a name."""
    from . import keys
    key = ("email", e) if (e := keys.email_key(value)) else ("phone", p) if (p := keys.phone_key(value)) else None
    if key is None:
        return None
    rows = _accounts().get(key) or []
    if len(rows) == 1:
        return {"verdict": "one", "ids": [str(rows[0].get("id") or "")], "names": [str(rows[0].get("name") or "")],
                "by": "door"}
    return {"verdict": "several" if rows else "none", "ids": [],
            "names": [n for n in (str(c.get("name") or "") for c in rows) if n]}


def resolve(name: str) -> dict:
    """Who a said name is, for the record sync and `recall(who=)`: the directory's own verdict, never one made here.
    A value that is an account (an email, a phone) is the row that carries it (`identity.keys`), vouched by our door.
    A name goes to `who.find`: `one` on his word for her or on every word of her name is vouched by our door; one by
    anything looser (the same sound, a stem, a slip) is deduced; several or a partial match names the candidates and
    ties nobody."""
    from . import who
    if (got := _by_account(str(name or ""))) is not None:
        return got
    got = who.find(str(name or ""))
    people = [one for one in got.get("people") or [] if isinstance(one.get("contact"), dict)]
    names = [str(one["contact"].get("name") or "") for one in people]
    if got.get("confidence") == "one" and people:
        c = people[0]
        return {"verdict": "one", "ids": [str(c["contact"].get("id") or "")], "names": names[:1],
                "by": "door" if c.get("by") == "alias" or c.get("exact") else "deduced"}
    return {"verdict": str(got.get("confidence") or "none"), "ids": [], "names": [n for n in names if n]}


def owner(platform: str, chat_id) -> dict | None:
    """The ONE person a chat belongs to ({id, name}): the contact that holds that conversation, else the one row this
    directory's own verdict vouches for (`resolve`: an address or a number exactly one row carries). None when nobody,
    or more than one, is it — never a guess."""
    from widgets import directory
    if (c := directory.find_by_channel(platform, chat_id)) is not None:
        return {"id": str(c.get("id") or ""), "name": str(c.get("name") or "")}
    got = resolve(str(chat_id or "").strip()) if str(chat_id or "").strip() else {}
    if got.get("verdict") == "one" and got.get("by") == "door" and got.get("ids"):
        return {"id": str(got["ids"][0]), "name": str((got.get("names") or [""])[0])}
    return None
