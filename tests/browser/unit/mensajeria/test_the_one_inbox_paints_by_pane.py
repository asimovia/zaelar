"""The one inbox and its conversation PAINT, by pane, the way the operator approved them (V2-955 M3, mockups v3).

Rendered in a real browser from the card's own client, at a phone's width and at a desktop card's:
  · one list of every chat platform, newest first; the views and the brand marks filter it and say so to the card
    with the act the voice takes (`show_view {platform, kind}`);
  · a tap on a row paints its conversation AT ONCE (before the card answers) and asks the card to open it;
  · a person on two platforms reads as one thread, each message with its platform's mark; the composer's route chip
    offers only her platforms and the send names the chat it goes to;
  · the acts of a message live in its menu, never a row of buttons under every bubble;
  · a phone shows one pane at a time, a card at least 720 px wide shows the list and the conversation side by side;
  · typing never repaints the conversation.
"""
from __future__ import annotations

import time

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

from tests.browser import widget_client

NOW = time.time()
WA, TG = "34600111222@s.whatsapp.net", "7770001"


def _conv(key, name, plats, ts, preview, kind="person", unread=0, forMe=False, last="whatsapp"):
    chats = [{"platform": p, "chatId": WA if p == "whatsapp" else TG} for p in plats]
    return {"key": key, "kind": kind, "name": name, "chats": chats, "platforms": plats, "unread": unread, "forMe": forMe,
            "ts": ts, "muted": False, "last": {"platform": last, "chatId": WA if last == "whatsapp" else TG, "ts": ts,
                                               "preview": preview, "fromMe": False, "mediaType": ""}}


INBOX = [_conv("p:odile", "Odile Varga", ["telegram", "whatsapp"], NOW - 60, "¿a las 7?", unread=2, forMe=True),
         _conv("c:telegram|g", "Viaje Lisboa", ["telegram"], NOW - 600, "vuelos", kind="group", unread=1, last="telegram"),
         _conv("c:whatsapp|t", "Taller Bici", ["whatsapp"], NOW - 9000, "Ya está lista")]
BASE = {"platforms": {p: {"status": "connected"} for p in ("whatsapp", "telegram")}, "items": [], "chats": [],
        "inbox": INBOX, "abilities": {"whatsapp": {"unsend": True}, "telegram": {}}, "drafts": {}, "outbox": []}
OPEN = {**BASE, "active_chat": {"platform": "whatsapp", "chatId": WA},
        "active_items": [{"messageId": "t1", "platform": "telegram", "dir": "in", "from": "Odile", "body": "el plano", "ts": NOW - 900},
                         {"messageId": "w1", "platform": "whatsapp", "dir": "in", "from": "Odile", "body": "¿a las 7?", "ts": NOW - 60},
                         {"messageId": "w2", "platform": "whatsapp", "dir": "out", "from": "Tú", "body": "vale", "ts": NOW - 30}],
        "thread_meta": {"key": "p:odile", "name": "Odile Varga", "platforms": ["telegram", "whatsapp"],
                        "chats": [{"platform": "whatsapp", "chatId": WA}, {"platform": "telegram", "chatId": TG}],
                        "reply_by": {"platform": "whatsapp", "chatId": WA}}}


@pytest.fixture(scope="module")
def browser():
    with widget_client.serve() as port, sync_playwright() as pw:
        b = pw.chromium.launch()
        yield b, f"http://127.0.0.1:{port}"
        b.close()


def _mount(browser, data, width=375, answer=None):
    b, origin = browser
    pg = b.new_page(viewport={"width": width, "height": 760})
    pg.goto(f"{origin}/widgets/mensajeria/")
    pg.set_content("<div id='w' style='width:100vw;height:100vh'></div>")
    pg.evaluate("""async ([src, data, answer]) => {
        window.__calls = []; const mod = await import(src); const root = document.getElementById('w');
        window.__ctx = {action: (n, p) => { window.__calls.push([n, p || {}]);
                          if(answer && n === 'open') setTimeout(() => mod.render(root, answer, window.__ctx), 200);
                          return Promise.resolve({ok: true}); },
                        top: () => {}, openConnector: () => {}, state: () => Promise.resolve(), lang: 'es'};
        window.__mod = mod; mod.render(root, data, window.__ctx); }""", [f"{origin}/widgets/mensajeria/widget.js", data, answer])
    return pg


def _calls(pg, name):
    return [p for n, p in pg.evaluate("window.__calls") if n == name]


def test_one_list_newest_first_and_the_filters_are_the_declared_act(browser):
    pg = _mount(browser, BASE)
    assert pg.locator(".mxrow b").all_inner_texts() == ["Odile Varga", "Viaje Lisboa", "Taller Bici"]
    pg.locator(".mxtab", has_text="Para ti").click()
    assert pg.locator(".mxrow b").all_inner_texts() == ["Odile Varga"]
    assert _calls(pg, "show_view")[-1] == {"platform": "all", "kind": "for_you"}
    pg.locator(".mxtab", has_text="Todos").click()
    pg.locator(".mxmark[aria-label='Telegram']").click()
    assert pg.locator(".mxrow b").all_inner_texts() == ["Odile Varga", "Viaje Lisboa"]
    assert pg.locator(".mxmark[aria-label='Telegram']").get_attribute("aria-pressed") == "true"
    assert _calls(pg, "show_view")[-1]["platform"] == "telegram"
    pg.close()


def test_a_tap_paints_the_conversation_before_the_card_answers(browser):
    pg = _mount(browser, BASE, answer=OPEN)
    pg.locator(".mxrow", has_text="Odile Varga").click()
    assert pg.locator(".mxthread .mxhd b").inner_text() == "Odile Varga", "the tap painted nothing of its own"
    assert pg.locator(".mxlist").is_hidden(), "a phone shows one pane at a time"
    assert _calls(pg, "open") == [{"platform": "whatsapp", "chatId": WA}]
    pg.wait_for_selector(".mxb.out")
    pg.close()


def test_her_two_platforms_are_one_thread_and_the_reply_names_its_chat(browser):
    pg = _mount(browser, OPEN)
    marks = pg.evaluate("[...document.querySelectorAll('.mxb')].map(b => !!b.querySelector('.m svg.mxbr'))")
    assert marks == [True, True, True], "each message of a person on two platforms wears its platform's mark"
    assert pg.locator(".mxb .tact, .mxb button").count() == 0, "a row of buttons under the bubbles came back"
    pg.locator(".mxvia").click()
    assert sorted(pg.locator(".mxpop .mxmi").all_inner_texts()) == ["Telegram", "WhatsApp"]
    pg.locator(".mxpop .mxmi", has_text="Telegram").click()
    assert _calls(pg, "open")[-1] == {"platform": "telegram", "chatId": TG}, "the route is the chat the card opens"
    # the card answers with her Telegram chat open: the same thread, the route on Telegram
    pg.evaluate("""data => window.__mod.render(document.getElementById('w'), data, window.__ctx)""",
                {**OPEN, "active_chat": {"platform": "telegram", "chatId": TG}})
    box = pg.locator(".mxpill textarea")
    box.fill("salgo ya")
    pg.locator(".mxgo").click()
    sent = _calls(pg, "send_draft")[-1]
    assert sent["chat"] == {"platform": "telegram", "chatId": TG} and sent["text"] == "salgo ya" and sent["ref"]
    pg.close()


def test_a_message_acts_by_its_menu(browser):
    pg = _mount(browser, OPEN)
    pg.locator(".mxb.out").click(button="right")
    items = pg.locator(".mxpop .mxmi").all_inner_texts()
    assert "Responder" in items and "Copiar" in items and any("Eliminar en WhatsApp" in i for i in items), items
    pg.locator(".mxpop .mxmi", has_text="Eliminar en WhatsApp").click()
    assert _calls(pg, "unsend") == [{"messageId": "whatsapp|34600111222@s.whatsapp.net|w2"}]   # the stable id (V2-965)
    pg.close()


def test_a_wide_card_shows_both_panes_and_typing_never_repaints_the_thread(browser):
    pg = _mount(browser, OPEN, width=1040)
    assert pg.locator(".mxlist").is_visible() and pg.locator(".mxthread .mxhd").is_visible()
    pg.evaluate("window.__first = document.querySelector('.mxb'); window.__box = document.querySelector('.mxpill textarea')")
    pg.locator(".mxpill textarea").type("hola")
    # the draft's autosave comes back as a push of the same conversation: nothing he sees may move
    pg.evaluate("""data => window.__mod.render(document.getElementById('w'), {...data, drafts: {['c:whatsapp:' + data.active_chat.chatId]: {text: 'hola'}}},
                                              window.__ctx)""", OPEN)
    assert pg.evaluate("document.querySelector('.mxb') === window.__first"), "a push repainted the conversation"
    assert pg.evaluate("document.querySelector('.mxpill textarea') === window.__box"), "a push rebuilt the composer"
    assert pg.locator(".mxpill textarea").input_value() == "hola"
    pg.close()


def test_the_mail_stays_one_tap_away_with_its_count_until_it_is_its_own_card(browser):
    """V2-955 M3, temporary until M2: mail is off the chats' list, so its mark carries the count of mail addressed to
    him (today's triage) and opens today's mail client."""
    data = {**BASE, "platforms": {**BASE["platforms"], "email": {"status": "connected"}},
            "items": [{"n": 1, "platform": "email", "chatId": "a@b.co", "from": "Ana", "subject": "Factura",
                       "body": "x", "highlight": True}]}
    pg = _mount(browser, data)
    mark = pg.locator(".mxmark[data-plat=email]")
    assert mark.locator(".mxcount").inner_text() == "1"
    assert pg.locator(".mxrow", has_text="Ana").count() == 0, "a mail is never a row of the chats' list"
    mark.click()
    assert _calls(pg, "show_view")[-1] == {"platform": "email"}
    pg.close()


def test_at_a_phones_width_the_views_are_in_sight_and_nothing_leaves_the_card(browser):
    """At 375 px the views get their own row (the pinned marks never hide «Para ti» or «No leídos»), and the send
    button sits inside the card, not clipped at its right edge."""
    pg = _mount(browser, BASE)
    pinned = pg.locator(".mxright").bounding_box()
    for name in ("Todos", "Para ti", "No leídos"):
        box = pg.locator(".mxtab", has_text=name).bounding_box()
        beside = box["y"] < pinned["y"] + pinned["height"]          # on the row of the pinned marks
        assert box["x"] >= 0 and box["x"] + box["width"] <= (pinned["x"] if beside else 375), (name, box, pinned)
    pg.close()
    pg = _mount(browser, OPEN)
    go = pg.locator(".mxgo").bounding_box()
    assert go["x"] + go["width"] <= 375, f"the send button leaves the card: {go}"
    pg.close()
