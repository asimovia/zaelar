"""A link to the account page arrives SIGNED IN wherever it opens (INI-089-T1, operator 2026-12-13).

The native app's WebView and a page installed on the home screen both hold the session cookie in a jar the link
leaves: the system browser has none, so «go to my account» asked for the password again. The class: a link that may
leave the agent's cookie jar carries its own one-time sign-in, minted by the deployment's front door on the agent's own
origin (`POST /__account/handoff`) — whatever the container, since no container check can list them all.
Rendered with the REAL `core/account-door.js`:
  * in the app AND in a plain page (standalone or tab), the link becomes the door's ticket opening the right section
    (`&to=buy`), asked BEFORE the tap;
  * a tap spends it, and the next read asks for a fresh one (single-use);
  * with no door (self-host: no JSON) the plain link stays and the door is not asked again on every read;
  * the ticket lives until the expiry the door gave, however far: the wait is cut to the platform's longest timer and
    `until` read again when it fires. Variants: far (2999), near (due in about a second) and already expired.
Disarms (in this file): `accountHref` served with a native-only gate — the ticket check outside the app must fail;
the wait served as it was (unclamped, `until` never read again) — a far expiry must drop the ticket on arrival and
loop on the door.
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
#: Far beyond the platform's longest timer (2^31-1 ms, ~24.8 days): a wait armed from it unclamped fires AT ONCE.
FAR = "2999-01-01T00:00:00Z"
CLAMP = "setTimeout(expireWhenDue, Math.min(wait, 2 ** 31 - 1))"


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


def _page(browser, port, *, native: bool, door: bool = True, src: str | None = None, expires: str = FAR):
    pg = browser.new_page()
    pg._asked = 0

    def handoff(route):
        pg._asked += 1
        if not door:
            return route.fulfill(status=404, content_type="text/html", body="<h1>no</h1>")
        return route.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"url": f"https://zaelar.example.test/login/handoff?token=T{pg._asked}", "expires_at": expires() if callable(expires) else expires}))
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


def _iso_in(seconds: float) -> str:
    import datetime as dt
    t = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=seconds)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def test_a_far_expiry_keeps_its_ticket_and_asks_once(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port, native=False)
    pg.wait_for_timeout(400)
    assert pg.evaluate("window.__href").endswith("token=T1&to=buy") and pg._asked == 1, \
        f"a ticket good until 2999 died on arrival: asked {pg._asked} times"
    pg.close()


def test_a_near_expiry_drops_its_ticket_when_due_and_asks_again(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port, native=False, expires=lambda: _iso_in(61.2))   # SPARE_MS (60 s) + ~1.2 s
    assert pg.evaluate("window.__href").endswith("token=T1&to=buy")
    pg.wait_for_timeout(1800)
    assert pg._asked == 2 and pg.evaluate("window.__href").endswith("token=T2&to=buy"), \
        f"a due ticket is dropped once and the next read asks for one: asked {pg._asked}"
    pg.close()


def test_an_expired_ticket_is_no_ticket(browser_and_port):
    b, port = browser_and_port
    pg = _page(b, port, native=False, expires=lambda: _iso_in(-5))
    pg.wait_for_timeout(300)
    assert pg.evaluate("window.__href") == ACCOUNT + "#buy" and pg._asked == 1, \
        f"an expired ticket keeps the plain link and the door is not asked again: asked {pg._asked}"
    pg.close()


def test_disarm_an_unclamped_wait_loses_a_far_ticket(browser_and_port):
    src = DOOR.read_text(encoding="utf-8")
    assert CLAMP in src, "the line this disarm moves is gone — update the disarm"
    b, port = browser_and_port
    pg = _page(b, port, native=False, src=src.replace(CLAMP, "setTimeout(() => setTicket(null), wait)"))
    pg.wait_for_timeout(400)
    assert pg._asked > 1, "the disarm stayed green: an unclamped far wait kept its ticket"
    pg.close()
