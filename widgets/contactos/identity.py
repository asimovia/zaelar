"""Contact identity across imports, migrations and periodic reconciliation.

Shared phones and addresses can belong to distinct people. Respect explicit splits
and local names. Reconcile accounts first, then unique full-name pairs across sources.
"""
from __future__ import annotations

import re

from . import model

#: The kinds that are people to unify. A group or an agent is an account of its own; a place is found by its name.
PEOPLE = ("person", "company")
#: The WhatsApp address suffixes whose digits ARE a phone number (a `@lid` is not one).
_PHONE_JID = ("s.whatsapp.net", "c.us")
KNOWN_MAX = 8
_NAME_RANK = {"his": 0, "google": 1, "icloud": 1, "carddav": 1, "telegram": 2, "whatsapp": 3}


def phone_key(v) -> str:
    """Match the final nine digits. A shorter value cannot identify a phone."""
    d = re.sub(r"\D+", "", str(v or ""))
    return d[-9:] if len(d) >= 9 else ""


def source_of(c: dict) -> str:
    """Where a row came from: a source's canonical name, or «his» for one he made here."""
    return model.source_key(c.get("source")) or ("google" if str(c.get("googleId") or "").strip() else "his")


def resources(c: dict, source: str) -> list[str]:
    """Return a source's primary resource followed by its additional ids."""
    s = model.source_key(source)
    out = [str(c.get("googleId") if s == "google" else (c.get("externalIds") or {}).get(s) or "").strip()]
    out += [str(r.get("id") or "").strip() for r in c.get("alsoIds") or [] if model.source_key(r.get("source")) == s]
    return list(dict.fromkeys(r for r in out if r))


def _put(c: dict, source: str, rids: list[str]) -> None:
    s = model.source_key(source)
    if s == "google":
        c["googleId"] = (rids or [""])[0]
    else:
        c.setdefault("externalIds", {})[s] = (rids or [""])[0]
    also = [r for r in c.pop("alsoIds", None) or [] if model.source_key(r.get("source")) != s]
    if also := also + [{"source": s, "id": r} for r in rids[1:]]:
        c["alsoIds"] = also


def hold(c: dict, source: str, rid) -> bool:
    """Add a resource without replacing the primary. Return whether the row changed."""
    if not (rid := str(rid or "").strip()) or rid in (have := resources(c, source)):
        return False
    _put(c, source, have + [rid])
    return True


def drop(c: dict, source: str, rid) -> None:
    """The row stops holding resource `rid` of `source`; when it was the primary, the next one takes its place."""
    _put(c, source, [r for r in resources(c, source) if r != str(rid or "").strip()])


def sources_held(c: dict) -> list[str]:
    out = ["google"] if str(c.get("googleId") or "").strip() else []
    out += [model.source_key(s) for s, v in (c.get("externalIds") or {}).items() if str(v or "").strip()]
    out += [model.source_key(r.get("source")) for r in c.get("alsoIds") or []]
    return list(dict.fromkeys(s for s in out if s))


def _account_phone(platform: str, field: str, value: str) -> str:
    """Extract a phone only from phone addresses or explicit phone handles. Account numbers are opaque."""
    base, _, host = value.partition("@")
    if platform == "whatsapp" and (host in _PHONE_JID or (not host and re.fullmatch(r"\+?[\d\s().-]+", base))):
        return phone_key(base)
    if platform == "telegram" and field == "handle" and re.fullmatch(r"\+[\d\s().-]+", value):
        return phone_key(value)
    return ""


def keys(c: dict) -> set[tuple]:
    """Everything that proves who this row is (see the module note). Empty for a row that is only a name."""
    out: set[tuple] = set()
    for v in model.values(c, "phones") + [c.get("phone")]:
        if k := phone_key(v):
            out.add(("phone", k))
    for v in model.values(c, "emails") + [c.get("email")]:
        if "@" in (k := model.norm(v)):
            out.add(("email", k))
    for ch in c.get("channels") or []:
        p = model.norm((ch or {}).get("platform"))
        if (ch or {}).get("linked_by") == "name":      # a chat tied to the row by a display name proves nothing
            continue
        for f in ("chatId", "handle"):
            v = str((ch or {}).get(f) or "").strip()
            if not v or not p:
                continue
            if p == "email":
                if "@" in v:
                    out.add(("email", model.norm(v)))
                continue
            out.add(("acct", p, model.norm(v).lstrip("@")))
            if k := _account_phone(p, f, v):
                out.add(("phone", k))
    for src, val in list((c.get("externalIds") or {}).items()) + [(r.get("source"), r.get("id"))
                                                                  for r in c.get("alsoIds") or []]:
        if str(val or "").strip():
            out.add(("acct", model.source_key(src), model.norm(val).lstrip("@")))
    if gid := str(c.get("googleId") or "").strip():
        out.add(("acct", "google", model.norm(gid)))
    return out


def names(c: dict) -> list[str]:
    """Every name the row is known by: its own, the ones other sources gave, and the one each chat shows."""
    out = [str(c.get("name") or "")] + [str(r.get("name") or "") for r in c.get("knownAs") or []]
    out += [str((ch or {}).get("name") or "") for ch in c.get("channels") or []]
    if not any(out[1:]):                       # the usual row: one name (this runs once per row of a name lookup)
        return [out[0].strip()] if out[0].strip() else []
    seen: dict[str, str] = {}
    for n in out:
        if n.strip():
            seen.setdefault(model.norm(n), n.strip())
    return list(seen.values())


def real_name(name) -> bool:
    """A human name contains letters and excludes handle punctuation and digits."""
    n = str(name or "").strip()
    return bool(re.search(r"[^\W\d_]", n)) and not re.search(r"[._@\d]", n)


def alike(a: dict, b: dict) -> bool:
    """Compare names by phonetic word containment or by a shared spelling prefix."""
    from widgets.directory import _spelled
    for x in names(a):
        for y in names(b):
            wx, wy = set(_ordered(x)), set(_ordered(y))
            if wx and wy and (wx <= wy or wy <= wx):
                return True
            sx, sy = _spelled(x), _spelled(y)
            if min(len(sx), len(sy)) >= 6 and (sx.startswith(sy) or sy.startswith(sx)):
                return True
    return False


AKIN_WORD, AKIN_STEM = 3, 4


def _ordered(name) -> list[str]:
    from widgets.directory import sound
    return [sound(t) for t in re.findall(r"[^\W\d_]+", model.norm(name)) if len(t) >= 2]


def akin(a: dict, b: dict) -> bool:
    """For a shared line, compare given names or a single-word nickname stem. A surname alone is insufficient."""
    for x in names(a):
        for y in names(b):
            wx, wy = _ordered(x), _ordered(y)
            if not wx or not wy:
                continue
            if wx[0] == wy[0] and len(wx[0]) >= AKIN_WORD:
                return True
            one, other = (wx, wy) if len(wx) == 1 else (wy, wx)
            if len(one) == 1 and len(one[0]) >= AKIN_STEM and any(t != one[0] and t.startswith(one[0]) for t in other):
                return True
    return False


def same(a: dict, b: dict, apart: set | None = None) -> str:
    """The reason two rows are ONE person — «phone», «email», «acct» — or "" (see the module note)."""
    if a is b or model.kind(a.get("kind")) != model.kind(b.get("kind")) or model.kind(a.get("kind")) not in PEOPLE:
        return ""
    if apart and frozenset((str(a.get("id")), str(b.get("id")))) in apart:
        return ""
    shared = keys(a) & keys(b)
    if not shared:
        return ""
    if any(k[0] == "acct" for k in shared):
        return "acct"
    if (source_of(a) == source_of(b) and real_name(a.get("name")) and real_name(b.get("name"))
            and not alike(a, b) and not akin(a, b)):
        return ""                                  # one source, two unrelated names, one line: two people
    return sorted(k[0] for k in shared)[0]


#: System-hidden rows keep their mapping and may resurface when the source supplies a name or contact.
MEMBER, NO_NAME = "member", "no_name"


def his(c: dict) -> bool:
    """Has HE said anything about this row — an edit, a favorite, a word, a relation, a note, a conversation?"""
    return bool(c.get("touchedAt") or c.get("favorite") or c.get("aliases") or c.get("relation")
                or str(c.get("notes") or "").strip()
                or any(float((ch or {}).get("volume") or 0) or float((ch or {}).get("last_seen") or 0)
                       for ch in c.get("channels") or []))


def keep_back(c: dict, why: str) -> bool:
    """Hide an unclaimed row without overriding a personal edit, address-book entry or deliberate hide."""
    if c.get("hidden") or his(c) or source_of(c) in ("his", "google", "icloud", "carddav"):
        return False
    c["hidden"], c["keptBy"] = True, why
    return True


def surface(c: dict, why: str = "") -> bool:
    """Bring back a row the engine kept out of sight (any reason, or only `why`). His own hide is never undone."""
    if not c.get("keptBy") or (why and c.get("keptBy") != why):
        return False
    c.pop("keptBy", None)
    c["hidden"] = False
    return True


def _full_names(c: dict) -> set[str]:
    """The names of the row that are a FULL name: two words or more, given by somebody (no handle, no number)."""
    return {model.norm(n) for n in names(c) if real_name(n) and len(model.norm(n).split()) >= 2}


def by_name(people: list[dict], apart: set) -> list[tuple[dict, dict]]:
    """Pair exactly two visible rows sharing a full name across sources, respecting kind and explicit splits."""
    holders: dict[str, list[dict]] = {}
    for c in people:
        if c.get("hidden"):
            continue
        for n in _full_names(c):
            holders.setdefault(n, []).append(c)
    out, seen = [], set()
    for rows in holders.values():
        if len(rows) != 2:
            continue
        a, b = rows
        pair = frozenset((str(a.get("id")), str(b.get("id"))))
        if (pair in seen or pair in apart or source_of(a) == source_of(b)
                or model.kind(a.get("kind")) != model.kind(b.get("kind"))):
            continue
        seen.add(pair)
        out.append((a, b))
    return out


def apart_pairs(db: dict) -> set:
    """The pairs he took apart (`split_contact`): never joined again."""
    return {frozenset(map(str, p)) for p in db.get("apart") or [] if isinstance(p, (list, tuple)) and len(p) == 2}


class Index:
    """key → rows, built once per pass (an import of thousands must not scan the directory per row)."""

    def __init__(self, contacts: list[dict], apart: set | None = None):
        self.by: dict[tuple, list[dict]] = {}
        self.apart = apart or set()
        for c in contacts:
            self.add(c)

    def add(self, c: dict) -> None:
        for k in keys(c):
            rows = self.by.setdefault(k, [])
            if not any(r is c for r in rows):
                rows.append(c)

    def holders(self, c: dict) -> list[dict]:
        seen: list[dict] = []
        for k in keys(c):
            seen += [r for r in self.by.get(k, []) if r is not c and not any(r is s for s in seen)]
        return seen


def find(index: Index, inc: dict, source: str = "") -> dict | None:
    """Prefer the source's own id, then a unique phone, email or account match. Use names to resolve ties."""
    probe = {**inc, "source": inc.get("source") or source, "kind": inc.get("kind") or "person"}
    mine, src = keys(probe), model.source_key(probe["source"])
    hits = [(c, mine & keys(c)) for c in index.holders(probe)]
    hits = [(c, sh) for c, sh in hits if model.kind(c.get("kind")) == model.kind(probe["kind"])]
    own = [c for c, sh in hits if any(k[0] == "acct" and k[1] == src for k in sh)]
    if own:
        return own[0]
    for rank in ("phone", "email", "acct"):
        tier = [c for c, sh in hits if any(k[0] == rank for k in sh)]
        rows = tier if rank == "acct" else [c for c in tier if model.kind(c.get("kind")) in PEOPLE
                                            and same(c, probe, index.apart)]
        if len(rows) > 1 and rank != "acct":
            rows = [c for c in rows if alike(c, probe)]
        if rows:
            return rows[0] if len(rows) == 1 or rank == "acct" else None
    return None


def known_as(c: dict, name, source: str) -> bool:
    """Keep the most recent distinct source names, excluding the displayed name."""
    n = re.sub(r"\s+", " ", str(name or "")).strip()[:120]
    src = model.source_key(source) or "his"
    if not re.search(r"[^\W\d_]", n) or model.norm(n) == model.norm(c.get("name")):
        return False
    rows = [r for r in c.get("knownAs") or [] if isinstance(r, dict) and str(r.get("name") or "").strip()]
    if any(model.norm(r["name"]) == model.norm(n) for r in rows):
        return False
    c["knownAs"] = (rows + [{"name": n, "source": src}])[-KNOWN_MAX:]
    return True


def name_rank(c: dict) -> int:
    """Prefer local names, then address books, then chat names. A real name outranks a handle."""
    src = str(c.get("nameSource") or "") or source_of(c)
    return _NAME_RANK.get(src, 4) + (0 if real_name(c.get("name")) else 10)


def said(c: dict, name, source: str) -> bool:
    """Honor source precedence, protect local names and retain the previous display name for lookup."""
    n = re.sub(r"\s+", " ", str(name or "")).strip()[:120]
    src = model.source_key(source) or "his"
    if not n or model.norm(n) == model.norm(c.get("name")):
        return False
    gave = str(c.get("nameSource") or "") or source_of(c)
    better = _NAME_RANK.get(src, 4) < name_rank(c)
    if src != "his" and gave != "his" and real_name(n) and (gave == src or better):
        old, c["name"], c["nameSource"] = str(c.get("name") or ""), n, src
        c["knownAs"] = [r for r in c.get("knownAs") or [] if model.norm(r.get("name")) != model.norm(n)]
        known_as(c, old, gave)
        return True
    return known_as(c, n, src)


def _clusters(contacts: list[dict], apart: set) -> list[list[dict]]:
    """Require pairwise agreement within a key group. Leave ambiguous matches separate."""
    parent: dict[int, int] = {}

    def root(i: int) -> int:
        while parent.setdefault(i, i) != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    people = [c for c in contacts if model.kind(c.get("kind")) in PEOPLE]
    index = Index(people, apart)
    for bucket in index.by.values():
        if len(bucket) < 2:
            continue
        groups: list[list[dict]] = []
        for c in sorted(bucket, key=name_rank):
            fits = [g for g in groups if all(same(c, m, apart) for m in g)]
            if len(fits) > 1:
                fits = [g for g in fits if any(alike(c, m) for m in g)]
            if len(fits) == 1:
                fits[0].append(c)
            elif not fits:
                groups.append([c])
        for g in groups:
            for m in g[1:]:
                parent[root(id(m))] = root(id(g[0]))
    sets: dict[int, list[dict]] = {}
    for c in people:
        if id(c) in parent:
            sets.setdefault(root(id(c)), []).append(c)
    return [rows for rows in sets.values() if len(rows) > 1]


def unify(db: dict) -> dict:
    """Fold every set of rows that are one person into one row. Idempotent; `{"merged": n, "into": [ids]}`."""
    from . import fusion
    contacts = db.setdefault("contacts", [])
    apart, merged, into_ids = apart_pairs(db), 0, []
    for rows in _clusters(contacts, apart):
        keep = fusion.keeper(rows)
        for other in rows:
            if other is keep or frozenset((str(keep.get("id")), str(other.get("id")))) in apart:
                continue
            fusion.fold(db, keep, other, by="key")
            merged += 1
        into_ids.append(keep.get("id"))
    gone: set = set()
    for a, b in by_name([c for c in db.get("contacts") or [] if model.kind(c.get("kind")) in PEOPLE], apart):
        if id(a) in gone or id(b) in gone:
            continue
        keep = fusion.keeper([a, b])
        other = b if keep is a else a
        fusion.fold(db, keep, other, by="name")
        gone.add(id(other))
        merged += 1
        into_ids.append(keep.get("id"))
    return {"merged": merged, "into": into_ids}
