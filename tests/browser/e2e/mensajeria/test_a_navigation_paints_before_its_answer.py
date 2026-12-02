"""A navigation is on screen before its answer, and the answer is what stays (V2-955 M6).

The real card at phone width, its acts through the server's own contract and the real `data.apply_action` as his
hand — and the ANSWER HELD BACK by the test, so what is on screen with zero answers received is what the page painted
by itself. The host here only carries the act and hands its answer back, as the desktop's does: it paints nothing.
The page's clock is the test's (paused, moved by hand), so no time is waited and none is measured.
What is pinned: a tap on a row shows that conversation's place at once (what the page last showed of it, or its
header), with a loading line only once the answer is slower than the declared value — never on a fast answer; back
shows the list at once; the acts travel one at a time in his order and one he superseded is never sent, so the screen
and the server end on the same place; a refusal, a disagreeing answer and an answer that never comes each leave him
where the server says, with the reason, and nothing is asked again by itself; and an answer never paints over a view the page holds that is later than it
(a message that came in while the act was on its road stays on screen). Invented people.
"""
from __future__ import annotations

import asyncio
import time

import pytest
from tests.browser import widget_client

from connectors.messaging import store as msgstore
from widgets import store as wstore
from widgets.mensajeria import data

TG, PERSON, OTHER, GROUP = "telegram", "7001", "7002", "-1007003"
_HTML = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>body{margin:0}#host{width:100%}</style></head><body><div id="host"></div></body></html>"""
_BOOT = """async view => {
  const host = document.getElementById('host');
  window.__ctx = {top(){}, openConnector(){}, state: async () => {}, action: (n, p) => window.__act(n, p || {})};
  window.__loading = 0;                                       // every loading line ever put on screen, counted
  new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => {
    if (n.nodeType === 1 && (n.matches('.mxnone') ? [n] : [...n.querySelectorAll('.mxnone')]).some(x => x.textContent.includes('Abriendo'))) window.__loading++; })))
    .observe(host, {childList: true, subtree: true});
  window.render(host, view, window.__ctx);
}"""
_ROW = "n => [...document.querySelectorAll('.mxrows .mxrow')].find(r => (r.querySelector('b') || {}).textContent === n).click()"
_SEEN = """() => ({open: !!document.querySelector('.hb-msg.open'), name: (document.querySelector('.thdname') || {}).textContent || '',
  bubbles: document.querySelectorAll('.mxmsgs .mxb').length, line: (document.querySelector('.mxnone') || {}).textContent || '',
  loading: window.__loading, sheet: (document.querySelector('.gisheet .giq') || {}).textContent || ''})"""


@pytest.fixture
def chats(tmp_path, monkeypatch):
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    db = data.load_db()
    db.setdefault("platforms", {})[TG] = {"status": "connected"}
    wstore.save("mensajeria", db)
    now = time.time()
    msgstore.add_chats(TG, {"chats": [{"chatId": PERSON, "name": "w_Tavi Roca", "kind": "person", "ts": now, "preview": "hola"},
                                      {"chatId": OTHER, "name": "w_Quinn Ferrer", "kind": "person", "ts": now - 5, "preview": "vale"},
                                      {"chatId": GROUP, "name": "w_Lighthouse trip", "kind": "group", "ts": now - 9, "preview": "plans"}],
                            "before": None})
    for cid, who in ((PERSON, "w_Tavi Roca"), (OTHER, "w_Quinn Ferrer")):
        msgstore.add_history(TG, cid, [{"id": f"{cid}m{i}", "dir": "in", "from": who, "body": f"w_line {i}", "ts": now - 90 + i}
                                       for i in range(6)], name=who)
    msgstore.add_history(TG, GROUP, [{"id": "g1", "dir": "in", "from": "w_Quinn Ferrer", "body": "w_plans", "ts": now - 9}],
                         name="w_Lighthouse trip", is_group=True)


def _hand(name, payload):
    from connectors import exit as door
    from widgets import contract, field_types
    from widgets.messages.outbound import lane
    payload = field_types.coerce("mensajeria", name, contract.fold_aliases("mensajeria", name, payload or {}))
    refused = contract.guard("mensajeria", name, payload)        # the server's own door
    if refused is not None:
        return refused
    token = lane._lane.set(door.HAND)
    try:
        return _served(data.apply_action(name, payload))
    finally:
        lane._lane.reset(token)


def _served(view):
    """As the server hands a view out: with the revision it was built at (`server_api`, data read and act alike)."""
    from widgets import state
    return {**view, "_rev": state.revision_of("mensajeria")}


def _play(scene):
    """Run `scene(pg, road)` on the mounted card. `road.sent` is every act that left the page, in order; an act waits
    on the road until `road.answer()` lets the oldest reach the server (optionally as another act: what the server
    did instead) — or never, when the scene does not call it."""
    class Road:
        def __init__(self):
            self.sent, self.waiting, self.returning = [], [], None

        async def act(self, name, payload):
            self.sent.append((name, {k: v for k, v in payload.items() if k != "q"}))
            fut = asyncio.get_event_loop().create_future()
            self.waiting.append(fut)
            name, payload = await fut or (name, payload)
            res = _hand(name, payload)                   # the server did it; its answer may still be on the way back
            if self.returning is not None:
                await self.returning
            return res

        async def answer(self, pg, instead=None):
            self.waiting.pop(0).set_result(instead)
            for _ in range(3):
                await pg.clock.run_for(5)

    async def go():
        from playwright.async_api import async_playwright
        async with async_playwright() as pw:
            b = await pw.chromium.launch(headless=True, args=["--no-sandbox"])
            pg = await b.new_page(viewport={"width": 375, "height": 812})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            await pg.clock.install(time=0)

            async def _page(route):
                await route.fulfill(status=200, content_type="text/html", body=_HTML)
            await pg.route("http://zaelar.test/", _page)
            await pg.goto("http://zaelar.test/")
            await pg.clock.pause_at(1000)
            await widget_client.mount(pg, "mensajeria")
            road = Road()
            await pg.expose_function("__act", road.act)
            await pg.evaluate(_BOOT, _served(data.view_data()))
            await pg.clock.run_for(5)
            out = await scene(pg, road)
            await b.close()
            assert not errors, errors
            return out
    return asyncio.run(go())


async def _tap(pg, name):
    await pg.evaluate(_ROW, name)
    await pg.clock.run_for(5)


async def _back(pg):
    await pg.evaluate("() => document.querySelector('.mxback').click()")
    await pg.clock.run_for(5)


def test_a_conversation_is_on_screen_before_its_answer_and_loading_is_said_only_when_slow(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")
        at_once = await pg.evaluate(_SEEN)
        await pg.clock.run_for(130)
        slow = await pg.evaluate(_SEEN)
        await road.answer(pg)
        return at_once, slow, await pg.evaluate(_SEEN), list(road.sent)
    at_once, slow, answered, sent = _play(scene)
    assert at_once["open"] and at_once["name"] == "w_Tavi Roca", f"his conversation's place with no answer yet: {at_once}"
    assert at_once["line"] == "" and at_once["loading"] == 0, "no loading line in the first instants"
    assert "Abriendo" in slow["line"], f"a slow answer is said: {slow}"
    assert answered["bubbles"] == 6 and answered["line"] == "", f"the answer is painted by the card itself: {answered}"
    assert sent == [("open", {"platform": TG, "chatId": PERSON})]


def test_a_fast_answer_never_shows_a_loading_line(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")
        await road.answer(pg)
        await pg.clock.run_for(500)
        return await pg.evaluate(_SEEN)
    seen = _play(scene)
    assert seen["bubbles"] == 6 and seen["loading"] == 0, f"zero loading paints on a fast answer: {seen}"


def test_back_shows_the_list_at_once_and_a_seen_conversation_reopens_with_what_it_showed(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")
        await road.answer(pg)
        await _back(pg)
        back = await pg.evaluate(_SEEN)
        rows = await pg.evaluate("() => document.querySelectorAll('.mxrows .mxrow').length")
        await road.answer(pg)
        settled = await pg.evaluate(_SEEN)
        await _tap(pg, "w_Tavi Roca")
        again = await pg.evaluate(_SEEN)
        await road.answer(pg)
        return back, rows, settled, again
    back, rows, settled, again = _play(scene)
    assert not back["open"] and rows == 3, f"the list, with the close still on its road: {back}"
    assert not settled["open"]
    assert again["open"] and again["bubbles"] == 6 and again["loading"] == 0, f"what this page last showed of it, at once: {again}"


def test_his_taps_reach_the_server_in_his_order_and_the_screen_ends_where_the_server_is(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")                      # on the road, held
        await _back(pg)                                    # waits its turn
        mid = await pg.evaluate(_SEEN)
        await _tap(pg, "w_Quinn Ferrer")                   # supersedes the back that never left
        on_road = len(road.sent)
        await road.answer(pg)                              # the first answer lands: his place is still the later one
        between = await pg.evaluate(_SEEN)
        await road.answer(pg)
        return mid, on_road, between, await pg.evaluate(_SEEN), list(road.sent)
    mid, on_road, between, end, sent = _play(scene)
    assert not mid["open"], "back is painted while the open before it is still on the road"
    assert on_road == 1, "one act on the road at a time"
    assert between["name"] == "w_Quinn Ferrer", f"an older answer does not undo the place he asked for after: {between}"
    assert [s[1].get("chatId") for s in sent] == [PERSON, OTHER] and [s[0] for s in sent] == ["open", "open"], f"the back he superseded was never sent: {sent}"
    assert end["name"] == "w_Quinn Ferrer" and end["bubbles"] == 6
    assert (data.load_db().get("active_chat") or {}).get("chatId") == OTHER, "the server is where the screen is"


def test_a_refused_navigation_leaves_him_where_the_server_says_with_the_reason(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")
        await road.answer(pg, instead=("open", {"platform": TG, "chatId": "70099"}))   # the chat is gone on the server
        return await pg.evaluate(_SEEN)
    seen = _play(scene)
    assert not seen["open"], f"never left in a painted place that does not exist: {seen}"
    assert "no tengo esa conversación" in seen["sheet"], f"the server's reason is shown: {seen}"


def test_an_answer_that_disagrees_is_the_one_painted(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")
        await road.answer(pg, instead=("open", {"platform": TG, "chatId": OTHER}))     # the server opened another
        return await pg.evaluate(_SEEN)
    seen = _play(scene)
    assert seen["name"] == "w_Quinn Ferrer" and seen["sheet"] == "", f"he is where the server is: {seen}"


def test_an_answer_that_never_comes_ends_said_and_nothing_is_asked_again(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")
        await pg.clock.run_for(9000)
        waiting = await pg.evaluate(_SEEN)
        await pg.clock.run_for(1100)
        return waiting, await pg.evaluate(_SEEN), len(road.sent)
    waiting, ended, sent = _play(scene)
    assert waiting["open"] and waiting["sheet"] == ""
    assert not ended["open"] and "No hay conexión con tu agente" in ended["sheet"], f"back on the last view the server gave, said: {ended}"
    assert sent == 1, "nothing is asked again by itself"


def test_an_answer_never_paints_over_a_later_view_the_page_already_holds(chats):
    async def scene(pg, road):
        await _tap(pg, "w_Tavi Roca")
        road.returning = asyncio.get_event_loop().create_future()      # the answer is built, and held on its way back
        road.waiting.pop(0).set_result(None)
        await pg.clock.run_for(5)
        msgstore.add_history(TG, PERSON, [{"id": "late1", "dir": "in", "from": "w_Tavi Roca", "body": "w_just now", "ts": time.time()}])
        await pg.evaluate("v => window.render(document.getElementById('host'), v, window.__ctx)", _served(data.view_data()))   # the host's own paint
        await pg.clock.run_for(5)
        pushed = await pg.evaluate(_SEEN)
        road.returning.set_result(None)                                # the older answer lands after it
        for _ in range(3):
            await pg.clock.run_for(5)
        return pushed, await pg.evaluate(_SEEN)
    pushed, after = _play(scene)
    assert pushed["bubbles"] == 7, f"the message that came in is painted by the host: {pushed}"
    assert after["bubbles"] == 7 and after["name"] == "w_Tavi Roca", f"the older answer did not take it off the screen: {after}"
