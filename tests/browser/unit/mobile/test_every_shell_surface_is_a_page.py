"""Every shell surface on the phone is a full-screen PAGE, and the dock has three controls a side (V2-876 D-A, D-C, D-D; 2026-11-16).

The operator, looking at the store screenshots (2026-11-11): «no ocupan full screen, queda vacío por arriba y parece un
contenido que sube desde abajo y se puede minimizar». So: chat, menu, apps, settings, feedback and the AI-services
question each take the screen from the status bar to the dock, with one header (‹ · title · ×), a body that scrolls
to its last row, no handle, nothing stacked; the dock is ≡ · chat · apps | orb | mic · speaker; feedback is a row of
the menu page and the wake word a row of Settings; the apps page is a grid where every app wears its own icon.

RENDERED: the real surfaces from `shell/mobile-surfaces.js`, the real Deck and the real stylesheets, in Chromium at
393×852 with touch, in Spanish.
"""
from __future__ import annotations

import json

import pytest

from tests.browser.unit.mobile.phone_page import PACK, H, W, open_phone, shot

ES = PACK["es"]
_APPS = ["agenda", "clock", "contactos", "documento", "fotos", "imagenes", "map", "markets", "mensajeria", "musica",
         "results", "search", "timer", "youtube"]
_REGISTRY = {"registry": [{"id": a, "name": ES.get(f"widgets.{a}.name", a.title()), "surface": "user",
                           "origin": "builtin"} for a in _APPS]
             + [{"id": "mi-dia", "name": "Mi día", "surface": "user", "origin": "user"},
                {"id": "chat", "name": "Chat", "surface": "system", "origin": "system"}]}
_STUB = "export function render(el) { el.innerHTML = '<p class=\"stub\">ok</p>'; }"


def _widgets(route):
    path = route.request.url.split("?")[0].split("/widgets", 1)[1]
    if path.endswith("/widget.js"):
        return route.fulfill(status=200, content_type="text/javascript", body=_STUB)
    body = _REGISTRY if path == "/registry" else {"widgets": [{"id": a} for a in _APPS]} if path in ("", "/") else {}
    route.fulfill(status=200, content_type="application/json", body=json.dumps(body))


SETUP = """
  const stage = document.createElement('div'); stage.id = 'zm-deck-wrap'; document.body.append(stage);
  const { Deck } = await import('/frontend/mobile/app/shell/Deck.js?v=5');
  window.__deck = new Deck(stage);
  const { MOBILE_SURFACES } = await import('/frontend/mobile/app/shell/mobile-surfaces.js?v=4');
  for (const s of MOBILE_SURFACES)
    if (['dock', 'chat', 'menu', 'apps', 'settings', 'feedback', 'connectors', 'ai-consent', 'account', 'devices',
         'voice', 'presence-page'].includes(s.id)) document.body.append(s.comp());
  window.__apps = await import('/frontend/mobile/app/shell/AppsPane.js?v=2');
  window.__conn = await import('/frontend/mobile/app/shell/ConnectorsSheet.js?v=1');
  window.__consent = await import('/frontend/app/services/ai-consent.js?v=1');
  const store = window.__store;
  window.__pages = await import('/frontend/mobile/app/shell/pages.js?v=1');
  window.__pages.onePageAtATime();          // main.js's rule
  window.__opened = [];
  document.addEventListener('hb:open-card', e => window.__opened.push(e.detail.id));
  // a cloud account with processes running, so the menu page is as long as it gets
  store.setCloudProfile(true);
  store.setEnergy({ cloud: true, known: true, balance: 61, capacity: 400 });
"""

OPENERS = {
    "chat": "s => s.setChatOpen(true)",
    "menu": "s => s.setMobileMenuOpen(true)",
    "apps": "s => window.__apps.setAppsOpen(true)",
    "settings": "s => s.setMobileSettingsOpen(true)",
    "feedback": "s => s.setMobileFeedbackOpen(true)",
    "consent": "s => window.__consent.setSheetOpen(true)",
    "connectors": "s => window.__conn.setConnectorsOpen(true)",
}


@pytest.fixture(scope="module")
def phone():
    with open_phone(SETUP, routes=[(lambda u: "/widgets" in u and "/frontend/" not in u, _widgets)]) as pg:
        pg.wait_for_timeout(300)
        yield pg


def _only(pg, name):
    pg.evaluate("""() => { const s = window.__store; s.setChatOpen(false); s.setMobileMenuOpen(false);
        s.setMobileSettingsOpen(false); s.setMobileFeedbackOpen(false); window.__conn.setConnectorsOpen(false); window.__apps.setAppsOpen(false);
        window.__consent.setSheetOpen(false); }""")
    pg.evaluate(f"() => ({OPENERS[name]})(window.__store)")
    pg.wait_for_timeout(260)


def _geom(pg, name):
    return pg.evaluate("""n => { const p = document.querySelector(`.zm-page[data-page="${n}"]`);
        const r = p.getBoundingClientRect(), d = document.querySelector('.zm-dock').getBoundingClientRect();
        const body = p.querySelector('.zm-page-b') || p.querySelector('.zm-msgs');
        if (body) body.scrollTop = body.scrollHeight;
        const kids = [...(body ? body.querySelectorAll('button, .zm-row, form, input') : [])]
          .filter(e => e.getBoundingClientRect().height > 0);
        const last = kids.length ? kids[kids.length - 1].getBoundingClientRect() : null;
        const head = p.querySelector('.zm-page-h').getBoundingClientRect();
        return {top: r.top, bottom: r.bottom, left: r.left, right: r.right, dockTop: d.top,
                headH: head.height, lastBottom: last ? last.bottom : null,
                open: [...document.querySelectorAll('.zm-page.open')].map(e => e.dataset.page),
                btns: [...p.querySelectorAll('.zm-page-h button')].map(b => {
                  const q = b.getBoundingClientRect(); return [q.width, q.height]; })}; }""", name)


@pytest.mark.parametrize("name", list(OPENERS))
def test_each_surface_is_a_full_screen_page_with_its_last_row_reachable(phone, name):
    _only(phone, name)
    g = _geom(phone, name)
    assert g["open"] == [name], f"one page at a time: {g['open']}"
    assert g["top"] == 0 and g["left"] == 0 and g["right"] == W, f"{name} is not the whole width from the top: {g}"
    assert abs(g["bottom"] - g["dockTop"]) <= 1, f"{name} must end at the dock's top edge: {g}"
    assert g["btns"] and all(w >= 44 and h >= 44 for w, h in g["btns"]), f"{name} header targets: {g['btns']}"
    if g["lastBottom"] is not None:
        assert g["lastBottom"] <= g["dockTop"] + 1, f"{name}: the last row is hidden under the dock: {g}"
    shot(phone, f"pr2-page-{name}")


def test_no_bottom_sheet_exists(phone):
    assert phone.evaluate("() => document.querySelectorAll('.zm-sheet, .zm-sheet-grab, .zm-sheet-h').length") == 0
    css = phone.evaluate("() => [...document.styleSheets].flatMap(s => { try { return [...s.cssRules]; } catch (_) "
                         "{ return []; } }).map(r => r.cssText).join('\\n')")
    assert "zm-sheet" not in css and "--zm-sheet-max" not in css


def test_settings_replaces_the_menu_and_back_returns_to_it(phone):
    _only(phone, "menu")
    phone.tap(f".zm-page[data-page='menu'] .zm-row:has-text('{ES['mobile.settings']}')")
    phone.wait_for_timeout(250)
    assert _geom(phone, "settings")["open"] == ["settings"], "settings never stacks on the menu"
    phone.tap(".zm-page[data-page='settings'] .zm-page-back")
    phone.wait_for_timeout(250)
    assert _geom(phone, "menu")["open"] == ["menu"]
    phone.evaluate("() => window.__store.setMobileFeedbackOpen(true)")
    assert phone.evaluate("() => window.__pages.backFromPage()") is True
    phone.wait_for_timeout(100)
    assert _geom(phone, "menu")["open"] == ["menu"], "the platform's back from feedback returns to the ☰ page"


@pytest.mark.parametrize("page", ["menu", "settings"])
def test_every_row_with_a_chevron_opens_a_page(phone, page):
    """A row that wears a chevron (›) is a door: a tap puts another page on the screen. The ☰ voice row wore one and
    only stepped to the next voice in place, with nothing to see; an action (log out) wears none."""
    _only(phone, page)
    sel = f".zm-page[data-page='{page}'] .zm-row:has(.zm-row-c)"
    n = phone.locator(sel).count()
    assert n >= 1, f"the fixture lost its rows: {n}"
    for i in range(n):
        _only(phone, page)
        label = phone.locator(sel).nth(i).locator("b").inner_text()
        phone.locator(sel).nth(i).tap()
        phone.wait_for_timeout(250)
        opened = phone.evaluate("() => [...document.querySelectorAll('.zm-page.open')].map(e => e.dataset.page)")
        assert len(opened) == 1 and opened != [page], f"{page} › «{label}» opened no page: {opened}"


def test_feedback_is_a_row_of_the_menu_page_with_its_thumbs_inside(phone):
    _only(phone, "menu")
    phone.tap(f".zm-page[data-page='menu'] .zm-row:has-text('{ES['feedback.title']}')")
    phone.wait_for_timeout(250)
    g = _geom(phone, "feedback")
    assert g["open"] == ["feedback"]
    assert phone.evaluate("() => document.querySelectorAll('.zm-page[data-page=\"feedback\"] .zm-fb-ic.up, "
                          ".zm-page[data-page=\"feedback\"] .zm-fb-ic.down').length") == 2


def test_the_wake_word_is_a_row_of_settings(phone):
    _only(phone, "settings")
    rows = phone.evaluate("() => [...document.querySelectorAll('.zm-page[data-page=\"settings\"] .zm-row b')].map(b => b.textContent)")
    assert any(r.startswith(ES["mobile.wake_word"].split("«")[0].strip()) for r in rows), rows


def test_a_settings_row_is_named_for_a_finger(phone):
    """V2-876 P-14: the speaker row read the desktop orb's tooltip, «Pulsa para silenciar…» / «Click to mute…»."""
    _only(phone, "settings")
    rows = phone.evaluate("() => [...document.querySelectorAll('.zm-page[data-page=\"settings\"] .zm-row b')].map(b => b.textContent)")
    assert ES["mobile.speaker"] in rows, rows
    assert not any(ES["orb.speaker_unmuted"] == r for r in rows), "a row's label is not a tooltip"


def test_an_account_is_never_asked_its_email_in_feedback(phone):
    """V2-876 P-14 (the audit: «asks the email of a signed-in user»): with an account — SETUP's cloud profile — the
    form has no address field; an install with none still offers it."""
    _only(phone, "feedback")
    assert phone.locator(".zm-page[data-page='feedback'] .zm-fb-email").count() == 0
    phone.evaluate("() => window.__store.setCloudProfile(false)")
    phone.wait_for_timeout(100)
    assert phone.locator(".zm-page[data-page='feedback'] .zm-fb-email").count() == 1
    phone.evaluate("() => window.__store.setCloudProfile(true)")


def test_the_dock_is_three_a_side_over_the_full_width(phone):
    """V2-956 T7 (operator, 2026-12-03; INI-090 S6.5): ☰ · chat · wake word | MIC | speaker · 🔒 screen lock · widgets — seven visible
    targets with the mic, the six side buttons sharing the full width (a third of a side each, ≥ 48pt) and 48pt tall.
    Before: four a side around the orb (2026-11-18), ≈35pt wide at 393."""
    _only(phone, "chat")
    phone.evaluate("() => window.__store.setChatOpen(false)")
    d = phone.evaluate("""() => { const d = document.querySelector('.zm-dock');
        const vis = [...d.querySelectorAll('button')].filter(b => b.getBoundingClientRect().width > 0
          && getComputedStyle(b).visibility !== 'hidden');
        return {n: vis.length, sizes: vis.map(b => { const r = b.getBoundingClientRect(); return [r.width, r.height]; }),
                sides: [...d.querySelectorAll('.zm-side')].map(s => [...s.querySelectorAll('button')]   // a narrow dock hides its wide-only switches
                  .filter(b => b.getBoundingClientRect().width > 0).length),
                apps: !!d.querySelector('[data-ctl="apps"]')}; }""")
    assert d["n"] == 7, d
    assert all(w >= 48 and h >= 48 for w, h in d["sizes"]), d
    assert d["sides"] == [3, 3] and d["apps"], d


def test_every_dock_glyph_is_drawn_at_its_size(phone):
    """A glyph with no width/height of its own has no size inside the flex button: iOS paints it at nothing."""
    _only(phone, "chat")
    phone.evaluate("() => window.__store.setChatOpen(false)")
    sizes = phone.evaluate("""() => [...document.querySelectorAll('.zm-dock .zm-side .zm-ic')]
        .filter(b => b.getBoundingClientRect().width > 0)
        .map(b => { const g = b.querySelector('svg'), r = g ? g.getBoundingClientRect() : null;
                    return [b.getAttribute('data-ctl') || b.className, r ? r.width : 0, r ? r.height : 0,
                            g ? g.getAttribute('width') : null]; })""")
    assert len(sizes) >= 4, sizes
    assert any(given is None for *_, given in sizes), "the fixture of this test is gone: every glyph carries its own size"
    assert all(w == 24 and h == 24 for _, w, h, _ in sizes), sizes


def test_the_apps_page_is_a_grid_where_every_app_wears_its_own_icon(phone):
    _only(phone, "apps")
    phone.wait_for_selector(".zm-apps-grid .zm-app", timeout=5000)
    g = phone.evaluate("""() => [...document.querySelectorAll('.zm-apps-grid .zm-app')].map(a => ({
        id: a.dataset.app, name: a.querySelector('b').textContent, line: (a.querySelector('small') || {}).textContent || '',
        icon: a.querySelector('.zm-app-ic').textContent + '|' + a.querySelector('.zm-app-ic').style.getPropertyValue('--tile'),
        w: a.getBoundingClientRect().width, h: a.getBoundingClientRect().height}))""")
    ids = [x["id"] for x in g]
    assert set(ids) == set(_APPS) | {"mi-dia"} and "chat" not in ids, ids
    assert len({x["icon"] for x in g}) == len(g), "two apps share an icon"
    assert all(x["w"] >= 44 and x["h"] >= 44 for x in g)
    assert next(x for x in g if x["id"] == "clock")["line"] == ES["widgets.clock.about"]
    assert next(x for x in g if x["id"] == "mi-dia")["line"] == "", "no line is invented for an app that has none"
    cols = phone.evaluate("() => getComputedStyle(document.querySelector('.zm-apps-grid')).gridTemplateColumns.split(' ').length")
    assert cols == 3, cols
    shot(phone, "pr2-apps-grid")
    phone.tap(".zm-apps-grid .zm-app[data-app='clock']")
    phone.wait_for_timeout(300)
    assert phone.evaluate("() => window.__opened") == ["clock"]
    assert _geom(phone, "apps")["open"] == [], "opening an app closes the page and shows the app"


def test_typing_in_the_chat_page_lays_it_over_the_keyboard(phone):
    phone.evaluate("async () => { const k = await import('/frontend/mobile/app/shell/keyboard.js?v=2'); k.initKeyboard(); }")
    _only(phone, "chat")
    phone.focus(".zm-page[data-page='chat'] .zm-compose input")
    phone.set_viewport_size({"width": W, "height": H - 336})
    phone.wait_for_timeout(250)
    st = phone.evaluate("""() => ({kbd: document.documentElement.dataset.kbd || '',
        dock: getComputedStyle(document.querySelector('.zm-dock')).display,
        h: Math.round(document.querySelector('.zm-page[data-page="chat"]').getBoundingClientRect().height)})""")
    phone.evaluate("() => document.activeElement.blur()")
    phone.set_viewport_size({"width": W, "height": H})
    phone.wait_for_timeout(200)
    assert st == {"kbd": "page", "dock": "none", "h": H - 336}, st


def test_no_script_error(phone):
    assert not phone._errors, phone._errors


# ── 2026-11-16 (App Review recording) ────────────────────────────────────────────────────────────────────────────
def test_a_widget_opened_over_the_chat_comes_to_the_front(phone):
    """«open activity» with the chat full screen opened the widget BEHIND it: the agent said «it's open» over a screen
    that showed none of it. A card brought to the front (card-front.js) closes every page over the deck."""
    for page in ("chat", "menu", "apps"):
        _only(phone, page)
        phone.evaluate("() => window.__deck.show('timer', { by: 'code' })")
        phone.wait_for_timeout(200)
        st = phone.evaluate("""() => ({chat: window.__store.chatOpen(), menu: window.__store.mobileMenuOpen(),
            apps: window.__apps.appsOpen(), front: window.__deck.order[window.__deck.at] || ''})""")
        assert st == {"chat": False, "menu": False, "apps": False, "front": "timer"}, (page, st)
    # a BACKGROUND show (a worker's) never takes the screen from him
    _only(phone, "chat")
    phone.evaluate("() => window.__deck.show('clock', { background: true })")
    phone.wait_for_timeout(200)
    assert phone.evaluate("() => window.__store.chatOpen()") is True


def test_the_menu_is_the_person_and_the_chat_is_the_agent(phone):
    """The unified menu: ☰ = account · energy · settings · voice · connectors · feedback · computer · desktop (the
    desktop's top bar); the chat page = Chat · Processes (the desktop wall's first two tabs)."""
    _only(phone, "menu")
    rows = phone.evaluate("() => [...document.querySelectorAll('.zm-page[data-page=\"menu\"] .zm-row b')].map(b => b.textContent)")
    order = [ES["mobile.account"], ES["mobile.settings"], ES["mobile.voice"], ES["chat.tabConnectors"], ES["feedback.title"]]
    assert [r for r in rows if r in order] == order, rows
    assert phone.locator(".zm-page[data-page='menu'] .zm-procs").count() == 0, "processes live in the chat now"
    _only(phone, "chat")
    tabs = phone.evaluate("() => [...document.querySelectorAll('.zm-page[data-page=\"chat\"] .zm-tab')].map(b => b.textContent.trim())")
    assert tabs[0] == ES["chat.tabChat"] and tabs[1].startswith(ES["chat.tabTasks"]), tabs


def test_the_connectors_page_is_a_page_of_the_menu(phone):
    _only(phone, "connectors")
    assert phone.evaluate("() => document.querySelector('.zm-page[data-page=\"connectors\"]').classList.contains('open')")
    phone.click(".zm-page[data-page='connectors'] .zm-page-back")
    phone.wait_for_timeout(200)
    assert phone.evaluate("() => window.__store.mobileMenuOpen()") is True, "‹ goes back to the menu"
