"""V2-870 — what App Review checks inside the native app, rendered with the real shell modules in Chromium.

The app is the phone shell in a WebView; `window.Capacitor.isNativePlatform()` is the one fact that tells it apart
(here a stub, `?app=1`). Three review rules, each checked in the app AND in a browser (where nothing must change):

  · 3.1.3(f) — no purchase path inside the app: the out-of-Energy notice and the menu's Energy row open the account
    page WITHOUT #buy, and the notice offers «your account», not «top up»; a browser keeps #buy and «top up».
  · 5.1.2(i) — nothing reaches the AI services before a yes: the question opens on load, the voice gate refuses,
    the orb looks disabled; Accept writes the engine's config, and after a reload the yes is still there.
  · 5.1.1(v) — ☰ → My account carries «Delete account», opening the account page at #delete in the system browser
    (2026-11-17: one tap under My account, not on the ☰ page). Plans and invoices stay out of the app.
"""
from __future__ import annotations

import json
import os

import pytest

ENGINE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
ACCOUNT = "https://account.example.org/account"

PAGE = """<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/static/mobile/app/styles.css">
<script>
  if (new URLSearchParams(location.search).get("app") === "1")
    window.Capacitor = { isNativePlatform: () => true, getPlatform: () => "ios", Plugins: {} };
  window.__opened = [];
  window.open = (u) => { window.__opened.push(String(u)); return null; };
</script>
<button class="zm-mic">mic</button>
<script>
  // `?boot=1`: the page still shows the real loader (its stylesheet and its host), as the shell does at load.
  window.__boot = new URLSearchParams(location.search).get("boot") === "1";
  if (window.__boot) document.write('<link rel="stylesheet" href="/static/app/core/shared-surfaces.css">'
    + '<div id="preboot" class="boot-ovl" data-stage="0"></div>');
</script>
<script type="module">
  // The SAME ?v= the shell uses: a module imported with another query string is a second instance.
  import { mount } from "/static/app/core/dom.js?v=2";
  import * as store from "/static/app/core/store.js?v=2";
  import * as consent from "/static/mobile/app/shell/ai-consent.js?v=1";
  import { AiConsentSheet } from "/static/mobile/app/shell/AiConsentSheet.js?v=1";
  import { EnergyNotice } from "/static/app/components/EnergyNotice.js?v=1";
  import { MenuSheet } from "/static/mobile/app/shell/MenuSheet.js?v=2";
  import { SettingsSheet } from "/static/mobile/app/shell/SettingsSheet.js?v=2";
  import { AccountSheet } from "/static/mobile/app/shell/AccountSheet.js?v=1";
  import { BootOverlay } from "/static/app/components/BootOverlay.js?v=4";
  store.setCloudProfile(true);
  store.setAccountUrl("%s");
  if (window.__boot) mount(BootOverlay());   // the real loader, over everything until the boot is ready
  else store.setEnergy({ cloud: true, known: true, balance: 0, capacity: 400, exhausted: { reason: "balance_depleted" } });
  mount(AiConsentSheet()); mount(EnergyNotice()); mount(MenuSheet()); mount(AccountSheet()); mount(SettingsSheet());
  const cfg = await fetch("/api/config").then((r) => r.json());
  consent.loadFrom(cfg);
  window.__consent = consent;
  window.__ready = true;
</script>""" % ACCOUNT


@pytest.fixture()
def browser_page():
    pw = pytest.importorskip("playwright.sync_api")
    engine = {"ai_providers": False, "posts": []}
    with pw.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # noqa: BLE001 — no browser on this machine is a skip, not a failure
            pytest.skip(f"chromium unavailable: {e}")
        ctx = browser.new_context(viewport={"width": 390, "height": 800}, is_mobile=True, has_touch=True)
        pg = ctx.new_page()

        def route(r):
            path = r.request.url.split("://", 1)[1].split("/", 1)[1].split("?")[0]
            if path in ("", "page"):
                return r.fulfill(status=200, body=PAGE, headers={"content-type": "text/html; charset=utf-8"})
            if path == "api/config":
                return r.fulfill(status=200, body=json.dumps({"v2": {"consent": {"ai_providers": engine["ai_providers"]}}}),
                                 headers={"content-type": "application/json"})
            if path == "api/config/v2" and r.request.method == "POST":
                body = json.loads(r.request.post_data or "{}")
                engine["posts"].append(body)
                if body.get("section") == "consent":
                    engine["ai_providers"] = bool(body["patch"]["ai_providers"])
                return r.fulfill(status=200, body=json.dumps({"ok": True}), headers={"content-type": "application/json"})
            if path.startswith(("api/", "events")):
                return r.fulfill(status=404, body="")
            fp = os.path.join(ENGINE, "frontend", path[len("static/"):]) if path.startswith("static/") else ""
            if not fp or not os.path.isfile(fp):
                return r.fulfill(status=404, body="")
            ct = "text/css" if fp.endswith(".css") else "application/javascript"
            with open(fp, "rb") as fh:
                r.fulfill(status=200, body=fh.read(), headers={"content-type": ct})

        pg.route("**/*", route)

        def open_(app: bool, boot: bool = False):
            pg.goto("http://phone.test/page?app=" + ("1" if app else "0") + ("&boot=1" if boot else ""))
            pg.wait_for_function("window.__ready === true", timeout=15000)
            return pg

        yield open_, engine
        browser.close()


def test_no_purchase_path_inside_the_app_and_unchanged_in_a_browser(browser_page) -> None:
    open_, _ = browser_page
    pg = open_(True)
    a = pg.locator(".en-btn.primary")
    assert a.get_attribute("href") == ACCOUNT, "inside the app the notice opens the account page, never #buy"
    assert a.get_attribute("target") == "_blank", "a new window leaves the app for the system browser"
    assert a.inner_text() == "energy.out.account"
    pg.locator(".zm-energy").evaluate("el => el.click()")
    assert pg.evaluate("window.__opened") == [ACCOUNT]

    pg = open_(False)
    assert pg.locator(".en-btn.primary").get_attribute("href") == ACCOUNT + "#buy"
    assert pg.locator(".en-btn.primary").inner_text() == "energy.out.top_up"
    pg.locator(".zm-energy").evaluate("el => el.click()")
    assert pg.evaluate("window.__opened") == [ACCOUNT + "#buy"]


def test_nothing_reaches_the_ai_services_before_a_yes_and_the_yes_survives_a_reload(browser_page) -> None:
    open_, engine = browser_page
    pg = open_(True)
    assert pg.locator(".zm-consent").get_attribute("class").endswith(" open"), "asked on load, before any turn"
    assert pg.evaluate("document.documentElement.classList.contains('zm-consent-pending')")
    assert pg.evaluate("getComputedStyle(document.querySelector('.zm-mic')).opacity") == "0.45"   # the centre (V2-956 T7)
    assert pg.evaluate("(() => { let ran = false; window.__consent.gate(() => { ran = true; }); return ran; })()") is False

    pg.locator(".zm-consent .zm-ghost").click()          # «Not now»: the sheet closes, the gate still refuses
    assert not pg.locator(".zm-consent").get_attribute("class").endswith(" open")
    pg.evaluate("window.__consent.gate(() => {})")       # a tap on the mic asks again
    assert pg.locator(".zm-consent").get_attribute("class").endswith(" open")

    pg.locator(".zm-consent .zm-primary").click()        # Accept
    pg.wait_for_function("!document.documentElement.classList.contains('zm-consent-pending')")
    assert engine["posts"][-1] == {"section": "consent", "patch": {"ai_providers": True}}
    assert pg.evaluate("(() => { let ran = false; window.__consent.gate(() => { ran = true; }); return ran; })()") is True

    pg = open_(True)                                     # reload: the engine remembers
    assert not pg.locator(".zm-consent").get_attribute("class").endswith(" open")
    assert not pg.evaluate("document.documentElement.classList.contains('zm-consent-pending')")


def test_the_question_is_never_asked_behind_the_loader(browser_page) -> None:
    """The voice does not start before the yes, and the loader waits for the voice: so the question ends the wait."""
    open_, engine = browser_page
    pg = open_(True, boot=True)                          # in the app, no yes yet, and no voice will ever come up
    pg.wait_for_function("!document.getElementById('preboot')", timeout=8000)
    accept = pg.locator(".zm-consent .zm-primary")
    box = accept.bounding_box()
    on_top = pg.evaluate("([x, y]) => document.elementFromPoint(x, y).className",
                         [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
    assert on_top == "zm-primary", f"Accept is not the element under the finger: {on_top!r}"

    engine["ai_providers"] = True                        # a yes already given: the loader keeps waiting for the voice
    pg = open_(True, boot=True)
    pg.wait_for_timeout(1500)
    assert pg.evaluate("!!document.getElementById('preboot')"), "with nothing to ask, only a ready boot ends the loader"
    engine["ai_providers"] = False
    pg = open_(False, boot=True)                         # a browser is never asked: same wait
    pg.wait_for_timeout(1500)
    assert pg.evaluate("!!document.getElementById('preboot')")


def test_a_browser_is_never_asked(browser_page) -> None:
    open_, engine = browser_page
    pg = open_(False)
    assert not pg.locator(".zm-consent").get_attribute("class").endswith(" open")
    assert pg.evaluate("(() => { let ran = false; window.__consent.gate(() => { ran = true; }); return ran; })()") is True
    assert engine["posts"] == []


def test_delete_account_lives_under_my_account_and_billing_stays_out_of_the_app(browser_page) -> None:
    open_, engine = browser_page
    pg = open_(True)
    assert pg.locator(".zm-menu .zm-row", has_text="mobile.delete_account").count() == 0, "not on the ☰ page"
    row = pg.locator(".zm-account .zm-row", has_text="mobile.delete_account")
    assert row.count() == 1
    row.evaluate("el => el.click()")
    assert pg.evaluate("window.__opened") == [ACCOUNT + "#delete"]
    assert pg.locator(".zm-account .zm-row", has_text="mobile.account_plans").count() == 0
    assert pg.locator(".zm-account .zm-row", has_text="mobile.account_billing").count() == 0
    assert pg.locator(".zm-settings", has_text="consent.settings_label").count() == 1

    pg = open_(False)
    assert pg.locator(".zm-account .zm-row", has_text="mobile.delete_account").count() == 1
    assert pg.locator(".zm-account .zm-row", has_text="mobile.account_plans").count() == 1
    assert pg.locator(".zm-account .zm-row", has_text="mobile.account_billing").count() == 1
    assert pg.locator(".zm-settings", has_text="consent.settings_label").count() == 0


def test_the_engine_keeps_the_answer_as_a_setting_that_starts_at_no() -> None:
    from config import v2
    assert v2.set_keys("consent") == frozenset({"ai_providers"})
    assert v2._DEFAULTS["consent"]["ai_providers"] is False, "a fresh engine has no yes until the person gives it"
