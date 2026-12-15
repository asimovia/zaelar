"""V2-961 P5b — a segment is drawn and redrawn in the ride's ONE km: its page's charts, the editor's profile
(`segment_track`) and a stretch said by voice («from kilometre 3 to 5.2», `segments.cut`) count the same km over the
same points. A redraw ranks every earlier ride again through the matcher and the attempt a saved ride records (the
owner that ranks at the save) and says in figures what it did. The editor is ONE kit screen: marks are km, placed on
the profile or the map, nudged ±10 m, and saved as the same `from_km`/`to_km` a voice act sends.
"""
from __future__ import annotations

import copy

import pytest

from tests.browser.unit.cycling.test_segments_keep_their_prs import _saved, three  # noqa: F401  (the fixture)
from widgets.cycling import segments as SG
from widgets.cycling import tracks


def test_the_page_the_editor_and_a_cut_count_one_km(cyc, three):
    db = cyc._load()
    rid = next(s["id"] for s in db["sessions"] if s["name"] == "Monday")
    tps = tracks.load(rid)
    stray = dict(tps[5], lat=tps[5]["lat"] + 0.01, ts=None)            # a placed point with no time: no figure counts it
    tracks.rewrite(rid, tps[:6] + [stray] + tps[6:])
    tr = cyc.apply_action("segment_track", {"ride": "Monday"})
    det = cyc.apply_action("ride_detail", {"ride": "Monday"})
    assert tr["ok"] and tr["cols"] == ["km", "lat", "lng", "alt"] and len(tr["rows"]) <= 1000
    assert tr["km"] == tr["rows"][-1][0] == det["series"][-1][det["cols"].index("km")]
    r = cyc.apply_action("create_segment", {"ride": "Monday", "name": "The climb", "from_km": 0.3, "to_km": 1.5})
    seg = cyc._load()["segments"][0]
    first = next(row for row in tr["rows"] if row[0] >= 0.3)                # where the editor's profile puts km 0.3
    assert r["ok"] and (seg["start_lat"], seg["start_lng"]) == (first[1], first[2]) and seg["ride"] == rid
    assert abs(r["distance_m"] - 1200) <= 30, r


def test_a_redraw_ranks_every_ride_again_through_the_saves_owner_and_says_it(cyc, three):
    made = cyc.apply_action("create_segment", {"ride": "Monday", "name": "The climb", "from_km": 0.3, "to_km": 1.5})
    pr0 = made["pr_time_sec"]
    r = cyc.apply_action("redo_segment", {"segment": "The climb", "from_km": 0.2, "to_km": 0.9})   # on the ride it was drawn on
    db = cyc._load()
    head = SG.ranking(db, r["segment"])[0]
    assert r["ok"] and r["times_ranked"] == 2 and r["pr_before_sec"] == pr0 and r["pr_changed"] and r["pr_time_sec"] == head["time_sec"]
    assert 650 <= r["distance_m"] <= 750 and r["pr_time_sec"] < pr0                     # a shorter stretch: a new PR
    assert (db["ui"]["view"], db["ui"]["part"], db["ui"]["segment"]) == ("segment", "ranking", r["segment"])
    saved = copy.deepcopy(db)                                                            # what each ride's save records
    saved["attempts"] = []
    saved["segments"][0].update(pr_time_sec=None, pr_session_id=None, attempts=0)
    for s in sorted(saved["sessions"], key=lambda s: s["started_at"]):
        SG.process_session_segments(saved, s["id"], tracks.load)
    key = lambda a: (a["session_id"], a["time_sec"])                                     # noqa: E731
    assert sorted(map(key, db["attempts"])) == sorted(map(key, saved["attempts"]))
    assert saved["segments"][0]["pr_time_sec"] == db["segments"][0]["pr_time_sec"]
    twin = cyc.apply_action("create_segment", {"ride": "Monday", "name": "the CLIMB", "from_km": 0.9, "to_km": 2.1})
    assert (twin["error"], twin["segment"]) == ("name_taken", made["segment"]) and "redo_segment" in twin["note"]   # a name names one
    assert len(cyc._load()["segments"]) == 1
    cyc.apply_action("create_segment", {"ride": "Monday", "name": "Other", "from_km": 0.2, "to_km": 0.9})
    assert not cyc.apply_action("rename_segment", {"segment": "Other", "name": "The climb"})["ok"]
    again = cyc.apply_action("redo_segment", {"segment": "The climb", "from_km": 0.2, "to_km": 0.9})
    assert again["pr_changed"] is False and again["times_ranked"] == 2                    # the same path: nothing moved
    assert cyc.apply_action("delete_ride", {"ride": "Monday"})["ok"]                      # the ride it was drawn on goes
    det = cyc.apply_action("segment_detail", {"segment": "The climb"})
    assert det["segment"]["drawn_on"] == det["pr"]["ride"] and det["pr"]["ride"] is not None
    assert cyc.apply_action("redo_segment", {"segment": "The climb", "from_km": 0.3, "to_km": 1.0})["ok"]


def test_the_saved_digest_is_hashed_once_per_write(cyc, monkeypatch):
    from widgets.cycling import rides as RD
    cyc.apply_action("set_option", {"key": "same_kind", "value": True})                                # a store on disk
    calls = []
    real = RD.rev
    monkeypatch.setattr(RD, "rev", lambda db: calls.append(1) or real(db))
    a, b = cyc.view_data()["saved_rev"], cyc.view_data()["saved_rev"]
    assert a == b and len(calls) == 1                                                    # no write between: one hash
    cyc.apply_action("set_option", {"key": "same_kind", "value": False})
    assert cyc.view_data()["saved_rev"] != a and len(calls) == 2


pytest.importorskip("playwright.sync_api")
from tests.browser.unit.cycling.test_the_card_draws_inside_its_frame import filled_view, phone_page  # noqa: E402,F401

_HARNESS = """async ([base, track]) => {
  const host = document.getElementById('host');
  window.__calls = [];
  const ctx = { device: async () => ({ details: async () => ({ sensors: {} }), location: async () => ({ error: 'x' }) }), t: null,
    lang: 'en', close() {}, top() {}, running: true, state: async () => ({}),
    action: async (name, p) => { window.__calls.push([name, p]);
      if (name === 'segment_track') return track;
      if (name === 'create_segment' && p.name === 'Taken') return { ok: false, error: 'name_taken', segment: 3, name: 'Taken', note: 'redo_segment redraws that segment' };
      if (name === 'create_segment') return { ok: true, segment: 7, times_ranked: 2 };
      if (name === 'segment_detail') return { ok: false };
      return { ok: true, rows: [], next: null, total: 0 }; } };
  const mod = await import('/widgets/cycling/widget.js');
  let n = 100, last = base.ui;
  window.__show = async (ui) => { last = { ...ui, n: ++n }; await mod.render(host, { ...base, ui: last }, ctx); };
  window.__push = async () => { await mod.render(host, { ...base, ui: last }, ctx); };
  await mod.render(host, base, ctx);
}"""


def test_the_editor_is_one_screen_whose_marks_are_the_rides_km(cyc, phone_page):
    page = phone_page
    rows = [[round(i * 0.05, 3), 41.4 + i * 0.00045, 2.1, 100 + (i if i < 50 else 100 - i)] for i in range(101)]   # 5 km
    track = {"ok": True, "ride": {"id": 1, "name": "Coast"}, "cols": ["km", "lat", "lng", "alt"], "rows": rows, "km": 5.0}
    page.evaluate(_HARNESS, [filled_view(cyc), track])
    page.evaluate("() => window.__show({view: 'editor', ride: 1})")
    page.wait_for_selector("#host .cy-ch-elev")
    prof = page.locator("#host .cy-charts")
    prof.scroll_into_view_if_needed()
    box = prof.bounding_box()
    at = lambda f: page.mouse.click(box["x"] + box["width"] * f, box["y"] + box["height"] / 2)   # noqa: E731
    page.locator("#host .cy-mark-a").click(); at(0.2)
    page.locator("#host .cy-mark-a").click()                                              # done placing the start
    page.locator("#host .cy-mark-b").click(); at(0.6)
    page.locator("#host .cy-nudges").nth(1).locator(".cy-nudge", has_text="+10 m").click()
    kms = page.locator("#host .cy-nudge-km").all_text_contents()
    assert kms == ["km 1.00", "km 3.01"], kms                                             # the profile's km, nudged 10 m
    assert page.locator("#host .cy-sstat-v").first.text_content() == "2.01 km"
    # a push: same nodes, nothing read (the map's own overlay is redrawn by its resize observer, so it is left out)
    page.evaluate("() => { window.__own = () => [...document.querySelectorAll('#host .cy-screen *')].filter((n) => !n.closest('.cy-mapbox')); window.__nodes = window.__own(); }")
    page.evaluate("() => window.__push()")
    same = page.evaluate("() => { const now = window.__own(); return now.length === window.__nodes.length && now.every((n, i) => n === window.__nodes[i]); }")
    assert same
    page.locator("#host .cy-name-input").fill("Taken")                                    # a refusal: his words, never the note
    page.locator("#host .cy-bbtn.is-primary").click()
    page.wait_for_selector("#host .cy-warn:not([hidden])")
    assert page.locator("#host .cy-warn").text_content() == "A segment is already called «Taken»."
    assert "redo_segment" not in page.locator("#host .cy-screen").inner_text()
    page.locator("#host .cy-name-input").fill("Lighthouse ramp")
    page.locator("#host .cy-bbtn.is-primary").click()
    page.wait_for_function("() => window.__calls.some((c) => c[0] === 'create_segment')")
    calls = page.evaluate("() => window.__calls")
    sent = [c[1] for c in calls if c[0] == "create_segment"][-1]
    assert sent == {"ride": "1", "name": "Lighthouse ramp", "from_km": 1.0, "to_km": 3.01}, sent   # what a voice act sends
    assert [c[0] for c in calls].count("segment_track") == 1
    assert not page._errors, page._errors
