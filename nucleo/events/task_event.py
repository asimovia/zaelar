"""A task MATTER goes to its task — the row and the out-of-turn mouth — never as a note in the next turn's prompt
(V2-851 F4, §8: «the notes mailbox for task matters» dies here; `brain_notes` itself went in F5).

`told(matter, task_id=… | key=…)`:
  · the ROW, when the matter has one: a question for him makes it WAIT for his answer with the question
    (`ask=True` → `ledger.waiting(…, user_answer, ask=…)`), a wait for something else names it (`waiting_for`);
  · the FLOW: one `task` event (literal label) with the matter, its task or key — what observability and the battery
    read, and what Flash reads back from the row when he asks how it is going (§2b);
  · the MOUTH, unless `speak=False`: the matter itself in his language (`spoken_delivery.matter`), an act in it said by
    its row's receipt (`circuit.verdict.of_row`, CRIT-CT18), through `pulse/notices.notify`.
The notice's identity is declared by whoever tells it: its `kind` (the type of matter) and its row, `kind:row:<fact>`
— the same fact told twice is said once, a new fact is a new notice. Only a teller that declares the LATEST one stands
(`latest`: a phase, a progress) makes it replace the one still owed in the slot `kind:row` (`detail.slot`). A matter
of no row is `kind:<fact>` and carries no receipt; a caller that holds its own identity passes it whole (`key`). The matter is the FACT, in plain words, and a NOTICE, never an ending: only an
ending the circuit judged goes through the composer of endings.
"""
from __future__ import annotations

import asyncio
import collections
import threading

from loguru import logger

from nucleo import events as _events

#: The matters told in this process, newest last (bounded) — what a test or a debugging session reads back.
_TOLD: collections.deque = collections.deque(maxlen=64)


def drain() -> list[str]:
    """The matters told since the last drain, oldest first (and forget them)."""
    out = list(_TOLD)
    _TOLD.clear()
    return out


def _receipt(task_id: str) -> str:
    """The receipt its row gives this matter's acts (`circuit.verdict.of_row`); "" for a matter of no row: none."""
    from nucleo.circuit import verdict
    row = None
    if task_id:
        try:
            from nucleo.circuit import ledger
            row = ledger.store().task_get(task_id)
        except Exception as e:  # noqa: BLE001 — an unread row confirms nothing
            logger.debug(f"task_event: row {task_id} unread — {e!r}")
    got = verdict.of_row(row)
    return got.name if got is not None else ""


def identity(matter: str, *, kind: str, task_id: str = "", key: str = "", latest: bool = False) -> tuple[str, str]:
    """(the notice's key, its slot): the caller's own `key` whole; else `kind[:row]:<fact>`, the fact's digest stable
    across restarts. Only a matter whose teller declares that the LATEST one stands (`latest`: a phase, a progress) takes
    the slot `kind:row`, replacing the one still owed there; every other fact is its own notice, never dropped."""
    if key:
        return str(key), ""
    from nucleo.pulse import notices
    base = f"{kind}:{task_id}" if task_id else str(kind)
    return f"{base}:{notices.digest(matter)}", (base if latest and task_id else "")


async def _say(matter: str, task_id: str, key: str, slot: str) -> None:
    try:
        from nucleo.pulse import notices
        from nucleo.workers import spoken_delivery as _sd
        line = await _sd.matter(matter, verdict=_receipt(task_id)) or _sd.clipped(matter)
        await notices.notify("zaelar", line, task_id=task_id, key=key, kind="info",
                             detail={"slot": slot} if slot else None)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"task_event: not said — {type(e).__name__}: {e}")


def _soon(coro) -> None:
    try:
        asyncio.get_running_loop().create_task(coro)
    except RuntimeError:                         # no loop here (a connector thread): its own, in a thread
        threading.Thread(target=asyncio.run, args=(coro,), daemon=True, name="task-event").start()


def _ask(task_id: str, question: str) -> str:
    """A question for him on row `task_id`, through THE asker (V2-857 P0-2): it carries its `ask_id`, so the screen
    and the model's `task_say` can answer it — a `waiting(user_answer)` written with no question was a wait
    nothing could end but the 7-day expiry. Said once out of turn below, so the pulse never relays it again."""
    from nucleo.circuit import asker
    from nucleo.runtime_ids import next_seq
    ask_id = f"{task_id}-m{next_seq('task.matter')}"
    return asker.ask(task_id, {"ask_id": ask_id, "corr_id": ask_id, "uid": task_id, "task_id": "", "inline": True,
                               "question": question[:600], "answer": "", "result": None, "said": True,
                               "retained": {"kind": "matter"}})


def told(matter: str, *, task_id: str = "", kind: str = "matter", key: str = "", ok: bool = True, ask: bool = False,
         waiting_for: str = "", speak: bool = True, latest: bool = False) -> None:
    """A task matter: on its row, in the flow, and said once out of turn. `kind` is the type of matter and `latest`
    whether only its newest stands — both declared by whoever tells it (its notice's identity, `identity`). Never raises."""
    m = " ".join(str(matter or "").split()).removeprefix("[SISTEMA]").strip()
    if not m:
        return
    task_id = str(task_id or "")
    _TOLD.append(m)
    if task_id:
        try:   # the row, when the matter has one: a question makes it wait for his answer, a wait names its event
            from nucleo.circuit import ledger
            if ask and ledger.store().task_get(task_id) is not None:
                _ask(task_id, m)
            elif waiting_for and ledger.store().task_get(task_id) is not None:
                ledger.waiting(task_id, waiting_for)
        except Exception as e:  # noqa: BLE001 — the matter is still told
            logger.debug(f"task_event: row {task_id} not written — {e!r}")
    key, slot = identity(m, kind=kind, task_id=task_id, key=key, latest=latest)
    _events.said("task", "📌 a task matter, on its task", m[:300], task_id=task_id, key=key, ask=bool(ask),
                 waiting_for=waiting_for, ok=bool(ok), spoken=bool(speak))
    if speak:
        _soon(_say(m, task_id, key, slot))
