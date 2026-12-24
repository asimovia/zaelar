"""Every action a card offers comes back with `done`: what was read back of its effect, never the call's own word (F-A
of «nothing done without checking it», T3 over the manifests).

«Open the group»: the receipt said `opened` the moment the order was queued and the model said «it's open» over a
screen that never moved. Now the receipt carries the verdict of `circuit.confirm` — for EVERY offered action of EVERY
manifest, a widget written tomorrow included:
  · with nothing declared to read (no `done_when`, or an end state its payload cannot render) → `unverifiable`;
  · an end state read on the SCREEN, with a surface that never answers → never `met` (`started`);
  · the same, with the surface reporting what the action declares → `met`, the moment it lands;
  · a door that refused it → `unmet`.
The surface is a test screen that reports through the one state door (`widgets.state.report`), the alarm the door
sleeps on. Invented values only.

Disarm (one, for every row): `circuit.receipt_waits` false → no `done` in any receipt → red everywhere.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

import pytest

from nucleo import circuit
from nucleo.circuit import reported, spec, verify
from tests.waiting import until_sync
from voice import screens
from widgets import screen_orders, state, state_decl, store
from tests.on_screen import show

ENGINE = Path(__file__).resolve().parents[4]
DEV = "desktop:t3"
SAMPLE = "7"
#: How long a row waits for a surface that never answers: the clock is a parameter of `confirm`, not of the rule.
SILENT_S = 0.05


def _offered():
    for p in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        if p.parent.name.startswith(("_", ".")):
            continue
        for name, sp in ((json.loads(p.read_text(encoding="utf-8")).get("actions") or {}).items()):
            if isinstance(sp, dict) and sp.get("internal") is not True:
                yield p.parent.name, name, sp


_ALL = list(_offered())
_IDS = [f"{w}:{a}" for w, a, _s in _ALL]


@pytest.fixture
def surface(monkeypatch, tmp_path):
    from server import canvas_api
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    for reset in (state._reset_for_tests, screens._reset_for_tests, screen_orders._reset_for_tests, spec.reset):
        reset()
    screens.attach(DEV)
    show({DEV: sorted({w for w, _a, _s in _ALL})})
    n = {"n": 0}

    def say(wid: str, patch: dict) -> None:
        n["n"] += 1
        code, got = state.report(wid, {"dev": DEV, "mount": "m1", "n": n["n"], "full": n["n"] == 1, "patch": patch,
                                       "host": list(patch), "ack": state.stamp(wid)})
        assert code == 200 and not got.get("refused"), (wid, patch, got)
    yield say
    for reset in (spec.reset, state._reset_for_tests, screens._reset_for_tests, screen_orders._reset_for_tests):
        reset()


def _payload(wid: str, action: str) -> dict:
    """A sample for every placeholder the end state names: the payload the act would carry — for a placeholder a clause
    compares with an ENUM the card reports, one of its values (a screen can only report those)."""
    tpl = spec.template_of(wid, action) or {}
    out = {k: SAMPLE for k in re.findall(r"\{(\w+)\??\}", json.dumps(tpl))}
    fields = state_decl.report_fields(state_decl.of(wid))
    for c in verify._clauses(tpl)[1]:
        m = re.fullmatch(r"\{(\w+)\??\}", str(c.get("is") or ""))
        kind, arg = state_decl.type_of(fields.get(reported.field_of(c) or ""))
        if m and kind == "enum":
            out[m.group(1)] = arg[-1]
    return out


def _clauses(e) -> list:
    return verify._clauses((e or {}).get("done_when"))[1] if e else []


def _screen_only(e) -> bool:
    """Its end state is read on the screen: every clause is a reported field, or already holds without the act."""
    cl = _clauses(e)
    return bool(cl) and any(reported.field_of(c) for c in cl) and all(
        reported.field_of(c) or verify.check_clause(c) is True for c in cl)


def _value(spec_, c: dict | None, *, before: bool):
    """A value of the field's declared type: what the clause asks for (`before=False`), or one that differs from it."""
    kind, arg = state_decl.type_of(spec_)
    want = None if c is None else c.get("is", c.get("has"))
    if c is not None and want is None and str(c.get("expect") or "").lower() == "absent" and kind == "text":
        return SAMPLE if before else ""           # «nothing open»: before the act something is
    # A clause with `is` AND `expect: absent` is the form `{x?}` writes (`agenda.show_day`: the day it shows, or no
    # day at all on the list): `is` is read first, as `nucleo/circuit/verify._scalar` reads it — one clause, one reading.
    if kind == "bool":
        v = str(want).lower() != "false" if want is not None else True
        return (not v) if before else v
    if kind == "int":
        v = int(want) if want is not None else arg[1]
        return (arg[0] if v != arg[0] else arg[1]) if before else v
    if kind == "enum":
        v = str(want) if want is not None else arg[0]
        return next((x for x in arg if x != v), v) if before else v
    if kind == "id":
        return "before" if before else str(want or SAMPLE)
    return "" if before else (f"{want} ({SAMPLE})" if want is not None else SAMPLE)


def _reports(wid: str, e, *, before: bool) -> dict:
    fields = state_decl.report_fields(state_decl.of(wid))
    out = {}
    for c in _clauses(e):
        if (name := reported.field_of(c)) and name in fields:
            out[name] = _value(fields[name], c, before=before)
    return out


def _open(wid: str, action: str):
    return spec.open_for_action(wid, action, {**_payload(wid, action), **_HOLDS.get(wid, ({}, {}))[1]})


@pytest.mark.parametrize("wid,action,sp", _ALL, ids=_IDS)
def test_a_surface_that_never_answers_is_never_done(surface, wid, action, sp):
    e = _open(wid, action)
    if _screen_only(e):
        surface(wid, _reports(wid, e, before=True))
        e = _open(wid, action)
    got = circuit.receipt_done(e, True, wait_s=SILENT_S)
    assert got.get("done") in ("met", "started", "unmet", "unverifiable"), f"{wid}:{action} — no `done`: {got}"
    if e is None:
        assert got["done"] == "unverifiable", f"{wid}:{action} declares nothing to read, yet says {got['done']}"
    if _screen_only(e):
        assert got["done"] != "met", f"{wid}:{action} — «done» over a screen that never answered"


_SCREEN = [(w, a, s) for w, a, s in _ALL if "report." in json.dumps(s.get("done_when") or {})]


#: what a widget holds for the act to name, and how the act names it: `imagenes.select` binds its `url` to a picture of
#: the set on screen (its `spec_call`), so with none named its end state asks the screen for a position it can never
#: report (−1)
_HOLDS = {"imagenes": ({"_v": 1, "items": [{"url": SAMPLE, "title": SAMPLE}], "i": 0, "set_seq": 0}, {"url": SAMPLE})}


@pytest.mark.parametrize("wid,action,sp", _SCREEN, ids=[f"{w}:{a}" for w, a, _s in _SCREEN])
def test_the_screen_reporting_what_it_declares_is_done_at_once(surface, wid, action, sp):
    if wid in _HOLDS:
        store.save(wid, _HOLDS[wid][0])
    e = _open(wid, action)
    if not _screen_only(e):
        pytest.skip(f"{wid}:{action} also reads its store: the screen alone cannot meet it")
    surface(wid, _reports(wid, e, before=True))
    e = _open(wid, action)
    e["born"] = time.time() + 0.001
    late = threading.Timer(0.2, surface, args=(wid, _reports(wid, e, before=False)))
    late.start()
    t0 = time.time()
    got = circuit.receipt_done(e, True, wait_s=3.0)
    late.join()
    assert got.get("done") == "met", f"{wid}:{action} — the screen said it, the receipt did not: {got}"
    assert time.time() - t0 < 2.0, "woken by the report, not by the clock"


@pytest.mark.parametrize("wid,action,sp", _ALL[:1] + _SCREEN[:1], ids=_IDS[:1] + [f"{w}:{a}" for w, a, _s in _SCREEN[:1]])
def test_a_door_that_refused_it_is_unmet(surface, wid, action, sp):
    assert circuit.receipt_done(_open(wid, action), False).get("done") == "unmet"


def test_the_screen_rows_are_measured():
    assert len(_SCREEN) >= 16, "the actions whose end state is read on the screen went missing from the catalogue"


# ── the door: `widget_action` carries `done`, and with the switch off its receipt is exactly what it was ──────────

#: the act as the model calls it: the door reads its class from the widget and action it names (`act_class`)
_OPEN = {"widget": "mensajeria", "action": "open", "payload": {"name": SAMPLE}}


def _door(monkeypatch, *, ok: bool = True, mode=None, answer: dict | None = None):
    import asyncio

    from nucleo.acts import data_ops, frontend
    from nucleo.conversation_host import acts_widget
    from widgets import actions as wactions, state_render
    monkeypatch.setattr(state_render, "PENDING_S", 0.1)
    monkeypatch.setattr(acts_widget, "_widget_target", lambda a: ("mensajeria", "open", {"name": SAMPLE}))
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a: mode or wactions.FAST)

    async def door(wid, action, payload, *, spec_box=None, **_k):
        if spec_box is not None:
            spec_box["entry"] = spec.open_for_action(wid, action, payload)
        if answer is not None:
            return answer
        return {"ok": ok, "result": {"found": SAMPLE}} if ok else {"ok": False, "error": "refused"}
    monkeypatch.setattr(data_ops, "dispatch_and_report", door)
    monkeypatch.setattr(acts_widget, "_on_engine_loop", lambda coro: coro)
    monkeypatch.setattr(acts_widget, "_mount", lambda *a: None)
    monkeypatch.setattr(acts_widget, "on_screen", lambda card: True)
    monkeypatch.setattr(acts_widget, "_ask", lambda *a: __import__("conversation.ports", fromlist=["x"]).ToolResult(
        "ok", {"asked": "?", "waits_for": "his yes"}))
    return asyncio.run(acts_widget.widget_act(_OPEN, "x1"))


def test_the_door_says_started_over_a_screen_that_never_answered(surface, monkeypatch):
    assert _door(monkeypatch).data["done"] == "started"


def test_the_door_says_unmet_when_the_card_refused_it(surface, monkeypatch):
    assert _door(monkeypatch, ok=False).data["done"] == "unmet"


def test_an_act_that_asks_first_has_only_begun(surface, monkeypatch):
    from widgets import actions as wactions
    got = _door(monkeypatch, mode=wactions.CONFIRM).data
    assert got["done"] == "started" and got["waits_for"] == "his yes"


def test_with_the_switch_off_the_receipt_is_what_it_was(surface, monkeypatch):
    on = _door(monkeypatch).data
    monkeypatch.setattr(circuit, "receipt_waits", lambda: False)
    spec.reset()
    off = _door(monkeypatch).data
    assert "done" not in off and off == {k: v for k, v in on.items() if k != "done"}



def test_a_cards_own_done_keeps_its_word_beside_the_verdict(surface, monkeypatch):
    got = _door(monkeypatch, answer={"ok": True, "done": 3}).data      # a card whose answer counts what it did
    assert got["done"] == "started" and got["card_done"] == 3


# ── a read whose answer IS the product declares its door as the truth (`{"door": …}`, C4 on the widget path) ──────

def test_a_read_declaring_its_door_is_met_when_it_answered_and_unmet_when_refused(surface, monkeypatch):
    monkeypatch.setattr(spec, "template_of", lambda wid, action: {"door": "answer", "reads": "its answer is the product"})
    assert _door(monkeypatch).data["done"] == "met"
    assert _door(monkeypatch, ok=False).data["done"] == "unmet"


_FX_TRUTH_IS_THE_SCREEN = ("present.mount", "output.start", "output.stop", "data.write", "external.send")


@pytest.mark.parametrize("wid,action,sp", _ALL, ids=_IDS)
def test_only_a_read_may_take_its_door_as_its_truth(wid, action, sp):
    """T2: what is shown, sounds, is written or leaves is never judged by the door's own word."""
    from widgets import effects
    if not (isinstance(sp.get("done_when"), dict) and "door" in sp["done_when"]):
        return
    assert str(sp["done_when"].get("reads") or "").strip(), f"{wid}:{action}: `reads` says what the door answers"
    assert spec.door_only(sp["done_when"]), f"{wid}:{action}: the door is the truth alone, never beside other clauses"
    bad = sorted(set(effects.of(wid, action)) & set(_FX_TRUTH_IS_THE_SCREEN))
    assert not bad, f"{wid}:{action} declares its door as its truth, but it {bad}: read it where its effect lives"


def test_a_door_mixed_with_other_clauses_is_no_door():
    assert spec.door_only({"door": "answer", "reads": "its answer"})
    assert not spec.door_only({"door": "answer", "reads": "r", "widget": "w", "field": "x"})
    assert not spec.door_only({"widget": "w", "field": "x"})


# ── an act read on the screen, its card closed: the act brings it, and its clock starts on the show ──────────────

def _closed_card(surface, monkeypatch, *, front_answers: bool, refuses: bool = False):
    """«Open the group X» with the messages card CLOSED: the card can only report the chat once it is on screen. The
    test screen answers the show's order and then, mounted, reports the chat — what a real card does."""
    import asyncio
    import threading
    import time

    from nucleo.acts import data_ops, frontend
    from nucleo.conversation_host import acts_widget
    from widgets import actions as wactions, state_render
    monkeypatch.setattr(state_render, "PENDING_S", 1.0)
    monkeypatch.setattr(acts_widget, "_widget_target", lambda a: ("mensajeria", "open", {"name": SAMPLE}))
    monkeypatch.setattr(frontend, "action_mode_now", lambda *a: wactions.FAST)

    async def door(wid, action, payload, *, spec_box=None, **_k):
        spec_box["entry"] = spec.open_for_action(wid, action, payload)
        return {"ok": True, "result": {"found": SAMPLE}, "queued": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", door)
    monkeypatch.setattr(acts_widget, "_on_engine_loop", lambda coro: coro)
    monkeypatch.setattr(acts_widget, "on_screen", lambda card: False)
    shows = []
    monkeypatch.setattr(acts_widget, "_order", lambda op, wid, src, **k: shows.append(op) or screen_orders.issue(op, wid, [DEV]))

    def card():
        p = until_sync(lambda: screen_orders.pending(DEV), "the show order sent to the screen", timeout_s=4.0, poll_s=0.01)
        screen_orders.ack(DEV, [{"seq": p[-1]["seq"], "ok": not refuses, "why": "refused" if refuses else "done"}])
        if not refuses:
            time.sleep(0.05)
            surface("mensajeria", {"thread_open": f"{SAMPLE} ({SAMPLE})"})
    t = threading.Thread(target=card) if front_answers else None
    t and t.start()
    got = asyncio.run(acts_widget.widget_act(_OPEN, "x9"))
    t and t.join()
    return got.data, shows


def test_an_act_read_on_the_screen_brings_its_closed_card_and_is_met_when_it_reports(surface, monkeypatch):
    got, shows = _closed_card(surface, monkeypatch, front_answers=True)
    assert shows == ["show"] and got["done"] == "met", (shows, got)


def test_its_closed_card_silent_is_started_never_done(surface, monkeypatch):
    got, shows = _closed_card(surface, monkeypatch, front_answers=False)
    assert shows == ["show"] and got["done"] == "started", (shows, got)


def test_its_card_refused_the_screen_is_unmet_at_once(surface, monkeypatch):
    import time
    t0 = time.time()
    got, shows = _closed_card(surface, monkeypatch, front_answers=True, refuses=True)
    assert shows == ["show"] and got["done"] == "unmet" and got["why"] == "not_shown", got
    assert time.time() - t0 < 1.0, "no second wait over a card that will never appear"

