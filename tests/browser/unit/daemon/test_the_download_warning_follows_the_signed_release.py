"""The install wizard says what the PUBLISHED release will do (V2-869 §5, INI-056 §4.1), RENDERED in ES and EN against
the real DaemonSetup and the shipped bundles.

  · `signed: true` for a platform → that card's signed sentence (no SmartScreen / «allow it in Settings» line), and a
    Mac release that lists its notarized `.pkg` downloads the package and walks the `.pkg` steps;
  · `signed: false` or unknown (`null`, an older engine that sends no field) → the unsigned sentence, and a Mac with
    no `.pkg` downloads the zipped app with the «allow it» step — preparing somebody for a dialog that does not come
    costs nothing, promising none and showing one costs trust;
  · Windows is «Coming soon» — its card disabled, no download — until its installer is signed: a consumer is never
    told to click «Run anyway» (INI-056, trust over speed); a Windows visitor then starts on the terminal card;
  · each card follows ITS platform's flag, not the other's.

Disarm (seen red 2026-11-28): the `signed === true` test in `daemon/wizard.js` replaced by `true` → the unsigned
cards show the signed sentence and `test_an_unsigned_or_unknown_release_keeps_the_warning` fails.
"""
from __future__ import annotations

import pytest

from tests.browser.unit.daemon.harness import BUNDLES, mount_screen, open_page

pytest.importorskip("playwright.sync_api")

_BASE = "https://example.invalid/releases/latest/download"


def _remote(macos: dict, windows: dict | None = None) -> dict:
    platforms = {"macos": {"command": "curl -fsSL x/get.sh | bash", "artifact": f"{_BASE}/Zaelar-macos.zip",
                           "installer": f"{_BASE}/zaelar-daemon-install-macos.sh",
                           "checksums": f"{_BASE}/SHA256SUMS-macos", **macos}}
    platforms["windows"] = {"command": "irm x/get.ps1 | iex", "artifact": f"{_BASE}/zaelar-daemon-windows.exe",
                            "installer": f"{_BASE}/zaelar-daemon-install-windows.ps1",
                            "checksums": f"{_BASE}/SHA256SUMS-windows", **(windows or {})}
    return {"ok": True, "local": False, "installed": False, "reachable": False, "running": False, "state": "remote",
            "platform": "macos", "downloads": {"tag": "latest", "platforms": platforms},
            "relay": {"paired": False, "connected": False}}


def _cards(pg) -> dict:
    pg.wait_for_selector(".dsx-ovl.on [data-step='1'] .dwz-next", timeout=5000)
    pg.click(".dwz-next")
    pg.wait_for_selector("[data-step='2']", timeout=3000)
    return pg.evaluate("""() => Object.fromEntries([...document.querySelectorAll('.dwz-opt')].map(
        e => [e.dataset.os, e.querySelector('p').textContent.trim()]))""")


def _install(pg, os: str) -> dict:
    pg.click(f".dwz-opt[data-os='{os}']")
    pg.click(".dwz-next")
    pg.wait_for_selector("[data-step='3']", timeout=3000)
    return pg.evaluate("""() => { const a = document.querySelector('.dwz-download');
        return {href: a && a.getAttribute('href'), steps: [...document.querySelectorAll('.dwz-howto p')].map(
          p => p.textContent.trim())}; }""")


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_signed_release_drops_the_warning(server, lang):
    from playwright.sync_api import sync_playwright
    b = BUNDLES[lang]
    with sync_playwright() as pw:
        pg = open_page(pw, server, {"status": _remote({"signed": True, "package": f"{_BASE}/Zaelar-macos.pkg"},
                                                       {"signed": True})}, lang=lang)
        mount_screen(pg)
        c = _cards(pg)
        assert c["macos"] == b["daemon.wiz.opt.macos.signed"] and c["windows"] == b["daemon.wiz.opt.windows.signed"]
        assert "SmartScreen" not in c["windows"]
        i = _install(pg, "macos")
        assert i["href"].endswith("/Zaelar-macos.pkg"), "a notarized .pkg is the file a person double-clicks"
        assert i["steps"][1] == b["daemon.wiz.mac.2.body"]
        assert not pg._errors, pg._errors
        pg._browser.close()


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("flag", [{"signed": False}, {"signed": None}, {}], ids=["false", "null", "absent"])
def test_an_unsigned_or_unknown_release_keeps_the_warning(server, lang, flag):
    from playwright.sync_api import sync_playwright
    b = BUNDLES[lang]
    with sync_playwright() as pw:
        pg = open_page(pw, server, {"status": _remote(flag, flag)}, lang=lang)
        mount_screen(pg)
        c = _cards(pg)
        assert c["macos"] == b["daemon.wiz.opt.macos.unsigned"] and c["windows"] == b["daemon.wiz.opt.windows.soon"]
        assert pg.is_disabled(".dwz-opt[data-os='windows']"), "an unsigned Windows installer is not offered"
        assert pg.inner_text(".dwz-opt[data-os='windows'] .dsx-tag") == b["daemon.wiz.soon"]
        i = _install(pg, "macos")
        assert i["href"].endswith("/Zaelar-macos.zip") and i["steps"][1] == b["daemon.wiz.mac_zip.2.body"]
        assert not pg._errors, pg._errors
        pg._browser.close()


def test_each_card_follows_its_own_platform(server):
    """An unsigned Mac build and a signed Windows one: Windows is offered with its download, the Mac keeps its line."""
    from playwright.sync_api import sync_playwright
    b = BUNDLES["en"]
    with sync_playwright() as pw:
        pg = open_page(pw, server, {"status": _remote({"signed": False}, {"signed": True})}, lang="en")
        mount_screen(pg)
        c = _cards(pg)
        assert c["macos"] == b["daemon.wiz.opt.macos.unsigned"] and c["windows"] == b["daemon.wiz.opt.windows.signed"]
        i = _install(pg, "windows")
        assert i["href"].endswith("/zaelar-daemon-windows.exe") and i["steps"][1] == b["daemon.wiz.win.2.body"]
        assert not pg._errors, pg._errors
        pg._browser.close()


def test_a_windows_visitor_starts_on_the_terminal_while_windows_is_unsigned(server):
    from playwright.sync_api import sync_playwright
    b = BUNDLES["es"]
    with sync_playwright() as pw:
        pg = open_page(pw, server, {"status": {**_remote({"signed": True}, {"signed": False}), "platform": "windows"}})
        mount_screen(pg)
        _cards(pg)
        assert pg.get_attribute(".dwz-opt.on", "data-os") == "source"
        assert pg.inner_text(".dwz-opt[data-os='source'] .dsx-default") == b["daemon.wiz.here"]
        pg.click(".dwz-next")
        pg.wait_for_selector("[data-step='3'] .dsx-cmd", timeout=3000)
        assert not pg.query_selector(".dwz-download"), "no .exe download while it is unsigned"
        assert not pg._errors, pg._errors
        pg._browser.close()
