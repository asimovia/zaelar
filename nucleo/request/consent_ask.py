"""nucleo/request/consent_ask.py — a card's irreversible act waits for his yes ON ITS ROW (V2-857 phase 3).

The question used to live in this process's memory (`widgets.confirm._PENDING`, 90 s) and its yes was read by a word
list before the brief: a restart or a barge-in lost it, and «ok, book it» once sent a mail. Now it is one more
durable question of the one asker (`inline_ask.held` → `circuit/asker`): the request's inline row waits with its
`ask_id`, the act is retained on the row, the two answers are DECLARED candidates (the screen's buttons:
`#0` yes, `#1` no) and the screen shows as buttons, the card's own button answers the same `ask_id`
(`widgets/confirm_answer.py`), and the yes re-runs the act through its own door once (`inline_ask.rerun`, `take`).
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


#: The acts that are not a card's data-op but still wait for his yes on a ROW (V2-857 phase 3, the operator's
#: decision 2026-11-06: «sí, tarea con fila»): deleting or restoring a card, connecting a cluster, a held cluster send.
#: Each is what his yes runs — the same door the old in-memory resolver ran, now from the row (`inline_ask.rerun`).
ACTS = {f.__name__.lstrip("_"): f for f in (_delete, _restore, _cluster)}   # keyed by its door's own name


def _own_row(wid: str, action: str, text: str) -> str:
    """No request of this turn to hang the question on (a card's endpoint, a gate reached outside a turn): the act gets
    its own row through the asker, so the question still waits durably and never only in memory (V2-878 §4)."""
    from nucleo.circuit import asker
    from nucleo.request import model as _rq
    row = asker.open_row(text, kind=_rq.KIND, surface=base(wid))
    if row:
        try:
            from nucleo.circuit import ledger
            ledger.store().task_patch(row, outcome=f"{wid}:{action}")
        except Exception as e:  # noqa: BLE001
            note(e)
    return row


def ask_consent(wid: str, action: str, payload: dict | None, question: str, *, text: str = "", kind: str = "",
                op: dict | None = None) -> tuple[str, str]:
    """An irreversible act of a card (`confirm:true`, or the one consent rule's ASK_CONSENT) waits for his yes ON ITS
    ROW through the one asker (V2-857 phase 3). It used to wait in this process's memory (`widgets.confirm._PENDING`,
    90 s) and its yes was read by a word list before the brief: a restart or a barge-in lost the question, and «ok,
    book it» sent a mail. Now the request's inline row (`request.model.opened`) waits with its `ask_id`, the act is
    retained on the row, the two answers are DECLARED candidates (the screen's buttons: `#0` yes,
    `#1` no) and the screen shows as buttons, and the yes re-runs the act through its own door (`rerun`). Returns
    `(row, ask_id)`, or `("", "")` when no row could be opened — the caller then keeps the act's old gate."""
    try:
        from nucleo.request import model as _rq
        row = (_rq.opened(wid, action, text=text) if text or _rq.current() else "") or _own_row(wid, action,
                                                                                              text or question)
        if not row:
            return "", ""
        ask_id = held(row, wid, action, payload, {"ok": False, "consent": "ask_consent"}, question=question,
                      options=yes_no())
        if not ask_id:
            return "", ""
        if kind:                                      # not a data-op: what his yes runs is one of ACTS
            from nucleo.circuit import asker
            art = asker.artefact(row)
            art.setdefault("retained", {}).update(kind=kind, op=dict(op or {}))
            asker.keep(row, art)
        try:
            from voice.observer import emit
            emit("task", "⚠️ an irreversible act waits for his yes on its row", role="system",
                 text=f"{base(wid)}:{action} · {question[:120]}",
                 extra={"cat": "flash", "task_id": row, "ask_id": ask_id, "widget": base(wid), "action": action,
                        "consent": "ask_consent"})
        except Exception as e:  # noqa: BLE001
            note(e)
        return row, ask_id
    except Exception as e:  # noqa: BLE001 — a question that could not reach its row keeps the old gate
        note(e)
        return "", ""


def _same_act(wid: str, action: str, payload: dict | None, retained: dict) -> bool:
    """Is the retained act the one asked again? Its action, and the fields its manifest DECLARES compared without case
    — a loose key the model adds («confirmar: true») is not another act; another selector value (another list) is."""
    if action and str(retained.get("action") or "") != action:
        return False
    if payload is None:
        return True
    from widgets import effects
    declared = (((effects._manifest(base(wid)).get("actions") or {}).get(action) or {}).get("payload") or {})
    held = retained.get("payload") or {}
    return all(_flat(str((payload or {}).get(k) or "")) == _flat(str(held.get(k) or "")) for k in declared)


def open_for_widget(wid: str, action: str = "", payload: dict | None = None) -> dict | None:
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
                    and _same_act(wid, action, payload, ret):
                return {**a, "options": [str(o) for o in (art.get("options") or [])]}
    except Exception as e:  # noqa: BLE001
        note(e)
    return None
