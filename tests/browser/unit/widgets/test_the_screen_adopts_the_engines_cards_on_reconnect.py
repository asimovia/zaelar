"""After a reconnect the screen adopts the engine's list of cards (V2-825 F5, refactor2710-04 T-04).

He saw two `documento` cards while the canvas report listed one: a card in the DOM that the desktop's own registry
(`wins`) no longer owned — the report is built from `wins`, so the engine could not name it, close it or answer for
it. `Desktop.reconcile()` runs on every reconnect of the event stream: an orphan goes, a card the engine does not list
closes, a card it lists that is not on screen opens beside without focus, and the drift is reported so the
timeline says how many cards were off (`widget`/`reconcile`).
"""
from __future__ import annotations

import json

import pytest

from tests.browser import widget_client

_PAGE = "<!doctype html><html><body><div id='stage'></div><div id='activity'></div></body></html>"

_BOOT = """async () => {
  const {Desktop} = await import('/frontend/app/widgets/desktop.js');
  window.__d = new Desktop(document.getElementById('stage'));
  await window.__d._restored;        // the desktop's OWN restore, started by its constructor, ends first: an empty one
  return window.__d.wins.size;
}"""

_DRIVE = """async () => {
  const stage = document.getElementById('stage');
  const d = window.__d;
  const card = (id) => { const c = document.createElement('div'); c.className = 'hb-win'; c.dataset.wid = id;
                         stage.appendChild(c); return c; };
  d.wins.set('documento', {card: card('documento'), id: 'documento'});   // the card the engine lists
  card('documento');                                                      // the ghost: in the DOM, not in wins
  d.wins.set('agenda', {card: card('agenda'), id: 'agenda'});             // on screen, not in the engine's list
  const closed = [], shown = [];
  d.close = (id, o) => { closed.push([id, o.by]); };
  d.show = async (id, o) => { shown.push([id, o.background, o.by]); };
  const got = await d.reconcile();
  return {got, closed, shown, documentos: stage.querySelectorAll('.hb-win[data-wid="documento"]').length};
}"""


# A reconnect that arrives while the desktop's own restore is still opening cards: the reconcile waits for it.
_WAITS = """async () => {
  const d = window.__d, seen = [];
  let finish; d._restored = new Promise(r => { finish = r; });
  d.close = () => seen.push('close'); d.show = async () => { seen.push('show'); };
  const p = d.reconcile();
  await new Promise(r => setTimeout(r, 150));
  const during = seen.slice();
  finish(); await p;
  return {during, after: seen.length > 0};
}"""


@pytest.fixture(scope="module")
def reconciled():
    from playwright.sync_api import sync_playwright
    reported = []

    engine = {"items": []}             # what the engine lists: nothing while the desktop boots, then two cards

    def _layout(route):
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"items": engine["items"], "live": []}))

    def _report(route):
        reported.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(status=200, content_type="application/json", body='{"ok": true}')

    with widget_client.serve() as port, sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        pg.route("**/api/**", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
        pg.route("**/api/canvas/layout*", _layout)          # the last route registered wins
        pg.route("**/api/canvas/reconcile", _report)
        pg.route(f"http://127.0.0.1:{port}/", lambda r: r.fulfill(status=200, content_type="text/html", body=_PAGE))
        pg.goto(f"http://127.0.0.1:{port}/")
        booted = pg.evaluate(_BOOT)
        engine["items"] = [{"id": "documento"}, {"id": "markets"}]
        out = pg.evaluate(_DRIVE)
        pg.wait_for_timeout(200)
        out["waited"] = pg.evaluate(_WAITS)
        b.close()
    out["reported"], out["booted"] = reported, booted
    return out


def test_the_orphan_the_engine_cannot_name_goes_and_one_documento_is_left(reconciled):
    assert reconciled["documentos"] == 1, "a ghost app stayed on screen beside the one the engine lists"
    assert reconciled["got"]["orphans"] == ["documento"]


def test_the_screen_takes_the_engines_list_not_the_reverse(reconciled):
    assert reconciled["closed"] == [["agenda", "restore"]], "a app the engine does not list must close"
    assert reconciled["shown"] == [["markets", True, "restore"]], "a app it lists opens beside, without focus"


def test_a_reconnect_during_the_desktops_own_restore_waits_for_it(reconciled):
    """The cause of a red seen once in a loaded run: the constructor's restore and the reconnect's reconcile were two
    actors over the same cards, in whichever order the machine gave. Both open what the registry lacks — the same card
    twice. One at a time: nothing is closed or opened until the restore in flight has ended."""
    assert reconciled["booted"] == 0, "the desktop's own restore ended before the scene was set"
    assert reconciled["waited"]["during"] == [] and reconciled["waited"]["after"] is True


def test_the_drift_is_reported_for_the_timeline(reconciled):
    assert reconciled["reported"][0] == {"orphans": ["documento"], "extra": ["agenda"], "missing": ["markets"]}


def test_the_engine_records_the_reconcile_as_a_widget_event(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from server import canvas_api
    seen = []
    monkeypatch.setattr(canvas_api, "emit", lambda kind, label, text="", extra=None, **k: seen.append((kind, label, extra)))
    app = FastAPI()
    app.include_router(canvas_api.router)
    TestClient(app).post("/api/canvas/reconcile", json={"orphans": ["documento"], "extra": [], "missing": ["markets"]})
    assert seen == [("widget", "reconcile", {"orphans": ["documento"], "extra": [], "missing": ["markets"],
                                             "src": "client:restore"})]
