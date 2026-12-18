"""The label the wall reports a refused action under, measured once from the real bridge.

The chat tests fail on a refusal of the WALL, never on any other «refused» the page logs (the headless browser denies
the screen wake lock, `screen-awake.js`). Which label that is belongs to `wall-bridge.js`; it is neither retyped nor
parsed out of its source here: a throwaway `createWallBridge` on an isolated page is made to refuse one action (a
second writer updating a line it does not own) and the one client log that refusal sends is what the tests filter by.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys

import pytest

from tests.waiting import port_listening

ENGINE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))

_MOUNT = """async () => {
  const { createWallBridge } = await import('/frontend/app/services/wall-bridge.js');
  const mount = document.createElement('div'); document.body.appendChild(mount);
  window.__hbProbe = createWallBridge({ mount, device: 'probe', input: false });
  window.__hbProbe.route({ kind: 'wall', writer: 'probe-a', op: { op: 'append', id: 'p1', role: 'agent', state: 'final', text: 'x' } });
}"""
#: A second writer updates a line it does not own: the wall refuses it (`not_owner`).
_REFUSE = """() => { window.__hbProbe.route({ kind: 'wall', writer: 'probe-b', op: { op: 'update', id: 'p1', text: 'y' } });
                    window.__hbProbe.destroy(); }"""


@pytest.fixture(scope="session")
def wall_refused() -> str:
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"], cwd=ENGINE,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        port_listening(port)
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True, args=["--no-sandbox"])
            pg = b.new_page()
            logs: list[dict] = []

            pg.route("**/api/**", lambda r: ((logs.append(json.loads(r.request.post_data or "{}"))
                                               if r.request.url.endswith("/api/client-log") else None),
                                              r.fulfill(status=200, content_type="application/json", body="{}")))
            pg.goto(f"http://127.0.0.1:{port}/", wait_until="domcontentloaded")
            pg.evaluate(_MOUNT)
            pg.wait_for_timeout(300)
            logs.clear()                      # only what the refusal itself sends
            pg.evaluate(_REFUSE)
            for _ in range(100):              # Playwright hands the route its request only while it is driven
                if logs:
                    break
                pg.wait_for_timeout(100)
            pg.wait_for_timeout(300)
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=10)
    refusals = [x for x in logs if "not_owner" in json.dumps(x)]
    assert len(logs) == 1 and refusals, f"one refused action, one client log naming its reason: {logs}"
    assert refusals[0].get("label"), refusals
    return refusals[0]["label"]
