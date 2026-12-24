"""A contract widget inside the present engine (V2-981-T3): the bridge, seen from the doors every card is asked through.

The timer is the widget; what is tested is the bridge's: his words find a row, a clock rings once whatever happens in between, and
what was done outside or undone leaves no clock behind. Time is given by hand: nothing here waits.
"""
from __future__ import annotations

import json
import shutil
import time

import pytest

from nucleo.pulse import scheduler
from widgets import contract, hooks, paths, runtime, state_render, store
from widgets._host import bridge
from widgets._host.bridge import alarms, catalog, told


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


def test_what_is_said_done_says_what_was_done(heard):
    assert do("set_timer", seconds=60)["did"] == bridge.live("timer").hint("set_timer")
    assert do("pause")["ok"] and do("pause")["error"] == "not_running" and not clocks()
    assert do("resume")["ok"] and len(clocks()) == 1


@pytest.mark.parametrize("action", ["pause", "resume", "remove_timer", "add_time", "undo"])
def test_with_nothing_set_no_order_says_yes(heard, action):
    assert not do(action, **({"seconds": 60} if action == "add_time" else {}))["ok"]


def test_a_stop_of_everything_holds_all_that_run_and_the_state_says_so(heard):
    do("set_timer", seconds=60, label="a"), do("set_timer", seconds=90, label="b")
    assert state_render.stops_now("timer") == [("timer", "pause", "active=True")]
    assert do("pause")["n"] == 2 and state_render.stops_now("timer") == [] and not clocks()
    assert do("undo")["n"] == 2 and len(clocks()) == 2, "one order is undone whole"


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
    assert do("undo")["there_again"] == ["el té"] and names() == ["el té"]
    assert [j["next_run"] for j in clocks()] == [at]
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
    assert man["actions"]["remove_timer"]["ref"]["key"] == "label", "he says its name, not its id"
    assert man["actions"]["stop"]["internal"] and not man["actions"]["remove_timer"].get("internal")
    assert man["actions"]["set_timer"]["effects"] == ["present.mount"] and "effects" not in man["actions"]["pause"]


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
