"""nucleo/cli/worker_policy.py — the pure ALLOW/CONFIRM/DENY policy for Brain Worker requests (split out of
worker_api.py, 2026-08-17 modularization pass). This is the decision logic only: given an action + payload,
what's allowed, what needs confirmation, what's denied, and why (in terms the worker can act on). No I/O, no
FastAPI, no asyncio — everything here is independently unit-testable without the request/response plumbing
that stays in worker_api.py (which re-exports these names; existing callers, including tests that do
`from nucleo.cli.worker_api import deny_reason, _PRESTABLE_TOOLS`, needed no changes)."""
from __future__ import annotations

# ── policy by action (§v3·J) ────────────────────────────────────────────────────────────────────────────────
ALLOW, CONFIRM, DENY = "allow", "confirm", "deny"
# FlashBrain tools AVAILABLE TO LEND to workers (FILTERED catalog, not all of router.TOOLS — anti prompt-injection
# from hostile web content, §v3·B/J). Grows only with an explicit designation, never by accident.
_PRESTABLE_TOOLS = {"web_search", "scrape"}
# Never available to lend (operator-only by semantics).
_DENY_TOOLS = {"authenticate_web", "login_done", "confirm_widget_delete", "set_style_directive", "delete_widget",
               "restore_widget"}

# Actions understood by the request/response layer. Declared HERE, next to the policy, so the denial message
# cannot become out of date with respect to what `classify_act` actually accepts.
#: `push_channel` was here until V2-851 F2: CONFIRM in the policy and no executor, so his yes ran nothing («acción ALLOW
#: no ejecutable»), and no product prompt or bridge ever named a channel to push to. A worker's message leaves through
#: `widget_data` on a messaging card, which crosses the message door (`nucleo/workers/exit_gate.py`); and no act of his
#: writes into a cluster. Deleted rather than built: a second door for the same act is the parallel rail F0 measured.
_KNOWN_ACTS = ("mesh_thread", "ask_user", "decide", "use_tool", "read_widget", "show_widget", "close_widget", "widget_data",
               "schedule", "schedules", "unschedule", "schedule_form", "not_mine", "mesh_serve", "rules", "propose_rule",
               "file_put", "files", "verify", "state", "reviewed", "card", "widget_build")

def deny_reason(action: str, payload: dict) -> str:
    """Why the request is denied, IN TERMS THE WORKER CAN CORRECT.

    It stems from a failure observed live (2026-08-12, sailboat search): with the provider's search quota
    exhausted, the worker tried to borrow the brain's `web_search` —which IS available to lend— but requested it in
    the wrong form: `act web_search {"query":…}` instead of `act use_tool {"tool":"web_search","args":{…}}`.
    `classify_act` fell into its unknown-action branch and always returned the SAME phrase, «action not permitted
    for a worker». The worker read it as literally stated —that this capability is not permitted to a worker— and
    ABANDONED its only fallback route («the bridge's web_search action is not permitted for workers»), leaving the
    search without a search engine. A MALFORMED CALL and a FORBIDDEN capability cannot produce the same error: the
    first is fixed by retrying correctly, the second is not, and confusing them costs the entire task."""
    a = (action or "").strip()
    if a not in _KNOWN_ACTS:
        hint = ""
        if a in _PRESTABLE_TOOLS or a in _DENY_TOOLS:
            # the exact incident case: supplied the TOOL NAME where the ACTION belongs
            hint = (f' — «{a}» es una TOOL, no una acción: pídela con use_tool, '
                    f'p.ej. act use_tool {{"tool":"{a}","args":{{…}}}}')
        return (f"acción DESCONOCIDA «{a}»{hint}. Acciones válidas: {', '.join(_KNOWN_ACTS)}. "
                f"Esto NO es una prohibición: es una llamada mal formada, corrígela y reintenta.")
    if a == "use_tool":
        tool = str((payload or {}).get("tool") or "")
        if tool in _DENY_TOOLS:
            return (f"la tool «{tool}» no se presta a un worker (es del operador). No insistas por esta vía; "
                    f"si necesitas que él decida, usa ask_user.")
        return (f"la tool «{tool}» no está en el catálogo prestable. Prestables: "
                f"{', '.join(sorted(_PRESTABLE_TOOLS))}.")
    if a == "widget_data" and operator_only(payload):
        wid = str((payload or {}).get("widget_id") or (payload or {}).get("id") or "")
        return (f"«{(payload or {}).get('action')}» is one of the operator's own controls of «{wid}» (its manifest "
                f"declares \"worker\": false): it changes his view or the widget's settings, and a worker never "
                f"reconfigures or navigates his widgets. Read the widget with read_widget if you need its data; if the "
                f"errand needs that change, say so in your report — he makes it himself.")
    if a == "widget_data" and (why := contract_closed(payload)):
        return why
    if a == "widget_data":
        # The route out has to be one the worker can actually take (the V2-710 T0.2 lesson, and the same one
        # `deny_reason` itself was written for): naming only the declared actions left a worker with an
        # undeclared operation nowhere to go, while the generic door was right there.
        return ("data-op no permitida: esa acción no está DECLARADA en el manifest de ese widget (o el widget no "
                "existe). LEE el widget primero (read_widget) y usa una de sus acciones declaradas — y si lo que "
                "necesitas no lo cubre ninguna, usa la puerta genérica: rows.list/patch/delete/put con "
                "{collection, where:{…}} sobre las colecciones que te devuelve read_widget.")
    return "acción no permitida para un worker"


def operator_only(payload: dict) -> bool:
    """Does the widget DECLARE this action as the operator's own control (`"worker": false`)? (V2-807 T-16)

    A worker improvising against a card's controls is how a request for a capability nobody built became seven
    minutes of a worker switching his mail folders. The widget knows which of its actions only change what HE
    sees or how the card is configured, so it says so in its manifest; nothing is inferred from a name. An
    undeclared flag keeps today's path."""
    try:
        from nucleo.acts.frontend import declared_actions
        p = payload or {}
        wid = str(p.get("widget_id") or p.get("id") or "")
        act = str(p.get("action") or "").strip()
        spec = (declared_actions(wid) or {}).get(act)
        return isinstance(spec, dict) and spec.get("worker") is False
    except Exception as e:  # noqa: BLE001 — an unreadable manifest keeps today's path
        from loguru import logger
        logger.debug(f"worker_policy: operator-only flag unreadable: {e!r}")
        return False


def contract_closed(payload: dict) -> str | None:
    """Why an INSTALLED widget's act is closed to the worker by the row contract (V2-965 P3), or None: a widget built
    before it (a fork, his own) that names a row by a place keeps the act for his screen and loses it for the worker,
    which has none. The reading is `widgets.check.ids`'s; this door only asks."""
    try:
        from widgets.check import ids
        p = payload or {}
        return ids.closed_to_worker(str(p.get("widget_id") or p.get("id") or ""), str(p.get("action") or "").strip())
    except Exception as e:  # noqa: BLE001 — an unreadable manifest keeps today's path
        from loguru import logger
        logger.debug(f"worker_policy: row contract unreadable: {e!r}")
        return None


def classify_act(action: str, payload: dict, rec=None) -> str:
    a = (action or "").strip()
    if a in ("ask_user", "mesh_thread"):
        return ALLOW
    if a in ("find_contact", "confirm_send"):
        # V2-931 — a send's two steps: a read of his contacts, and the run of the act HE answered (the engine finds
        # it on the task's own question; the worker supplies nothing but the word).
        return ALLOW
    if a == "not_mine":
        # V2-844 F2 (V2-784 F5) — the worker hands back words the route folded into its errand that are not its
        # business: they become an errand of their own. It writes nothing and reaches nothing by itself.
        return ALLOW
    if a == "decide":
        # V2-726 A1 — a BOUNDED CHOICE among candidates the worker already holds. ALLOW without
        # confirmation because it is the least consequential act on this list: it reads nothing new,
        # writes nothing, reaches no widget and no connector. It returns which of the strings the
        # worker itself supplied fits best, and the worker still has to go and DO something through
        # one of the doors below — every one of which keeps its own policy. Denying it would only
        # push the same choice back into a reasoning round trip, which is the cost V2-726 exists to
        # remove: «find the formula», not «follow a script» (the Brain Worker doctrine).
        return ALLOW
    if a == "use_tool":
        tool = (payload or {}).get("tool", "")
        if tool in _DENY_TOOLS:
            return DENY
        return ALLOW if tool in _PRESTABLE_TOOLS else DENY
    if a in ("read_widget", "show_widget", "close_widget", "state", "reviewed", "card"):   # state/card: declarations, no data
        return ALLOW
    if a == "widget_build":            # a draft, its check, its install — which asks him when it would read his data
        return CONFIRM if _install_asks(payload, rec) else ALLOW
    if a == "widget_data":
        # THE GENERIC DATA DOOR IS OPEN TO THE WORKER IT WAS BUILT FOR (V2-710 T0.2). `widgets/rows.py`
        # (V2-707 F1) was born from a sentence about the Brain Worker — «puede perfectamente ver la
        # estructura de los datos y borrarlo todo […] el resto también tiene que ser posible» — and every
        # piece shipped except this wire: `cli.widget` documents `hbwidget rows`, `read_widget` hands over
        # the collection schema to write the expression with, and then the branch below answered DENY for
        # all four ops, because `frontend.action_mode` returns None for anything not DECLARED in the
        # manifest and `rows.*` is not declared there BY DESIGN — it is the door for what nobody declared.
        # The denial even told the worker to «read the widget and use one of its declared actions», advice
        # it cannot follow. Measured 2026-09-16: the door had no live caller at all.
        #
        # ALLOW and not CONFIRM, deliberately: the friction of this door is the RADIUS, not the verb. One
        # matching row runs (the store snapshots what it overwrites), several come back asking with the
        # count and the names, and every row is executed through the widget's OWN declared action — so the
        # V2-705 contract, the external mirror, the canvas refresh and the snapshot all still happen. A
        # CONFIRM here would put a second question in front of a gate that already asks the right one, and
        # would ask it on `rows.list`, which is a read.
        if str((payload or {}).get("action") or "").strip().startswith("rows."):
            return ALLOW
        if operator_only(payload) or contract_closed(payload):
            return DENY
        # V2-061: DATA-OP on a widget (reflect in the local MIRROR what happened in reality — e.g. remove from the
        # agenda an appointment already canceled on the web). The gate is the CANONICAL CATALOG (widgets/actions.py
        # via frontend.action_mode), the SAME one as FlashBrain: FAST→ALLOW, CONFIRM(irreversible)→CONFIRM.
        # ESCALATE/None (undeclared action) → DENY: a worker does not escalate a data-op or invent actions — have it
        # READ the widget first.
        # V2-719 — decided for THIS CALL, by the same rule the voice channel uses (`action_mode_now`, V2-712),
        # not for the action in the abstract. Measured 2026-09-17 21:26 (session 923f0adc, task «Invite Ivan
        # via Gmail»): the worker had read the chat, found «send me a calendar invite to: ivan@example.com»,
        # composed `agenda.invite {who: ivan@example.com, meeting: Ivan, date: 2026-09-17}` — and this branch
        # parked it on «¿Lo autorizas?» because `action_mode` reads the manifest flag alone. The voice channel,
        # asked the same call, answers FAST: level standard, one named recipient, no class rule. Two answers
        # to one call is exactly what «una sola regla de consentimiento» forbade; the operator, who had said
        # «asegúrate de que termine sin intervención humana», was the one the question went to.
        try:
            from nucleo.acts.frontend import action_mode_now
            from widgets import actions as _wa
            _inner = (payload or {}).get("payload")
            m = action_mode_now(str((payload or {}).get("widget_id") or (payload or {}).get("id") or ""),
                                str((payload or {}).get("action") or ""),
                                _inner if isinstance(_inner, dict) else {})
        except Exception:
            m = None
        if m == _wa.FAST:
            return ALLOW
        if m == _wa.CONFIRM:
            return CONFIRM
        if m == _wa.ESCALATE:       # an act that leaves is a TASK's (CRIT-T2e): the worker runs it, and its exit door
            return _task_act(payload)   # asks (C14); its declared friction still stands
        return DENY
    if a in ("file_put", "files", "verify"):
        # V2-851 F2 §3 — the task's own files (slots of ITS row) and the circuit's verdict on its end state: they
        # reach nothing outside the task, and `verify` never closes it (`circuit.settle` does).
        return ALLOW
    if a == "rules":
        return ALLOW           # V2-851 F2: his rules as DATA — a read; the door of each act still applies them
    if a == "propose_rule":
        return CONFIRM         # V2-851 F2: a worker never writes a gate silently — his yes, then `rules.shape.write`
    if a == "mesh_serve":
        # V2-851 F2 — the errand text leaving to a third-party agent: ALLOW here, decided at its exit gate
        # (`nucleo/workers/exit_gate.mesh`: outbound scan, the consent class, the session's taint).
        return ALLOW
    if a == "schedule_form":
        return ALLOW           # INI-090 S1 F3: the form of the row this run belongs to — its door checks every step
    if a in ("schedules", "unschedule"):
        # V2-883 — his scheduled jobs are an OBJECT with one reader and one door by reference: a worker holding an
        # order over one (an old errand) reads them and cancels the ONE its reference names, through the same door the
        # turn uses (`scheduler.unschedule`, which refuses a reference naming none or several). ALLOW for the reason
        # `schedule` is: internal, visible in its panel, and the door never guesses which.
        return ALLOW
    if a == "schedule":
        # V2-249 — SCHEDULE A REMINDER. A worker tasked with «remind them on Wednesday» could not do it: the
        # capability did not exist, and it would SAY that it had done so and write it durably to memory (the
        # «self-scoring pill» that the harness has been measuring over several rounds). It was a gap, not a pending
        # decision: a Brain Worker already operates widgets, drives the browser, and writes to memory — this
        # system's security is a FILTER, not a short permission list.
        #
        # ALLOW rather than CONFIRM, for comparison with its neighbors: a send asks (the message door) because it goes
        # OUTWARD and cannot be undone; a scheduled reminder is internal, visible in its panel, and canceled with
        # one gesture. Its filter: grant the capability and enforce the LIMIT when it is
        # executed (per-task cap, `schedule` must parse, and the reminder remains attributed to whoever created it).
        return ALLOW
    return DENY                # unknown → deny (fail-safe)


def _install_asks(payload: dict, rec=None) -> dict:
    """What installing this draft must ask him first (`widgets/access.asks`): {} for a draft, a check, an install
    that reads nothing of his the installed widget did not already — and for a draft the door has not yet checked
    green as it stands (INI-083 N3: his yes is spent only on what the door would install; the install itself checks
    it first, and asks then). With no row to read a check from, it asks (fails closed)."""
    p = payload or {}
    if str(p.get("verb") or "") != "install" or not p.get("folder"):
        return {}
    from nucleo.cli import worker_api_widget
    if rec is not None and not worker_api_widget.checked_green(rec, str(p["folder"])):
        return {}
    from widgets import access
    return access.asks(str(p["folder"]))


def _confirm_question(action: str, payload: dict, rec=None) -> str:
    """The question put to him, in HIS language (the table in `i18n/langs.py`, never a literal here)."""
    from i18n import langs as _lg
    sp = _lg.current_language()
    if action == "widget_build":
        ask = _install_asks(payload, rec)
        what = _lg.words("widget_uses.and").join(_lg.words(f"widget_uses.{u.split('.')[0]}") for u in ask.get("reads", []))
        calls = _lg.words("widget_uses.calls").format(hosts=", ".join(ask["hosts"])) if ask.get("hosts") else ""
        return sp.worker_confirm_widget_uses.format(widget=ask.get("widget", ""), what=what, calls=calls)
    if action == "propose_rule":
        return sp.worker_confirm_rule.format(rule=str((payload or {}).get("sentence") or "")[:200])
    if action == "widget_data":
        wid = (payload or {}).get("widget_id") or (payload or {}).get("id") or ""
        return sp.worker_confirm_widget.format(action=(payload or {}).get("action") or "", widget=wid)
    return sp.worker_confirm_generic.format(action=action)


def _task_act(payload: dict) -> str:
    """A worker's act its manifest makes a task (`external.send`): the friction of THIS call (`action_mode_now`,
    `runner=False`) — ALLOW or CONFIRM; its exit door asks too (C14). An explicit `escalate` that does not leave stays
    DENY: a worker does not escalate."""
    try:
        from nucleo.acts.frontend import action_mode_now, declared_actions
        from widgets import actions as _wa, effects as _fx
        p = payload or {}
        wid, act = str(p.get("widget_id") or p.get("id") or ""), str(p.get("action") or "").strip()
        if not _fx.spec_leaves((declared_actions(wid) or {}).get(act)):
            return DENY
        inner = p.get("payload") if isinstance(p.get("payload"), dict) else {}
        return CONFIRM if action_mode_now(wid, act, inner, runner=False) == _wa.CONFIRM else ALLOW
    except Exception:  # noqa: BLE001 — unreadable: refused, never run blind
        return DENY
