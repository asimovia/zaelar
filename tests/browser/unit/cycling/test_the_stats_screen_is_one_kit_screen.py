"""V2-961 P6 — «Stats» is ONE kit screen at (stats, part), the fourth section of the strip: the period is its part,
switched in place by the kit's strip; it is mounted once, each period is the internal `stats` read; a read that is out
keeps what is shown; a push with the same `saved_rev` reads nothing and keeps every node, a new one reads the period
again. Rendered in the phone deck with the reads held in the test's hand: no time waited, none measured.
"""
from __future__ import annotations

import pytest

pytest.importorskip("playwright.sync_api")
from tests.browser.unit.cycling.test_the_card_draws_inside_its_frame import filled_view, phone_page  # noqa: E402,F401


def _period(p, km, prev_km):
    return {"ok": True, "period": p, "start": "2026-12-01" if p == "month" else "2026-01-01", "km": km, "time_sec": 5400,
            "climb_m": 610, "rides": 3, "previous": {"km": prev_km, "time_sec": 3600, "climb_m": 700, "rides": 2},
            "bars": [0, km] + [0] * ({"week": 7, "month": 31, "year": 12}[p] - 2), "kinds": [{"kind": "pedal", "km": km, "time_sec": 5400, "rides": 3}],
            "zones": [], "records": {"longest_km": {"value": 42.0, "ride": 1, "name": "Coast"}},
            "prs": [{"segment": 4, "name": "Coll", "time_sec": 280, "ride": 1}], "streak": {"weeks": 3, "best": 5}}


_HARNESS = """async ([base]) => {
  const host = document.getElementById('host');
  window.__calls = []; window.__held = [];
  const ctx = { device: async () => ({ details: async () => ({ sensors: {} }), location: async () => ({ error: 'x' }) }), t: null,
    lang: 'en', close() {}, top() {}, running: true, state: async () => ({}),
    action: (name, p) => { window.__calls.push([name, p]);
      if (name === 'stats') return new Promise((ok) => window.__held.push([p.period, ok]));
      return Promise.resolve({ ok: true, rows: [], next: null, total: 0 }); } };
  const mod = await import('/widgets/cycling/widget.js');
  let n = 100, last = base.ui, data = base;
  window.__show = async (ui) => { last = { ...ui, n: ++n }; await mod.render(host, { ...data, ui: last }, ctx); };
  window.__push = async (more) => { data = { ...data, ...(more || {}) }; await mod.render(host, { ...data, ui: last }, ctx); };
  window.__answer = (got) => { const [p, ok] = window.__held.shift(); ok(got[p]); };
  await mod.render(host, base, ctx);
}"""


def test_stats_is_one_screen_whose_part_is_the_period(cyc, phone_page):
    page = phone_page
    got = {"month": _period("month", 90.5, 55.5), "year": _period("year", 146.0, 61.0), "week": _period("week", 20.0, 9.0)}
    page.evaluate(_HARNESS, [filled_view(cyc)])
    assert page.locator("#host .cy-tab").nth(3).inner_text().strip() == "Stats"          # the fourth section
    page.evaluate("() => window.__show({view: 'stats', part: 'month'})")
    page.wait_for_function("() => window.__held.length === 1")
    page.evaluate("(g) => window.__answer(g)", got)
    page.wait_for_selector("#host .cy-st-fig")
    figs = page.locator("#host .cy-st-fig .cy-stat-val").all_text_contents()
    assert figs[0] == "90.50" and page.locator("#host .cy-st-delta").first.text_content() == "+35.00"
    assert page.locator("#host .cy-st-vs").text_content() == "vs last month"
    assert page.locator("#host .cy-ptab.is-on").inner_text().strip() == "Month"
    page.evaluate("() => { window.__nodes = [...document.querySelectorAll('#host .cy-screen *')]; }")
    page.evaluate("() => window.__push()")                                                # same saved_rev: nothing read
    assert page.evaluate("() => { const now = [...document.querySelectorAll('#host .cy-screen *')]; return now.length === window.__nodes.length && now.every((n, i) => n === window.__nodes[i]); }")
    page.locator("#host .cy-ptab", has_text="Year").click()                              # the strip switches the part
    page.wait_for_function("() => window.__held.length === 1")
    page.evaluate("(g) => window.__answer(g)", got)
    page.wait_for_function("() => document.querySelector('#host .cy-st-fig .cy-stat-val').textContent === '146.00'")
    page.evaluate("() => window.__push({saved_rev: 'moved'})")                            # the saved rides moved
    page.wait_for_function("() => window.__held.length === 1")
    held = page.locator("#host .cy-st-fig .cy-stat-val").first
    assert held.is_visible() and held.text_content() == "146.00"                         # held read: kept on screen
    assert [c[1]["period"] for c in page.evaluate("() => window.__calls") if c[0] == "stats"] == ["month", "year", "year"]
    page.evaluate("(g) => window.__answer(g)", got)
    page.locator("#host .cy-ptab", has_text="Week").click()                              # 31 columns built, 7 shown
    page.wait_for_function("() => window.__held.length === 1")
    page.evaluate("(g) => window.__answer(g)", got)
    page.wait_for_function("() => document.querySelector('#host .cy-st-fig .cy-stat-val').textContent === '20.00'")
    span = page.evaluate("""() => { const box = document.querySelector('#host .cy-screen .cy-bars').getBoundingClientRect();
      const on = [...document.querySelectorAll('#host .cy-screen .cy-bars .cy-bar')].filter((c) => c.getBoundingClientRect().width > 0);
      const hid = [...document.querySelectorAll('#host .cy-screen .cy-bars .cy-bar[hidden]')];
      return [on.length, hid.length, (on[on.length - 1].getBoundingClientRect().right - on[0].getBoundingClientRect().left) / box.width]; }""")
    assert span[0] == 7 and span[1] == 24 and span[2] > 0.9, span                     # a hidden column keeps no place
    assert not page._errors, page._errors
