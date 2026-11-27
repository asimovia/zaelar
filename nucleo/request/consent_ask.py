"""nucleo/request/consent_ask.py — the ONE entry of a consent question: an act waits for his yes ON ITS ROW.

`ask_consent` opens it through the one asker (`inline_ask.held` → `circuit/asker`): the row waits with its `ask_id`, the
act is retained on it, its two answers are DECLARED (`#0` yes, `#1` no: the screen's buttons, the card's own button
`widgets/confirm_answer.py`), and the yes re-runs the act through its own door once (`inline_ask.rerun`, `take`).
"""
from __future__ import annotations

from nucleo.request import base, note
from nucleo.request.inline_ask import held


def yes_no() -> list[str]:
    """The two declared answers to a consent question, in the interface's language (`answer_yes`, `answer_no`): the
    answers the answer door reads (`<ask_id>#0` is the yes) and the screen's two buttons."""
    try:
        from i18n import langs
        spec = langs.current_language()
        return [str(spec.answer_yes or "yes"), str(spec.answer_no or "no")]
    except Exception as e:  # noqa: BLE001
        note(e)
        return ["yes", "no"]


def question(wid: str, action: str, payload: dict | None = None) -> str:
    """An irreversible act's question asked outside a turn: the card's declared `confirm_q` in his language, its item named."""
    from i18n import runtime as _rt
    from widgets import effects, refs
    card = base(wid)
    raw = str(((effects._manifest(card).get("actions") or {}).get(action) or {}).get("confirm_q") or "")
    item = str((payload or {}).get(field := refs.id_field_for_action(card, action) or "") or "")
    return _rt.text(f"widgets.{card}.confirm.{action}", raw).replace("{item}", refs.label_for(card, field, item) or item)


def _flat(text) -> str:
    import unicodedata
    n = unicodedata.normalize("NFKD", str(text or ""))
    return " ".join("".join(c for c in n if not unicodedata.combining(c)).casefold().split())


def declared_answer(text: str, options=None) -> str | None:
    """'yes' | 'no' | None — his reply IS one of the question's two DECLARED answers (`options`, default `yes_no()` in
    his language): the whole reply, accents, case and punctuation aside. The one reader of a yes/no that is not the
    screen's pick (V2-878 §4b) — a declared datum of the row, never a word table; anything longer is read by whoever drives the act."""
    import re
    opts = [str(o) for o in (options or yes_no())][:2]
    said = " ".join(re.findall(r"\w+", _flat(text)))
    for verdict, opt in zip(("yes", "no"), opts):
        if said and said == " ".join(re.findall(r"\w+", _flat(opt))):
            return verdict
    return None


async def _delete(ret: dict) -> dict:
    from widgets import lifecycle
    return await lifecycle.delete_widget(str(ret.get("widget") or ""), "flash")


async def _restore(ret: dict) -> dict:
    from widgets import lifecycle
    return await lifecycle.restore_widget(str(ret.get("widget") or ""), "flash")


async def _cluster(ret: dict) -> dict:
    from connectors import meshkore
    from connectors.meshkore import send_gate
    tag = send_gate.confirmed_tag(ret.get("op") or {})
    if tag is None:
        return {"ok": False, "error": "not a cluster act"}
    await meshkore.dispatch_tag(*tag)
    return {"ok": True}


#: The acts that are not a card's data-op but still wait for his yes on a ROW (V2-857 phase 3, «sí, tarea con fila»):
#: deleting or restoring a card, connecting a cluster, a held cluster send — what his yes runs (`inline_ask.rerun`).
ACTS = {f.__name__.lstrip("_"): f for f in (_delete, _restore, _cluster)}   # keyed by its door's own name


def _own_row(wid: str, action: str, text: str) -> str:
    """No request of this turn to hang it on (a card's endpoint, a gate outside a turn): its own row, with the trace."""
    from nucleo.circuit import asker
    from nucleo.request import model as _rq
    row = asker.open_row(text, kind=_rq.KIND, surface=base(wid))
    if row:
        try:
            from nucleo.circuit import ledger
            from voice import trace
            ledger.store().task_patch(row, outcome=f"{wid}:{action}", trace_id=trace.current() or "")
        except Exception as e:  # noqa: BLE001
            note(e)
    return row


def ask_consent(wid: str, action: str, payload: dict | None, question: str, *, text: str = "", kind: str = "",
                op: dict | None = None, row: str = "", task_id: str = "", retained: dict | None = None,
                rec=None) -> tuple[str, str]:
    """THE one entry that builds a consent question (V2-950 P1), for a card's act, a card's delete or restore (`kind`,
    one of ACTS), a cluster act (`op`), an errand's start (`row` + `retained`) and a worker's held act (`rec`). The same
    act asked again — its declared fields, synonyms folded (`contract.fold_aliases`), the same `op` — is the question
    that already waits (V2-950 C2), whichever row asks again (an errand's start names no card). `(row, ask_id)` or `("", "")`."""
    try:
        if rec is not None:
            from nucleo.cli import worker_api
            return str(getattr(rec, "uid", "") or ""), worker_api._register_ask(
                rec, question, action=action, retained={"action": action, "payload": payload}, options=yes_no())
        if not kind:
            from widgets import contract
            payload = contract.fold_aliases(base(wid), action, dict(payload or {}))
        if wid and (same := open_for_widget(wid, action, payload, op=op)) is not None:
            from nucleo.circuit import asked_last        # the asker says it again: the last question he is told
            asked_last.said_now(str(same["ask_id"]))
            return str(same["task_id"]), str(same["ask_id"])
        from nucleo.request import model as _rq
        row = row or (_rq.opened(wid, action, text=text) if text or _rq.current() else "") or _own_row(
            wid, action, text or question)
        extra = {**({"kind": kind, "op": dict(op or {})} if kind else {}), **(retained or {})}
        ask_id = held(row, wid, action, payload, {"ok": False, "consent": "ask_consent"}, question=question,
                      options=yes_no(), task_id=task_id, retained=extra, entry=True) if row else ""
        if not ask_id:
            return "", ""
        try:
            from voice.observer import emit
            emit("task", "⚠️ an irreversible act waits for his yes on its row", role="system",
                 text=f"{base(wid)}:{action} · {question[:120]}",
                 extra={"cat": "flash", "task_id": row, "ask_id": ask_id, "widget": base(wid), "action": action,
                        "consent": "ask_consent"})
        except Exception as e:  # noqa: BLE001
            note(e)
        return row, ask_id
    except Exception as e:  # noqa: BLE001 — a question that could not reach its row is not asked
        note(e)
        return "", ""


def _same_act(wid: str, action: str, payload: dict | None, retained: dict, op: dict | None = None) -> bool:
    """Is the retained act the one asked again? Its action, its `op`, and the fields its manifest DECLARES without case —
    a loose key the model adds is not another act; another selector value (another list, another message) is."""
    if (action and str(retained.get("action") or "") != action) or (op is not None and retained.get("op") != op):
        return False
    if payload is None:
        return True
    from widgets import effects
    declared = (((effects._manifest(base(wid)).get("actions") or {}).get(action) or {}).get("payload") or {})
    held = retained.get("payload") or {}
    return all(_flat(str((payload or {}).get(k) or "")) == _flat(str(held.get(k) or "")) for k in declared)


def open_for_widget(wid: str, action: str = "", payload: dict | None = None, *, op: dict | None = None) -> dict | None:
    """The open consent question an act of card `wid` waits on (its row, ask_id and options), or None — what the
    card's own Yes/No button answers (`POST /widgets/{id}/confirm`), so the button and the voice answer ONE question.
    `wid` may be a native surface's reserved id (the Clusters tab). With `action` (and `payload`), only a question
    held for THAT act (`_same_act`): what a repeated act reuses instead of opening a second row (V2-950 C2)."""
    try:
        from nucleo.circuit import asker
        from nucleo.cli import worker_api
        for a in sorted(worker_api.open_asks(), key=lambda a: -int(a.get("since") or 0)):
            art = asker.artefact(a["task_id"])
            ret = art.get("retained") or {}
            if art.get("inline") and art.get("consent") == "ask_consent" and base(ret.get("widget")) == base(wid) \
                    and _same_act(wid, action, payload, ret, op):
                return {**a, "options": [str(o) for o in (art.get("options") or [])]}
    except Exception as e:  # noqa: BLE001
        note(e)
    return None
