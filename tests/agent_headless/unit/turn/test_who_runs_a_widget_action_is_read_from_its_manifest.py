"""Who runs a widget action is read from its manifest: `external.send` ⇒ a task (CRIT-T2e, INI-078, 2026-11-22).

Measured on his engine the night of 2026-11-21: a WhatsApp group was created through a graft in the message owner —
created without asking, told done from a queue receipt, denied by the model, created again. The act leaves the
machine and its end lies outside the call, so it is a TASK: its worker asks at its exit door and verifies its
`done_when`. One reader decides it for every widget (`widgets/actions.classify`); no list of cases.

Read over EVERY widget's manifest and EVERY declared action: the runner is derivable, an act that leaves is a task
with an end state to verify, the two readers of «it leaves» agree, and a declared `playbook` exists. Disarmed: when
`classify` ignores `external.send`, the acts that leave run at the manager again and the class goes red.
"""
from __future__ import annotations

import pytest

from widgets import actions, effects, runtime


def _cases() -> list[tuple[str, str, dict]]:
    out = []
    for man in runtime.catalog():
        wid = str(man.get("id") or "")
        for name, spec in sorted((man.get("actions") or {}).items()):
            if isinstance(spec, dict):
                out.append((wid, name, spec))
    return out


CASES = _cases()


def test_the_catalogue_is_read_whole():
    assert len({w for w, _a, _s in CASES}) >= 10 and any(effects.spec_leaves(s) for _w, _a, s in CASES)


@pytest.mark.parametrize("wid,act,spec", CASES, ids=[f"{w}:{a}" for w, a, _s in CASES])
def test_every_declared_action_has_a_runner_its_manifest_derives(wid, act, spec):
    mode = actions.classify(spec, act)
    assert mode in (actions.FAST, actions.CONFIRM, actions.ESCALATE), mode
    leaves = effects.spec_leaves(spec)
    assert leaves == effects.leaves(wid, act), "the two readers of «it leaves» disagree"
    if leaves:
        assert mode == actions.ESCALATE, f"{wid}:{act} leaves the machine and runs at the manager ({mode})"
        assert spec.get("done_when") or str(spec.get("done_when_unreadable") or "").strip(), \
            f"{wid}:{act} is a task with no end state to verify"
    if mode == actions.ESCALATE and not leaves:
        assert spec.get("escalate") is True, f"{wid}:{act} is a task with no declaration that makes it one"
    if (pb := spec.get("playbook")) is not None:
        from nucleo.workers.prompts import playbook
        assert pb in playbook.NAMES, f"{wid}:{act} declares a playbook nobody has: {pb!r}"


def test_disarmed_the_acts_that_leave_run_at_the_manager_again(monkeypatch):
    """The test of the class goes red when `classify` stops reading `external.send`."""
    leaving = [(w, a, s) for w, a, s in CASES if effects.spec_leaves(s)]
    monkeypatch.setattr(actions, "_leaves", lambda spec: False)
    assert any(actions.classify(s, a) != actions.ESCALATE for _w, a, s in leaving), "the disarm changed nothing"


def test_a_group_act_asks_his_yes_by_its_type():
    """Creating a group puts the people he named in it: it touches other people, so it asks once at the exit — the
    same threshold as changing who is in one (H1, 22-nov: `standard` let it run unasked)."""
    from nucleo.events import vocabulary as voc
    for t in ("messaging.create_group", "messaging.group_members", "messaging.leave_group"):
        assert voc.asks_by_itself(t), t
    from nucleo.workers import exit_risk
    assert exit_risk.asks_by_itself("mensajeria", "create_group", {"platform": "whatsapp", "name": "w_trip",
                                                                     "members": ["w_ana"]})


def test_a_worker_runs_a_tasks_act_and_never_an_escalation_that_stays_here():
    """The bridge's policy: a task's act is the worker's, never refused — a group asks his yes (genesis `ask`, one
    question with its exit door's); an explicit `escalate` that does not leave stays refused to a worker."""
    from nucleo.cli import worker_policy as wp
    grp = {"widget_id": "mensajeria", "action": "create_group", "payload": {"platform": "whatsapp", "name": "w_trip",
                                                                            "members": ["w_ana"]}}
    assert wp.classify_act("widget_data", grp) == wp.CONFIRM
    nav = [a for w, a, s in CASES if w == "navegador" and s.get("escalate") is True and not effects.spec_leaves(s)]
    if nav:
        assert wp.classify_act("widget_data", {"widget_id": "navegador", "action": nav[0], "payload": {}}) == wp.DENY


def test_the_tasks_worker_reads_the_leaving_acts_own_method_from_its_first_act(monkeypatch):
    """The task the manager opens carries the act as `first_act`; its worker reads the method for ONE act that leaves
    (`send_errand.brief_block`: who each person is by `find_contact`, the act and its fields, the call as a hint) —
    never the generic playbook, and never for a message (its owner's)."""
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    from nucleo.request import send_errand
    grp = {"first_act": {"widget": "mensajeria", "action": "create_group",
                         "payload": {"platform": "whatsapp", "name": "w_trip", "members": ["w_ana"]}}}
    brief = send_errand.brief_block(grp)
    assert "mensajeria:create_group" in brief and "find_contact" in brief and "w_trip" in brief
    assert send_errand.brief_block({"first_act": {"widget": "mensajeria", "action": "send_to"}}) == ""
    assert send_errand.brief_block({"first_act": {"widget": "agenda", "action": "add_meeting"}}) == ""


def test_the_prefix_never_tells_the_model_a_widgets_task_is_held():
    """Measured in the sandbox (2026-11-22): «crea un grupo de WhatsApp…» → «no lo puedo hacer yo», because the prefix
    listed `messaging.create_group` among the acts held now. A widget's act that leaves is a task its door opens: its
    type is not held; one no widget action declares still is."""
    from nucleo.conversation_host import acts, prefix
    held = prefix.held_acts(acts.HostTools().catalog())
    for t in ("messaging.create_group", "messaging.group_members", "messaging.leave_group", "messaging.send_new"):
        assert t not in held, t
    assert "payment.authorize" in held
