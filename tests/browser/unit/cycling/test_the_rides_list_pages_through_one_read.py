"""V2-961 P2 — the list of rides is ONE internal read, `rides_page` (rides.py), and the screen holds a page at a time.

The class: the list painted every ride the pushed state carried, and the state carried 100 with every push (each
5-s batch of a recording). Filters, search and sort over those rows would have judged the rows the card happened to
hold, not his rides. The rule that holds now: the state carries the newest 20 and `rides_total`; everything the list
shows comes from `rides_page {cursor, q, kind, year, sort}`, which filters, searches and sorts over EVERY ride and
pages by cursor; the month headers are `totals(db, "month", now=…)` — the function the home's week reads. A row's
thumbnail and moving time are derived from the track and cached beside it.

Measured with 500 made-up rides: the cursor walks every ride exactly once in each sort, the filters answer over all
of them, and the screen in the phone deck holds 20 rows, then 40 after «More».
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from widgets.cycling import rides as RD
from widgets.cycling import totals as TT
from widgets.cycling import tracks as T

N_RIDES = 500


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def made_up(cyc, n=N_RIDES) -> dict:
    """`n` made-up rides, one every ~1.3 days back from a fixed day, on two bikes (pedal, electric), a few named."""
    db = cyc._load()
    t0 = datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc)
    db["bikes"] = [{"id": 1, "name": "Road", "kind": "pedal"}, {"id": 2, "name": "City", "kind": "electric"}]
    db["sessions"] = [{"id": i, "status": "done", "name": "Coastal loop" if i % 25 == 0 else None,
                       "locality": "Riverside" if i % 2 else "Hilltown", "started_at": _iso(t0 - timedelta(hours=31 * i)),
                       "duration_sec": 3600 + i, "distance_km": 20 + (i * 7) % 61, "avg_speed_kmh": 18 + (i * 3) % 17,
                       "elevation_gain_m": 100 + i % 300, "bike_id": 2 if i % 3 == 0 else 1} for i in range(1, n + 1)]
    pr = db["sessions"][min(7, n) - 1]
    db["attempts"] = [{"id": 1, "segment_id": 1, "session_id": pr["id"], "time_sec": 300, "is_pr": True,
                       "started_at": pr["started_at"]}]
    db["next_id"].update(session=n + 1, bike=3, attempt=2)
    cyc._save(db)
    return db


def walk(db, **f) -> list:
    rows, cur = [], None
    while True:
        p = RD.page(db, cur, **f)
        assert len(p["rows"]) <= RD.SIZE
        rows += p["rows"]
        cur = p["next"]
        if not cur:
            return rows


@pytest.mark.parametrize("sort", ("newest", "longest", "fastest"))
def test_the_cursor_walks_every_ride_once_in_its_order(cyc, sort):
    db = made_up(cyc)
    rows = walk(db, sort=sort)
    assert len(rows) == N_RIDES and len({r["id"] for r in rows}) == N_RIDES
    by = {s["id"]: s for s in db["sessions"]}
    if sort == "longest":
        ks = [by[r["id"]]["distance_km"] for r in rows]
    elif sort == "fastest":
        ks = [by[r["id"]]["avg_speed_kmh"] for r in rows]
    else:
        ks = [r["started_at"] for r in rows]
    assert ks == sorted(ks, reverse=True)


def test_filters_and_search_answer_over_every_ride_not_the_pushed_ones(cyc):
    db = made_up(cyc)
    assert len(cyc.view_data()["rides"]) == 20 and cyc.view_data()["rides_total"] == N_RIDES
    el = walk(db, kind="electric")
    assert len(el) == N_RIDES // 3 and {r["kind"] for r in el} == {"electric"}
    named = walk(db, q="COASTAL")                      # case folded; matched on name or town
    assert [r["id"] for r in named] == list(range(25, N_RIDES + 1, 25))   # newest first: id 1 is the newest
    assert len(walk(db, q="hilltown")) == N_RIDES // 2
    p = RD.page(db, year=2025)
    assert p["matching"] == sum(1 for s in db["sessions"] if s["started_at"].startswith("2025")) and \
        {r["started_at"][:4] for r in p["rows"]} == {"2025"}
    assert p["years"][:2] == [2026, 2025]
    assert RD.page(db, kind="unicycle")["matching"] == N_RIDES   # an unknown kind is no filter, never zero rows


def test_month_headers_are_the_month_totals_and_a_pr_is_marked(cyc):
    db = made_up(cyc)
    p = RD.page(db)
    first = p["rows"][0]
    t = TT.local(first["started_at"])
    m = TT.totals(db, "month", now=t)
    assert p["months"][first["month"]] == {k: m[k] for k in ("km", "time_sec", "climb_m", "rides")}
    assert [r["id"] for r in p["rows"] if r["pr"]] == [7]
    assert all(r["month"] == "" for r in RD.page(db, sort="longest")["rows"])   # months group only the time order


def test_a_thumbnail_is_derived_from_the_track_cached_and_gone_with_the_ride(cyc):
    from widgets.cycling.engine import iso
    made_up(cyc, n=3)
    pts = [{"ts": iso(1_800_000_000_000 + k * 5000), "lat": 41.4 + k * 1e-4, "lng": 2.1 + (k % 7) * 1e-4} for k in range(60)]
    T.append(1, pts)
    db = cyc._load()
    th = RD.thumb(db["sessions"][0])
    assert th["path"].startswith("M") and th["moving_sec"] and os.path.isfile(T.thumb_path(1))
    real = T.load
    T.load = lambda rid: (_ for _ in ()).throw(AssertionError("read the track again"))
    try:
        assert RD.thumb(db["sessions"][0]) == th       # the cache answers while the track is the same file
    finally:
        T.load = real
    T.append(1, [{"ts": iso(1_800_000_000_000 + 61 * 5000), "lat": 41.5, "lng": 2.2}])
    assert RD.thumb(db["sessions"][0])["path"] != th["path"]   # the track changed: derived again
    assert RD.thumb(db["sessions"][1]) == {"path": "", "moving_sec": None}   # no track: no thumbnail, no error
    assert cyc.apply_action("delete_ride", {"ride": "1"})["ok"]
    assert not os.path.exists(T.thumb_path(1))


def test_disarm_a_cursor_that_skips_a_tie_is_seen(cyc):
    db = made_up(cyc, n=45)
    for s in db["sessions"]:
        s["distance_km"] = 30                          # every ride ties on distance AND time: only the id orders them
        s["started_at"] = "2026-11-30T09:00:00.000Z"
    assert len({r["id"] for r in walk(db, sort="longest")}) == 45
    real = RD._key
    RD_key_without_id = lambda s, sort: real(s, sort)[:-1]   # noqa: E731
    import widgets.cycling.rides as mod
    mod._key = RD_key_without_id
    try:
        assert len({r["id"] for r in walk(db, sort="longest")}) < 45   # without the id, a page boundary loses rides
    finally:
        mod._key = real


@pytest.fixture
def clock(monkeypatch, cyc):
    import time as _time
    now = [1_800_000_000_000.0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    return now


def test_one_revision_moves_with_a_saved_ride_and_never_with_a_batch(cyc, clock):
    from tests.browser.unit.cycling.conftest import ride_samples
    made_up(cyc, n=30)
    rev = lambda: cyc.view_data()["saved_rev"]          # noqa: E731
    r0 = rev()
    assert cyc.apply_action("rename_ride", {"ride": "28", "name": "Old harbour"})["ok"] and rev() != r0   # outside the 20
    r1 = rev()
    assert cyc.apply_action("set_bike", {"bike": "2", "ride": "29"})["ok"] and rev() != r1
    r2 = rev()
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    cur = cyc._load()["current"]
    assert rev() == r2                                   # a ride being recorded is not saved yet
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 60)
    cyc.apply_action("samples", {"owner": "phone", "samples": batch})
    assert cyc.view_data()["current"]["distance_km"] > 0 and rev() == r2   # a batch moves the ride, not the revision
    assert RD.thumb(next(s for s in cyc._load()["sessions"] if s["id"] == cur["id"])) == {"path": "", "moving_sec": None}
    clock[0] += 120_000
    assert cyc.apply_action("stop", {})["ok"] and rev() != r2                    # saved: it moves once
    r3 = rev()
    assert cyc.apply_action("delete_ride", {"ride": "30"})["ok"] and rev() != r3


@pytest.mark.parametrize("cursor", ["{}", "[\"a\"]", "nope", "[1, null]", "true"])
def test_a_cursor_that_is_not_a_sort_key_is_the_first_page(cyc, cursor):
    db = made_up(cyc, n=30)
    assert RD.page(db, cursor)["rows"] == RD.page(db)["rows"]


def test_a_new_segments_ranking_carries_each_rides_kind(cyc):
    from tests.browser.unit.cycling.conftest import straight_track
    db = made_up(cyc, n=25)
    for rid in (1, 24):                                  # the newest ride and one outside the pushed 20
        T.append(rid, straight_track(200, t0=1_800_000_000_000 + rid * 10_000_000))
    res = cyc.apply_action("create_segment", {"ride": "1", "from_km": 0.3, "to_km": 1.0, "name": "Test climb"})
    assert res["ok"], res
    kinds = {a["session_id"]: a["kind"] for a in cyc.apply_action("segment_detail", {"segment": str(res["segment"])})["ranking"]}
    assert kinds == {1: "pedal", 24: "electric"}, kinds   # ride 24 is on the electric bike, and older than the 20
    assert db


# ── The screen, in the phone deck's real stylesheets ────────────────────────────────────────────────────────────────

pytest.importorskip("playwright.sync_api")
from .test_the_card_draws_inside_its_frame import phone_page  # noqa: E402,F401  (the fixture)

_MOUNT = """async (data) => {
  const host = document.getElementById('host');
  const dev = { details: async () => ({ sensors: {} }), location: async () => ({ error: 'unavailable' }) };
  window.__calls = [];
  const READS = ['rides_page', 'ride_detail', 'segment_detail', 'enrich'];
  // as the host does: an action that writes is followed by a push of the new state
  const ctx = { action: async (a, p) => { window.__calls.push(a); const r = JSON.parse(await window.py(a, JSON.stringify(p || {})));
    if (!READS.includes(a) && window.pyview) await window.__data({ ...JSON.parse(await window.pyview()), ui: data.ui }); return r; },
    device: async () => dev, state: async () => ({}), t: null, lang: 'en', close() {}, top() { const b = document.querySelector('#host .cy-body'); if (b) b.scrollTop = 0; }, running: true };
  const mod = await import('/widgets/cycling/widget.js');
  window.__ctx = ctx; window.__data = (d) => mod.render(host, d, ctx);
  await mod.render(host, data, ctx);
}"""

_SEEN = """() => { const b = document.querySelector('#host .cy-body'), s = document.querySelector('#host .cy-screen');
  const rows = [...s.querySelectorAll('.cy-rrow')];
  return { rows: rows.length, heads: s.querySelectorAll('.cy-rmonth').length, top: b.scrollTop,
    h: rows.length ? Math.round(rows[0].querySelector('.cy-ropen').getBoundingClientRect().height) : 0,
    thumbs: s.querySelectorAll('.cy-rthumb path[d^="M"]').length, more: !s.querySelector('.cy-rmore').hidden,
    out: [...s.querySelectorAll('*')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && r.right > b.getBoundingClientRect().right + 1; }).length,
    count: s.querySelector('.cy-rcount').textContent }; }"""


def _ready(page, rows, op="==="):
    try:
        page.wait_for_function(f"() => document.querySelectorAll('#host .cy-rrow').length {op} {rows}", timeout=5000)
    except Exception:
        raise AssertionError((rows, page.evaluate(_SEEN), page.evaluate("() => window.__calls"), page._errors)) from None
    page.wait_for_timeout(50)


def test_the_list_holds_a_page_pages_on_and_keeps_its_place(cyc, phone_page):
    made_up(cyc)
    from widgets.cycling.engine import iso
    T.append(1, [{"ts": iso(1_800_000_000_000 + k * 5000), "lat": 41.4 + k * 1e-4, "lng": 2.1} for k in range(30)])
    db = cyc._load()
    newest = max(db["sessions"], key=lambda s: s["started_at"])["id"]
    page = phone_page
    page.expose_function("py", lambda a, p: json.dumps(cyc.apply_action(a, json.loads(p))))
    page.expose_function("pyview", lambda: json.dumps(cyc.view_data()))
    view = cyc.view_data()
    page.evaluate(_MOUNT, {**view, "ui": {"view": "history", "n": 1}})
    _ready(page, 20)
    s = page.evaluate(_SEEN)
    assert not page._errors, page._errors
    assert (s["rows"], s["more"], s["h"]) == (20, True, 72), s
    assert s["heads"] >= 1 and s["out"] == 0 and s["count"] == f"{N_RIDES} rides", s
    assert s["thumbs"] == 1, s                         # the one ride with a track has its route drawn
    page.click("#host .cy-rmore")                      # scrolling it into view may ask for one more page as well
    _ready(page, 40, ">=")
    page.wait_for_timeout(200)
    held = page.evaluate(_SEEN)["rows"]
    assert held in (40, 60) and held == 20 * len(page.evaluate("() => window.__calls")), held   # a page per read
    first = page.evaluate("() => document.querySelector('#host .cy-rrow')")
    page.evaluate("() => { window.__first = document.querySelector('#host .cy-rrow'); }")
    page.evaluate("(d) => window.__data(d)", {**view, "ui": {"view": "history", "n": 1}})    # a push, no change
    page.wait_for_timeout(100)
    assert page.evaluate("() => document.querySelector('#host .cy-rrow') === window.__first")   # same node, same ride
    assert first is not None
    # leave for a ride's page and come back: the same 40 rows, at the same scroll, without asking again
    page.evaluate("() => { document.querySelector('#host .cy-body').scrollTop = 900; }")
    page.wait_for_timeout(50)
    page.evaluate("() => { window.__calls = []; }")
    page.evaluate("() => document.querySelectorAll('#host .cy-ropen')[25].click()")   # a tap where he scrolled to
    page.wait_for_function("() => !document.querySelector('#host .cy-rrow')", timeout=5000)
    page.click("#host .cy-topbar button >> visible=true")         # the header he sees (a hidden one takes no room)
    _ready(page, held)
    page.wait_for_timeout(100)
    s = page.evaluate(_SEEN)
    assert s["rows"] == held and abs(s["top"] - 900) <= 2, s
    assert "rides_page" not in page.evaluate("() => window.__calls"), page.evaluate("() => window.__calls")
    # a filter asks the read again from the first page
    page.click("#host .cy-rchips button:nth-child(3)")
    page.wait_for_function("() => document.querySelector('#host .cy-rcount').textContent === '166 rides'", timeout=5000)
    assert page.evaluate("() => document.querySelectorAll('#host .cy-rrow').length") == 20
    # under a kind (or a search) the month's sum is of other rows too: the header says only the month's name
    assert page.evaluate("() => [...document.querySelectorAll('#host .cy-rmonth span')].every((e) => e.hidden)")
    page.click("#host .cy-rchips button:nth-child(1)")
    page.wait_for_function("() => document.querySelector('#host .cy-rcount').textContent === '500 rides'", timeout=5000)
    assert page.evaluate("() => [...document.querySelectorAll('#host .cy-rmonth span')].every((e) => !e.hidden && e.textContent)")
    assert newest


def test_the_rows_menu_is_a_sheet_with_the_acts_a_ride_has(cyc, phone_page):
    made_up(cyc, n=3)
    page = phone_page
    page.expose_function("py", lambda a, p: json.dumps(cyc.apply_action(a, json.loads(p))))
    page.expose_function("pyview", lambda: json.dumps(cyc.view_data()))
    page.evaluate(_MOUNT, {**cyc.view_data(), "ui": {"view": "history", "n": 1}})
    _ready(page, 3)
    page.click("#host .cy-rrow .cy-rmenu")
    page.wait_for_timeout(300)
    got = page.evaluate("""() => { const s = document.querySelector('#host .cy-sheet');
      return s && { input: !!s.querySelector('input'), bike: !!s.querySelector('select.cy-bikesel'), del: !!s.querySelector('.cy-danger') }; }""")
    assert got == {"input": True, "bike": True, "del": True}, got
    page.fill("#host .cy-sheet input", "Harbour ride")
    page.click("#host .cy-sheet .cy-rename button")
    page.wait_for_function("() => [...document.querySelectorAll('#host .cy-rtitle')].some((e) => e.textContent === 'Harbour ride')",
                           timeout=5000)
    assert not page.evaluate("() => document.querySelector('#host .cy-sheet')")
    assert not page._errors, page._errors
