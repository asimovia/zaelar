"""contactos/keys.py — how this widget keys his values for the install door (`collections.contacts.identifying` in
its manifest, read by `widgets/access.py`): value -> key, "" for a value that names nobody on its own. How good each
key is belongs here, to the owner of the data, never to the door."""
from __future__ import annotations

import time

from .. import store
from . import identity, model


def phone_key(v) -> str:
    """A phone as an ACCOUNT (`identity.phone_key`: its last nine digits); "" for a text with a letter in it, in any
    script: a phone is written with digits and separators only, so words around numbers («id 12345 label 2345») never
    join into one."""
    s = str(v or "")
    return "" if any(ch.isalpha() for ch in s) else identity.phone_key(s)


_CITIES: dict = {}


def _cities() -> set[str]:
    """The cities his rows name (`city`, the row's own field), compared as `model.norm`: one scan asks it for every
    value, so it is read again only when this process changed the store or a second passed, and rebuilt only when
    the store's version moved."""
    if _CITIES.get("rev") == store.revision("contactos") and time.monotonic() - _CITIES.get("t", -9.0) < 1.0:
        return _CITIES["set"]                                   # one scan asks it for every value: read once
    ver = store.version("contactos")
    _CITIES.update(t=time.monotonic(), rev=store.revision("contactos"))
    if _CITIES.get("v") != ver or ver is None or "set" not in _CITIES:
        rows = store.load("contactos", {}).get("contacts") or []
        _CITIES.update(v=ver, set={k for c in rows if isinstance(c, dict) and (k := model.norm(c.get("city") or ""))})
    return _CITIES["set"]


def address_key(v) -> str:
    """An address as a PLACE: its comparable form when it carries a place's name (two letters together, in any
    script: «calle de la peña 3», «北京市朝阳区建国路8号»); "" for a part that names no place alone (a door, a floor: «5D»)
    and for a value that IS a city one of his rows names (`city`): a locality many share, not an address of his."""
    k, run = model.norm(v), 0
    if k in _cities():
        return ""
    for ch in k:
        run = run + 1 if ch.isalpha() else 0
        if run >= 2:
            return k
    return ""


def email_key(v) -> str:
    """An email as an ACCOUNT: its comparable form; "" for a value that is not one."""
    k = model.norm(v)
    return k if "@" in k.strip("@") else ""
