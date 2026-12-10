"""V2-961 §12.2 (L3) — the segment bar and the ghost as the segment's view.

Inside a segment, ONE bar on every live page (data · map · ghost), a row of the frame above the page: the segments he
is inside as numbered pills in THE order (`ghost.order`: longest first, 1 is the main one), the gap to the reference
and a thin progress. Outside a segment there is no bar, and the Ghost page says so in one line with the next one near.
A warning on the state line wins the shared row. Fit (§12.7): three overlapping segments with long names, at 375×667
and 393×852, ES and EN: nothing scrolls, no label is cut, the bar covers nothing, and what does not fit says how many
more. The engine side: the order is one function; a new inner segment never steals the selection; the exit of the
selected one falls to the next still inside; `ghost_select` takes a number or a name and reads as done.
"""
from __future__ import annotations

import time

import pytest

from tests.browser.unit.cycling.test_the_live_ride_fits_the_phone import (  # noqa: F401 — `browser` is a fixture
    LANGS, PAGES, SIZES, _MEASURE, _RENDER, _page, _riding, _words, browser)

LONG = ["Coll de la Creu from the old river bridge", "The long drag past the lighthouse road", "Short kick by the station"]

_BAR = """() => { const host = document.getElementById('host'), b = host.querySelector('.cy-segbar'),
  body = host.querySelector('.cy-body').getBoundingClientRect(), st = host.querySelector('.cy-state');
  const on = !!b && !b.hidden && getComputedStyle(b).display !== 'none', r = b && b.getBoundingClientRect();
  const pills = on ? [...b.querySelectorAll('.cy-segpill')].map((p) => p.textContent) : [];
  const more = on && b.querySelector('.cy-segmore') ? b.querySelector('.cy-segmore').textContent : '';
  const g = on ? b.querySelector('.cy-seggap').getBoundingClientRect() : null;
  return { on, pills, more, above: on ? r.bottom <= body.top + 0.5 : null, gapIn: on ? g.right <= r.right + 0.5 && g.width > 0 : null,
           state: !st.hidden, gap: on ? b.querySelector('.cy-seggap').className : '' }; }"""


def _three(view):
    now = time.time() * 1000
    inside = [{"n": i + 1, "id": 10 + i, "name": n, "distance_m": 3000 - i * 900, "entered_ms": now - 60_000, "dist_accum": 600}
              for i, n in enumerate(LONG)]
    g = {**view["current"]["ghost"], "inside": inside, "selected": 12, "active": inside[2]}
    return {**view, "current": {**view["current"], "ghost": g}}


@pytest.mark.parametrize("w, h", SIZES)
@pytest.mark.parametrize("lang", LANGS)
def test_three_long_segments_fit_the_bar_on_every_live_page(cyc, browser, w, h, lang):
    view, words = _three(_riding(cyc)), _words(lang)
    ctx, page, errors = _page(browser, w, h)
    try:
        for part in PAGES:
            view = {**view, "ui": {"view": "recording", "n": view["ui"]["n"] + 1, "part": part}}
            page.evaluate(_RENDER, [view, words, lang])
            page.wait_for_timeout(120)
            m, b = page.evaluate(_MEASURE), page.evaluate(_BAR)
            assert m["scroll"] <= 1 and not m["overlaps"] and not m["unfit"] and not m["cut"], (w, h, lang, part, m)
            assert b["on"] and b["above"] and b["gapIn"] and not b["state"], (part, b)
            assert any(p.startswith("3 · ") for p in b["pills"]), b                # the selected one is always shown
            assert len(b["pills"]) == 3 or b["more"], b                            # all three, or how many more
            assert "is-ahead" in b["gap"], b                                       # 60 s in, half of it, vs a 300 s PR
        assert not errors, errors
    finally:
        ctx.close()


def test_outside_a_segment_there_is_no_bar_and_ghost_says_what_is_next(cyc, browser):
    view, words = _riding(cyc), _words("en")
    g = {**view["current"]["ghost"], "inside": [], "selected": None, "active": None, "attempts": [],
         "nearby": [{"id": 4, "name": "River flats", "dist_m": 640}], "approach": None}
    view = {**view, "current": {**view["current"], "ghost": g}}
    ctx, page, errors = _page(browser, 375, 667)
    try:
        for n, part in ((990, "data"), (991, "ghost")):                    # the live screen mounts, then its Ghost page
            page.evaluate(_RENDER, [{**view, "ui": {"view": "recording", "n": n, "part": part}}, words, "en"])
            page.wait_for_timeout(120)
        assert not page.evaluate(_BAR)["on"]
        seen = page.evaluate("""() => [...document.querySelectorAll('#host .cy-lghost > *')].filter((e) => !e.hidden
          && e.getBoundingClientRect().height > 0).map((e) => [e.className, e.textContent])""")
        assert seen == [["cy-note", "Not in a segment. Next: River flats in 640 m"]], seen    # one line, no empty gauge
        assert not errors, errors
    finally:
        ctx.close()


def test_a_warning_wins_the_row_over_the_bar(cyc, browser):
    view, words = _riding(cyc), _words("en")
    view = {**view, "current": {**view["current"], "fix_age_s": 99, "idle_s": 99}, "ui": {"view": "recording", "n": 991, "part": "data"}}
    ctx, page, errors = _page(browser, 375, 667)
    try:
        page.evaluate(_RENDER, [view, words, "en"])
        page.wait_for_timeout(120)
        b = page.evaluate(_BAR)
        assert not b["on"] and b["state"], b
        assert not errors, errors
    finally:
        ctx.close()


# ── The engine side ──────────────────────────────────────────────────────────────────────────────────────────────

def _segs():
    # three overlapping, all starting at the same point: the long one, a middle one, a short one
    return [{"id": i, "name": n, "distance_m": d, "start_lat": 41.0, "start_lng": 2.0, "end_lat": 41.0 + d / 111_000,
             "end_lng": 2.0} for i, n, d in ((1, "Short kick", 400), (2, "Long climb", 3000), (3, "Middle drag", 1500))]


def test_the_order_is_longest_first_and_entry_never_steals_a_selection():
    from widgets.cycling import ghost as G
    cur = {}
    G.tick(cur, _segs(), 41.0, 2.0, 1000)
    assert [s["id"] for s in G.order(cur["ghost"]["inside"])] == [2, 3, 1]
    assert cur["ghost"]["selected"] == 2                                   # nothing selected: number 1, the main one
    G.select(cur, 1)
    later = _segs() + [{"id": 4, "name": "Inner", "distance_m": 9000, "start_lat": 41.0001, "start_lng": 2.0,
                        "end_lat": 41.2, "end_lng": 2.0}]
    G.tick(cur, later, 41.0001, 2.0, 2000)
    assert 4 in {s["id"] for s in cur["ghost"]["inside"]} and cur["ghost"]["selected"] == 1   # entry steals nothing
    G.tick(cur, later, 41.0 + 400 / 111_000, 2.0, 60_000)                  # the end of «Short kick»: it exits
    assert 1 not in {s["id"] for s in cur["ghost"]["inside"]}
    assert cur["ghost"]["selected"] == 4                                   # falls to the next still inside, in order
    assert any(e["kind"] == "finish" and e["segment"] == 1 for e in cur["events"])   # its result is shown


def test_ghost_select_takes_a_number_or_a_name_and_reads_as_done(cyc):
    from nucleo.circuit import spec
    from widgets.cycling import ghost as G
    assert cyc.apply_action("start", {})["ok"]
    db = cyc._load()
    G.tick(db["current"], _segs(), 41.0, 2.0, 1000)
    cyc._save(db)
    man = __import__("json").loads((__import__("pathlib").Path(cyc.__file__).parent / "manifest.json").read_text())
    dw = man["actions"]["ghost_select"]["done_when"]

    def done(payload):
        v = cyc.view_data()
        cl = spec._fill(dw, payload)["all"]
        out = []
        for c in cl:
            val = v
            for k in c["field"].split("."):
                val = (val or {}).get(k)
            out.append(str(val).lower() == str(c["is"]).lower() if "is" in c else
                       str(c["has"]).lower() in str(val).lower() if "has" in c else val not in (None, ""))
        return all(out)

    r = cyc.apply_action("ghost_select", {"n": 3})
    assert r["ok"] and r["selected"] == 1 and r["n"] == 3 and done({"n": 3}) and not done({"n": 1})
    r = cyc.apply_action("ghost_select", {"segment": "middle drag"})
    assert r["ok"] and r["selected"] == 3 and done({"segment": "middle drag"})
    r = cyc.apply_action("ghost_select", {"n": 1})                          # «the main one»
    assert r["ok"] and r["selected"] == 2 and r["name"] == "Long climb" and done({"n": 1})
    r = cyc.apply_action("ghost_select", {"n": 1, "segment": "Short kick"})     # both: the segment (identity) wins
    assert r["ok"] and r["selected"] == 1
    r = cyc.apply_action("ghost_select", {"segment": "2"})                   # digits in `segment` are an id, as everywhere
    assert r["ok"] and r["selected"] == 2 and r["n"] == 1
    r = cyc.apply_action("ghost_select", {"n": 9})
    assert not r["ok"] and r["inside"] == ["1 · Long climb", "2 · Middle drag", "3 · Short kick"]


def _riding_inside(cyc):
    from widgets.cycling import ghost as G
    assert cyc.apply_action("start", {})["ok"]
    db = cyc._load()
    G.tick(db["current"], _segs(), 41.0, 2.0, 1000)
    db["segments"] = _segs()
    cyc._save(db)


def test_the_ghost_page_on_a_segment_races_it_or_is_refused_never_dropped(cyc):
    """The Ghost page's address carries its segment: `show` part ghost + a segment he is inside makes the ghost race
    it (the pill's function) and opens the page, answering with the one it races; one he is not inside is refused with
    the numbered list, the selection and the screen untouched; a segment on another live page is refused; the
    segment's own page stays its own address. Its end state reads the race, not only the screen."""
    from nucleo.circuit import spec
    from widgets.cycling import told
    _riding_inside(cyc)
    r = cyc.apply_action("show", {"part": "ghost", "segment": "Short kick"})
    assert r["ok"] and r["view"] == "recording" and r["part"] == "ghost" and r["ghost"] == {"n": 3, "name": "Short kick"}
    v = cyc.view_data()
    assert v["ghost_races"] == 1 and v["ui"].get("part") == "ghost"
    _, call = told.spec_call("show", {"part": "ghost", "segment": "Short kick"})
    clauses = spec._fill(cyc.manifest["actions"]["show"]["done_when"] if hasattr(cyc, "manifest") else
                         __import__("json").loads((__import__("pathlib").Path(cyc.__file__).parent / "manifest.json")
                                                  .read_text())["actions"]["show"]["done_when"], call)["all"]
    assert {"widget": "cycling", "field": "ghost_races", "is": 1} in clauses       # met only once it races it
    r = cyc.apply_action("show", {"part": "ghost", "segment": "middle drag"})
    assert r["ok"] and r["ghost"]["n"] == 2 and cyc.view_data()["ghost_races"] == 3
    before = cyc.view_data()
    r = cyc.apply_action("show", {"part": "data"})
    assert r["ok"] and r.get("ghost") is None
    cyc._save({**cyc._load(), "segments": cyc._load()["segments"] + [{"id": 9, "name": "Far hill", "distance_m": 900}]})
    r = cyc.apply_action("show", {"part": "ghost", "segment": "Far hill"})
    assert not r["ok"] and r["inside"] == ["1 · Long climb", "2 · Middle drag", "3 · Short kick"], r
    after = cyc.view_data()
    assert after["ghost_races"] == before["ghost_races"] and after["ui"].get("part") == "data"
    r = cyc.apply_action("show", {"part": "map", "segment": "Short kick"})
    assert not r["ok"] and r["error"] == "segment_on_a_live_page"
    r = cyc.apply_action("show", {"view": "segment", "segment": "Short kick"})        # its own page: a viewing request
    assert r["ok"] and r["view"] == "segment", r
    assert cyc.view_data()["ghost_races"] == 3
    r = cyc.apply_action("show", {"part": "ghost"})
    assert r["ok"] and r["ghost"] == {"n": 2, "name": "Middle drag"}


@pytest.mark.parametrize("lang, main", (("en", "main"), ("es", "principal")))
def test_the_digest_tells_the_bar_as_its_controls(cyc, monkeypatch, lang, main):
    """Each pill as it reads on his screen with its act, the first one by the bar's own name for it (`seg_main`, the
    key its accessible label reads), and the one the ghost races now — no verb of his in it."""
    from i18n import runtime as rt
    from widgets.cycling import told
    _riding_inside(cyc)
    monkeypatch.setattr(rt, "active_code", lambda: lang)
    d = told.prompt_digest()
    assert f"«1 · Long climb», the «{main}» (ghost_select n 1)" in d, d
    assert "«3 · Short kick» (ghost_select n 3)" in d and "the ghost races «" in d, d
    js = (__import__("pathlib").Path(cyc.__file__).parent / "js" / "segbar.js").read_text()
    assert 'tt("seg_main"' in js                                                    # the screen reads the same key
