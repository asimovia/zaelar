"""V2-961 P7 — «Setup» is ONE kit screen at (setup, part): bikes · heart · zones · options, switched in place; every
ride option is ONE act, `set_option {key, value}`, over a declared set of keys kept in the one prefs block — the same
from his hand and his voice. Auto-pause is read by a ride at its start (default off); «ghost opens by itself» turns
the live ride to its ghost page when he enters a segment; the strap is tested with its live bpm through the device
door, in a session the module holds (`S.test`), never the screen's mount.
"""
from __future__ import annotations

import pytest

from widgets.cycling import bikes as BK

pytest.importorskip("playwright.sync_api")
from tests.browser.unit.cycling.test_the_card_draws_inside_its_frame import filled_view, phone_page  # noqa: E402,F401


def test_an_option_is_one_act_over_its_declared_keys(cyc):
    assert cyc.view_data()["options"] == BK.OPTIONS == {"same_kind": True, "auto_pause": False, "ghost_auto": False}
    r0 = cyc.view_data()["saved_rev"]
    for key in BK.OPTIONS:
        flip = not BK.OPTIONS[key]
        assert cyc.apply_action("set_option", {"key": key, "value": flip}) == {"ok": True, "key": key, "value": flip}
        assert cyc.view_data()["options"][key] is flip and cyc._load()["bike_pref"][key] is flip   # the one prefs block
    assert cyc.view_data()["saved_rev"] != r0                                          # the lists read again
    bad = cyc.apply_action("set_option", {"key": "units", "value": "mi"})
    assert (bad["ok"], bad["error"], bad["options"]) == (False, "unknown_option", list(BK.OPTIONS))
    assert cyc.apply_action("start", {})["ok"] and cyc._load()["current"]["auto_pause"] is True   # read at its start
    assert "set_compare" not in cyc.ACTIONS                                            # one act, not two


def test_an_option_with_no_value_switches_nothing(cyc):
    before = cyc._load()
    for half in ({"key": "auto_pause"}, {"key": "auto_pause", "value": "maybe"}, {"key": "auto_pause", "value": None}):
        r = cyc.apply_action("set_option", half)
        assert (r["ok"], r["error"], r["key"]) == (False, "value_missing", "auto_pause"), half
    assert cyc._load() == before                                                       # nothing changed
    assert cyc.apply_action("set_option", {"key": "ghost_auto", "value": "true"})["value"] is True
    assert cyc.apply_action("set_option", {"key": "ghost_auto", "value": "false"})["value"] is False


def test_the_acts_are_exactly_the_manifests():
    """The act table is read off the handlers' names (`a_<act>`): a helper named so would become an act in silence."""
    import json
    from pathlib import Path
    from widgets.cycling import data
    man = json.loads((Path(data.__file__).parent / "manifest.json").read_text())
    assert sorted(data.ACTIONS) == sorted(man["actions"])


def test_every_end_state_reads_what_the_card_reports():
    """An end state over a collection the card does not declare is never verifiable: the circuit says «not confirmed»
    over an act that worked (measured: «renamed» told as not done). Each names a field of the view or a declared one."""
    import json
    from pathlib import Path
    from widgets import rows
    from widgets.cycling import data
    man = json.loads((Path(data.__file__).parent / "manifest.json").read_text())
    golden = json.loads((Path(data.__file__).parent / "golden.json").read_text())["view_data_shape"]

    def clauses(dw):
        return [c for x in (dw.get("any") or dw.get("all") or [dw]) for c in clauses(x)] if ("any" in dw or "all" in dw) else [dw]
    for name, a in man["actions"].items():
        for c in clauses(a.get("done_when") or {}) if a.get("done_when") else []:
            assert c.get("collection") in rows.declared("cycling") if c.get("collection") else \
                str(c["field"]).split(".")[0] in {*golden, "report"}, (name, c)


def test_a_zone_said_as_its_number_is_that_zone_and_an_unknown_one_starts_nothing(cyc):
    from widgets.cycling import engine as E
    z3 = E.default_hr_zones(None)["z3"]
    assert cyc.apply_action("set_zone", {"zone": 3})["ok"] and (cyc._load()["zone"]["min"], cyc._load()["zone"]["max"]) == (z3["min"] or None, z3["max"])
    r = cyc.apply_action("start", {"zone": "tempo"})
    assert (r["ok"], r["zones"]) == (False, ["z1", "z2", "z3", "z4", "z5"]) and not cyc._load().get("current")
    assert cyc.apply_action("start", {"zone": "2"})["zone"] == [cyc.zones(cyc._load())["defaults"]["z2"]["min"] or None,
                                                               cyc.zones(cyc._load())["defaults"]["z2"]["max"]]


def test_the_model_is_told_every_option_as_it_stands(cyc, monkeypatch):
    from widgets.cycling import told
    cyc.apply_action("set_option", {"key": "auto_pause", "value": True})
    for said in (told.read_query("is auto-pause on?"), told.prompt_digest()):
        assert "same_kind on, auto_pause on, ghost_auto off" in said, said
    monkeypatch.setitem(BK.OPTIONS, "quiet", False)                                    # a new option: no line in told.py
    assert "ghost_auto off, quiet off" in told.read_query("")


def test_an_old_store_reads_the_defaults_and_its_rev_does_not_move_by_reading(cyc):
    db = cyc._load()
    db["bike_pref"] = {"current": None, "same_kind": False}                            # saved before the options
    cyc._save(db)
    r = cyc.view_data()["saved_rev"]
    assert cyc.view_data()["options"] == {"same_kind": False, "auto_pause": False, "ghost_auto": False}
    assert cyc.view_data()["saved_rev"] == r


_HARNESS = """async (base) => {
  const host = document.getElementById('host');
  window.__calls = []; window.__stopped = 0; window.__emit = null;
  const dev = { details: async () => ({ sensors: { heart_rate: { available: true, saved_strap: true } } }),
    location: async () => ({ error: 'unavailable' }),
    activity: async (o, onSample) => { if (!o.sensors.includes('heart_rate') || o.sensors.includes('location')) return { error: 'unsupported' };
      if (window.__hold) await new Promise((r) => { window.__release = r; });   // the phone still asking for the strap
      window.__emit = onSample; return { stop: async () => { window.__stopped++; } }; } };
  const ctx = { device: async () => dev, t: null, lang: 'en', close() {}, top() {}, running: true, state: async () => ({}),
    action: async (name, p) => { window.__calls.push([name, p]); return { ok: true }; } };
  const mod = await import('/widgets/cycling/widget.js');
  let n = 100;
  window.__show = async (ui, more) => { await mod.render(host, { ...base, ...(more || {}), ui: { ...ui, n: ++n } }, ctx); };
  window.__data = async (d) => { await mod.render(host, d, ctx); };
  await mod.render(host, base, ctx);
}"""


def test_setup_switches_its_parts_sends_one_act_and_tests_the_strap(cyc, phone_page):
    page = phone_page
    page.evaluate(_HARNESS, {**filled_view(cyc), "options": {"same_kind": True, "auto_pause": False, "ghost_auto": False}})
    page.evaluate("() => window.__show({view: 'setup', part: 'options'})")
    page.wait_for_selector("#host .cy-su-options .cy-toggle")
    boxes = page.locator("#host .cy-su-options input[type=checkbox]")
    assert [boxes.nth(i).is_checked() for i in range(3)] == [True, False, False]
    boxes.nth(1).click()                                                   # auto-pause: the same act the voice sends
    assert page.evaluate("() => window.__calls.at(-1)") == ["set_option", {"key": "auto_pause", "value": True}]
    page.evaluate("() => { window.__nodes = [...document.querySelectorAll('#host .cy-screen *')]; }")
    page.evaluate("() => window.__show({view: 'setup', part: 'options'}, {options: {same_kind: true, auto_pause: true, ghost_auto: false}})")
    assert page.evaluate("() => { const now = [...document.querySelectorAll('#host .cy-screen *')]; return now.length === window.__nodes.length && now.every((n, i) => n === window.__nodes[i]); }")
    assert boxes.nth(1).is_checked()                                       # patched from the push, same nodes

    page.locator("#host .cy-ptab", has_text="Heart rate").click()
    page.locator("#host .cy-su-heart .cy-btn2", has_text="Test").click()
    page.wait_for_function("() => typeof window.__emit === 'function'")
    page.evaluate("() => window.__emit({ kind: 'heart_rate', t: 1, bpm: 131.6 })")
    assert page.locator("#host .cy-su-bpm").text_content() == "♥ 132 bpm"
    page.evaluate("() => window.__show({view: 'stats'})")                  # leaving Setup stops the test
    page.wait_for_function("() => window.__stopped === 1", timeout=3000)   # well before the test runs out by itself
    assert not page._errors, page._errors


def test_a_strap_session_that_arrives_after_the_test_ended_is_stopped(cyc, phone_page):
    page = phone_page
    page.evaluate(_HARNESS, {**filled_view(cyc), "options": {}})
    page.evaluate("() => { window.__hold = true; return window.__show({view: 'setup', part: 'heart'}); }")
    page.locator("#host .cy-su-heart .cy-btn2", has_text="Test").click()
    page.wait_for_function("() => typeof window.__release === 'function'")
    page.evaluate("() => window.__show({view: 'stats'})")                  # he leaves while the phone is still asking
    page.evaluate("() => { window.__hold = false; window.__release(); }")
    page.wait_for_function("() => window.__stopped === 1", timeout=3000)   # the late session is stopped, not kept
    assert not page._errors, page._errors


def test_a_ride_that_starts_takes_the_strap_from_a_test(cyc, phone_page):
    page = phone_page
    page.evaluate(_HARNESS, {**filled_view(cyc), "options": {}})
    page.evaluate("() => window.__show({view: 'setup', part: 'heart'})")
    page.locator("#host .cy-su-heart .cy-btn2", has_text="Test").click()
    page.wait_for_function("() => typeof window.__emit === 'function'")
    assert cyc.apply_action("start", {})["ok"]
    page.evaluate("(d) => window.__data(d)", cyc.view_data())             # a ride starts with the test on: the card goes to the live ride, Setup goes, its test with it
    page.wait_for_function("() => window.__stopped >= 1", timeout=3000)
    assert not page._errors, page._errors


def test_the_ghost_opens_by_itself_only_when_he_asked_for_it(cyc, phone_page):
    page = phone_page
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    run = cyc.view_data()
    run["current"]["ghost"] = {**(run["current"].get("ghost") or {}), "inside": [], "approach": None,
                               "active": {"id": 4, "name": "Coll", "entered_ms": 1000, "pr_time_sec": 300, "dist_accum": 0}}
    page.evaluate(_HARNESS, {**run, "current": {**run["current"], "ghost": {"inside": [], "approach": None, "active": None}},
                             "options": {"ghost_auto": False}})
    part = "() => document.querySelector('#host .cy-ptabs .cy-ptab.is-on, #host .cy-ltabs .is-on, #host [aria-selected=true]')?.textContent"
    page.evaluate("(d) => window.__data({...d, options: {ghost_auto: false}})", run)
    off = page.evaluate(part)
    page.evaluate("(d) => window.__data({...d, current: {...d.current, ghost: {...d.current.ghost, active: {...d.current.ghost.active, entered_ms: 2000}}}, options: {ghost_auto: true}})", run)
    on = page.evaluate(part)
    assert "Ghost" not in (off or "") and "Ghost" in (on or ""), (off, on)
    assert not page._errors, page._errors
