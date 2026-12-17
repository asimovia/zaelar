"""The primary and additional resource IDs each address book holds for a person."""
from . import model


def source_of(c: dict) -> str:
    """Where a row came from: a source's canonical name, or «his» for one he made here."""
    return model.source_key(c.get("source")) or ("google" if str(c.get("googleId") or "").strip() else "his")


def resources(c: dict, source: str) -> list[str]:
    """Every resource of `source` this row holds, the primary first (`googleId` for the writable address book,
    `externalIds` for any other source; the rest in `alsoIds`): one row may be several people of one book."""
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
    """The row holds resource `rid` of `source` — beside the primary, never over it: a read of another person of
    the same book is not this row changing who it is there. True when the row changed."""
    if not (rid := str(rid or "").strip()) or rid in (have := resources(c, source)):
        return False
    _put(c, source, have + [rid])
    return True


def drop(c: dict, source: str, rid) -> None:
    """The row stops holding resource `rid` of `source`; when it was the primary, the next one takes its place."""
    _put(c, source, [r for r in resources(c, source) if r != str(rid or "").strip()])


def sources_held(c: dict) -> list[str]:
    """The sources this row holds a resource of."""
    out = ["google"] if str(c.get("googleId") or "").strip() else []
    out += [model.source_key(s) for s, v in (c.get("externalIds") or {}).items() if str(v or "").strip()]
    out += [model.source_key(r.get("source")) for r in c.get("alsoIds") or []]
    return list(dict.fromkeys(s for s in out if s))
