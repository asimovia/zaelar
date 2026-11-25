"""The screen says a card is at full screen when the BROWSER's full screen holds it (node 4.561).

A typed order carries a user gesture, so `nativeFullscreen` really enters the browser's own full screen — with no
`_restore`. The circuit's «youtube is maximized» once never came true and the mouth said «I couldn't make it full
screen» over a card that had been full screen (demo sandbox 2026-11-17, V3→V4). What the circuit reads
(`truth.canvas_state`) is the screen's own document (`screen_doc.canvas`, plan estado-UI N2): the desk's adapter says
`fs` for the card the browser's full screen holds and reports on `fullscreenchange`.

RENDERED: the real `desktop.js` + `desktop-screen.js` in Chromium. A card enters the browser's full screen the way
`nativeFullscreen` does (`requestFullscreen`), then leaves it the way Escape does. After each, the last document POSTed
to `/api/screen/report` is handed to the REAL server route, and the canvas state the circuit reads must say
`maximized`, then `visible`. Disarms: no `fullscreenchange` report; `fs` never said.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from tests.browser.unit.screen.test_the_desktop_reports_what_it_shows import ADAPTER, _order, browser  # noqa: F401
from tests.browser.unit.screen.test_the_desktop_reports_what_it_shows import _page

_LISTEN = 'try { document.addEventListener("fullscreenchange", () => rep.changed()); } catch (_) {}'
_FS = "fs: !!c && document.fullscreenElement === c"


def _served(reports) -> str:
    """What the circuit reads for `agenda` once the last document reached the real server route."""
    from nucleo import truth
    from server import canvas_api
    from voice import screens
    body = reports[-1]
    if not screens.is_open(body["dev"]):
        screens.attach(body["dev"])
    with ThreadPoolExecutor(1) as pool:             # Playwright's sync API holds this thread's event loop
        pool.submit(asyncio.run, canvas_api.screen_report(body)).result()
    return truth.canvas_state("agenda")


def _scenario(page, reports) -> None:
    _order(page, "show", "agenda", 1)
    page.evaluate("() => { window.__desk.fitAll = () => {}; }")   # the desk's own refit is not the signal
    page.wait_for_timeout(800)
    n = len(reports)
    page.evaluate("() => window.__desk.wins.get('agenda').card.requestFullscreen()")
    page.wait_for_timeout(600)
    assert page.evaluate("() => document.fullscreenElement && document.fullscreenElement.dataset.wid") == "agenda"
    assert len(reports) > n, "entering the browser's full screen was not reported"
    assert _served(reports) == "maximized", reports[-1]["doc"]
    n = len(reports)
    page.evaluate("() => document.exitFullscreen()")
    page.wait_for_timeout(600)
    assert len(reports) > n, "leaving the browser's full screen was not reported"
    assert _served(reports) == "visible", reports[-1]["doc"]


def test_the_browsers_full_screen_reaches_the_canvas_state(browser):  # noqa: F811
    page, reports, errors = _page(browser)
    try:
        _scenario(page, reports)
        assert not errors, errors
    finally:
        page.close()


@pytest.mark.parametrize("guard,plain,match", [
    (_LISTEN, "", "was not reported"),
    (_FS, "fs: false", "not reported|maximized"),   # an unchanged document is not said again
])
def test_disarm_turns_it_red(browser, guard, plain, match):  # noqa: F811
    src = ADAPTER.read_text(encoding="utf-8")
    assert src.count(guard) == 1, "disarm did not land"
    page, reports, _ = _page(browser, src.replace(guard, plain))
    try:
        with pytest.raises(AssertionError, match=match):
            _scenario(page, reports)
    finally:
        page.close()
