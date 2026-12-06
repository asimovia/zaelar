"""contactos/keys.py — how this widget keys his values for the install door (`collections.contacts.identifying` in
its manifest, read by `widgets/access.py`): value -> key, "" for a value that names nobody on its own. How good each
key is belongs here, to the owner of the data, never to the door."""
from __future__ import annotations

from .. import store
from . import identity, model

phone_key = identity.phone_key
_CITIES: dict = {}


def _cities() -> set[str]:
    """The cities his rows name (`city`, the row's own field), compared as `model.norm`: built once per version of
    the store, so one scan of his data reads it once."""
    ver = store.version("contactos")
    if _CITIES.get("v") != ver or ver is None:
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
