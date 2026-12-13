"""A link to the account page arrives SIGNED IN wherever it opens (INI-089-T1, operator 2026-12-13).

The native app's WebView and a page installed on the home screen both hold the session cookie in a jar the link
leaves: the system browser has none, so «go to my account» asked for the password again. The class: a link that may
leave the agent's cookie jar carries its own one-time sign-in, minted by the deployment's front door on the agent's own
origin (`POST /__account/handoff`) — whatever the container, since no container check can list them all.
Rendered with the REAL `core/account-door.js`:
  * in the app AND in a plain page (standalone or tab), the link becomes the door's ticket opening the right section
    (`&to=buy`), asked BEFORE the tap;
  * a tap spends it, and the next read asks for a fresh one (single-use);
  * with no door (self-host: no JSON) the plain link stays and the door is not asked again on every read.
Disarm (in this file): `accountHref` served with a native-only gate — the ticket check outside the app must fail.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from tests.waiting import until_sync

ENGINE = Path(__file__).resolve().parents[4]
DOOR = ENGINE / "frontend/app/core/account-door.js"
BRANCH = "if (!plain) return plain;"
ACCOUNT = "https://account.example.test/account"


def _listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        return True
    except OSError:
        return False


@pytest.fixture(scope="module")
def browser_and_port():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until_sync(lambda: _listening(port), "the static server to accept connections", timeout_s=10)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            yield b, port
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=10)


def _page(browser, port, *, native: bool, door: bool = True, src: str | None = None):
    pg = browser.new_page()
    pg._asked = 0

    def handoff(route):
        pg._asked += 1
        if not door:
            return route.fulfill(status=404, content_type="text/html", body="<h1>no</h1>")
        return route.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"url": f"https://zaelar.example.test/login/handoff?token=T{pg._asked}", "expires_at": "2999-01-01T00:00:00Z"}))
    pg.route("**/__account/handoff", handoff)
    pg.route("**/api/**", lambda r: r.fulfill(status=200, content_type="application/json", body="{}"))
    if src is not None:
        pg.route("**/core/account-door.js*", lambda r: r.fulfill(status=200, content_type="text/javascript", body=src))
    if native:
        pg.add_init_script("window.Capacitor = { isNativePlatform: () => true };")
    pg.goto(f"http://127.0.0.1:{port}/", wait_until="domcontentloaded")
    pg.evaluate("""async () => {
        window.__store = await import('/frontend/app/core/store.js?v=2');
        window.__door = await import('/frontend/app/core/account-door.js?v=1');
        window.__store.setAccountUrl('%s');
        const { createEffect } = await import('/frontend/app/core/reactive.js?v=2');
        window.__href = ''; createEffect(() => { window.__href = window.__door.accountHref('buy'); });
    }""" % ACCOUNT)
    pg.wait_for_timeout(150)
    return pg


def test_in_the_app_the_link_carries_its_one_time_sign_in(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port, native=True)
    assert pg.evaluate("window.__href") == "https://zaelar.example.test/login/handoff?token=T1&to=buy"
    pg.evaluate("window.__door.spendTicket()")
    pg.wait_for_timeout(150)
    assert pg.evaluate("window.__href") == "https://zaelar.example.test/login/handoff?token=T2&to=buy", \
        "a tap spends the ticket and the next read asks for a fresh one"
    pg.close()


def test_outside_the_app_the_link_carries_it_too(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port, native=False)
    assert pg.evaluate("window.__href") == "https://zaelar.example.test/login/handoff?token=T1&to=buy", \
        "a home-screen page opens the system browser too: the ticket cannot depend on the native app"
    pg.close()


def test_without_a_door_the_plain_link_stays_and_it_is_not_asked_again(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port, native=True, door=False)
    assert pg.evaluate("window.__href") == ACCOUNT + "#buy"
    pg.evaluate("() => { for (let i = 0; i < 5; i++) window.__door.accountHref('plans'); }")
    pg.wait_for_timeout(100)
    assert pg._asked == 1, f"a door that answered nothing was asked {pg._asked} times"
    pg.close()


def test_disarm_a_native_only_gate_is_red(browser_and_port):
    src = DOOR.read_text(encoding="utf-8")
    assert BRANCH in src, "the line this disarm moves is gone — update the disarm"
    b, port = browser_and_port
    pg = _page(b, port, native=False, src=src.replace(BRANCH, "if (!plain || !inNativeApp()) return plain;"))
    assert pg.evaluate("window.__href") == ACCOUNT + "#buy", "the disarm stayed green"
    pg.close()
