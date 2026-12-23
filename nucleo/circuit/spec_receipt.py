"""The RECEIPT an end state declares (`spec.RECEIPT`: the artefact slot a door writes when its act is done) — owed
until written after the row's end state was born, and what it measured rules the row's end. Split from `spec` by
concern (INI-083 N11); `spec` re-exports every name."""
from __future__ import annotations

from loguru import logger


def _spec():
    from nucleo.circuit import spec          # read at call time: `spec` re-exports this module
    return spec


def receipt_owed(uid: str, done_when: dict | None) -> str:
    """Why the receipt this end state declares is missing, or "": its slot on row `uid`, written after it was born."""
    slot = str((done_when or {}).get(_spec().RECEIPT) or "") if isinstance(done_when, dict) else ""
    if not slot:
        return ""
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(uid, slot) if uid else None
    except Exception as e:  # noqa: BLE001 — unread: owed, the row is not done on a receipt nobody read
        logger.debug(f"spec: the receipt {slot} of {uid} unread — {e!r}")
        got = None
    born = float((_spec().of_task(uid) or {}).get("born") or 0)
    if isinstance(got, dict) and float(got.get("at") or 0) >= born:
        return ""
    return f"the receipt «{slot}» its end state needs was not written after this task began"


def by_receipt(uid: str, done_when: dict | None) -> tuple[str, str] | None:
    """The end read off the receipt THIS row's door wrote, when it carries what that door measured (`criteria`: id →
    status of the cut it installed) — never the widget as it stands now, which may be the copy it started from or
    another row's cut (INI-083 N11). None when the receipt measured nothing: the end state is read as before."""
    slot = str((done_when or {}).get(_spec().RECEIPT) or "") if isinstance(done_when, dict) else ""
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(uid, slot) if uid and slot else None
    except Exception as e:  # noqa: BLE001 — unread: judged as before
        logger.debug(f"spec: the receipt {slot} of {uid} unread — {e!r}")
        return None
    measured = got.get("criteria") if isinstance(got, dict) else None
    if not isinstance(measured, dict) or not measured:
        return None
    left = [i for i, status in measured.items() if status != "met"]
    return ("unmet", f"not met in the cut this task installed: {', '.join(left)}") if left else ("met", "")


def his_no(uid: str, done_when: dict | None = None) -> str:
    """The end his no withdrew (`withdrawn`), said as HIS decision with the act he refused (`declined`); '' when his no
    withdrew nothing. The one writer of every close (`circuit._settle_row`) ends such a row with it (INI-083 N11)."""
    if not withdrawn(uid, done_when):
        return ""
    from nucleo.circuit import declined, verdict
    return f"{verdict.REASONS['said_no']}: {declined(uid).get('action') or 'the act'}"


def followed(entry):
    """The complete list, including tasks stored with a single receipt."""
    if entry.get("receipts"):
        return list(entry["receipts"])
    return [entry] if entry.get("source") == "send" and entry.get("done_when") else []


def provisional(goal, template):
    """Only one positive witness. An exact count, an upper bound or any extra predicate must still be checked."""
    if isinstance(goal, dict) and set(goal) in ({"all"}, {"any"}):
        goal = next(iter(goal.values()))
    if isinstance(goal, list) and len(goal) == 1:
        goal = goal[0]
    from widgets import rows
    if not isinstance(template, dict) or not isinstance(template.get("where"), dict):
        return False
    if not isinstance(goal, dict) or goal.get("count", {"min": 1}) != {"min": 1}:
        return False
    where = goal.get("where")
    return (isinstance(where, dict) and len(where) == 1 and rows.operator(next(iter(where))) in ("=", "~")
            and goal.get("expect", "present") == "present" and rows.matches(template["where"], where)
            and {k: v for k, v in goal.items() if k not in ("count", "expect", "where")} == {
                k: v for k, v in template.items() if k != "where"})


def matches_goal(uid: str, wid: str, action: str, payload: dict) -> bool:
    """Before dispatch the worker's goal has no act id. Compare its predicates with the
    widget's postcondition while the refused call is available. Keep no copy of its data."""
    from nucleo.circuit import baseline, verify
    from widgets import rows
    spec = _spec()
    entry = spec.of_task(uid) or {}
    goal = verify._clauses(entry.get("done_when"))[1]
    if not goal or entry.get("act"):
        return True  # withdrawn checks the durable identity when one exists
    rendered = spec._fill(spec.template_of(wid, action), payload)
    effects = verify._clauses(rendered)[1]
    declaration = (spec._manifest(wid).get("actions") or {}).get(action) or {}
    # Only composed slots carry content. A recipient or channel cannot witness the message.
    composed = {slot["key"]: payload[slot["key"]] for slot in (declaration.get("slots") or {}).values()
                if isinstance(slot, dict) and slot.get("from") == "composed" and slot.get("key") in payload}
    content = {rows._fold(v) for v in composed.values()}
    listed = lambda c: str(rows.spec(wid, c).get("key") or c)   # noqa: E731 — `sends` reads the `outbox` it records
    from widgets import directory   # the person a selector names: the action's own resolver, never a text compare
    keys = [s["key"] for s in (declaration.get("slots") or {}).values() if isinstance(s, dict) and s.get("from") ==
            "his_words" and s.get("key") in payload]
    him = {directory.subject_id(str(payload[k])) for k in keys} - {""}
    names = {f for c in verify._clauses(spec.template_of(wid, action))[1] + verify._clauses(declaration.get(
        "provisional_goal"))[1] for k, v in (c.get("where") or {}).items() if v in {f"{{{x}}}" for x in keys}
        | {f"{{{x}?}}" for x in keys} for f in rows._split(k)[0].split("|")} | set(keys)   # or the slot's own key

    def covers(clause, effect):
        if verify.kind_of(clause) != "rows" or verify.kind_of(effect) != "rows":
            return False
        # A refusal has no result row to verify. Require the declared effect to witness every
        # extra constraint (including with, acted and count). Baseline ids are a snapshot only.
        expected = clause.get("expect", "present")
        declared_end = effect.get("expect", "present")
        if expected != declared_end and (expected, declared_end) != ("present", "added"):
            return False
        if not isinstance(clause.get("with", {}), dict):
            return False
        if not baseline.stated_values(clause).issubset(content | baseline.stated_values(effect)):
            return False
        for key, want in clause.items():
            if key == "collection" and listed(want) == listed(effect.get(key)) or key == "count" and want == {"min": 1}:
                continue   # the same list; one positive witness, which this call's own receipt is
            if key not in ("where", "with", "baseline_ids", "expect") and (key not in effect or effect[key] != want):
                return False
        declared = effect.get("where") or {}
        # A selector may name several alternative fields. Only positive values can witness a match.
        values = {field: value for key, value in declared.items() if rows.operator(key) in ("=", "~")
                  for field in rows._split(key)[0].split("|")}
        for key, want in (clause.get("where") or {}).items():
            if key in declared and declared[key] == want:
                continue
            field, op = rows._split(key)
            if field in composed and rows.matches({field: composed[field]}, {key: want}):
                continue   # what he asked said is the call's own composed text: the act carries it
            if field in names and him and directory.subject_id(str(want)) in him:
                continue   # the name he said is the person this call reaches (its receipt alone is then exact)
            # A substring can find a row, but only the whole selector can withdraw its goal.
            match = field if op == "~" else key
            if not any(f in values for f in field.split("|")) or not rows.matches(values, {match: want}):
                return False
        return True

    return all(any(covers(c, effect) for effect in effects) for c in goal)


def _message_goal(uid, no, done_when):
    """A message can have other recipients or other work. Only a sole delivery ends on this refusal.
    Older decisions name just the action: recover its declaration from the goal's widget."""
    from nucleo.circuit import ledger, verify
    from nucleo.workers.prompts.playbook import MESSAGE
    from nucleo.workers.exit_risk import family
    playbook = (ledger.store().task_get(uid) or {}).get("playbook")
    if no.get("matches_goal") is False or (playbook and playbook != MESSAGE):
        return False
    mode, clauses = verify._clauses(done_when)
    if not clauses:
        return not done_when and playbook == MESSAGE and no.get("send", False)
    if (mode == "all" and len(clauses) > 1) or any(
            "count" in c and not verify._count_ok(1, c["count"]) for c in clauses):
        return False
    wid = no.get("widget") or clauses[0].get("widget")
    action = no.get("action")
    if not wid or not action or family(wid, action) != "send":
        return False
    targets = {_spec().target_of(c) for c in verify._clauses(_spec().template_of(wid, action))[1]}
    return bool(targets) and all(_spec().target_of(c) in targets for c in clauses)


def withdrawn(uid: str, done_when: dict | None = None) -> bool:
    """Only a refusal of the current goal's writer or its sole delivery withdraws the goal."""
    from nucleo.circuit import declined
    if not uid or not (no := declined(uid)):
        return False
    entry = _spec().of_task(uid) or {}
    if float(no.get("at") or 0) < float(entry.get("born") or 0):
        return False
    dw = done_when or entry.get("done_when")
    if any(entry.get(k) and entry[k] != no.get(k) for k in ("action", "act")):
        return False
    slot = str((dw or {}).get(_spec().RECEIPT) or "") if isinstance(dw, dict) else ""
    if slot:
        return str(no.get("writes") or "") == slot
    return _message_goal(uid, no, dw)


def owed(uid: str, done_when=None) -> str:
    """What row `uid`'s end state still owes — its receipt — or "": the one clause read at ANY close (`circuit.settle`:
    a row closed done while it owes one ends unfinished, INI-083 N2), unless his no withdrew it. `done_when` defaults
    to the row's own spec."""
    dw = done_when if isinstance(done_when, dict) and done_when else (_spec().of_task(uid) or {}).get("done_when")
    return receipt_owed(uid, dw) if isinstance(dw, dict) and not withdrawn(uid, dw) else ""


def end(uid: str, done_when: dict | None, state: str, by: str, why: str = "") -> tuple | None:
    """The end the receipt rules for a close that brings `state` by `by`, read at EVERY close before that state (INI-083
    N20/N21, one rule): his no → cancelled by him, whatever close came; a `done` that still owes its receipt →
    unfinished; HIS stop (`stopped`, by him) over a met receipt written in THIS run (after the end was last born) →
    done, stopped after it; an unmet receipt under his stop stays cancelled, and is told by that receipt.
    Returns (state, verdict, why, outcome, by) — outcome None keeps the closer's — or None: the close stands."""
    if state not in ("done", "failed", "cancelled"):
        return None
    if no := his_no(uid, done_when):
        return "cancelled", "skipped", "said_no", no, "him"
    dw = done_when if isinstance(done_when, dict) and done_when else (_spec().of_task(uid) or {}).get("done_when")
    if not (isinstance(dw, dict) and dw.get(_spec().RECEIPT)):
        return None
    if receipt_owed(uid, dw):
        return ("failed", "unmet", "", None, by) if state == "done" else None
    if (state, by, why) == ("cancelled", "him", "stopped") and (by_receipt(uid, dw) or ("met",))[0] == "met":
        return "done", "met", "stopped_after", None, "him"
    return None
