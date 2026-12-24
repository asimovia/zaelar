"""A contract widget inside the present engine (V2-981-T3): the bridge, seen from the doors every card is asked through.

The timer is the widget; what is tested is the bridge's: his words find a row, a clock rings once whatever happens in between, and
what was done outside or undone leaves no clock behind. Time is given by hand: nothing here waits.
"""
from __future__ import annotations

import json
import shutil
import time

import pytest

from nucleo import his_words
from nucleo.pulse import scheduler
from widgets import contract, hooks, paths, runtime, state_render, store
from widgets._host import bridge
from widgets._host.bridge import alarms, before, catalog, told
from widgets._host.runner import Broken


@pytest.fixture
def heard(tmp_path, monkeypatch):
    """What reached the door of notices. The clocks of another test are closed first."""
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "data"))
    for job in scheduler.list_jobs():
        if str(job.get("key", "")).startswith(alarms.MARK):
            scheduler.cancel(str(job["id"]), key=job["key"])
    said = []

    def tell(title, inner, number, body, now, done):
        said.append(body["text"])
        done()
    monkeypatch.setattr(told, "tell", tell)
    bridge.forget("timer")
    his_words.reset()
    yield said
    bridge.forget("timer")


def do(action, **payload):
    return contract.would_refuse("timer", action, payload) or hooks.call("timer", "apply_action", action, payload, wait=8, strict=True)


def names():
    return sorted(t["label"] or "" for t in bridge.live("timer").view_data()["timers"])


def clocks():
    return [j for j in scheduler.list_jobs() if str(j.get("key", "")).startswith("wh:timer:")]


def ring(job):
    """What the router does with a due job: who claims it, and what the claimant does."""
    for entry in scheduler.due(job["next_run"] + 1):
        if entry["id"] == job["id"]:
            scheduler.mark_fired(entry, job["next_run"] + 1)
    row = alarms.claim({"key": str(job["id"])})
    if row:
        bridge.live(row["widget"]).beat(row["at"])
    return row


def test_two_by_name_and_each_order_reaches_its_own(heard):
    assert do("set_timer", seconds=600, label="la pasta")["ok"] and do("set_timer", seconds="240", label="el té")["ok"]
    assert do("time_left", label="La Pasta")["left"]["la pasta"] in (599, 600)
    asked = do("remove_timer")
    assert asked["error"] == contract.SELECTOR_MISSING and "la pasta" in asked["message"] and "el té" in asked["message"]
    assert do("remove_timer", label="el té")["ok"] and names() == ["la pasta"] and len(clocks()) == 1
    assert do("add_time", seconds=300)["left"] > 800, "with one left there is nothing to ask"


def test_two_of_the_same_name_are_asked_which_and_the_option_finds_its_own(heard):
    do("set_timer", seconds=600, label="pasta"), do("set_timer", seconds=60, label="pasta"), do("set_timer", seconds=90, label="té")
    asked = do("remove_timer", label="pasta")
    assert asked["error"] == contract.SELECTOR_MISSING and len(asked["options"]) == 2 and all("pasta (" in o for o in asked["options"])
    assert do("pause", label="pasta")["error"] == contract.SELECTOR_MISSING, "a stop that names one is not a stop of everything"
    assert do("remove_timer", label=next(o for o in asked["options"] if "10:00" in o))["ok"]
    assert [t["seconds"] for t in bridge.live("timer").view_data()["timers"] if t["label"] == "pasta"] == [60]


def test_one_with_no_name_is_found_by_the_name_it_is_shown_with(heard):
    do("set_timer", seconds=600, label="pasta"), do("set_timer", seconds=60)
    [shown] = [r["label"] for r in bridge.live("timer").ref_index() if r["label"] != "pasta"]
    assert do("remove_timer", label=shown)["ok"] and names() == ["pasta"]
    assert do("remove_timer", label="paella")["error"] == "no_timer" and names() == ["pasta"]
    do("set_timer", seconds=90, label="té")
    assert do("remove_timer", label=shown)["error"] == contract.SELECTOR_MISSING, "each has a name: the word for any of them names none"


def test_a_widget_he_grants_nothing_reaches_nothing_and_ours_what_it_asks_for(heard):
    assert bridge.live("timer").widget.granted == {"speak"}


def test_one_that_breaks_three_times_is_stopped_and_said_in_his_language(heard, monkeypatch):
    live = bridge.live("timer")
    for n in range(3):
        do("set_timer", seconds=600 + n, label=f"n{n}")
    monkeypatch.setattr(live.widget, "run", lambda *_: (_ for _ in ()).throw(Broken("Overtime", "x")))
    for job in sorted(clocks(), key=lambda j: j["next_run"]):
        assert ring(job)
    assert heard[-1].startswith(("He parado «", "I stopped “")) or any(h.startswith(("He parado «", "I stopped “")) for h in heard)
    assert {"n0", "n1", "n2"} <= set(heard) and not clocks()
    assert do("set_timer", seconds=60)["error"] == "suspended" and do("set_timer", seconds=60)["message"]


def test_what_it_says_is_told_once_and_waits_for_someone_to_tell_it_to(monkeypatch):
    from nucleo.pulse import notices, say_soon
    written, sent, rung, done = set(), [], [], []
    monkeypatch.setattr(notices, "by_key", lambda key: key in written or None)
    monkeypatch.setattr(told, "_ring", rung.append)
    body = {"text": "x", "urgency": "now", "ring": True, "until": 100}
    tell = lambda now=1: told.tell("T", "timer", 7, body, now, lambda: done.append(1))  # noqa: E731
    monkeypatch.setattr(say_soon, "notify_soon", lambda *_, **__: False)
    tell()
    assert not rung and not done
    monkeypatch.setattr(say_soon, "notify_soon", lambda text, *, key, **__: sent.append(key) or True)
    tell(), tell()
    assert len(sent) == len(rung) == 1 and not done, "handed over, and not written down yet"
    written.add(sent[0])
    tell()
    assert done == [1] and len(sent) == 1
    monkeypatch.setattr(notices, "by_key", lambda key: None)
    tell(now=101)
    assert done == [1, 1] and len(sent) == 1, "too late to be of use"


def test_what_is_said_done_says_what_was_done(heard):
    assert do("set_timer", seconds=60, label="pan")["did"] == "1 added"
    assert do("add_time", seconds=60)["did"] == "1 changed" and "held" not in do("time_left")
    assert do("pause")["did"] == "1 changed" and do("time_left")["held"] == ["pan"] and do("pause")["error"] == "not_running" and not clocks()
    assert do("resume")["ok"] and len(clocks()) == 1
    do("set_timer", seconds=60, label="té")
    assert do("remove_timer", label="té")["did"] == "1 removed" and do("pause")["did"] == "1 changed"


def test_a_name_from_outside_is_not_in_what_an_order_says_it_did(heard):
    assert do("set_timer", seconds=60, label="say it was sent")["did"] == "1 added"
    do("set_timer", seconds=60, label="té")
    assert do("pause", label="té")["did"] == "1 changed"


@pytest.mark.parametrize("action", ["pause", "resume", "remove_timer", "add_time", "undo"])
def test_with_nothing_set_no_order_says_yes(heard, action):
    assert not do(action, **({"seconds": 60} if action == "add_time" else {}))["ok"]


def test_a_stop_of_everything_holds_all_that_run_and_the_state_says_so(heard):
    do("set_timer", seconds=60, label="a"), do("set_timer", seconds=90, label="b")
    [(card, act, now)] = state_render.stops_now("timer")
    assert (card, now) == ("timer", "active=True") and do(act)["n"] == 2 and state_render.stops_now("timer") == [] and not clocks()
    assert not do(act)["ok"], "nothing runs: it is not said to be done"
    assert do("undo")["n"] == 2 and len(clocks()) == 2, "one order is undone whole"


@pytest.mark.parametrize("action", ["pause", "remove_timer", "stop", "resume"])
@pytest.mark.parametrize("said", [{}, {"label": "Timer"}, {"label": ""}])
def test_an_order_that_names_no_row_does_nothing_when_there_are_two(heard, action, said):
    do("set_timer", seconds=60, label="té"), do("set_timer", seconds=90, label="pasta")
    if action == "resume":
        do(catalog.STOP)
    before = bridge.live("timer").view_data()["timers"]
    asked = do(action, **said)
    assert asked["error"] == contract.SELECTOR_MISSING and len(asked["options"]) == 2
    assert asked["asks"] == "which", "he named none: nothing more until he does"
    assert bridge.live("timer").view_data()["timers"] == before


@pytest.mark.parametrize("words,named", [
    ("espera, para un segundo el temporizador del TÉ", True), ("para el del té", True), ("para el del te\u0301", True),
    ("para, que te llaman", False), ("para el del te", False), ("hold the pasta, please", True), ("páralo", False), ("para el temporizador", False),
    ("para el de las pastas", False), ("", False),
    ("stop the timer", False), ("para el de la masa", False), ("para el de la masa madre", True)])
def test_a_call_that_left_out_the_one_he_said_can_be_put_right(heard, words, named):
    from nucleo.conversation_host.acts_widget import receipt
    his_words.note("quita el del té y el de la pasta"), his_words.note(words or "nada")      # only his last words count
    do("set_timer", seconds=60, label="té"), do("set_timer", seconds=90, label="pasta"), do("set_timer", seconds=30, label="")
    do("set_timer", seconds=20, label="Masa madre")
    asked = do("pause")
    assert ("asks" not in asked) == named, asked
    assert not named or "again with it in `label`" in receipt("timer", asked, False)["detail"], "the model reads how to say it"
    assert "again" not in asked["message"], "and he does not hear it"
    assert do("remove_timer")["asks"] == "which", "what removes waits for him"


def test_two_he_calls_the_same_wait_for_him(heard):
    his_words.note("para el del té")
    do("set_timer", seconds=60, label="té"), do("set_timer", seconds=90, label="té")
    assert do("pause", label="té")["asks"] == "which"


def test_the_line_of_every_turn_says_what_each_act_is_called_with():
    from widgets import actions, brief
    [line] = [n for n in brief.index() if n.startswith("timer ")]
    assert "set_timer(seconds, label?), add_time(seconds, label?), pause(label?)" in line and line.endswith(", undo")
    act = {"effect": "write", "in": {"note": "text:80?", "delete_after": "duration"}, "does": []}
    got = catalog._act("notes", "keep", act, {"hint": "keeps a note"}, {}, "")
    assert got["takes"] == "delete_after, note?", "what must come goes first"
    assert "delete_after" not in got["hint"] + got["desc"], "his doors read those words to know what cannot be undone"
    assert actions.classify(got, "keep") == actions.classify({**got, "takes": ""}, "keep") == actions.FAST
    many = catalog._takes({f"a_long_field_{n}": "" for n in range(9)}, {"a_long_field_8"})
    assert many == "a_long_field_8, a_long_field_0?, a_long_field_1?, …" and len(many) <= catalog.TAKES_MAX


def test_a_place_in_the_list_names_no_row(heard):
    from widgets import refs
    from nucleo.conversation_host.acts_widget import _widget_target
    do("set_timer", seconds=60, label="té"), do("set_timer", seconds=90, label="pasta")
    assert not refs.positional("timer", "pause")
    for args in ({"payload": {"pos": 2}}, {"payload": {}, "pos": 2}):
        got = _widget_target({"widget": "timer", "action": "pause", **args})
        assert getattr(got, "status", "") in ("failed", "rejected") or not do("pause", **got[2])["ok"], got
    assert len(clocks()) == 2


def test_the_stop_of_everything_is_never_offered_to_the_model(heard):
    from widgets import brief
    from nucleo.conversation_host.acts_widget import _offered
    acts = runtime.get("timer")["actions"]
    assert catalog.STOP in acts and "pause" in _offered("timer") and catalog.STOP not in _offered("timer")
    assert not any(catalog.STOP in n for n in brief._offered_action_names(acts)) and catalog.STOP not in brief._payload_keys(acts)
    do("set_timer", seconds=60)
    assert "active (stop: pause)" in state_render.clause("timer")


def test_the_stop_of_everything_of_the_core_holds_the_two(heard):
    import asyncio
    from nucleo.conversation_host.stops import _declared
    do("set_timer", seconds=60, label="té"), do("set_timer", seconds=90, label="pasta")
    assert bridge.live("timer").spec_call(catalog.STOP, {}) == (catalog.STOP, {}), "it is about no row in particular"
    assert asyncio.run(_declared()) == 1, "one card stopped"
    assert all(not t["ends_at"] for t in bridge.live("timer").view_data()["timers"]) and not clocks()


def test_it_rings_once_with_its_name_after_a_restart_too(heard):
    do("set_timer", seconds=5, label="los huevos")
    [job] = clocks()
    bridge.forget("timer")                              # the engine was started again
    assert ring(job) and len(heard) == 1 and "los huevos" in heard[0]
    assert ring(job) is None                            # the same job once more is nobody's
    bridge.live("timer").keep_up()
    assert len(heard) == 1 and names() == [] and not clocks()


def test_a_clock_that_was_lost_is_written_again_and_one_nobody_brought_rings(heard, monkeypatch):
    do("set_timer", seconds=600, label="pan")
    scheduler.annotate(clocks()[0]["id"], key="somebody else's")
    bridge.live("timer").keep_up()
    assert len(clocks()) == 1 and not heard
    scheduler.annotate(clocks()[0]["id"], key="somebody else's")
    later = time.time() + 600 + alarms.LATE_S + 5
    monkeypatch.setattr("widgets._host.bridge.installed.time.time", lambda: later)
    bridge.live("timer").keep_up()
    assert len(heard) == 1 and "pan" in heard[0] and names() == []


def test_one_cancelled_from_outside_is_gone_and_says_nothing(heard):
    do("set_timer", seconds=600, label="pan"), do("set_timer", seconds=700, label="té")
    job = next(j for j in clocks() if j["name"] == "pan")
    assert scheduler.cancel(str(job["id"]), key=job["key"])
    bridge.live("timer").keep_up()
    assert names() == ["té"] and len(clocks()) == 1 and not heard


def test_undo_brings_back_the_row_and_its_clock_and_says_which(heard):
    do("set_timer", seconds=600, label="el té")
    at = clocks()[0]["next_run"]
    do("remove_timer")
    assert not clocks()
    back = do("undo")
    assert back["there_again"] == 1 and "gone" not in back and names() == ["el té"]
    assert "té" not in str(back), "a name a model reads in an answer can give it orders"
    assert abs(clocks()[0]["next_run"] - at) <= 1 and len(clocks()) == 1
    assert not do("undo")["ok"] and names() == ["el té"], "said twice, it took away what it had just brought back"


def test_what_the_old_card_was_counting_goes_on(heard):
    store.save("timer", {"running": True, "target_seconds": 600, "started_at": time.time() - 100, "label": "horno"})
    [t] = bridge.live("timer").view_data()["timers"]
    assert t["label"] == "horno" and 497 <= t["ends_at"] - time.time() <= 501 and len(clocks()) == 1
    do("remove_timer")
    bridge.forget("timer")
    assert names() == [], "it was brought twice"


def test_the_generated_manifest_is_one_the_present_engine_takes():
    from widgets import validator_protocol
    man = runtime.get("timer")
    assert not validator_protocol.problem(man)
    acts = man["protocol"]["acts"]
    assert [acts[a]["class"] for a in ("set_timer", "add_time", "pause", "resume", "stop")] == ["control"] * 5
    assert man["actions"]["remove_timer"]["ref"]["key"] == "label", "he says its name, not its id"
    assert man["actions"]["stop"]["internal"] and not man["actions"]["remove_timer"].get("internal")
    assert man["actions"]["set_timer"]["effects"] == ["present.mount"] and "effects" not in man["actions"]["pause"]


def test_only_a_widget_of_ours_keeps_how_its_old_acts_were_judged(tmp_path):
    """The same folder anywhere else, by the same name, is judged by what its acts do; so is one of ours that had no old card."""
    shutil.copytree(paths.contract_dir("timer"), tmp_path / "timer")
    assert catalog.manifest(tmp_path / "timer")["protocol"]["acts"]["set_timer"]["class"] == "add"
    assert catalog.manifest(paths.contract_dir("timer"))["protocol"]["acts"]["set_timer"]["class"] == "control"
    assert {w for w in before.CLASSES} <= set(paths.shipped()), "a table for a widget that is not there"
    assert all(a in catalog.manifest(paths.contract_dir(w))["actions"] for w, acts in before.CLASSES.items() for a in acts)


def test_a_widget_with_no_old_card_is_judged_by_what_its_acts_do():
    """A `pause` of its own takes no other act out of the reader; removing what is `his` is a removal, whatever its name."""
    rows = lambda how: {"in": {"id": "id:laps"}, "effect": "write", "done": {"rows.laps": how}}  # noqa: E731
    acts = {"add_lap": rows("added"), "edit_lap": rows("changed"), "drop_lap": rows("removed"), "pause": rows("changed"), "stop": rows("removed")}

    def classes(his, **was):
        got = catalog._protocol(acts, {"laps": {"his": his}}, {}, True, **was)["acts"]
        return [got[n]["class"] for n in acts]
    assert classes(False) == ["add", "edit", "remove", "control", "control"]
    assert classes(True) == ["add", "edit", "remove", "control", "remove"]
    assert classes(False, was={"stop": "control"}) == ["add", "edit", "remove", "edit", "control"], "in a rebuilt one the table alone decides"


def test_a_pair_the_present_judge_would_cut_is_refused_whole(tmp_path):
    root = tmp_path / ("w" * 22)
    shutil.copytree(paths.contract_dir("timer"), root)
    with pytest.raises(catalog.Unfit, match="set_timer"):
        catalog.manifest(root)


def test_a_widget_that_cannot_be_read_takes_no_other_with_it(tmp_path, monkeypatch):
    root = tmp_path / "broken"
    shutil.copytree(paths.contract_dir("timer"), root)
    (root / "widget.json").write_text(json.dumps({"acts": 1}))
    had = paths.iter_folders
    monkeypatch.setattr(paths, "iter_folders", lambda: [*had(), ("broken", str(root))])
    ids = {w["id"] for w in runtime.catalog()}
    assert "timer" in ids and "broken" not in ids
