"""Who OWNS a fact memory keeps (V2-967-T5): the `<widget>.<collection>` a record kind is registered for.

A fact a piece keeps (an appointment, a contact, a send) is answered only from a read of that piece; memory keeps
the pill but marks it `meta.owner`, and recall points to the owner instead of answering. The owner is always a
DECLARATION, never a word:

  · origin first — a pill written by a task that acted on a piece takes the owner of the collection its declared end
    state names (`done_when`), when that collection declares a record: deterministic, no model;
  · else the distiller's verdict `about: <kind>` over the registered kinds (`kinds_block` renders the list from the
    registry, so a new record kind appears without code); a kind that is not registered is dropped (`of_kind`).
"""
from __future__ import annotations


def owners() -> dict[str, str]:
    """{kind: owner} as registered (the record sync registers every declared record)."""
    from memory import api as memory
    return memory.record_owners()


def of_kind(kind) -> str:
    """The owner of a registered kind, or '' (an unregistered kind owns nothing)."""
    return owners().get(str(kind or "").strip().lower(), "")


def of_done_when(done_when) -> str:
    """The one registered owner the end state's clauses name (`widget` + `collection`), or '' (none, or more than one)."""
    from nucleo.circuit import verify as _verify
    held = set(owners().values())
    named = {f"{str(c.get('widget') or '').split('::', 1)[0]}.{c.get('collection')}"
             for c in (_verify._clauses(done_when)[1] if isinstance(done_when, dict) else ())
             if isinstance(c, dict) and c.get("collection")}
    got = named & held
    return next(iter(got)) if len(got) == 1 else ""


def of_task(task_id: str) -> str:
    """The owner of what task `task_id` acted on, read from the end state its row keeps; '' when it names none."""
    from nucleo.circuit import spec as _spec
    e = _spec.of_task(str(task_id or "")) if task_id else None
    return of_done_when((e or {}).get("done_when")) if e else ""


def kinds_block() -> str:
    """The distiller's offer, in its prompt's dynamic tail (the cached prefix is unchanged): the registered kinds, each
    with its owner ('' while none is registered, or when the registry cannot be read — said, never a failed turn)."""
    try:
        got = owners()
    except Exception as e:  # noqa: BLE001 — a turn is distilled without the offer rather than not at all
        from loguru import logger
        logger.debug(f"owner: the registered kinds are unreadable ({e!r}); distilled without them")
        return ""
    if not got:
        return ""
    return ("DATOS QUE LLEVA UNA PIEZA — pon about con el tipo SOLO si la píldora dice lo que ese registro guarda (lo "
            "que su descripción nombra), nunca por mencionar algo relacionado; la pieza es su dueña y la memoria no lo "
            "contesta. Si no es ninguno, no pongas about:\n"
            + "".join(f"  · {k} ({o}): {_about(o)}\n" for k, o in sorted(got.items())))


def _about(owner: str) -> str:
    """What the owning collection declares it holds (`about` in its manifest), or its name alone."""
    from widgets import rows
    wid, _, coll = owner.partition(".")
    try:
        return str(rows.spec(wid, coll).get("about") or coll)
    except Exception as e:  # noqa: BLE001 — a collection that cannot be read is offered by its name
        from loguru import logger
        logger.debug(f"owner: {owner} unreadable ({e!r})")
        return coll
