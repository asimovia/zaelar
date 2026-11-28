"""The install wizard (INI-056 §4.1, I-05…I-12): what the 🖥 screen is while no computer is connected, RENDERED in ES
and EN against the real DaemonSetup and the shipped bundles.

  · no tabs before a computer is connected; the four steps in order, each named in the step bar;
  · step 1's button never says «install» (nothing downloads until step 3), and says that nothing downloads yet;
  · step 2 preselects the visitor's own system (the engine's `platform`) and the Continue button follows the pick;
  · step 4 asks for the one-time code BY ITSELF on arrival (one request), shows it with a running countdown, and an
    expired code offers a new one; «I already have it» on step 1 jumps straight to it;
  · the relay turning paired shows «Connected» once, which leads to the Folders tab — and the tabs only then.

Disarm (seen red 2026-11-28): `face()` in DaemonSetup.js forced to "tabs" → the tabs show before a computer is
connected and `test_the_wizard_walks_from_what_it_is_to_connected` fails on its first assertion.
"""
from __future__ import annotations

import time

import pytest

from tests.browser.unit.daemon.harness import BUNDLES, mount_screen, open_page, read, recheck
from tests.waiting import until_sync

pytest.importorskip("playwright.sync_api")

_PLATFORMS = {"macos": {"command": "curl -fsSL x/get.sh | bash", "package": "https://x.invalid/Zaelar-macos.pkg",
                        "artifact": "https://x.invalid/Zaelar-macos.zip", "signed": True},
              "windows": {"command": "irm x/get.ps1 | iex", "artifact": "https://x.invalid/zaelar-daemon-windows.exe",
                          "signed": False}}
_AWAY = {"ok": True, "local": False, "installed": False, "reachable": False, "running": False, "state": "remote",
         "platform": "macos", "downloads": {"platforms": _PLATFORMS}, "relay": {"paired": False, "connected": False}}
_PAIRED = {**_AWAY, "relay": {"paired": True, "connected": True, "version": "0.9.2", "since": "2026-11-28T10:00:00Z"}}


def _code(seconds: float):
    return lambda: {"ok": True, "code": "ABCD-EFGH", "expires_at": time.time() + seconds}


def _step(pg) -> str:
    e = pg.query_selector(".dsx-ovl.on [data-step]")
    return e.get_attribute("data-step") if e else ""


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_wizard_walks_from_what_it_is_to_connected(server, lang):
    from playwright.sync_api import sync_playwright
    b = BUNDLES[lang]
    signed_win = {**_PLATFORMS, "windows": {**_PLATFORMS["windows"], "signed": True}}
    api = {"status": {**_AWAY, "downloads": {"platforms": signed_win}}, "pair": (200, _code(600))}
    with sync_playwright() as pw:
        pg = open_page(pw, server, api, lang=lang)
        mount_screen(pg)
        pg.wait_for_selector(".dsx-ovl.on [data-step='1']", timeout=5000)
        assert read(pg)["tabs"] == [], "no tabs before a computer is connected"
        next1 = pg.inner_text(".dwz-next")
        assert next1 == b["daemon.wiz.s1.next"] and "instal" not in next1.lower(), next1
        assert pg.inner_text(".dwz-nodl") == b["daemon.wiz.s1.nodl"]
        assert pg.inner_text(".dwz-stepname") == f'{b["daemon.wiz.step"].replace("{n}", "1")} · {b["daemon.wiz.name.1"]}'
        pg.click(".dwz-next")
        pg.wait_for_selector("[data-step='2']", timeout=3000)
        assert pg.get_attribute(".dwz-opt.on", "data-os") == "macos", "the visitor's own system is preselected"
        assert pg.query_selector(".dwz-opt[data-os='macos'] .dsx-default")
        assert len(pg.query_selector_all(".dwz-guar li")) == 5
        pg.click(".dwz-opt[data-os='windows']")
        assert pg.inner_text(".dwz-next") == b["daemon.wiz.s2.next"].replace("{os}", b["daemon.wiz.os.windows"])
        pg.click(".dwz-next")
        pg.wait_for_selector("[data-step='3'] .dwz-download", timeout=3000)
        assert pg.get_attribute(".dwz-download", "href").endswith("/zaelar-daemon-windows.exe")
        assert api.get("pair_hits", 0) == 0, "no code is asked for before step 4"
        pg.click(".dwz-next")
        pg.wait_for_selector("[data-step='4']", timeout=3000)
        until_sync(lambda: read(pg)["pairCode"] == "ABCD-EFGH", "the code to be asked for by itself", timeout_s=5)
        assert api["pair_hits"] == 1
        first = read(pg)["pairLeft"]
        until_sync(lambda: read(pg)["pairLeft"] != first, "the countdown to tick", timeout_s=4)
        assert pg.inner_text(".dwz-where") == b["daemon.wiz.s4.where"]
        api["status"] = {**_PAIRED, "downloads": {"platforms": signed_win}}
        recheck(pg)
        pg.wait_for_selector("[data-card='connected']", timeout=5000)
        assert read(pg)["tabs"] == [], "«Connected» first, the tabs after"
        pg.click(".dwz-folders")
        until_sync(lambda: read(pg)["tab"] == "folders", "the Folders tab", timeout_s=5)
        assert read(pg)["tabs"] == [b["daemon.tab." + t] for t in ("status", "install", "folders", "browser", "link",
                                                                    "tunnel")]
        assert api["pair_hits"] == 1, "the code is asked for once, not per poll"
        assert not pg._errors, pg._errors
        pg._browser.close()


def test_i_already_have_it_jumps_to_the_code_and_an_expired_one_is_renewed(server):
    from playwright.sync_api import sync_playwright
    b = BUNDLES["es"]
    api = {"status": {**_AWAY, "platform": "windows"}, "pair": (200, _code(1.5))}
    with sync_playwright() as pw:
        pg = open_page(pw, server, api)
        mount_screen(pg)
        pg.wait_for_selector(".dsx-ovl.on [data-step='1'] .dwz-have", timeout=5000)
        pg.click(".dwz-have")
        until_sync(lambda: read(pg)["pairCode"] == "ABCD-EFGH", "the code", timeout_s=5)
        until_sync(lambda: read(pg)["pairLeft"] == b["daemon.wiz.s4.expired"], "the code to expire", timeout_s=5)
        assert pg.query_selector(".dwz-code.is-expired") and not pg.query_selector(".dwz-wait")
        api["pair"] = (200, _code(600))
        pg.click(".dwz-again")
        until_sync(lambda: api["pair_hits"] == 2 and not pg.query_selector(".dwz-code.is-expired"),
                   "a new code", timeout_s=5)
        pg.click(".dwz-back")
        pg.click(".dwz-back")
        pg.wait_for_selector("[data-step='2']", timeout=3000)
        assert pg.get_attribute(".dwz-opt.on", "data-os") == "source", \
            "a Windows visitor starts on the terminal while the Windows installer is unsigned"
        assert not pg._errors, pg._errors
        pg._browser.close()


def test_without_a_relay_there_is_no_code_step(server):
    """An engine without the relay cannot pair: no «I have it», the limit said on step 2, no step-3 «next»."""
    from playwright.sync_api import sync_playwright
    status = {k: v for k, v in _AWAY.items() if k != "relay"}
    with sync_playwright() as pw:
        pg = open_page(pw, server, {"status": status})
        mount_screen(pg)
        pg.wait_for_selector(".dsx-ovl.on [data-step='1']", timeout=5000)
        assert not pg.query_selector(".dwz-have")
        pg.click(".dwz-next")
        pg.wait_for_selector("[data-step='2'] .dsx-warn", timeout=3000)
        pg.click(".dwz-next")
        until_sync(lambda: _step(pg) == "3", "step 3", timeout_s=3)
        assert not pg.query_selector(".dwz-next"), "a code step that can never complete is not offered"
        assert not pg._errors, pg._errors
        pg._browser.close()
