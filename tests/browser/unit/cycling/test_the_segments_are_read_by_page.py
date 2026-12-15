"""V2-961 P5a — the segments are read, never carried: the list is ONE paged read sorted over every segment
(`segments_page`), a segment's page is ONE read (`segment_detail`) with its PR naming its reference, the ranking of
the kind he compares with (`bikes.ranking`, the one order) and the trend of his times. The pushed state keeps only the
home's three most-ridden, whatever the number of segments. Both screens are kit screens at (view, segment, part): a
push with the same `saved_rev` reads nothing and keeps the nodes; a segment renamed, or the switch moved, moves it.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.cycling.test_rides_are_compared_on_the_same_kind_of_bike import _seed


def _many(cyc, n):
    db = cyc._load()
    db["sessions"] = [{"id": 1, "status": "done", "started_at": "2026-11-01T08:00:00.000Z"}]
    db["segments"] = [{"id": i, "name": f"Hill {i}", "distance_m": 500 + (i * 37) % 900, "ele_gain_m": 20,
                       "pr_time_sec": 100 + i, "pr_session_id": 1, "attempts": i % 4} for i in range(1, n + 1)]
    db["attempts"] = [{"id": 100 * i + k, "segment_id": i, "session_id": 1, "time_sec": 100 + i + k,
                       "started_at": f"2026-11-01T08:{k:02d}:00.000Z"} for i in range(1, n + 1) for k in range(i % 4)]
    cyc._save(db)


def test_the_list_is_one_paged_read_and_the_state_does_not_grow_per_segment(cyc):
    _many(cyc, 5)
    small = cyc.view_data()
    _many(cyc, 45)
    v = cyc.view_data()
    assert len(v["segments"]) == len(small["segments"]) == 3 and v["segments_total"] == 45   # the home's few only
    for sort in ("ridden", "newest", "longest"):
        first = cyc.apply_action("segments_page", {"sort": sort})
        got, nxt = list(first["rows"]), first["next"]
        while nxt:
            r = cyc.apply_action("segments_page", {"sort": sort, "cursor": nxt})
            got += r["rows"]; nxt = r["next"]
        assert len(first["rows"]) == 20 and first["total"] == 45 and len({r["id"] for r in got}) == 45, sort
        key = {"ridden": lambda r: (-r["attempts"], -r["id"]), "newest": lambda r: -r["id"],
               "longest": lambda r: (-r["distance_m"], -r["id"])}[sort]
        assert got == sorted(got, key=key), sort
    assert v["segments"] == cyc.apply_action("segments_page", {})["rows"][:3]       # the home's rows ARE the list's first
    assert cyc.apply_action("segments_page", {"cursor": "not a key"})["rows"][0]["id"] == v["segments"][0]["id"]
    read = cyc.read_query("which segments")                                       # the widget's read names them as records
    assert f"segment {v['segments'][0]['id']} «{v['segments'][0]['name']}»" in read
    assert "Segments, most ridden first — 40 of 45 shown; any other is named by its name:" in read   # a cut list says so
    assert "Saved rides, newest first — 1 of 1 shown (" in read                                       # a whole one too


def test_a_segments_page_ranks_within_the_kind_he_compares_with_and_names_it(cyc):
    pedal, ebike = _seed(cyc)
    det = cyc.apply_action("segment_detail", {"segment": "7"})
    assert [x["time_sec"] for x in det["ranking"]] == [380, 400] and det["ranked"] == 2  # the pedal ride and the one on no bike
    assert det["pr"] == {"time_sec": 380, "at": "2026-11-03T08:10:00.000Z", "ride": 3, "kind": "pedal"}
    rev = cyc.view_data()["saved_rev"]
    cyc.apply_action("set_option", {"key": "same_kind", "value": False})
    assert cyc.view_data()["saved_rev"] != rev                                          # the pages read again on it
    det = cyc.apply_action("segment_detail", {"segment": "7"})
    assert [(x["place"], x["time_sec"], x["kind"]) for x in det["ranking"]] == [(1, 300, "electric"), (2, 380, None), (3, 400, "pedal")]
    assert det["pr"]["kind"] is None and det["pr"]["time_sec"] == 300                   # every bike, its best
    assert [r["time_sec"] for r in det["trend"]] == [400, 300, 380] and [r["place"] for r in det["trend"]] == [3, 1, 2]
    rev = cyc.view_data()["saved_rev"]
    cyc.apply_action("rename_segment", {"segment": "7", "name": "The wall"})
    assert cyc.view_data()["saved_rev"] != rev                                          # a renamed segment moves it too


def test_every_segment_act_moves_the_field_its_end_state_reads_on_a_segment_the_home_does_not_carry(cyc):
    """R1: an act proves it ran on what its `done_when` reads. A field the state no longer carries per segment (the
    home's three) does not move for a segment outside them: a delete that ran would be judged «unmet»."""
    import json
    from pathlib import Path
    from tests.browser.unit.cycling.conftest import straight_track
    from widgets.cycling import tracks
    _many(cyc, 8)
    db = cyc._load()
    db["sessions"][0].update(duration_sec=600, distance_km=3.6)
    cyc._save(db)
    tracks.append(1, straight_track(120, 6.0, climb_per_pt=0.4))
    acts = json.loads((Path(cyc.__file__).parent / "manifest.json").read_text())["actions"]
    home = {r["id"] for r in cyc.view_data()["segments"]}
    far = next(r["id"] for r in reversed(cyc.apply_action("segments_page", {})["rows"]) if r["id"] not in home)
    runs = [("rename_segment", {"segment": str(far), "name": "Renamed far one"}),
            ("redo_segment", {"segment": str(far), "ride": "1", "from_km": 0.5, "to_km": 1.5}),
            ("create_segment", {"ride": "1", "name": "Brand new", "from_km": 1.0, "to_km": 2.0}),
            ("delete_segment", {"segment": str(far)})]
    for name, payload in runs:
        field = acts[name]["done_when"]["field"]
        before = cyc.view_data()[field]
        res = cyc.apply_action(name, payload)
        assert res["ok"], name
        if name == "delete_segment":                                    # what it did, said in figures and by name
            assert (res["deleted_segment"], res["name"], res["times_deleted"]) == (far, "Renamed far one", res["times_deleted"])
            assert isinstance(res["times_deleted"], int) and "deleted" not in res
        assert cyc.view_data()[field] != before, (name, field)          # what proves it moved
        assert far not in {r["id"] for r in cyc.view_data()["segments"]} or name == "create_segment"


pytest.importorskip("playwright.sync_api")
from tests.browser.unit.cycling.test_the_card_draws_inside_its_frame import filled_view, phone_page  # noqa: E402,F401

_HARNESS = """async ([base, det, rides]) => {
  const host = document.getElementById('host');
  window.__states = []; window.__calls = [];
  const ctx = { device: async () => ({ details: async () => ({ sensors: {} }), location: async () => ({ error: 'x' }) }), t: null,
    lang: 'en', close() {}, top() {}, running: true, state: async (p) => { window.__states.push(p); return {}; },
    action: async (name, p) => { window.__calls.push([name, p]);
      if (name === 'segment_detail') return det;
      if (name === 'rides_page') return { ok: true, rows: rides, next: null, matching: rides.length };
      if (name !== 'segments_page') return { ok: true };
      const rows = base.segments.map((s, i) => ({ ...s, id: 100 + i }));
      if (window.__hold) return new Promise((ok) => { window.__release = () => ok({ ok: true, rows, next: null, total: rows.length }); });
      return { ok: true, rows, next: null, total: rows.length }; } };
  const mod = await import('/widgets/cycling/widget.js');
  let n = 100, last = base.ui;
  window.__show = async (ui) => { last = { ...ui, n: ++n }; await mod.render(host, { ...base, ui: last }, ctx); };
  window.__push = async (rev) => { if (rev) base = { ...base, saved_rev: rev }; await mod.render(host, { ...base, ui: last }, ctx); };
  await mod.render(host, base, ctx);
}"""

_STATE = """() => { const h = document.querySelector('#host'); const vis = (s) => [...h.querySelectorAll(s)].filter((e) => e.offsetParent !== null);
  return { screen: (window.__states.at(-1) || {}).screen, on: (vis('.cy-ptab.is-on')[0] || {}).textContent, rows: vis('.cy-segrow').length,
    ref: (vis('.cy-prref')[0] || {}).textContent,
    charts: vis('.cy-ch-trend').length, read: (vis('.cy-chart-km')[0] || {}).textContent,
    reads: window.__calls.map((c) => c[0]).filter((c) => c.endsWith('_page') || c === 'segment_detail') }; }"""


def test_the_list_and_a_segments_page_are_kit_screens_that_read_on_one_fact(cyc, phone_page):
    page = phone_page
    _seed(cyc)
    cyc.apply_action("set_option", {"key": "same_kind", "value": False})
    cyc.apply_action("segment_detail", {"segment": "7"})
    det = cyc.apply_action("segment_detail", {"segment": "7"})
    rides = [{"id": 1, "name": "Coast", "started_at": "2026-11-01T08:00:00Z", "distance_km": 20, "duration_sec": 3600}]
    page.evaluate(_HARNESS, [filled_view(cyc), det, rides])
    page.evaluate("() => window.__show({view: 'segments'})")
    page.wait_for_selector("#host .cy-segrow")
    s = page.evaluate(_STATE)
    assert (s["screen"], s["on"], s["rows"], s["reads"]) == ("segments", "Your segments", 3, ["segments_page"]), s
    page.evaluate("() => { window.__nodes = [...document.querySelectorAll('#host .cy-screen *')]; }")
    page.evaluate("() => window.__push()")                                        # the same revision: nothing read, same nodes
    same = page.evaluate("() => { const now = [...document.querySelectorAll('#host .cy-screen *')]; return now.length === window.__nodes.length && now.every((n, i) => n === window.__nodes[i]); }")
    assert same and page.evaluate(_STATE)["reads"] == ["segments_page"]
    page.evaluate("() => { window.__hold = true; }")
    page.evaluate("() => window.__push('rev-2')")                                 # a segment moved: read again, keep the rows meanwhile
    s = page.evaluate(_STATE)
    assert s["reads"] == ["segments_page"] * 2 and s["rows"] == 3, s
    page.evaluate("() => { window.__hold = false; window.__release(); }")
    page.locator("#host .cy-ptab", has_text="New segment").click()                # the rides he can draw one on: their own read
    page.wait_for_function("() => document.querySelectorAll('#host .cy-sg-sec:not([hidden]) .cy-hrow').length === 1")
    call = [c for c in page.evaluate("() => window.__calls") if c[0] == "rides_page"]
    assert call and call[0][1]["long_enough"] is True and page.evaluate(_STATE)["on"] == "New segment"

    page.evaluate("() => window.__show({view: 'segment', segment: 7})")
    page.wait_for_selector("#host .cy-prref")
    s = page.evaluate(_STATE)
    assert (s["screen"], s["on"]) == ("segment", "Ranking") and s["ref"].startswith("PR · every bike · "), s
    assert page.locator("#host .cy-sp-ranking .cy-att").count() == 3
    page.locator("#host .cy-ptab", has_text="Trend").click()
    s = page.evaluate(_STATE)
    assert s["charts"] == 1 and "#2 of 3" in s["read"], s                         # the latest attempt, its place
    page.locator("#host .cy-charts").scroll_into_view_if_needed()
    box = page.locator("#host .cy-charts").bounding_box()
    page.mouse.click(box["x"] + 2, box["y"] + box["height"] / 2)                  # the first time he rode it
    assert "#3 of 3" in page.evaluate(_STATE)["read"]
    assert not page._errors, page._errors
