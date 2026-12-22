"""The manager's local acts reach the doors that already do them (node 13.127, INI-078 F2 step 1).

Which acts exist, their arguments and their door are declared data, their class derived from their declared act: a
local act is a write; one whose act were a leaving type of the event vocabulary would be held by the gateway. The
widget an act names is resolved against the CATALOGUE, so a widget nobody wrote code for is covered as soon as its
manifest is installed. The canvas acts cross `nucleo.acts.canvas.apply` with the reservation as their provenance
(`turn:<effect>`); the side panel is the `panel` event, on one of the tabs its schema declares. A close never goes with
an empty id (that closes every card): with nothing to name, it asks which. A message never crosses here.
"""
from __future__ import annotations

import pytest

from conversation.types import EffectClass
from nucleo.conversation_host import acts, tools_read

NEW = "w_new_widget"            # a widget installed with no code of ours: a manifest, nothing else


@pytest.fixture
def doors(monkeypatch):
    from nucleo import canvas_focus
    from nucleo.acts import canvas
    from server import voice_api
    from voice import observer
    from widgets import runtime
    seen: dict = {"canvas": [], "panel": [], "open": []}
    manifests = {NEW: {"id": NEW, "title": "w_title"}, "youtube": {"id": "youtube"}}
    monkeypatch.setattr(runtime, "get", lambda wid: manifests.get(str(wid)))
    monkeypatch.setattr(runtime, "catalog", lambda: list(manifests.values()))
    monkeypatch.setattr(runtime, "identify_named", lambda q, **kw: NEW if q == "w_title" else None)
    monkeypatch.setattr(runtime, "identify", lambda q, **kw: {"match": None, "ambiguous": False, "candidates": []})
    monkeypatch.setattr(voice_api, "open_instances", lambda: list(seen["open"]))
    monkeypatch.setattr(canvas_focus, "last_turn_card", lambda ids: "")
    monkeypatch.setattr(canvas, "apply_seq", lambda op, wid="", *, src, **kw: seen["canvas"].append((op, wid, src, kw)) or 1)
    monkeypatch.setattr(observer, "emit", lambda kind, label, **kw: seen["panel"].append((kind, label, kw["extra"])))
    return seen


def test_the_acts_are_declared_data_and_each_class_derived(monkeypatch):
    import a2a
    monkeypatch.setitem(a2a._RUNTIME, "agent", object())     # every runtime an act runs with is up: the whole catalogue
    cat = acts.catalog()
    assert [t.name for t in cat] == list(acts.ACTS) and cat
    assert all(t.about for t in cat)
    assert all(t.effect_class is EffectClass.WRITE for t in cat), "an act that leaves is a task's, never a tool here"
    assert tools_read.derive("messaging.send_new", False) is EffectClass.LEAVES     # a leaving act: held, never here
    reads = [t.name for t in tools_read.catalog()]
    assert [t.name for t in acts.HostTools().catalog()][:len(reads)] == reads


def test_a_widget_with_no_code_of_ours_opens_by_its_name_and_closes_by_its_card(doors):
    assert acts.run("show_widget", {"widget": "w_title"}, "x_1").status == "ok"
    doors["open"] = [f"{NEW}::c1"]
    assert acts.run("close_widget", {"widget": NEW}, "x_2").status == "ok"
    assert [(op, wid, src) for op, wid, src, _kw in doors["canvas"]] == [
        ("show", NEW, "turn:x_1"), ("close", f"{NEW}::c1", "turn:x_2")]   # its reservation is its provenance


def test_a_close_with_nothing_to_name_asks_and_never_closes_every_card(doors):
    doors["open"] = ["youtube", NEW]
    got = acts.run("close_widget", {}, "x_3")
    assert got.status == "failed" and got.data["reason"] == "which_one" and not doors["canvas"]
    missing = acts.run("show_widget", {"widget": "w_nothing"}, "x_4")
    assert missing.data["reason"] == "no_such_widget" and NEW in missing.data["widgets"] and not doors["canvas"]


def test_full_screen_off_leaves_whichever_covers_the_screen(doors, monkeypatch):
    from nucleo.acts import show_target
    monkeypatch.setattr(show_target, "at_full_screen", lambda: "youtube")
    assert acts.run("fullscreen_widget", {"mode": "off"}, "x_5").status == "ok"
    doors["open"] = ["youtube"]
    assert acts.run("fullscreen_widget", {"mode": "on", "widget": "youtube"}, "x_6").status == "ok"
    assert [(op, wid, kw.get("on")) for op, wid, _src, kw in doors["canvas"]] == [
        ("fullscreen", "youtube", False), ("fullscreen", "youtube", True)]


def test_the_side_panel_is_its_own_event_on_a_declared_tab(doors):
    assert acts.run("show_panel", {"panel": "procesos"}, "x_7").status == "ok"
    assert acts.run("show_panel", {"panel": "conectores", "connector": "telegram"}, "x_8").status == "ok"
    assert [(k, lab, x["tab"], x.get("connector")) for k, lab, x in doors["panel"]] == [
        ("panel", "open", "procesos", None), ("panel", "open", "conectores", "telegram")]
    other = acts.run("show_panel", {"panel": "w_tab"}, "x_10")                # no tab of words: only the declared ones
    assert other.data["reason"] == "no_such_tab" and "procesos" in other.data["tabs"] and len(doors["panel"]) == 2
    assert not doors["canvas"]


def test_every_run_carries_what_is_open_the_widget_in_front_and_an_index_and_reads_the_rest(doors, monkeypatch):
    """What is open comes first (the tasks, a draft), the dates beside NOW, the widget in front with its actions and
    what it holds, then the facts and the short index; the connectors, what was done, the browser and every other
    open widget are topics read when named — never in every run."""
    from nucleo.conversation_host import memory_read
    from tests.on_screen import show
    from widgets import read as widget_read
    assert [t for t, _r in memory_read.READERS] == ["DAYS", "OPEN", "ARRIVED", "PRESENT", "FRONT", "SCREEN"]
    monkeypatch.setattr(widget_read, "read", lambda wid, **k: f"w_holds of {wid}")
    show("desktop:t", [f"{NEW}::c1", "youtube"])                           # the one on top is in front
    assert memory_read.front_card() == f"{NEW}::c1"
    assert memory_read._front().splitlines() == [f"{NEW}::c1", f"holds: w_holds of {NEW}::c1"]
    show("desktop:t", [f"{NEW}::c1", "youtube"], full="youtube")
    assert memory_read.front_card() == "youtube"                           # the one at full screen covers the rest
    show("desktop:t", [])
    assert memory_read._front() == ""


@pytest.fixture
def widget_door(doors, monkeypatch):
    """A widget with no code of ours declaring three actions; the data-op door and the one asker recorded."""
    import asyncio

    from nucleo.acts import data_ops


    from nucleo.acts import frontend
    from widgets import read as widget_read
    from nucleo.request import consent_ask
    from widgets import confirm_gate
    from widgets import effects, producers, runtime
    acts_of = {"w_play": {"direct": True, "payload": {"query": "x"}}, "w_wipe": {"direct": True, "confirm": True}, "w_send": {},
               "w_tick": {"internal": True}}
    manifest = {"id": NEW, "actions": acts_of, "protocol": {"acts": {"play": {"class": "control", "to": "w_play"}}}}
    other = {"id": "w_other", "protocol": {"acts": {"refresh": {"class": "read", "to": "w_refresh"}}}}
    monkeypatch.setattr(runtime, "get", lambda wid: {NEW: manifest, "w_other": other}.get(str(wid)))
    monkeypatch.setattr(widget_read, "resolve", lambda named, text="": NEW if named in (NEW, "w_title") else None)
    monkeypatch.setattr(frontend, "action_mode_now", lambda w, a, p=None: "confirm" if a == "w_wipe" else "fast")
    monkeypatch.setattr(effects, "leaves", lambda w, a: a == "w_send")
    monkeypatch.setattr(effects, "carries", lambda w, a, e: a == "w_play" and e == effects.PRESENT_MOUNT)
    monkeypatch.setattr(producers, "starts_production", lambda w, a: False)
    monkeypatch.setattr(confirm_gate, "decide", lambda w, a, p, order="": {"kind": "ask", "question": "w_sure?"})
    from nucleo.cli import worker_api_asks
    pending = {}

    def ask(w, a, p, q, **kw):
        doors.setdefault("asked", []).append((w, a, q))
        pending["ask1"] = {"ask_id": "ask1", "gen": "generation1", "question": q}
        return "row1", "ask1"

    monkeypatch.setattr(consent_ask, "ask_consent", ask)
    monkeypatch.setattr(worker_api_asks, "open_asks", lambda ask_id: [pending[ask_id]] if ask_id in pending else [])

    async def dispatch(wid, action, payload, **kw):
        doors.setdefault("ran", []).append((wid, action, payload))
        return {"ok": True, "now_playing": "w_song"}
    monkeypatch.setattr(data_ops, "dispatch_and_report", dispatch)
    from nucleo.conversation_host import acts_widget
    return lambda args: asyncio.run(acts_widget.widget_act(args, "x_w"))


def test_a_declared_action_runs_through_the_data_op_door_and_brings_its_card(widget_door, doors):
    got = widget_door({"widget": "w_title", "action": "w_play", "payload": {"query": "w_q"}})
    assert got.status == "ok" and got.data["now_playing"] == "w_song"
    assert doors["ran"] == [(NEW, "w_play", {"query": "w_q"})]
    assert [(op, wid) for op, wid, _s, _k in doors["canvas"]] == [("show", NEW)]   # its output lives in its card


def test_an_undeclared_action_fails_naming_the_declared_ones(widget_door, doors):
    got = widget_door({"widget": NEW, "action": "w_tick"})                 # internal: the card fires it, never the model
    assert got.status == "failed" and got.data["actions"] == ["w_play", "w_send", "w_wipe"] and "ran" not in doors


def test_an_act_that_asks_waits_on_its_row_and_one_that_leaves_opens_a_task(widget_door, doors, monkeypatch):
    from conversation.ports import ToolResult
    from nucleo.acts import frontend
    from nucleo.conversation_host import acts_tasks
    from nucleo.circuit import asked_last
    assert not asked_last.question("ask1")["asked"]
    asked = widget_door({"widget": NEW, "action": "w_wipe"})
    assert asked.data["ask_gen"] == "generation1" and asked.data["ask_id"] == "ask1"
    assert not asked_last.question("unrelated")["asked"]
    assert asked.status == "ok" and asked.data["asked"] == "w_sure?" and doors["asked"] == [(NEW, "w_wipe", "w_sure?")]
    monkeypatch.setattr(frontend, "action_mode_now", lambda w, a, p=None: "escalate")     # its manifest: a task
    monkeypatch.setattr(acts_tasks, "_start", lambda args: doors.setdefault("tasks", []).append(args)
                        or ToolResult("ok", {"task": 7}))
    task = widget_door({"widget": NEW, "action": "w_send", "payload": {"to": "w_ana"}})
    assert task.status == "failed" and task.data["reason"] == "this_is_a_task" and task.data["call"] == "start_task"
    assert "ran" not in doors and "tasks" not in doors, "a task is born by start_task alone"


def test_a_group_created_on_a_messaging_platform_opens_a_task(monkeypatch):
    """«crea un grupo de WhatsApp con w_ana y w_luis»: `mensajeria · create_group` declares `external.send`, so its
    manifest makes it a TASK (CRIT-T2e): opened through the one errand door with the act as its first step — never
    run here (22-nov: created unasked, told done from a queue receipt, twice)."""
    import asyncio
    from server import voice_api
    from nucleo.conversation_host import acts_tasks, acts_widget
    from conversation.ports import ToolResult
    started = []
    monkeypatch.setattr(voice_api, "open_instances", lambda: [])
    monkeypatch.setattr(acts_tasks, "_start", lambda args: started.append(args) or ToolResult("ok", {"task": 9}))
    payload = {"platform": "whatsapp", "name": "w_trip", "members": ["w_ana", "w_luis"], "text": "w_hi"}
    got = asyncio.run(acts_widget.widget_act({"widget": "mensajeria", "action": "create_group", "payload": payload},
                                             "x_g"))
    assert got.status == "failed" and got.data["reason"] == "this_is_a_task" and started == []
    ctx = acts_tasks.errand_context({"request": "w_a group", "widget": "mensajeria", "action": "create_group"})   # its NAME only (C16)
    assert ctx["first_act"] == {"widget": "mensajeria", "action": "create_group"}


def test_the_widgets_index_names_what_each_widget_can_send_out(monkeypatch):
    """«créame un grupo de WhatsApp con w_ana» was answered «no puedo»: the index carried only each widget's mission, and
    `create_group` was a `read_widget` away that the model never asked for (2026-11-21). The prefix's index now names
    EVERY action a widget offers (`widgets.brief.index`, node 7.136) — the ones that leave among them."""
    from nucleo.conversation_host import prefix
    line = next(ln for ln in prefix.current([]).splitlines() if ln.startswith("WIDGETS: "))
    mensajeria = next(w for w in line.split(" | ") if w.split(" — ")[0].removeprefix("WIDGETS: ") == "mensajeria")
    mensajeria = mensajeria.replace(__import__("widgets.brief", fromlist=["x"]).WORK, "")   # work's mark, not a name
    import re
    names = {h + t for h, tails in re.findall(r"(\w+_)\{([^}]*)\}", mensajeria) for t in tails.split(",")}
    names |= set(re.findall(r"\b\w+\b(?![_{])", mensajeria.split(" · actions: ")[1]))   # folded by first word
    assert {"create_group", "leave_group", "send_to"} <= names


def test_a_widgets_act_says_whether_the_widget_is_still_on_screen(widget_door, doors, monkeypatch):
    """«cierra YouTube» ran `youtube:close`: the video stopped and the card stayed open, and the model said it had closed
    it. The receipt says the card is still `on_screen`, so it closes the widget too; with the card gone, it says so."""
    doors["open"] = [f"{NEW}::c1"]
    got = widget_door({"widget": NEW, "action": "w_play", "payload": {"query": "w_q"}})
    assert got.status == "ok" and got.data["on_screen"] is True
    assert got.data["if_window_close_requested"] == "close_widget"
    from nucleo.conversation_host.acts_widget import on_screen
    assert on_screen(f"{NEW}::c1") and not on_screen(f"{NEW}::c2")
    doors["open"] = []
    got = widget_door({"widget": NEW, "action": "w_play", "payload": {"query": "w_q"}})
    assert got.data["on_screen"] is False and "if_window_close_requested" not in got.data
    from nucleo.acts import data_ops
    async def refused(*args, **kwargs):
        return {"ok": False, "if_window_close_requested": "wrong"}
    doors["open"] = [NEW]
    monkeypatch.setattr(data_ops, "dispatch_and_report", refused)
    got = widget_door({"widget": NEW, "action": "w_play", "payload": {"query": "w_q"}})
    assert got.status == "rejected" and got.data["on_screen"] and "if_window_close_requested" not in got.data


def test_front_actions_have_priority_when_the_request_fits_live_work(monkeypatch):
    from nucleo.conversation_host import memory_read
    monkeypatch.setattr(memory_read, "front_card", lambda: NEW)
    monkeypatch.setattr(memory_read, "widget_facts", lambda w: {
        "actions": ["pause", "resume", "show"], "fields": "show: view", "holds": "recording"})
    front = memory_read._front()
    assert "pause, resume, show" in front
    assert "views of the active widget" in front and "priority over an inactive widget" in front


@pytest.mark.parametrize("card,action", [(NEW, "w_play"), ("w_other::w_instance", "w_refresh")])
def test_widget_fields_cannot_replace_the_host_receipt(widget_door, monkeypatch, card, action):
    from nucleo import circuit
    from nucleo.acts import data_ops
    from nucleo.conversation_host import acts_widget

    async def dispatch(*args, **kwargs):
        return {"ok": True, "widget": "w_link", "action": "w_next", "act_class": "remove", "act_handle": "w_wrong",
                "says": "sound", "done": 8, "already": ["w_member"], "on_screen": True, "refused": "w_reason"}

    monkeypatch.setattr(acts_widget, "_widget_target", lambda args: (card, action, {}))
    monkeypatch.setattr(data_ops, "dispatch_and_report", dispatch)
    monkeypatch.setattr(circuit, "already_so", lambda *args: False)
    monkeypatch.setattr(acts_widget, "_done", lambda *args: {"done": "unmet"})
    got = widget_door({"widget": card, "action": action}).data
    assert (got["widget"], got["action"]) == (card, action)
    assert got["done"] == "unmet" and got["on_screen"] is False
    assert not {"act_class", "act_handle", "refused", "already", "says"}.intersection(got)
    assert got["card_done"] == 8
    assert got["card_widget"] == "w_link" and got["card_action"] == "w_next"
    assert got["card_already"] == ["w_member"]


@pytest.mark.parametrize("verdict", [{}, {"done": "met"}])
def test_a_playback_repeat_mode_is_not_a_replayed_operation(widget_door, monkeypatch, verdict):
    from conversation.manager.failed import went
    from conversation.ports import ToolResult
    from nucleo.acts import data_ops
    from nucleo.conversation_host import acts_widget

    async def dispatch(*args, **kwargs):
        return {"ok": True, "card_done": 6, "done": 4, "repeat": "all", "declined": True, "card_name": "w_track"}

    monkeypatch.setattr(data_ops, "dispatch_and_report", dispatch)
    monkeypatch.setattr(acts_widget, "_done", lambda *args: verdict)
    got = widget_door({"widget": NEW, "action": "w_play"})
    assert went(got) and not went(ToolResult("ok", {"repeat": True}))
    assert got.data.get("done") == verdict.get("done") and "declined" not in got.data
    assert got.data["card_repeat"] == "all" and got.data["card_name"] == "w_track"
    assert got.data["card_done"] == 4 and got.data["card_card_done"] == 6


def test_a_widget_refusal_keeps_its_question_and_host_reason(widget_door, monkeypatch):
    from nucleo.acts import data_ops
    from nucleo.request import refusal_line
    from nucleo.conversation_host import acts_widget

    async def dispatch(*args, **kwargs):
        return {"ok": False, "error": "w_need", "field": "w_when", "verdict": "asked", "say": "w_key",
                "asked": 3, "says": "sound", "missing": "w_when", "asks": {"which": "w_one"}}

    monkeypatch.setattr(data_ops, "dispatch_and_report", dispatch)
    monkeypatch.setattr(acts_widget, "_done", lambda *args: {"done": "unmet", "missing": ["w_check"]})
    monkeypatch.setattr(refusal_line, "speakable", lambda card, res: "w_when?")
    got = widget_door({"widget": NEW, "action": "w_play"})
    assert got.status == "rejected" and got.data["says"] == "door" and got.data["why"] == "w_when?"
    assert got.data["field"] == "w_when" and got.data["asks"] == {"which": "w_one"}
    assert "asked" not in got.data and got.data["card_asked"] == 3 and got.data["verdict"] == "asked"
    assert got.data["missing"] == ["w_check"] and got.data["card_missing"] == "w_when"


def test_the_resolved_rows_and_the_returned_rows_remain_distinct(widget_door, monkeypatch):
    from nucleo.acts import data_ops
    from nucleo.conversation_host import acts_widget

    async def dispatch(*args, **kwargs):
        return {"ok": True, "rows": [79], "result": {"widget": "w_link", "done": 5}}

    monkeypatch.setattr(data_ops, "dispatch_and_report", dispatch)
    monkeypatch.setattr(acts_widget, "_widget_target", lambda args: (NEW, "w_play", dict(args)))
    request = {"widget": NEW, "action": "w_play"}
    got = widget_door({**request, "_ref": [61]})
    assert got.data["rows"] == [61] and got.data["card_rows"] == [79]
    assert got.data["result"] == {"widget": "w_link", "done": 5}
    assert set(got.evidence[0].numbers) == {61, 79, 5}
    assert widget_door(request).data["rows"] == [79]


@pytest.mark.parametrize("kind", ["add", "edit", "remove", "go"])
@pytest.mark.parametrize("verdict", ["requested", "not_requested", "unclear"])
def test_a_view_request_cannot_write_widget_data(widget_door, doors, monkeypatch, kind, verdict):
    from nucleo.conversation_host import routing
    from nucleo.request import asked
    from widgets import validator_protocol
    reads = []
    monkeypatch.setattr(validator_protocol, "class_of", lambda man: {"w_play": {kind}})
    monkeypatch.setattr(routing, "said", lambda: "w_current_turn")
    from widgets import runtime
    spec = {"class": kind, "collection": "items", "to": "w_play"}
    monkeypatch.setattr(runtime, "catalog", lambda: [{"id": NEW, "protocol": {"acts": {"play": spec}}}])
    code = f"{NEW}.w_play" if verdict == "requested" else "none" if verdict == "not_requested" else verdict
    monkeypatch.setattr(asked, "_ask", lambda system, words: reads.append(words) or code)
    result = widget_door({"widget": NEW, "action": "w_play", "payload": {"query": "w_model_value"}})
    if kind == "go":
        assert not reads
    else:
        assert len(reads) == 1 and "w_current_turn" in reads[0] and "w_model_value" not in reads[0]
    if kind == "go" or verdict == "requested":
        assert result.status == "ok" and len(doors["ran"]) == 1
    else:
        assert result.status != "ok" and not doors.get("ran") and not doors.get("canvas")


def test_a_failed_intent_read_never_writes_or_asks_for_consent(widget_door, doors, monkeypatch):
    from nucleo.conversation_host import routing
    from nucleo.request import asked
    from widgets import validator_protocol

    def unavailable(*_):
        raise TimeoutError

    monkeypatch.setattr(validator_protocol, "class_of", lambda man: {"w_play": {"add"}})
    monkeypatch.setattr(routing, "said", lambda: "w_current_turn")
    monkeypatch.setattr(asked, "_ask", unavailable)
    result = widget_door({"widget": NEW, "action": "w_play"})
    assert result.status == "failed" and result.data["reason"] == asked.UNCLEAR
    assert not doors.get("ran") and not doors.get("asked")


def test_direct_changes_read_the_current_exchange_without_expired_requests(monkeypatch):
    import time
    from nucleo import his_words
    from nucleo.request import asked
    seen = []
    monkeypatch.setattr(asked, "_ask", lambda system, words: seen.append(words) or "agenda.add_meeting")
    his_words.note("w_expired", ts=time.time() - asked.BEFORE_S - 5)
    for words in ("w_request", "w_day", "w_time"):
        his_words.note(words)
    assert asked.read("w_time", "add", target="agenda.add_meeting") == asked.REQUESTED
    assert "w_expired" not in seen[0] and "w_request" in seen[0] and "w_day" in seen[0]
    assert seen[0].count("w_time") == 1 and "agenda.add_meeting" in seen[0]


def test_a_failed_classification_is_not_a_read(widget_door, doors, monkeypatch):
    from widgets import validator_protocol

    def unreadable(man):
        raise ValueError

    monkeypatch.setattr(validator_protocol, "class_of", unreadable)
    result = widget_door({"widget": NEW, "action": "w_play"})
    assert result.status == "failed" and not doors.get("ran")


def test_every_offered_direct_action_has_a_manifest_class():
    from nucleo.conversation_host.acts_widget import _offered
    from widgets import actions, runtime
    direct = [(m["id"], name) for m in runtime.catalog() for offered in [_offered(m["id"])]
              for name, spec in offered.items() if actions.direct(spec, name, offered)]
    assert direct
    assert not [(wid, name) for wid, name in direct
                if not acts.act_class("widget_action", {"widget": wid, "action": name})]


def test_an_invalid_neighbor_cannot_disable_a_valid_widget(monkeypatch):
    from nucleo.request import asked
    from widgets import runtime
    valid = {"class": "add", "collection": "items", "to": "create"}
    broken = {"class": "add", "to": "create"}
    monkeypatch.setattr(runtime, "catalog", lambda: [
        {"id": "neighbor", "protocol": {"acts": {"create": broken}}},
        {"id": "valid", "protocol": {"acts": {"create": valid}}}])
    monkeypatch.setattr(asked, "_ask", lambda system, words: "valid.create")
    assert asked.read("w_order", "add", target="valid.create") == asked.REQUESTED
    assert asked.read("w_order", "add", target="neighbor.create") == asked.UNCLEAR
