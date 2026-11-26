"""The activity rail's card ends its reporter when it fades (plan estado-UI V7, node 4.633).

The rail above the orb takes no data pushes; once its card faded away its reporter, frozen, kept saying its last
snapshot. The fade now closes it through the desk's one close (`Desktop.close`), which ends the reporter. RENDERED on
the real `desktop.js`. Disarm: the fade that only empties the rail → red.
"""
from __future__ import annotations

from tests.browser.unit.screen.test_the_desktop_reports_what_it_shows import _page, browser  # noqa: F401


def test_the_activity_rail_ends_its_reporter_when_it_fades(browser):  # noqa: F811
    page, _reports, errors = _page(browser)
    try:
        page.clock.install()
        page.evaluate("""async () => { await window.__desk._showActivity('clock', '', {time: '10:00'});
            const rep = window.__desk._actHold._rep, dispose = rep.dispose.bind(rep);
            rep.dispose = () => { window.__ended = true; dispose(); }; }""")
        page.clock.run_for(17000)                      # it lingers 15 s, then fades for 0.6 s
        assert page.evaluate("() => window.__ended === true && window.__desk._actId === null"), \
            "the rail faded and its reporter kept speaking"
        assert not errors, errors
    finally:
        page.close()
