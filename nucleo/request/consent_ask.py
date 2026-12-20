"""nucleo/request/consent_ask.py — the ONE entry of a consent question: an act waits for his yes ON ITS ROW.

`ask_consent` opens it through the one asker (`inline_ask.held` → `circuit/asker`): the row waits with its `ask_id`, the
act is retained on it, its two answers are DECLARED (`#0` yes, `#1` no: the screen's buttons, the card's own button
`widgets/confirm_answer.py`), and the yes re-runs the act through its own door once (`inline_ask.rerun`, `take`).
"""
from __future__ import annotations

from nucleo.request import base, note
from nucleo.request.inline_ask import held
from nucleo.request.inline_answer import ACTS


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


def _flat(text) -> str:
    import unicodedata
    n = unicodedata.normalize("NFKD", str(text or ""))
    return " ".join("".join(c for c in n if not unicodedata.combining(c)).casefold().split())


def _words(text: str) -> list[str]:
    import re
    return re.findall(r"\w+", text)


def declared_answer(text: str, options=None, *, lead: bool = False) -> str | None:
    """'yes' | 'no' | None — his reply IS one of the question's two DECLARED answers (`options`, default `yes_no()` in
    his language): the whole reply, accents, case and punctuation aside. The one reader of a yes/no that is not the
    screen's pick (V2-878 §4b) — a declared datum of the row, never a word table; anything longer is read by whoever drives the act.
    `lead`: his words only START with the declared yes, accents kept («Sí, adelante», never «Si quieres…») — the proof
    half of a longer yes; it decides only with the model's `is: yes` beside it (`vouched_yes`, INI-042 H2)."""
    opts = [str(o) for o in (options or yes_no())][:2]
    said = _words(_flat(text))
    for verdict, opt in zip(("yes", "no"), opts):
        if said and said == _words(_flat(opt)):
            return verdict
    words, yes = _words(str(text or "").casefold()), _words(opts[0].casefold())
    return "yes" if lead and yes and words[:len(yes)] == yes else None


def vouched_yes(p: dict, art: dict, said: str, declared: str, reads: str = "") -> str:
    """'yes' when his LONGER words (`said`, routed by `task_say` to process `p`) START with the declared yes of its
    yes/no question (`art`: one DECLARED so — a consent question, or one that declares the requirement it decides —
    INI-083 N16: a `--decides` question took only its bare declared yes), heard last but for lines of ours that asked nothing
    (`asked_last.last(any_line=False)`: only another QUESTION displaces it), AND the model that read them whole
    declares them a plain yes to it (`is`): his words are the proof, `is` only the veto — it never makes a yes (INI-042
    H2). A yes that carries a change (`reads: changes`, the manager's verdict) stays undecided: its worker reads it. A
    bare answer is not: it carries nothing the model can check, and after a line of ours it may answer that line (C1).
    '' otherwise, and the answer door reads his words as always."""
    from nucleo.circuit import asked_last, asker
    ask, opts = str(p.get("ask_id") or ""), art.get("options") or None
    yes_no = asker.kind_of(art) == asker.KIND_CONSENT or bool(art.get("decides"))   # what it declares, never its shape (options)
    if declared != "yes" or reads == "changes" or not ask or not yes_no or declared_answer(said, opts) \
            or declared_answer(said, opts, lead=True) != "yes" or not asked_last.last(ask, any_line=False, gen=art.get("gen")):
        return ""
    return "yes"


def unconfirmed(art: dict, said: str) -> bool:
    """His words to a one-step act of OURS waiting on its consent question (`art`: an inline row holding a card's own
    act or one of `ACTS`) are not its declared yes: no worker stands behind the row to read them, so they are delivered
    as not confirmed and the model that drives the act gets it back (INI-042 E1). Structural, never the model's `is`;
    never an errand's start, a matter or a notice (their readers keep his words) nor an act that leaves (its worker's)."""
    ret = art.get("retained") or {}
    if not (art.get("inline") and art.get("consent") == "ask_consent" and str(said or "").strip()) \
            or str(ret.get("kind") or "") not in ("", *ACTS) or declared_answer(said, art.get("options") or None) == "yes":
        return False
    from nucleo.request import acts_of
    from widgets import effects
    return not (ret.get("widget") and any(effects.leaves(base(ret["widget"]), a) for a in acts_of(ret)))


def vouched_taken(ask_id: str, said: str) -> None:
    """The answer door TOOK a yes `vouched_yes` proved: counted in the Master, with whether it decided past a line of
    ours — what tells whether the rule misfires. Never for a delivery that failed."""
    from nucleo.circuit import asked_last
    from voice.observer import emit
    emit("task", "👍 his yes, vouched by the model, decided its question", text=said[:160], role="system",
         extra={"cat": "conversation", "ask_id": ask_id, "past_our_line": not asked_last.last(ask_id)})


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
    """His yes authorised the count its question said (`retained.n`, the widget's own): counted AGAIN at that yes by
    BOTH executors (the inline row's `rerun` and the worker's `_run_retained`), before anything runs. No count, or the
    same → None: it runs. Nothing left → `{"outcome": "already", "done": "met"}`. Another count → nothing runs and the
    same row asks again with it → `{"outcome": "asked_again", "ask_id", "question"}` (V2-950 P5)."""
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
    whose terms moved between his answer and its run (V2-979 step 5). None when it holds no card act to ask about."""
    retained = entry.get("retained") or {}
    wid, action, payload = act_of(retained)
    if not (wid and action):
        return None
    from widgets import confirm_gate
    q = str((confirm_gate.decide(wid, action, payload) or {}).get("question")
            or confirm_gate.own_question(wid, action, payload) or "")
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
    """The open consent question an act of card `wid` waits on (its row, ask_id and options), or None — what the
    card's own Yes/No button answers (`POST /widgets/{id}/confirm`), so the button and the voice answer ONE question.
    `wid` may be a native surface's reserved id (the Clusters tab). With `action` (and `payload`), only a question
    held for THAT act (`_same_act`): what a repeated act reuses instead of opening a second row (V2-950 C2). With
    `at` (a `destination`), the question said for ANY act on that destination (P7a); `at=""` finds none."""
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
