"""«Nuevo chat» RENDERED at phone and desktop width (V2-955 M5c-2c-2).

The real card, its acts through the server's own contract and then the real `data.apply_action` as his hand, the
card painted again with `view_data()` after each act that answers it. What only a render shows: the pen opens his
contacts in the list's place, one page with a way to more; typing asks once per pause and its answer is painted in
place; a row shows what tells namesakes apart; the ones he cannot write to now are one line; choosing a row opens
the conversation with that person; nothing overflows and every control is a thumb wide. What makes it fast is pinned
as a mechanism — one ask per pause, ONE paint of the rows for its answer (counted) — and the times are printed
(`MEASURED`) as information for M6 only: a wall-clock limit in a test fails by the machine's load. Invented people.
"""
from __future__ import annotations

import asyncio
import json
import os

import pytest
from tests.browser import widget_client

from widgets import directory
from widgets import store as wstore
from widgets.mensajeria import data

_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>body{margin:0}#host{width:100%}</style></head><body><div id="host"></div></body></html>"""
_DRAW = """async () => {
  const ctx = {top: () => {}, openConnector: p => window.__act('__connectors', {platform: p}), action: async (n, p) => {
    window.__t0 = performance.now();
    const r = await window.__act(n, p);
    if (!(r && r.new_chat) || r.inbox) await window.__draw();
    return r; }};
  window.__draw = async () => window.render(document.getElementById('host'), JSON.parse(await window.__view()), ctx);
  await window.__draw();
}"""
_UNTIL = """async ([sel, n]) => { const t0 = window.__t0 || performance.now();
  while (performance.now() - t0 < 3000 && document.querySelectorAll(sel).length !== n) await new Promise(r => requestAnimationFrame(r));
  await new Promise(r => requestAnimationFrame(r));
  return performance.now() - (window.__t0 || t0); }"""


def _person(i, platform="telegram"):
    return {"id": f"c{i}", "name": f"Quinn Ferrer {i:03d}" if i % 4 == 0 else f"Tavi Roca {i:03d}",
            "channels": [{"platform": platform, "handle": f"@w_handle{i:03d}", "chatId": ""}]}


@pytest.fixture
def contacts(tmp_path, monkeypatch):
    from nucleo import consent
    from widgets.messages.outbound import targets
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    people = [_person(i) for i in range(1000)] + [_person(5000 + i, "whatsapp") for i in range(12)]
    monkeypatch.setattr(directory, "_contacts", lambda: people)
    monkeypatch.setattr(targets, "connected_platforms", lambda db=None: {"telegram"})
    db = data.load_db()
    db.setdefault("platforms", {})["telegram"] = {"status": "connected"}
    wstore.save("mensajeria", db)
    yield
    consent._reset_for_tests()


def _run(steps, width, height):
    acts: list = []
    refusals: list = []

    def act(name, payload):
        from connectors import exit as door
        from widgets import contract, field_types
        from widgets.messages.outbound import lane
        acts.append((name, dict(payload or {})))
        if name == "__connectors":
            return {}
        payload = field_types.coerce("mensajeria", name, contract.fold_aliases("mensajeria", name, payload or {}))
        refused = contract.guard("mensajeria", name, payload)    # the server's own door (`server_api._dispatch`, step 0)
        if refused is not None:
            refusals.append((name, refused.get("error"), refused.get("field")))
            return refused
        token = lane._lane.set(door.HAND)
        try:
            return data.apply_action(name, payload)
        finally:
            lane._lane.reset(token)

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
            await widget_client.mount(pg, "mensajeria")
            await pg.expose_function("__act", act)
            await pg.expose_function("__view", lambda: json.dumps(data.view_data(), default=str))
            await pg.evaluate(_DRAW)
            out = await steps(pg, acts, errors)
            out["errors"] = errors + [f"refused at the door: {r}" for r in refusals]
            await b.close()
            return out
    return asyncio.run(go()), acts


@pytest.mark.parametrize("width, height", [(375, 812), (1180, 800)])
def test_the_pen_opens_his_contacts_a_search_asks_once_and_a_row_opens_that_person(contacts, capsys, width, height):
    async def steps(pg, acts=None, errors=None):
        out = {}
        await pg.evaluate("() => (document.querySelector('.mxfab') || [...document.querySelectorAll('.mxmark')].find(b => b.title === 'Nuevo chat')).click()")
        out["open_ms"] = await pg.evaluate(_UNTIL, [".mxrows .mxrow", 50])
        out["first"] = await pg.evaluate("""() => ({
            title: (document.querySelector('.mxnewhd b') || {}).textContent, rows: document.querySelectorAll('.mxrows .mxrow').length,
            head: (document.querySelector('.mxsech') || {}).textContent, sub: (document.querySelector('.mxrows .mxrow .mxr2 p') || {}).textContent,
            marks: document.querySelectorAll('.mxrows .mxrow')[0].querySelectorAll('.mxr2 svg').length,
            group: (document.querySelector('.mxnewgrp') || {}).textContent, more: !!document.querySelector('.mxrows .mxmore'),
            rest: (document.querySelector('.mxnewrest') || {}).textContent, label: document.querySelector('.mxsearch input').getAttribute('aria-label'),
            small: [...document.querySelectorAll('.mxnewhd button, .mxnewgrp, .mxrows button')].filter(b => b.getBoundingClientRect().height < 44).map(b => b.className),
            wide: document.documentElement.scrollWidth > window.innerWidth})""")
        if os.environ.get("ZAELAR_SHOTS"):
            await pg.screenshot(path=os.path.join(os.environ["ZAELAR_SHOTS"], f"newchat-{width}.png"))
        await pg.evaluate("""() => { window.__paints = 0;
            new MutationObserver(() => { window.__paints++; }).observe(document.querySelector('.mxrows'), {childList: true}); }""")
        await pg.evaluate("""async () => { const i = document.querySelector('.mxsearch input'); i.focus();
            for (const ch of 'ferrer 0') { i.value += ch; i.dispatchEvent(new Event('input', {bubbles: true})); await new Promise(r => setTimeout(r, 30)); } }""")
        await pg.wait_for_timeout(320)
        out["search_ms"] = await pg.evaluate(_UNTIL, [".mxrows .mxrow", 25])
        out["paints"] = await pg.evaluate("() => new Promise(r => setTimeout(() => r(window.__paints), 0))")
        out["searched"] = await pg.evaluate("""() => ({names: [...document.querySelectorAll('.mxrows .mxrow b')].map(b => b.textContent),
            head: document.querySelector('.mxsech').textContent, value: document.querySelector('.mxsearch input').value})""")
        await pg.evaluate("() => document.querySelector('.mxnewrest').click()")
        await pg.evaluate("() => document.querySelector('.mxrows .mxrow').click()")
        await pg.wait_for_timeout(300)
        out["opened"] = {"header": await pg.evaluate("() => (document.querySelector('.thdname') || {}).textContent"),
                         "picker": data.load_db().get("picker"), "active": data.load_db().get("active_chat")}
        return out

    out, acts = _run(steps, width, height)
    assert not out["errors"], out["errors"]
    first = out["first"]
    assert first["title"] == "Nuevo chat" and first["rows"] == 50 and "1" in first["head"] and first["more"], first
    assert first["sub"].startswith("@w_handle") and first["marks"] == 1 and first["group"] == "Nuevo grupo", first
    assert first["rest"] == "12 más sin canal conectado" and first["label"], first
    assert not first["wide"] and not first["small"], f"no overflow, every control a thumb wide: {first}"
    searches = [p for n, p in acts if n == "show_view" and "search" in p]
    assert searches == [{"search": "ferrer 0"}], f"eight keys, one ask: {searches}"
    assert out["searched"]["value"] == "ferrer 0" and len(out["searched"]["names"]) == 25, out["searched"]
    assert all(n.startswith("Quinn Ferrer 0") for n in out["searched"]["names"]) and "25" in out["searched"]["head"]
    assert ("__connectors", {"platform": ""}) in acts, "the people he cannot write to now open the connectors"
    assert out["opened"]["header"].startswith("Quinn Ferrer 0") and out["opened"]["picker"] is None, out["opened"]
    assert [p for n, p in acts if n == "open"][0].keys() == {"_contactId"}
    with capsys.disabled():
        print(f"\nMEASURED (information for M6, not a bound) «Nuevo chat» at {width} px, 1,000 contacts: tap-to-paint {out['open_ms']:.0f} ms, search-to-paint {out['search_ms']:.0f} ms")
    assert out["paints"] == 1, f"a search's answer is painted ONCE: {out['paints']}"


@pytest.mark.parametrize("width, height", [(375, 812), (1180, 800)])
def test_a_new_group_is_the_people_ticked_created_by_the_declared_act(contacts, width, height):
    """«Nuevo grupo» from the face: two people ticked, a name, «Crear» — the real `create_group` through the server's
    contract, the people by their directory ids, one order on the group's queue, and the face is left."""
    async def steps(pg, acts=None, errors=None):
        await pg.evaluate("() => (document.querySelector('.mxfab') || [...document.querySelectorAll('.mxmark')].find(b => b.title === 'Nuevo chat')).click()")
        await pg.evaluate(_UNTIL, [".mxrows .mxrow", 50])
        await pg.evaluate("() => document.querySelector('.mxnewgrp').click()")
        await pg.wait_for_function("() => (document.querySelector('.mxnewhd b') || {}).textContent === 'Nuevo grupo'")
        await pg.evaluate("() => { const r = document.querySelectorAll('.mxrows .mxrow'); r[0].click(); }")
        await pg.evaluate("() => { const r = document.querySelectorAll('.mxrows .mxrow'); r[1].click(); }")
        await pg.evaluate("() => { const n = document.querySelector('.mxnewname'); n.value = 'Lighthouse trip'; n.dispatchEvent(new Event('input', {bubbles: true})); }")
        out = {"head": await pg.evaluate("""() => ({chips: [...document.querySelectorAll('.mxpickc')].map(c => c.textContent),
            where: document.querySelector('.mxnewplat').textContent, max: document.querySelector('.mxnewmax').textContent,
            ready: !document.querySelector('.mxnewgo').disabled,
            small: [...document.querySelectorAll('.mxnewtop button, .mxnewtop input, .mxnewhd button')].filter(b => b.getBoundingClientRect().height < 44).map(b => b.className),
            wide: document.documentElement.scrollWidth > window.innerWidth})""")}
        if os.environ.get("ZAELAR_SHOTS"):
            await pg.screenshot(path=os.path.join(os.environ["ZAELAR_SHOTS"], f"newgroup-{width}.png"))
        await pg.evaluate("() => document.querySelector('.mxnewgo').click()")
        await pg.wait_for_timeout(400)
        orders = data.load_db().get("pending_group") or []
        out["waiting"] = await pg.evaluate("() => [(document.querySelector('.mxnewgo') || {}).textContent, !!document.querySelector('.mxnewhd')]")
        # the platform's echo of that order, through the owner's real applier: he lands IN the new group
        from widgets.mensajeria import owner
        o = owner._Owner.__new__(owner._Owner)
        o._chats_sub = object()
        o._drain = lambda sub: [{"platform": "telegram", "chats": [{"chatId": "-100777", "name": "Lighthouse trip", "kind": "group",
                                                                    "ts": 2_000_000_000, "ref": orders[0]["ref"]}]}]
        o._apply_chats()
        await pg.evaluate("() => window.__draw()")
        await pg.wait_for_timeout(200)
        out["after"] = {"picker": data.load_db().get("picker"), "orders": orders, "active": data.load_db().get("active_chat"),
                        "face": await pg.evaluate("() => !!document.querySelector('.mxnewhd')"),
                        "header": await pg.evaluate("() => (document.querySelector('.thdname') || {}).textContent"),
                        "composer": await pg.evaluate("() => !!document.querySelector('.mxcmp textarea, .mxpill textarea')")}
        return out

    out, acts = _run(steps, width, height)
    assert not out["errors"], out["errors"]
    head = out["head"]
    assert head["chips"] == ["Quinn Ferrer 000", "Tavi Roca 001"] and "Telegram" in head["where"] and head["ready"], head
    assert head["max"].startswith("3 de 200") and not head["small"] and not head["wide"], head
    assert ("create_group", {"platform": "telegram", "name": "Lighthouse trip", "members": ["c0", "c1"], "_open": True}) in acts
    assert out["waiting"] == ["Creando el grupo…", True], "asked of the platform: he waits on the face"
    (order,) = out["after"]["orders"]
    assert order["name"] == "Lighthouse trip" and [m["to"] for m in order["members"]] == ["@w_handle000", "@w_handle001"]
    after = out["after"]
    assert after["picker"] is None and not after["face"] and str(after["active"]["chatId"]) == "-100777", after
    assert after["header"] == "Lighthouse trip" and after["composer"], f"he is IN the new group, its composer ready: {after}"
