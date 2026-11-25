"""Every act the manager can take comes back with `done`, read where its effect lives (F-A of «nothing done without
checking it», T3 over `declared.json`).

The canvas said `ok` the moment it emitted an order, and the model said «it's open» over a screen that never moved. Now
every act declares what it is judged by (`done_when`) and its receipt carries the verdict:
  · a canvas order is the screens' answer to its `seq` (`circuit.order_done`): answered → `met`, nothing to do →
    `met` with its `why`, refused → `unmet`, no answer in time → `started`;
  · a screen order no screen answers yet (the panel, his controls) → `started`, never `met`;
  · a door that re-reads what it wrote, or takes the provider's acceptance → `met`; an act that only begins → `started`
    — every act that opens a task or takes one up again, whatever its door re-read;
    nothing to read → `unverifiable`; any refused act → `unmet`;
  · with `circuit.receipt_waits` off, the receipt is exactly what it was.
Where an act may claim its door as its truth is bounded (T2): never for what is shown, sounds or is written in his apps.

Disarm: the switch off → no `done` in any receipt → red on every act.
"""
from __future__ import annotations

import asyncio
import threading

import pytest

from conversation.ports import ToolResult
from nucleo import circuit
from nucleo.circuit import verify
from nucleo.conversation_host import acts
from tests.waiting import until_sync

DESK = "desktop:d-t3"
KINDS = ("canvas", "screen", "manifest", "started", "door", "unreadable")
#: Doors whose return is a re-read of what they wrote in Zaelar, or the provider's acceptance (C4).
READ_BACK_DOORS = {"self", "memory", "task", "network", "life", "support"}
#: Acts that show, sound or reach his screen: their truth is never their door's word.
ON_SCREEN = {"canvas", "panel"}
_ACTS = sorted(acts.ACTS)


def _kind(dw: dict) -> str:
    return "canvas" if verify.kind_of(dw) == "canvas" else next((k for k in KINDS if k in dw), "")


@pytest.mark.parametrize("name", _ACTS)
def test_every_act_declares_what_it_is_judged_by(name):
    dw = acts.ACTS[name].get("done_when")
    assert isinstance(dw, dict) and _kind(dw), f"{name}: declare `done_when` — one of {KINDS}"
    if _kind(dw) == "door":
        assert dw["door"] in READ_BACK_DOORS and str(dw.get("reads") or "").strip(), \
            f"{name}: a door is a truth only when it re-reads what it wrote (`reads` says what)"


@pytest.mark.parametrize("name", _ACTS)
def test_what_reaches_the_screen_is_read_on_the_screen(name):
    a = acts.ACTS[name]
    kind = _kind(a["done_when"])
    if a["door"] in ON_SCREEN or a["act"] in ("self.controls", "images.show"):
        assert kind in ("canvas", "screen", "unreadable"), f"{name} reaches his screen: its door's word is no truth"
    if kind == "canvas":
        assert a["door"] == "canvas"


#: `task_say` is judged by its door again: a receipt that says `started` beside a line that promises is read as a
#: promise nothing began (node 13.186), so it waits for that check to read the verdict.
BY_ITS_DOOR = {"task_say"}


def test_an_act_that_starts_or_takes_up_a_task_only_begins():
    """What a task does ends at ITS close, so every act that opens a task or takes one up again (`route_class` B and C)
    declares `started`, never its door — but the one in `BY_ITS_DOOR`, named there with its reason."""
    from nucleo.conversation_host.declared import declared
    table = declared()["route_class"]
    assert BY_ITS_DOOR <= {*table["B"], *table["C"]}
    for name in sorted({*table["B"], *table["C"]} - BY_ITS_DOOR):
        assert _kind(acts.ACTS[name]["done_when"]) == "started", \
            f"{name} hands work to a task: its receipt says it began, the task's close says it is done"
    for name in BY_ITS_DOOR:
        assert _kind(acts.ACTS[name]["done_when"]) == "door", f"{name}: move it out of BY_ITS_DOOR with its change"


# ── the receipt, act by act ────────────────────────────────────────────────────────────────────────────────────

def _call(name: str, args: dict | None = None) -> ToolResult:
    return asyncio.run(acts.HostTools().call(name, args or {}, effect_id=f"e-{name}", idempotency_key=None,
                                             deadline_mono_ms=0))


def _expected(name: str) -> set[str]:
    kind = _kind(acts.ACTS[name]["done_when"])
    return {"door": {"met"}, "started": {"started"}, "screen": {"started"}, "unreadable": {"unverifiable"},
            "manifest": {"met", "started", "unverifiable"}, "canvas": {"met", "started"}}[kind]


_DOORLESS = [n for n in _ACTS if acts.ACTS[n]["door"] not in ("canvas", "panel", "widget")]


@pytest.fixture
def stub_doors(monkeypatch):
    from nucleo.conversation_host import route
    monkeypatch.setattr(route, "acted", lambda *a, **k: None)
    answers = {}

    async def door(self, name, args, **_k):
        return answers.get(name) or ToolResult("ok", {"tool": name})
    monkeypatch.setattr(acts.HostTools, "_call", door)
    return answers


@pytest.mark.parametrize("name", _DOORLESS)
def test_an_act_its_door_took_says_what_it_declares(stub_doors, name):
    got = _call(name)
    assert got.data.get("done") in _expected(name), f"{name}: {got.data}"


@pytest.mark.parametrize("name", _DOORLESS)
def test_a_refused_act_is_unmet(stub_doors, name):
    stub_doors[name] = ToolResult("rejected", {"reason": "refused"})
    assert _call(name).data["done"] == "unmet"


def test_with_the_switch_off_the_receipt_is_what_it_was(stub_doors, monkeypatch):
    monkeypatch.setattr(circuit, "receipt_waits", lambda: False)
    for name in _DOORLESS:
        assert _call(name).data == {"tool": name}, name


# ── canvas orders: the screens' answer to their seq ──────────────────────────────────────────────────────────

@pytest.fixture
def screen(monkeypatch):
    from nucleo.acts import canvas
    from nucleo.conversation_host import route
    from voice import screens
    from widgets import screen_doc, screen_orders, state_render
    screen_doc._reset_for_tests()
    screen_orders._reset_for_tests()
    acts._SENT.clear()
    monkeypatch.setattr(route, "acted", lambda *a, **k: None)
    monkeypatch.setattr(state_render, "PENDING_S", 0.3)
    monkeypatch.setattr(screens, "is_open", lambda dev: screens.clean(dev) == DESK)
    monkeypatch.setattr(screens, "open_screens", lambda: [{"dev": DESK}])
    monkeypatch.setattr(screens, "origin_of", lambda ev: DESK)
    monkeypatch.setattr(canvas._arb, "decide", lambda *a, **k: type("V", (), {"allow": True, "rule": "test"})())
    import nucleo.circuit
    monkeypatch.setattr(nucleo.circuit, "a_step_not_a_show", lambda *a, **k: False)
    monkeypatch.setattr(acts, "_open", lambda: ["mensajeria"])
    monkeypatch.setattr(acts, "_live_work", lambda cards: [])
    screen_doc.write(DESK, "m1", 1, {"layout": "deck", "open": [{"id": "mensajeria", "layer": 0, "vis": "front"}]})

    def answer(why: str) -> threading.Thread:
        def run():
            p = until_sync(lambda: screen_orders.pending(DESK), "an order sent to the screen", timeout_s=2.0, poll_s=0.01)
            screen_orders.ack(DESK, [{"seq": p[-1]["seq"], "ok": why == "done", "why": why}])
        t = threading.Thread(target=run)
        t.start()
        return t
    yield answer
    screen_doc._reset_for_tests()
    screen_orders._reset_for_tests()


_CANVAS = [("show_widget", {"widget": "mensajeria"}), ("close_widget", {"widget": "mensajeria"}),
           ("fullscreen_widget", {"widget": "mensajeria", "mode": "on"}), ("arrange_canvas", {})]


@pytest.mark.parametrize("name,args", _CANVAS, ids=[n for n, _a in _CANVAS])
def test_a_canvas_order_no_screen_answered_is_started(screen, name, args):
    assert _call(name, args).data["done"] == "started"


@pytest.mark.parametrize("name,args", _CANVAS, ids=[n for n, _a in _CANVAS])
def test_a_canvas_order_the_screen_did_is_met(screen, name, args):
    t = screen("done")
    got = _call(name, args).data
    t.join()
    assert got["done"] == "met", got


def test_a_screen_with_nothing_to_do_is_met_and_says_why(screen):
    t = screen("already_front")
    got = _call("show_widget", {"widget": "mensajeria"}).data
    t.join()
    assert got["done"] == "met" and got["why"] == "already_front"


def test_a_screen_that_refused_it_is_unmet(screen):
    t = screen("refused")
    got = _call("close_widget", {"widget": "mensajeria"}).data
    t.join()
    assert got["done"] == "unmet"


def _panel() -> dict:
    return {"panel": acts._choices(acts.ACTS["show_panel"], "panel")[0]}


def test_the_panel_no_screen_answered_is_started(screen):
    assert _call("show_panel", _panel()).data["done"] == "started"


def test_the_panel_the_screen_shows_open_is_met(screen):
    t = screen("done")
    got = _call("show_panel", _panel()).data
    t.join()
    assert got["done"] == "met", got


def test_his_control_the_buttons_show_is_met_and_one_they_do_not_is_unmet(screen, monkeypatch):
    from voice import observer
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    t = screen("done")
    got = _call("agent_controls", {"act": "mute"}).data
    t.join()
    assert got["done"] == "met" and got["act"] == "mute", got
    t = screen("refused")
    got = _call("agent_controls", {"act": "unmute"}).data
    t.join()
    assert got["done"] == "unmet", got


def test_an_unknown_ending_is_reconciled_by_the_screens_answer(screen):
    t = screen("done")
    _call("show_widget", {"widget": "mensajeria"})
    t.join()
    assert acts.HostTools().receipt("e-show_widget") == "provider_accepted"
    assert acts.HostTools().receipt("e-nothing") is None


def test_a_door_that_named_its_act_done_gives_the_word_to_the_verdict(screen, monkeypatch):
    """`agent_controls` answered `done: <the act>`: the verdict must not be shadowed by it, nor it by the verdict."""
    from voice import observer
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    got = _call("agent_controls", {"act": "mute"}).data
    assert got["done"] == "started" and got["act"] == "mute"



def test_an_act_not_met_carries_no_line_of_its_own_and_says_why(screen, monkeypatch):
    """«sube el volumen» on a screen whose volume never moved: the receipt said `done: unmet` beside the act's own line
    «Subo el volumen…», and the model said the line. Now the line goes with anything but `met`, and the screen's `why`
    comes instead."""
    from voice import observer
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    t = screen("refused")
    got = _call("agent_controls", {"act": "volume_up"}).data
    t.join()
    assert got["done"] == "unmet" and got["why"] == "refused" and "say" not in got and "says" not in got, got
    t = screen("done")
    got = _call("agent_controls", {"act": "mute"}).data
    t.join()
    assert got["done"] == "met" and got.get("say"), "a met act keeps its own line"
