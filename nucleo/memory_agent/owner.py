"""Who OWNS a fact memory keeps (V2-967-T5): the `<widget>.<collection>` a record kind is registered for.

A fact a piece keeps (an appointment, a contact, a send) is answered only from a read of that piece; memory keeps
the pill but marks it `meta.owner`, and recall points to the owner instead of answering. The owner is always a
DECLARATION, never a word:

  · origin first — a pill written by a task that acted on a piece takes the owner of the collection its declared end
    state names (`done_when`), when that collection declares a record: deterministic, no model;
  · else ONE small verdict over the written pill (`verdict`, the same for a live write and the backfill), outside the
    distiller's turn: it picks `<kind>.<field>` among the FIELDS each registered record declares, and the stamp is
    kept only when that field is declared. A pill owns a record only when it STATES A VALUE the record holds; the
    field that only names it (the collection's `label`: a person's name, an appointment's title) is never offered, so
    a pill that merely mentions someone owns nothing.
"""
from __future__ import annotations

import json

import asyncio

from loguru import logger

#: The verdicts still running after their writes (a test, or a drain, awaits them).
PENDING: set = set()

#: The verdict's instruction (English: it reads pills in any language and names declared ids, never his words).
_ASK = ("You classify ONE memory note about a person. Below are the records his apps keep: what each record IS (as it "
        "declares) and the fields an entry of it holds. Name a record ONLY when the note is about AN ENTRY OF THAT "
        "RECORD, as its description says, and states the value of one of its fields. Carrying a date, an hour or a "
        "person's name does not make a note an entry: anything lent, owed, said, done or planned that is not such an "
        "entry owns nothing. Answer {\"owner\": \"<record>.<field>\"} or {\"owner\": null}, the JSON only.")


def owners() -> dict[str, str]:
    """{kind: owner} as registered (the record sync registers every declared record)."""
    from memory import api as memory
    return memory.record_owners()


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


def fields(owner: str) -> list[str]:
    """The fields the owning collection's record declares it holds — its text, time and people, and his own fields —
    without its `label` (what names an entry is no value it holds)."""
    from widgets import rows
    wid, _, coll = owner.partition(".")
    spec = rows.spec(wid, coll)
    rec = spec.get("record") if isinstance(spec.get("record"), dict) else {}
    people = (rec.get("people") or {}).get("field") if isinstance(rec.get("people"), dict) else None
    time_ = {k: v for k, v in (rec.get("time") or {}).items() if k != "clock" and isinstance(v, str)}   # `clock`: how
    got = [*(rec.get("text") or ()), *time_.values(),                                                    # it is read
           *([people] if isinstance(people, str) else people or ()), *(spec.get("his") or ())]
    return [f for f in dict.fromkeys(str(x) for x in got) if f and f != spec.get("label")]


def _about(owner: str) -> str:
    """What the owning collection declares it holds (`about` in its manifest), or its name."""
    from widgets import rows
    wid, _, coll = owner.partition(".")
    return str(rows.spec(wid, coll).get("about") or coll)


def _offer() -> dict[str, tuple[str, list[str]]]:
    """{kind: (owner, its declared fields)} for every registered kind with fields."""
    out = {}
    for kind, owner in sorted(owners().items()):
        try:
            if (f := fields(owner)):
                out[kind] = (owner, f)
        except Exception as e:  # noqa: BLE001 — a collection that cannot be read is not offered this time
            logger.debug(f"owner: {owner} unreadable ({e!r})")
    return out


def stamp(answer, offer: dict) -> str:
    """The owner a verdict's `<kind>.<field>` names, only when that field is declared for that kind; else ''."""
    kind, _, field = str(answer or "").strip().partition(".")
    got = offer.get(kind.lower())
    return got[0] if got and field in got[1] else ""


async def verdict(text: str) -> str:
    """The owner of a written pill by its one small verdict, or '' (no record offered, none stated, or no model)."""
    offer = _offer()
    if not offer or not str(text or "").strip():
        return ""
    records = "\n".join(f"- {k} — {_about(o)}; fields: {', '.join(f)}" for k, (o, f) in offer.items())
    msgs = [{"role": "system", "content": _ASK}, {"role": "user", "content": f"Records:\n{records}\n\nNote: {text}"}]
    from nucleo.memory_agent.processor import distill, distill_config as cfg
    for url, model in cfg.rung_chain():
        try:
            data = await distill._post(url, {"model": model, "temperature": 0, "messages": msgs}, cfg.TIMEOUT)
            raw = str(data["choices"][0]["message"]["content"] or "")
            return stamp(json.loads(raw[raw.find("{"):raw.rfind("}") + 1]).get("owner"), offer)
        except Exception as e:  # noqa: BLE001 — the next rung; with none, the pill is kept with no owner
            logger.debug(f"owner: verdict on {model} failed ({type(e).__name__}: {e})")
    return ""


def after_write(text: str, turn: str, kind: str) -> None:
    """After a pill is written (never before: the next turn's distiller must see it as it always did), its verdict
    runs apart and stamps the row it landed as; his own kinds are never asked."""
    from memory import api as memory
    if kind in memory.UNOWNED_KINDS or not str(text or "").strip():
        return
    try:
        task = asyncio.get_running_loop().create_task(_stamp_after(text, turn))
    except RuntimeError:                         # no loop (a script): the backfill stamps it later
        logger.debug("owner: no running loop; the pill is left for the backfill")
        return
    PENDING.add(task)
    task.add_done_callback(PENDING.discard)


async def _stamp_after(text: str, turn: str) -> None:
    from memory import api as memory
    if (o := await verdict(text)):
        await memory.drain(10.0)
        memory.stamp_written(text, turn, o)
