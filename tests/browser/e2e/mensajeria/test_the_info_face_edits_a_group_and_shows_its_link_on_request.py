"""A group's Info face RENDERED at phone and desktop width (V2-955 M5c-2).

The card is the real one; its acts go to the real `data.apply_action` as his hand, and the card is painted again with
`view_data()` after each act that answers the card, as its host does. What only a render shows: a rename is on screen
at once and comes BACK with the reason when the platform refuses it; the link appears only after his press, and is
in no view the card was painted with; the sheet before a revoke or leaving says the act's own question; «Salir del
grupo» is red and last; a member's ⋮ sends the role by the row's id; who is known not to be an admin gets no pen.
Invented people; the connector's answers are folded in by hand.
"""
from __future__ import annotations

import asyncio
import json
import time

import pytest
from tests.browser import widget_client

from connectors.messaging import link_box, store as msgstore
from widgets import store as wstore
from widgets.mensajeria import data

TG, CID = "telegram", "-100600000311"
SECRET = "https://t.me/+w_Zq9secretKey"
_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>body{margin:0}#host{width:100%}</style></head><body><div id="host"></div></body></html>"""
_DRAW = """async () => {
  const ctx = {top: () => {}, state: async s => window.__state(JSON.stringify(s)), action: async (n, p) => {
    const r = await window.__act(n, p);
    if (!(r && (r.group_link || r.group_ask || r.group_members)) || r.group) await window.__draw();
    return r; }};
  window.__draw = async () => window.render(document.getElementById('host'), JSON.parse(await window.__view()), ctx);
  await window.__draw();
}"""
_SEEN = """() => ({
  name: (document.querySelector('.giname b') || {}).textContent,
  pen: !!document.querySelector('.giname .mxib'),
  desc: (document.querySelector('.gidesc') || {}).textContent,
  link: (document.querySelector('.gilnk') || {}).textContent || '',
  buttons: [...document.querySelectorAll('.ginfo .gibtn')].map(b => b.textContent),
  subs: [...document.querySelectorAll('.ginfo .gisub')].map(b => b.textContent),
  alerts: [...document.querySelectorAll('.ginfo [role=alert]')].map(b => b.textContent).filter(Boolean),
  sheet: (document.querySelector('.gisheet .giq') || {}).textContent || '',
  last: (() => { const a = [...document.querySelectorAll('.ginfo .giact')].pop(); return a ? [a.textContent, a.classList.contains('red'), getComputedStyle(a).color] : null; })(),
  small: [...document.querySelectorAll('.ginfo button')].filter(b => b.getBoundingClientRect().height < 44).map(b => b.className),
  wide: document.documentElement.scrollWidth > window.innerWidth,
})"""


@pytest.fixture
def group(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(link_box, "_BOX", {})
    consent._reset_for_tests()
    db = data.load_db()
    db.setdefault("platforms", {})[TG] = {"status": "connected"}
    wstore.save("mensajeria", db)
    msgstore.add_chats(TG, {"chats": [{"chatId": CID, "name": "Lighthouse trip", "kind": "group", "ts": time.time(),
                                       "description": "Plans for June"}], "before": None})
    yield
    consent._reset_for_tests()


def _members(me_admin: str):
    people = [{"id": "5550001", "name": "Quinn Ferrer", "handle": "w_quinn", "admin": "owner"},
              {"id": "5550002", "name": "Tavi Roca", "handle": "w_tavi", "admin": ""},
              {"id": "5550009", "name": "Me", "admin": me_admin, "me": True}]
    msgstore.add_chats(TG, {"chats": [{"chatId": CID, "kind": "group", "members": people}], "chatId": CID})


def _run(steps, width=375, height=812, clock=False):
    acts: list = []
    refusals: list = []

    def act(name, payload):
        from connectors import exit as door
        from widgets.messages.outbound import lane
        acts.append((name, dict(payload or {})))
        from widgets import contract, field_types
        payload = field_types.coerce("mensajeria", name, contract.fold_aliases("mensajeria", name, payload or {}))
        refused = contract.guard("mensajeria", name, payload)    # the server's own door (`server_api._dispatch`, step 0)
        if refused is not None:
            refusals.append((name, refused.get("error"), refused.get("field")))
            return refused
        token = lane._lane.set(door.HAND)                     # his hand on the card
        try:
            return data.apply_action(name, payload or {})
        finally:
            lane._lane.reset(token)

    views: list = []
    reports: list = []

    def view():
        views.append(json.dumps(data.view_data(), default=str))
        return views[-1]

    async def go():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            b = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
            pg = await b.new_page(viewport={"width": width, "height": height})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))

            async def _page(route):
                await route.fulfill(status=200, content_type="text/html", body=_HTML)
            await pg.route("http://zaelar.test/", _page)
            await pg.goto("http://zaelar.test/")
            if clock:
                await pg.clock.install()
            await widget_client.mount(pg, "mensajeria")
            await pg.expose_function("__act", act)
            await pg.expose_function("__view", view)
            await pg.expose_function("__state", lambda s: reports.append(s))
            await pg.evaluate(_DRAW)
            out = await steps(pg, acts)
            out["errors"] = errors + [f"refused at the door: {r}" for r in refusals]
            await b.close()
            return out
    out = asyncio.run(go())
    out["reports"] = reports
    return out, acts, views


async def _seen(pg):
    return await pg.evaluate(_SEEN)


async def _click(pg, text, scope=".ginfo"):
    await pg.evaluate("""([scope, text]) => [...document.querySelectorAll(scope + ' button, .gisheet button')]
        .find(b => b.textContent.trim() === text).click()""", [scope, text])
    await pg.wait_for_timeout(120)


@pytest.mark.parametrize("width, height", [(375, 812), (1180, 800)])
def test_an_admin_renames_sees_the_link_on_request_and_is_asked_before_what_cannot_be_undone(group, width, height):
    from widgets import confirm_gate
    from widgets.messages import sent
    data.apply_action("open", {"platform": TG, "chatId": CID})
    _members("admin")
    data.apply_action("open", {"tab": "info"})

    async def steps(pg, acts):
        out = {"first": await _seen(pg)}
        # a rename shows at once, and comes back with the reason when the platform refuses it
        await pg.evaluate("() => document.querySelector('.giname .mxib').click()")
        await pg.evaluate("() => { const i = document.querySelector('.giinp'); i.value = 'Lighthouse 2027'; }")
        await _click(pg, "Guardar")
        await pg.wait_for_timeout(150)
        out["renamed"] = await _seen(pg)
        db = data.load_db()
        sent.outbox_settle(db, db["pending_group"][-1]["ref"], False, "only the admins of that group can change it")
        wstore.save("mensajeria", db)
        await pg.evaluate("() => window.__draw()")
        out["refused"] = await _seen(pg)
        # the link: nothing until he presses, then asked of the platform, shown when it answers
        await _click(pg, "Ver enlace")
        out["asking"] = await _seen(pg)
        link_box.put(TG, CID, SECRET)
        msgstore.add_chats(TG, {"chats": [{"chatId": CID, "kind": "group", "has_link": True, "link_at": time.time(), "link_error": ""}]})
        await pg.wait_for_timeout(1500)
        out["asks_before_the_notice"] = len([p for n, p in acts if n == "open" and p.get("link")])
        await pg.evaluate("() => window.__draw()")              # the row moved: the card is painted again, as its host does
        await pg.wait_for_timeout(200)
        out["shown"] = await _seen(pg)
        await pg.evaluate("() => window.__draw()")
        await pg.wait_for_timeout(300)
        out["asks_after"] = len([p for n, p in acts if n == "open" and p.get("link")])
        await _click(pg, "Revocar…")
        await pg.wait_for_timeout(150)
        out["revoke_sheet"] = await _seen(pg)
        await _click(pg, "Cancelar", ".gisheet")
        out["cancelled"] = {**await _seen(pg), "revokes": len([p for n, p in acts if n == "edit_group" and p.get("revoke_link")])}
        await _click(pg, "Revocar…")
        await pg.wait_for_timeout(150)
        await _click(pg, "Revocar", ".gisheet")
        await pg.wait_for_timeout(200)
        out["revoked"] = await _seen(pg)
        await _click(pg, "Salir del grupo")
        await pg.wait_for_timeout(150)
        out["leave_sheet"] = await _seen(pg)
        await _click(pg, "Cancelar", ".gisheet")
        return out

    out, acts, views = _run(steps, width, height)
    assert not out["errors"], out["errors"]
    first = out["first"]
    assert first["name"] == "Lighthouse trip" and first["pen"] and first["desc"] == "Plans for June", first
    assert first["link"] == "" and "Ver enlace" in first["buttons"], "no link until he asks"
    assert first["last"][0] == "Salir del grupo" and first["last"][1], f"red and last: {first['last']}"
    assert not first["wide"] and not first["small"], f"no overflow, every control 44 px: {first}"
    assert ("edit_group", {"group": "Lighthouse trip", "_chatId": CID, "platform": TG, "name": "Lighthouse 2027"}) in acts
    assert out["renamed"]["name"] == "Lighthouse 2027" and "Guardando…" in out["renamed"]["subs"], out["renamed"]
    assert out["refused"]["name"] == "Lighthouse trip", "the old name comes back"
    assert out["refused"]["alerts"] == ["only the admins of that group can change it"], out["refused"]
    assert out["asking"]["link"] == "" and any("Telegram" in s for s in out["asking"]["subs"]), out["asking"]
    assert [p for n, p in acts if n == "open" and p.get("link")][0] == {"tab": "info", "link": "show"}
    assert out["asks_before_the_notice"] == 1, "no timer asks again: one ask until the row's notice"
    assert out["shown"]["link"] == SECRET and {"Copiar", "Revocar…"} <= set(out["shown"]["buttons"]), out["shown"]
    assert out["asks_after"] == 2, "the notice asks ONCE more, and a later repaint asks nothing"
    assert out["reports"] and all("secretKey" not in r for r in out["reports"]), "what the card reports it shows never carries the link"
    assert all("secretKey" not in v for v in views), "the link is in no view the card was painted with"
    q = confirm_gate.own_question("mensajeria", "edit_group", {"group": "Lighthouse trip", "_chatId": CID, "platform": TG, "revoke_link": True})
    assert q and out["revoke_sheet"]["sheet"] == q, "the sheet says the act's own question"
    assert out["cancelled"]["sheet"] == "" and out["cancelled"]["revokes"] == 0, "«Cancelar» runs nothing"
    assert [p for n, p in acts if n == "edit_group" and p.get("revoke_link")] == [{"group": "Lighthouse trip", "_chatId": CID, "platform": TG, "revoke_link": True}]
    assert out["revoked"]["link"] == "", "a revoked link leaves the screen"
    assert "«Lighthouse trip»" in out["leave_sheet"]["sheet"] and not [n for n, _p in acts if n == "leave_group"]


def test_who_is_known_not_to_be_an_admin_gets_no_pen_and_a_members_menu_sends_the_role_by_id(group, capsys):
    data.apply_action("open", {"platform": TG, "chatId": CID})
    _members("")
    data.apply_action("open", {"tab": "info"})

    async def steps(pg, acts):
        out = {"member": await _seen(pg)}
        data.apply_action("open", {"tab": "members"})
        await pg.evaluate("() => window.__draw()")
        await pg.evaluate("() => document.querySelectorAll('.gmem .gmore2')[1].click()")
        await pg.wait_for_timeout(100)
        out["member_items"] = await pg.evaluate("() => [...document.querySelectorAll('.mxpop .mxmi')].map(b => b.textContent)")
        await pg.evaluate("() => document.querySelector('.mxdim').click()")
        _members("admin")
        data.apply_action("open", {"tab": "members"})
        await pg.evaluate("() => window.__draw()")
        out["menus"] = await pg.evaluate("() => [...document.querySelectorAll('.gmem')].map(r => [r.querySelector('.gname').textContent,"
                                         " (r.querySelector('.gmore2') || {getAttribute: () => ''}).getAttribute('aria-label')])")
        await pg.evaluate("() => document.querySelectorAll('.gmem .gmore2')[1].click()")
        await pg.wait_for_timeout(100)
        out["items"] = await pg.evaluate("() => [...document.querySelectorAll('.mxpop .mxmi')].map(b => b.textContent)")
        await pg.evaluate("() => [...document.querySelectorAll('.mxpop .mxmi')][1].click()")
        await pg.wait_for_timeout(150)
        # «remove from the group» asks first, with the act's own question naming who and where
        await pg.evaluate("() => window.__draw()")
        await pg.evaluate("() => document.querySelectorAll('.gmem .gmore2')[1].click()")
        await pg.wait_for_timeout(100)
        await pg.evaluate("() => [...document.querySelectorAll('.mxpop .mxmi')].pop().click()")
        await pg.wait_for_timeout(200)
        out["remove_sheet"] = await pg.evaluate("() => (document.querySelector('.gisheet .giq') || {}).textContent || ''")
        out["removes_before_yes"] = len([n for n, _p in acts if n == "remove_from_group"])
        await _click(pg, "Quitar", ".gisheet")
        await pg.wait_for_timeout(200)
        # «add people» on Info: someone nobody knows is refused under the box, nothing queued
        data.apply_action("open", {"tab": "info"})
        await pg.evaluate("() => window.__draw()")
        await pg.evaluate("() => { const i = document.querySelector('.ginfo input.giinp'); i.value = 'w_nobody at all'; }")
        await _click(pg, "Añadir")
        await pg.wait_for_timeout(200)
        out["add"] = await pg.evaluate("() => ({alerts: [...document.querySelectorAll('.ginfo [role=alert]')].map(a => a.textContent).filter(Boolean),"
                                       " hint: [...document.querySelectorAll('.ginfo .gisub')].map(a => a.textContent)})")
        # «send a message» from a member: his conversation with that person opens, empty, and nothing else is written
        data.apply_action("open", {"tab": "members"})
        await pg.evaluate("() => window.__draw()")
        await pg.evaluate("() => document.querySelectorAll('.gmem .gmore2')[1].click()")
        await pg.wait_for_timeout(100)
        out["person_ms"] = await pg.evaluate("""async () => { const t0 = performance.now();
            document.querySelector('.mxpop .mxmi').click();
            while (performance.now() - t0 < 3000 && (document.querySelector('.thdname') || {}).textContent !== 'Tavi Roca')
              await new Promise(r => requestAnimationFrame(r));
            return performance.now() - t0; }""")
        out["person"] = {"header": await pg.evaluate("() => (document.querySelector('.thdname') || {}).textContent"),
                         "active": data.load_db().get("active_chat"), "threads": list((data.load_db().get("threads") or {}))}
        # one whose row the page no longer holds is refused, and he is told
        data.apply_action("open", {"platform": TG, "chatId": CID})
        data.apply_action("open", {"tab": "members"})
        await pg.evaluate("() => window.__draw()")
        msgstore.add_chats(TG, {"chats": [{"chatId": CID, "kind": "group", "members": [{"id": "5550001", "name": "Quinn Ferrer", "admin": "owner"}]}], "chatId": CID})
        await pg.evaluate("() => document.querySelectorAll('.gmem .gmore2')[1].click()")
        await pg.wait_for_timeout(100)
        await pg.evaluate("() => document.querySelector('.mxpop .mxmi').click()")
        await pg.wait_for_timeout(250)
        out["refused"] = await pg.evaluate("() => (document.querySelector('.gisheet .giq') || {}).textContent || ''")
        return out

    out, acts, _views = _run(steps)
    assert not out["errors"], out["errors"]
    m = out["member"]
    assert m["pen"] and "Revocar…" not in m["buttons"], f"a name is not admin-only: the pen stays, the platform answers: {m}"
    assert out["member_items"] == ["Enviar mensaje"], "a role and a removal are admin-only: who is known not to be an admin is offered neither"
    assert dict(out["menus"]) == {"Quinn Ferrer": "Acciones para Quinn Ferrer", "Tavi Roca": "Acciones para Tavi Roca", "Me": ""}, out["menus"]
    assert out["items"] == ["Enviar mensaje", "Hacer admin del grupo", "Quitar del grupo"]
    assert ("open", {"_memberId": "5550002"}) in acts and out["person"]["header"] == "Tavi Roca", out["person"]
    assert out["person"]["active"]["chatId"] == "5550002" and not [k for k in out["person"]["threads"] if "5550002" in k]
    assert out["refused"], "a refused act of the screen is shown to him"
    with capsys.disabled():
        print(f"\nMEASURED tap-to-paint, «Enviar mensaje» → the person's empty conversation at 375 px: {out['person_ms']:.0f} ms")
    assert out["person_ms"] < 400, f"opening a person's conversation took {out['person_ms']:.0f} ms"
    assert "Tavi Roca" in out["remove_sheet"] and "Lighthouse trip" in out["remove_sheet"] and out["removes_before_yes"] == 0
    assert ("remove_from_group", {"group": "Lighthouse trip", "_chatId": CID, "platform": TG, "_member_ids": ["5550002"]}) in acts
    assert [o["op"] for o in data.load_db()["pending_group"]] == ["edit", "remove"]
    assert ("add_to_group", {"group": "Lighthouse trip", "_chatId": CID, "platform": TG, "members": ["w_nobody at all"]}) in acts
    assert out["add"]["alerts"] and any("200" in h for h in out["add"]["hint"]), f"the refusal under the box, the limit as data: {out['add']}"
    assert ("edit_group", {"group": "Lighthouse trip", "_chatId": CID, "platform": TG, "roles": [{"id": "5550002", "role": "admin"}]}) in acts
    assert data.load_db()["pending_group"][0]["set_roles"][0]["chatId"] == "5550002"


def test_a_link_the_platform_never_answers_ends_in_one_message_and_a_retry(group):
    data.apply_action("open", {"platform": TG, "chatId": CID})
    _members("admin")
    data.apply_action("open", {"tab": "info"})

    async def steps(pg, acts):
        await _click(pg, "Ver enlace")
        await pg.clock.fast_forward(44_000)
        out = {"waiting": await _seen(pg), "asks_waiting": len([p for n, p in acts if n == "open" and p.get("link")])}
        await pg.clock.fast_forward(2_000)
        await pg.wait_for_timeout(100)
        out["timed_out"] = await _seen(pg)
        await _click(pg, "Reintentar")
        out["asks_after_retry"] = len([p for n, p in acts if n == "open" and p.get("link")])
        return out

    out, _acts, _views = _run(steps, clock=True)
    assert not out["errors"], out["errors"]
    assert out["asks_waiting"] == 1 and out["waiting"]["alerts"] == [], "forty-four seconds of waiting ask nothing more"
    assert out["timed_out"]["alerts"] == ["No se pudo leer el enlace"] and "Reintentar" in out["timed_out"]["buttons"], out["timed_out"]
    assert out["asks_after_retry"] == 2


def test_the_link_is_sent_as_his_own_message_and_choosing_the_chat_writes_nothing(group, tmp_path):
    """«Enviar a…» (V2-955 M5c-2c-4) is the normal send: he chooses a chat of his list and the link waits in that
    chat's box, written by nobody but him. Choosing the chat writes NOTHING to the store and no view carries the link;
    from his first keystroke it is his text like any other — the composer's autosave included."""
    data.apply_action("open", {"platform": TG, "chatId": CID})
    _members("admin")
    data.apply_action("open", {"tab": "info"})

    def _stored():
        return b"".join(f.read_bytes() for f in sorted(tmp_path.rglob("*")) if f.is_file())

    async def steps(pg, acts):
        await _click(pg, "Ver enlace")
        link_box.put(TG, CID, SECRET)
        msgstore.add_chats(TG, {"chats": [{"chatId": CID, "kind": "group", "has_link": True, "link_at": time.time(), "link_error": ""}]})
        await pg.evaluate("() => window.__draw()")
        await pg.wait_for_timeout(200)
        await _click(pg, "Enviar a…")
        await pg.wait_for_timeout(200)
        out = {"banner": await pg.evaluate("() => (document.querySelector('.mxoffer span') || {}).textContent || ''"),
               "listed": await pg.evaluate("() => document.querySelectorAll('.mxrows .mxrow').length")}
        await pg.evaluate("() => document.querySelector('.mxrows .mxrow').click()")
        await pg.wait_for_timeout(300)
        out["box"] = await pg.evaluate("() => (document.querySelector('.mxpill textarea') || {}).value")
        out["banner_after"] = await pg.evaluate("() => !!document.querySelector('.mxoffer')")
        out["send_ready"] = await pg.evaluate("() => !document.querySelector('.mxgo').disabled")
        out["drafts_before"] = len([n for n, _p in acts if n == "draft"])
        out["stored_before"] = b"secretKey" in _stored()
        # his first keystroke: from here it is his text, autosave and all
        await pg.evaluate("() => { const b = document.querySelector('.mxpill textarea'); b.value += ' 👋'; b.dispatchEvent(new Event('input', {bubbles: true})); }")
        await pg.wait_for_timeout(900)
        out["drafts_after"] = [p.get("text") for n, p in acts if n == "draft"]
        out["stored_after"] = b"secretKey" in _stored()
        return out

    out, acts, _views = _run(steps)
    assert not out["errors"], out["errors"]
    assert ("show_view", {"platform": "all"}) in acts and out["banner"] and out["listed"] >= 1, out
    assert out["box"] == SECRET and out["send_ready"] and not out["banner_after"], f"the link waits in that chat's box: {out}"
    assert out["drafts_before"] == 0 and out["stored_before"] is False, "choosing the chat wrote nothing to the store"
    assert out["drafts_after"] and out["drafts_after"][-1].startswith(SECRET), "from his keystroke it is his text: the composer's own autosave"
    assert out["stored_after"] is True, "…and only then is it in the store (the same reading that found nothing before)"


async def _offer_the_link(pg):
    await _click(pg, "Ver enlace")
    link_box.put(TG, CID, SECRET)
    msgstore.add_chats(TG, {"chats": [{"chatId": CID, "kind": "group", "has_link": True, "link_at": time.time(), "link_error": ""}]})
    await pg.evaluate("() => window.__draw()")
    await pg.wait_for_timeout(200)
    await _click(pg, "Enviar a…")
    await pg.wait_for_timeout(200)


def _box_and_line():
    return """() => ({box: (document.querySelector('.mxpill textarea') || {}).value, line: !!document.querySelector('.mxoffer')})"""


def test_a_conversation_that_opens_by_any_other_road_takes_nothing_and_the_offer_is_gone(group):
    """A key waiting in page memory lands only where he pointed while he was being asked. A conversation opened by
    the voice, a notice or another card — the act arriving from the server's side — leaves its box empty, and the
    offer is dropped: it is not there for the next chat he opens either."""
    data.apply_action("open", {"platform": TG, "chatId": CID})
    _members("admin")
    data.apply_action("open", {"tab": "info"})

    async def steps(pg, acts):
        await _offer_the_link(pg)
        out = {"offered": await pg.evaluate(_box_and_line())}
        data.apply_action("open", {"platform": TG, "chatId": CID})        # not his tap on the list
        await pg.evaluate("() => window.__draw()")
        await pg.wait_for_timeout(200)
        out["other_road"] = await pg.evaluate(_box_and_line())
        data.apply_action("show_view", {"platform": "all"})
        await pg.evaluate("() => window.__draw()")
        await pg.wait_for_timeout(100)
        out["back_on_the_list"] = await pg.evaluate(_box_and_line())
        await pg.evaluate("() => document.querySelector('.mxrows .mxrow').click()")
        await pg.wait_for_timeout(300)
        out["his_tap_later"] = await pg.evaluate(_box_and_line())
        return out

    out, _acts, _views = _run(steps)
    assert not out["errors"], out["errors"]
    assert out["offered"]["line"] is True
    assert out["other_road"] == {"box": "", "line": False}, f"nothing placed, the offer gone: {out}"
    assert out["back_on_the_list"]["line"] is False and out["his_tap_later"]["box"] == "", out


def test_the_offer_ends_with_the_links_own_life(group, monkeypatch):
    """The holder keeps a link a few minutes; an offer of it lives no longer. Past that, his tap places nothing."""
    monkeypatch.setattr(link_box, "TTL_S", 1.0)
    data.apply_action("open", {"platform": TG, "chatId": CID})
    _members("admin")
    data.apply_action("open", {"tab": "info"})

    async def steps(pg, acts):
        await _offer_the_link(pg)
        out = {"offered": await pg.evaluate(_box_and_line())}
        await pg.wait_for_function("() => !document.querySelector('.mxoffer')", timeout=5000)
        await pg.evaluate("() => document.querySelector('.mxrows .mxrow').click()")
        await pg.wait_for_timeout(300)
        out["after"] = await pg.evaluate(_box_and_line())
        return out

    out, _acts, _views = _run(steps)
    assert not out["errors"], out["errors"]
    assert out["offered"]["line"] is True and out["after"] == {"box": "", "line": False}, out
