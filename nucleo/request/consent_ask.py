"""Screen and voice share one pending question, its choices and a single claim on the held act."""
from __future__ import annotations

import unicodedata

from nucleo.request import base, note
from nucleo.request.inline_ask import held
from nucleo.request.inline_answer import ACTS


def yes_no() -> list[str]:
    """Localized choices in screen and voice order. Index zero grants consent."""
    try:
        from i18n import langs
        spec = langs.current_language()
        return [str(spec.answer_yes or "yes"), str(spec.answer_no or "no")]
    except Exception as e:  # noqa: BLE001
        note(e)
        return ["yes", "no"]


def _flat(text) -> str:
    n = unicodedata.normalize("NFKD", str(text or ""))
    return " ".join("".join(c for c in n if not unicodedata.combining(c)).casefold().split())


def _label(text):
    value = unicodedata.normalize("NFC", str(text or "").strip().casefold())
    return value[:-1] if value.endswith((".", "!", "。", "！")) else value


def declared_answer(text: str, options=None) -> str | None:
    """Only an unambiguous whole option can bypass interpretation. Quotes, questions and accents matter."""
    labels = [_label(o) for o in (yes_no() if options is None else options)]
    if len(labels) != 2 or not all(labels) or labels[0] == labels[1]:
        return None
    return dict(zip(labels, ("yes", "no"))).get(_label(text))


def interpreted(p, art, said, declared, reads):
    """The live question and the independent assessment must agree. Neither can grant by itself."""
    from conversation.manager.before_model import answer, observation
    from nucleo.circuit import asked_last, asker
    aid, evidence = p.get("ask_id"), answer.get()
    if not aid:
        return ""
    if (run := (art.get("claim") or {}).get("state") in ("accepted", "started")) or art.get("ask_id") != aid or art.get("state") != "pending":   # his answer to THIS is taken:
        return "taken" if art.get("ask_id") == aid and (run or art.get("state") == "answered") and reads != "changes" and not (evidence and evidence.reading in ("changes", "no")) else "retry"   # words that change nothing ask nothing
    start = (art.get("retained") or {}).get("kind") == "start"
    if observation.get() is None and not evidence:
        # Direct worker input has no model invocation. Rewriting a parked start always needs one.
        return "retry" if start and reads == "changes" else ""
    if (not evidence or not said or evidence.words != said or aid != evidence.ask_id
            or not evidence.gen or evidence.gen != art.get("gen")):
        return "retry"
    scoped = reads in ("changes", "neither") or (evidence and evidence.reading == "changes")
    if not scoped and not (asker.kind_of(art) == asker.KIND_CONSENT or art.get("decides")):
        return ""
    literal = declared_answer(said, art.get("options"))
    if scoped and not literal:
        if evidence.judge == "separate":
            return "separate"
        if reads == "neither" and not art.get("inline") and not start:
            return "" if evidence.reading == "not_an_answer" and evidence.judge == "aside" else "retry"
        return "" if reads == evidence.reading == "changes" and evidence.judge == "edit" else "retry"
    # `reads` answers or omitted: the task named is the identity; the assessment below decides (INI-103-T2)
    if (literal and literal != evidence.reading) or not asked_last.last(aid, any_line=bool(literal), gen=evidence.gen):
        return "retry"
    if evidence.reading == "no" and declared != "yes":
        return "no"
    return "yes" if evidence.reading == "yes" and declared in ("", "yes") and (evidence.sure or evidence.judge == "clear") else "retry"   # sure: no second verdict


def revision_scope(text, result):
    from nucleo.workers.exit_review import cites_instruction
    if result == "separate":
        return result
    key, _, link = result.partition(":")
    return key if key in ("edit", "aside") and cites_instruction(text, link.strip()) else "unknown"


def unconfirmed(art: dict, said: str) -> bool:
    """Only our inline actions can return unconfirmed. Worker questions and parked starts keep their owner."""
    ret = art.get("retained") or {}
    if not (art.get("inline") and art.get("consent") == "ask_consent" and str(said or "").strip()) \
            or str(ret.get("kind") or "") not in ("", *ACTS) or declared_answer(said, art.get("options") or None) == "yes":
        return False
    from nucleo.request import acts_of
    from widgets import effects
    return not (ret.get("widget") and any(effects.leaves(base(ret["widget"]), a) for a in acts_of(ret)))


def vouched_taken(ask_id: str, said: str) -> None:
    from voice.observer import emit
    emit("task", "semantic approval delivered", role="system", extra={"cat": "conversation", "ask_id": ask_id})


def _own_row(wid: str, action: str, text: str) -> str:
    """No request of this turn to hang it on (a card's endpoint, a gate outside a turn): its own row, with the trace."""
    from nucleo.circuit import asker
    from nucleo.request import model as _rq
    row = asker.open_row(text, kind=_rq.KIND, surface=base(wid))
    if row:
        try:
            from nucleo.circuit import ledger
            from voice import trace
            ledger.store().task_patch(row, trace_id=trace.current() or "")
            _rq.kept_act(row, wid, action)
        except Exception as e:  # noqa: BLE001
            note(e)
    return row


def ask_consent(wid: str, action: str, payload: dict | None, question: str, *, text: str = "", kind: str = "",
                op: dict | None = None, row: str = "", task_id: str = "", retained: dict | None = None,
                rec=None, source: tuple | None = None) -> tuple[str, str]:
    """THE one entry that builds a consent question (V2-950 P1), for a card's act, a card's delete or restore (`kind`,
    one of ACTS), a cluster act (`op`), an errand's start (`row` + `retained`) and a worker's held act (`rec`). The same
    act asked again — its declared fields, synonyms folded (`contract.fold_aliases`), the same `op` — is the question
    that already waits (V2-950 C2), whichever row asks again (an errand's start names no card). `(row, ask_id)` or `("", "")`.

    CRIT-C13 🔒 · An irreversible act of a card waits for his yes ON ITS ROW.
    — nodes 2.1613, 2.1616, 2.1624, 2.1692, 2.1826"""
    try:
        if rec is not None:
            from nucleo.cli import worker_api
            from widgets import confirm_gate
            w, a, inner = act_of({"action": action, "payload": payload})   # the item it names, bound for his yes (P5b)
            payload = {**payload, "payload": confirm_gate.bound(w, a, inner)} if w and isinstance(payload, dict) else payload
            n = _count_of({"action": action, "payload": payload})     # the count its question says, kept (P5)
            return str(getattr(rec, "uid", "") or ""), worker_api._register_ask(
                rec, question, action=action, options=yes_no(), source=source, requested=(retained or {}).get("requested", ""),
                retained={"action": action, "payload": payload, **({"n": n} if n is not None else {}),
                          **({"effective": retained["effective"]} if (retained or {}).get("effective") else {})})
        if not kind:
            from widgets import confirm_gate, contract
            payload = confirm_gate.bound(base(wid), action, contract.fold_aliases(base(wid), action, dict(payload or {})))
        same = open_for_widget(wid, action, payload, op=op) if wid else None
        if same is not None and _counted(same) == (retained or {}).get("n"):  # the same act, the same count:
            return str(same["task_id"]), str(same["ask_id"])  # the question that waits, said again by its gate
        if same is None and wid and not kind:  # another act on the same destination: ONE live question (P7a)
            same = open_for_widget(wid, payload=payload, at=destination(wid, action, payload))
        if same is not None:   # its count changed, or another act on its destination: its row asks again, and
            row = str(same["task_id"])    # the one before is superseded (`asker.ask`) — its act never runs (P5, P7a)
        from nucleo.request import model as _rq
        row = row or (_rq.opened(wid, action, text=text) if text or _rq.current() else "") or _own_row(
            wid, action, text or question)
        extra = {**({"kind": kind, "op": dict(op or {})} if kind else {}), **(retained or {})}
        ask_id = held(row, wid, action, payload, {"ok": False, "consent": "ask_consent"}, question=question,
                      options=yes_no(), task_id=task_id, retained=extra, entry=True, source=source) if row else ""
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


def act_of(retained: dict) -> tuple[str, str, dict]:
    """(widget, action, payload) of a kept act: a card's own (`widget`), or the worker's `widget_data` resolved."""
    if retained.get("widget"):
        return str(retained["widget"]), str(retained.get("action") or ""), dict(retained.get("payload") or {})
    if str(retained.get("action") or "") == "widget_data":
        from nucleo import on_his_behalf
        return on_his_behalf._resolve(dict(retained.get("payload") or {}))
    return "", "", {}


def _count_of(retained: dict) -> int | None:
    wid, action, payload = act_of(retained)
    from widgets import confirm_gate
    return confirm_gate.count(wid, action, payload) if wid and action else None


def recount(entry: dict, *, row: str = "", rec=None) -> dict | None:
    """Both executors recount at approval. Zero means already done. A changed count requires a new question."""
    retained = entry.get("retained") or {}
    said = retained.get("n")
    now = _count_of(retained) if said is not None else None
    if now is None or int(now) == int(said):
        return None
    if int(now) == 0:
        return {"outcome": "already", "done": "met"}
    return ask_again(entry, row=row, rec=rec, n=int(now)) or {"ok": False, "outcome": "stale"}


def ask_again(entry: dict, *, row: str = "", rec=None, n: int | None = None) -> dict | None:
    """Nothing runs: the same row asks again for the act its question holds NOW — another count (`recount`), or an act
    whose terms moved between his answer and its run (V2-979 step 5). Only the gate can issue a replacement question."""
    retained = entry.get("retained") or {}
    wid, action, payload = act_of(retained)
    if not (wid and action):
        return None
    from widgets import confirm_gate
    verdict = confirm_gate.decide(wid, action, payload) or {}
    if verdict.get("kind") != "ask" or not (q := str(verdict.get("question") or "").strip()):
        return None
    source = (entry["gen"], entry["rev"]) if entry.get("gen") else None
    if rec is not None:
        _row, ask_id = ask_consent("", str(retained.get("action") or ""), retained.get("payload"), q, rec=rec, source=source)
    else:
        _row, ask_id = ask_consent(wid, action, payload, q, row=row, retained={} if n is None else {"n": n}, source=source)
    return {"outcome": "asked_again", "ask_id": ask_id, "question": q} if ask_id else None


def _counted(ask: dict) -> int | None:
    """The count an open question said (`retained.n`, the widget's own), or None."""
    from nucleo.circuit import asker
    return (asker.artefact(str(ask.get("task_id") or "")).get("retained") or {}).get("n")


def _same_act(wid: str, action: str, payload: dict | None, retained: dict, op: dict | None = None) -> bool:
    """Is the retained act the one asked again? Its action, its `op`, and the fields its manifest DECLARES without case —
    a loose key the model adds is not another act; another selector value (another list, another message) is."""
    if (action and str(retained.get("action") or "") != action) or (op is not None and retained.get("op") != op):
        return False
    return payload is None or _declared(wid, action, payload) == _declared(wid, action, retained.get("payload") or {})


def _declared(wid: str, action: str, payload: dict) -> dict:
    from widgets import effects
    declared = (((effects._manifest(base(wid)).get("actions") or {}).get(action) or {}).get("payload") or {})
    return {k: _flat(payload.get(k)) for k in declared}


def act_terms(wid: str, action: str, payload: dict) -> list[str]:
    """Fingerprints for blocking repeats only. A declared list can repeat the action's own slots.
    A slot that is itself a list (e.g. the members of a group) is still one value."""
    from nucleo.circuit import ask_trace
    from widgets import effects
    spec = (effects._manifest(base(wid)).get("actions") or {}).get(action) or {}
    slots = {role: s.get("key") for role, s in (spec.get("slots") or {}).items() if isinstance(s, dict)}
    calls = [payload]
    for key, kind in (spec.get("types") or {}).items():
        if kind != "list" or key in slots.values() or not isinstance(payload.get(key), list):
            continue
        shared = {k: v for k, v in payload.items() if k != key}
        for part in payload[key]:
            if isinstance(part, dict):
                call = {**shared, **part}
                # The widget can resolve an implicit recipient. Compare every declared field either way.
                if "recipient" in slots and slots.get("text") in call:
                    calls.append(call)
    return [ask_trace.terms_of({"retained": {"widget": base(wid), "action": action,
                                             "payload": _declared(wid, action, call)}}) for call in calls]


def same_act(asked: dict, now: dict) -> bool:
    """THE identity of a held act, between the question and what runs on his answer: the same card and action, the same
    declared fields (`_same_act`: a loose key is not another act), the same count. A held act of no card (an errand's
    start, a matter, a notice) is its kind: what it carries is his own words, which his answer may add to."""
    asked, now = dict(asked or {}), dict(now or {})
    if asked.get("n") != now.get("n"):
        return False
    w0, a0, p0 = act_of(asked)
    wid, action, payload = act_of(now)
    if not (wid and action and w0 and a0):
        return (asked.get("kind"), asked.get("action"), bool(w0 or a0)) == (now.get("kind"), now.get("action"),
                                                                          bool(wid or action))
    return base(w0) == base(wid) and _same_act(wid, action, payload, {"action": a0, "payload": p0, "op": asked.get("op")},
                                               now.get("op"))


def destination(wid: str, action: str, payload: dict | None) -> str:
    """What an act acts on: its card and the value of the selector its manifest declares (`refs.id_field_for_action`),
    on the payload ALREADY bound (`confirm_gate.bound`). "" when it declares none, or names nothing: no destination."""
    from widgets import refs
    key = refs.id_field_for_action(base(wid), action)
    said = _flat(str((payload or {}).get(key) or "")) if key else ""
    return f"{base(wid)}:{key}={said}" if said else ""


def open_for_widget(wid: str, action: str = "", payload: dict | None = None, *, op: dict | None = None,
                    at: str | None = None) -> dict | None:
    """Voice and the widget button share a pending question. Match an action by its declared fields or any
    presented action at the same destination. An empty destination never matches."""
    if at == "":
        return None
    try:
        from nucleo.circuit import asker
        from nucleo.cli import worker_api
        for a in sorted(worker_api.open_asks(), key=lambda a: -int(a.get("since") or 0)):
            art = asker.artefact(a["task_id"])
            ret = art.get("as_asked") or art.get("retained") or {}   # what the question SAID, not what moved since
            if art.get("inline") and art.get("consent") == "ask_consent" and base(ret.get("widget")) == base(wid) \
                    and (_same_act(wid, action, payload, ret, op) if at is None else bool(a.get("said"))
                         and destination(wid, str(ret.get("action") or ""), ret.get("payload")) == at):
                return {**a, "options": [str(o) for o in (art.get("options") or [])]}
    except Exception as e:  # noqa: BLE001
        note(e)
    return None
