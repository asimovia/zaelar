# V2-876 P-20…P-23 — the music card on the phone, measured at 393x852 (iPhone 15/16/17) inside the phone shell's own
# geometry (Deck.js: a 48 px head, the scroller padding its child 12/12/40, the dock under it). The audit
# (TMP/phone-audit 66-69b) found up to FOUR strips at the foot (mini-player + the card's tabs + the pips + the dock),
# a 16:9 thumbnail letterboxed in a square frame, the embed's own pause glyph and logo over the art, «Unknown artist»,
# the «Up next» sheet half over the art and the Search tab prefilled with the playing query saying «Nothing for…».
# Every claim here is geometry or a rendered string, so it is asserted on a rendered document. The last test pins the
# desktop arrangements: the phone pass must not move one desktop pixel of layout.
from __future__ import annotations

import pathlib
import socket
import subprocess
import sys

import pytest
from tests.waiting import port_listening

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
W, H = 393, 852

# YouTube's guaranteed thumbnail: a 16:9 picture with black bars baked into a 4:3 file.
_BARRED_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' width='480' height='360'><rect width='480' height='360' "
               "fill='black'/><rect y='45' width='480' height='270' fill='#c06'/></svg>")
_ART = "https://i.ytimg.com/vi/VID00000001/hqdefault.jpg"

_SHELL = """<meta name='viewport' content='width=device-width,initial-scale=1'>
<style>body{margin:0}.zm-card{position:absolute;inset:0;bottom:110px;display:flex;flex-direction:column}
.zm-head{height:48px;flex:0 0 auto}.zm-scroll{flex:1 1 auto;min-height:0;overflow:auto;display:flex;flex-direction:column}
.zm-scroll > *{padding:12px 12px 40px;margin-block:0;min-height:100%;box-sizing:border-box}
.zm-dock{position:fixed;left:0;right:0;bottom:0;height:110px}</style>
<div class='zm-card'><div class='zm-head'></div><div class='zm-scroll'><div id='w'></div></div></div>
<div class='zm-dock'></div>"""

_DESK = """<style>body{margin:0}.hb-win{position:fixed;left:20px;top:20px;display:flex;flex-direction:column;
padding:30px 16px 16px;overflow:hidden;box-sizing:border-box;background:#fff}
.hb-scroll{flex:1 1 auto;min-height:0;overflow:auto}</style>"""


def _t(title, artist="", art="", **kw):
    d = {"title": title, "artist": artist, "album": "", "art": art, "query": f"{title} {artist}".strip(), "uri": ""}
    d.update(kw)
    return d


RECENT = [_t("Relaxing Jazz Piano Radio - 24/7 Live Stream - Slow Jazz Music for Work", "Cafe Music BGM", _ART),
          _t("Music For Work & Study", "Lofi", _ART), _t("Bossa Nova Morning", "Cafe", _ART),
          _t("Night Jazz", "Smooth", _ART)]


def _data(**over):
    d = {"connected": False, "mode": "youtube", "now_playing": None, "local": {}, "playlists": [],
         "recent": RECENT, "top": [], "fav_current": False,
         "yt": {"videoId": "VID00000001", "title": RECENT[0]["title"], "artist": "", "paused": False,
                "cmd_seq": 1, "art": _ART, "volume": 70},
         "modes": {"shuffle": False, "repeat": "off", "supported": True}, "volume": {"level": 70, "muted": False},
         "queue": {"items": RECENT[1:], "editable": True, "source": "youtube"},
         # what the agent's own play request leaves in the store (browse.after_play)
         "browse": {"search": {"query": "relaxing jazz", "candidates": [], "chosen": "youtube:track:x"}},
         "view": {"kind": "now", "id": ""}}
    d.update(over)
    return d


@pytest.fixture(scope="module")
def _browser():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_listening(port)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            b._hb_port = port
            yield b
            b.close()
    finally:
        srv.terminate()


def _open(browser, phone=True):
    ctx = browser.new_context(viewport={"width": W, "height": H} if phone else {"width": 1400, "height": 1000},
                              has_touch=phone, is_mobile=phone)
    page = ctx.new_page()
    page.route("https://i.ytimg.com/**", lambda r: r.fulfill(status=200, content_type="image/svg+xml", body=_BARRED_SVG))
    page.route("https://www.youtube-nocookie.com/**", lambda r: r.fulfill(status=200, content_type="text/html",
                                                                       body="<body></body>"))
    page._hb_port = browser._hb_port
    return page


def _mount(page, data, desk=None):
    port = page._hb_port
    page.goto(f"http://127.0.0.1:{port}/widgets/musica/")
    if desk:
        w, h = desk
        page.set_content(f"{_DESK}<div class='hb-win' style='width:{w}px;height:{h}px'>"
                         f"<div class='hb-scroll'><div id='w'></div></div></div>")
    else:
        page.set_content(_SHELL)
    page.evaluate(
        """async ([src, data]) => {
             window.__calls = [];
             const mod = await import(src);
             window.__ctx = {action: (n, p) => { window.__calls.push([n, p || {}]); return Promise.resolve({ok: true}); },
                             openConnector: () => {}, running: true};
             mod.render(document.getElementById('w'), data, window.__ctx);
           }""", [f"http://127.0.0.1:{port}/widgets/musica/widget.js", data])
    page.wait_for_timeout(350)     # the 250 ms tick that lays the embed over its slot


@pytest.fixture()
def phone(_browser):
    page = _open(_browser)
    yield page
    page.context.close()


# ── rule 1: one bar at the bottom, and it is the shell's ─────────────────────────────────────────────────────

@pytest.mark.parametrize("view", ["library", "search", "collection", "now", "queue"])
def test_the_card_draws_no_bar_at_its_foot_and_its_tabs_sit_on_top(phone, view):
    _mount(phone, _data(view={"kind": view, "id": ""}))
    geo = phone.evaluate("""() => {
        const sc = document.querySelector('.hb-mus2-scroll').getBoundingClientRect();
        const tabs = document.querySelector('.hb-mus2-ptabs').getBoundingClientRect();
        // every piece of the card that is not the scrolling content must sit ABOVE it — nothing at the foot
        const below = [...document.querySelectorAll('.hb-mus2 > *, .hb-mus2-main > *, .hb-mus2-body > *')]
          .filter(e => !e.matches('.hb-mus2-body, .hb-mus2-main, .hb-mus2-scroll, .hb-mus2-mini'))
          .filter(e => e.getBoundingClientRect().height && e.getBoundingClientRect().top >= sc.bottom - 1)
          .map(e => e.className);
        return {tabsBottom: tabs.bottom, scTop: sc.top, below, n: document.querySelectorAll('[role=tablist]').length,
                old: document.querySelectorAll('.hb-mus2-bnav, .hb-mus2-bar').length};
    }""")
    assert geo["old"] == 0, "no bottom navigation, no desktop bar on the phone"
    assert geo["below"] == [], f"{view}: something stacks under the content: {geo['below']}"
    assert geo["tabsBottom"] <= geo["scTop"] + 1, "the four destinations are segmented tabs ABOVE the content"
    labels = phone.eval_on_selector_all(".hb-mus2-psegb > span", "els => els.map(e => e.textContent)")
    assert labels == ["Inicio", "Buscar", "Tu música", "Sonando"]


def _player_plays(pg):
    """The page player SAYS it plays (INI-042 #53): the faces read its word, never the order."""
    pg.evaluate("() => window.postMessage(JSON.stringify({event: 'infoDelivery', id: 'hb-musica', "
                "info: {playerState: 1, muted: false, volume: 70}}), '*')")
    pg.wait_for_timeout(200)


@pytest.mark.parametrize("view", ["library", "search", "collection", "queue"])
def test_the_mini_player_is_one_row_at_the_foot_while_something_sounds(phone, view):
    """As every music app has it (the operator, 2026-11-26): while a song sounds and the face is not the player, ONE
    row at the card's foot — the song (a tap opens the player) and previous · play/pause · next, each 44 pt — under
    the content, never in the tab row. On the player itself, and with nothing sounding, there is no row."""
    _mount(phone, _data(view={"kind": view, "id": ""}))
    _player_plays(phone)
    geo = phone.evaluate("""() => {
        const m = document.querySelector('.hb-mus2-mini'); if (!m) return null;
        const r = m.getBoundingClientRect(), sc = document.querySelector('.hb-mus2-scroll').getBoundingClientRect();
        const btns = [...m.querySelectorAll('.hb-mus2-barc button')].filter(b => b.getBoundingClientRect().width);
        return {top: r.top, h: r.height, scBottom: sc.bottom, right: r.right, vw: innerWidth,
                btns: btns.map(b => b.getAttribute('aria-label')),
                small: btns.filter(b => b.getBoundingClientRect().width < 44 || b.getBoundingClientRect().height < 44).length,
                title: m.querySelector('.hb-mus2-minit').textContent, rows: document.querySelectorAll('.hb-mus2-mini').length};
    }""")
    assert geo is not None and geo["rows"] == 1, f"{view}: no mini-player while a song sounds"
    assert geo["top"] >= geo["scBottom"] - 1 and geo["h"] <= 72 and geo["right"] <= geo["vw"] + 1
    assert geo["btns"] == ["Anterior", "Pausa", "Siguiente"] and geo["small"] == 0 and geo["title"]
    assert phone.query_selector(".hb-mus2-ptabs .hb-mus2-ptabpp, .hb-mus2-ptabs .hb-mus2-cbtn") is None
    assert phone.query_selector(".hb-mus2-psegb:last-child .hb-mus2-eq") is not None, "«Now Playing» says it sounds"
    phone.click(".hb-mus2-mini .hb-mus2-cbtn.main")
    assert phone.evaluate("() => window.__calls.map(c => c[0])")[-1] == "pause"
    phone.click(".hb-mus2-minimeta")
    assert phone.evaluate("() => window.__calls.slice(-1)[0]") == ["open_view", {"kind": "now"}]


def test_no_mini_player_on_the_player_itself_nor_with_nothing_sounding(phone):
    _mount(phone, _data(view={"kind": "now", "id": ""}))
    _player_plays(phone)
    assert phone.query_selector(".hb-mus2-mini") is None, "on the player itself it would say the same thing twice"
    _mount(phone, _data(yt={}, queue={"items": [], "editable": True, "source": "youtube"}, view={"kind": "library", "id": ""}))
    assert phone.query_selector(".hb-mus2-mini") is None, "nothing sounds: nothing at the foot"


# ── rule 2: 44 pt targets ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("view", ["library", "now"])
def test_tabs_and_transport_are_44_points(phone, view):
    _mount(phone, _data(view={"kind": view, "id": ""}))
    small = phone.evaluate("""() => [...document.querySelectorAll(
        '.hb-mus2-psegb, .hb-mus2-ptabpp, .hb-mus2-barc.big button, .hb-mus2-nowxb, .hb-mus2-nowacts button')]
        .filter(b => { const r = b.getBoundingClientRect(); return r.width < 44 || r.height < 44; })
        .map(b => b.className + ' ' + Math.round(b.getBoundingClientRect().width) + 'x'
                  + Math.round(b.getBoundingClientRect().height))""")
    assert small == [], small
    assert phone.evaluate("() => document.scrollingElement.scrollWidth <= innerWidth"), "no sideways scroll"


# ── rule 3: artwork never letterboxed; a missing artist is no line at all ────────────────────────────────────

def test_a_barred_thumbnail_is_cropped_to_its_picture_in_a_square(phone):
    _mount(phone, _data(view={"kind": "library", "id": ""}))
    imgs = phone.evaluate("""() => [...document.querySelectorAll('.hb-mus2-shelf .hb-mus2-art img')].map(i => {
        const f = i.parentElement.getBoundingClientRect(), r = i.getBoundingClientRect();
        // the bars are the top and bottom 12.5 % of the picture; cropped means they fall outside the frame
        return {lb: i.classList.contains('lb'), top: r.top + r.height * .125 <= f.top + .5,
                bottom: r.bottom - r.height * .125 >= f.bottom - .5}; })""")
    assert imgs and all(i["lb"] and i["top"] and i["bottom"] for i in imgs), imgs


def test_the_video_slot_is_the_square_cover_and_a_paused_embed_leaves_the_art(phone):
    """The operator, 2026-11-26: a square cover inside a wide black box is not a music app. The slot is square on the
    phone; the playing embed lies exactly over it and its 16:9 frame is as tall as the square, centred, so what shows
    is the middle square (the cover of a music upload) — no bars on any side."""
    _mount(phone, _data(view={"kind": "now", "id": ""}))
    _player_plays(phone)
    geo = phone.evaluate("""() => { const a = document.querySelector('.hb-mus2-nowart').getBoundingClientRect();
        const host = document.querySelector('.hb-mus2-audio'), v = host.getBoundingClientRect();
        const f = host.querySelector('.hb-mus2-frame').getBoundingClientRect();
        return {ar: a.width / a.height, vis: host.classList.contains('vis'),
                same: Math.abs(a.width - v.width) < 1 && Math.abs(a.height - v.height) < 1,
                fr: f.width / f.height, centred: Math.abs((f.left + f.right) / 2 - (a.left + a.right) / 2) < 1.5}; }""")
    assert abs(geo["ar"] - 1) < 0.02, f"the cover slot is square, not {geo['ar']:.2f}"
    assert geo["vis"] and geo["same"], "the playing embed lies exactly over the slot"
    assert abs(geo["fr"] - 16 / 9) < 0.03 and geo["centred"], f"the 16:9 player covers the square, centred: {geo}"
    d = _data(view={"kind": "now", "id": ""})
    d["yt"] = {**d["yt"], "paused": True}
    _mount(phone, d)
    assert not phone.evaluate("() => document.querySelector('.hb-mus2-audio').classList.contains('vis')"), \
        "paused, the embed's own pause glyph and logo must not paint over the art"
    assert phone.query_selector(".hb-mus2-nowart img") is not None


# ── the player FILLS the card: art on top, transport on the foot, no dead band under anything (2026-11-26) ──────

_FOOT = """() => { const q = s => { const e = document.querySelector(s); return e && e.getBoundingClientRect(); };
  const root = q('.hb-mus2-root'), tabs = q('.hb-mus2-ptabs'), art = q('.hb-mus2-nowart'), ctrl = q('.hb-mus2-barc.big'),
        info = q('.hb-mus2-nowinfo'), extra = q('.hb-mus2-nowxw'), seek = q('.hb-mus2-seekslot'), mini = q('.hb-mus2-mini');
  const r = o => o && [Math.round(o.top), Math.round(o.bottom), Math.round(o.width), Math.round(o.height)];
  return {root: r(root), tabs: r(tabs), art: r(art), ctrl: r(ctrl), info: r(info), extra: r(extra), seek: r(seek),
          mini: r(mini), vw: innerWidth}; }"""


@pytest.mark.parametrize("paused", [False, True])
def test_the_player_fills_the_card_with_the_transport_on_its_foot(phone, paused):
    d = _data(view={"kind": "now", "id": ""})
    d["yt"] = {**d["yt"], "paused": paused}
    _mount(phone, d)
    g = phone.evaluate(_FOOT)
    root_bottom = g["root"][1]
    assert root_bottom - g["ctrl"][1] <= 16, f"the transport rests on the card's foot, not in its middle: {g}"
    assert g["art"][0] - g["tabs"][1] <= 48, f"the cover starts right under the tabs: {g}"
    assert abs(g["art"][2] - g["art"][3]) <= 1 and g["art"][2] >= g["vw"] - 40, f"a square as wide as the card: {g}"
    order = [g["art"], g["info"], g["extra"], g["seek"], g["ctrl"]]
    assert all(a[1] <= b[0] + 1 for a, b in zip(order, order[1:])), f"art · song · row · scrubber · transport: {g}"


@pytest.mark.parametrize("view", ["search", "library"])
def test_the_mini_player_rests_on_the_cards_bottom_edge(phone, view):
    _mount(phone, _data(view={"kind": view, "id": ""}))
    g = phone.evaluate(_FOOT)
    assert g["mini"] and abs(g["mini"][1] - g["root"][1]) <= 1, f"no band under the mini-player: {g}"


def test_an_unknown_artist_prints_nothing_and_a_long_title_keeps_its_end(phone):
    _mount(phone, _data(view={"kind": "now", "id": ""}))
    assert phone.query_selector(".hb-mus2-nowa") is None
    text = phone.inner_text(".hb-mus2")
    assert "desconocido" not in text and "Unknown artist" not in text
    geo = phone.evaluate("""() => { const t = document.querySelector('.hb-mus2-nowt').getBoundingClientRect();
        const tail = document.querySelector('.hb-mus2-nowtt'), head = document.querySelector('.hb-mus2-nowth');
        return {tail: tail.textContent, inside: tail.getBoundingClientRect().right <= t.right + 1,
                cut: head.scrollWidth > head.clientWidth, lines: Math.round(t.height)}; }""")
    assert RECENT[0]["title"].endswith(geo["tail"]) and geo["tail"].strip(), geo
    assert geo["inside"] and geo["cut"], "the ellipsis is in the MIDDLE: the head is cut, the end stays on screen"


@pytest.mark.parametrize("title, tail", [
    ("Relaxing Jazz for Work and Study - Autumn Jazz & Chill", "Jazz & Chill"),       # by letters: «azz & Chill»
    ("Canción del mariachi con un título larguísimo", "larguísimo"),
    ("Bohemian Rhapsody (Remastered 2011)", "2011)"),
    ("Supercalifragilisticexpialidocious", "alidocious"),                             # one word: nowhere to break
])
def test_the_end_of_a_long_title_starts_at_a_word(phone, title, tail):
    """Measured on a phone (2026-11-16): the end that stays on screen was counted in letters, so it began inside a
    word and the title read as cut in half. It now starts at the nearest word; a single long word keeps the count."""
    d = _data(view={"kind": "now", "id": ""})
    d["recent"] = [dict(d["recent"][0], title=title)] + d["recent"][1:] if d.get("recent") else d.get("recent")
    d["yt"] = {**d["yt"], "title": title}
    _mount(phone, d)
    got = phone.evaluate("""() => ({tail: document.querySelector('.hb-mus2-nowtt').textContent,
                                    whole: document.querySelector('.hb-mus2-nowt').textContent})""")
    assert got["whole"] == title and got["tail"] == tail, got


# ── the queue, search and home ─────────────────────────────────────────────────────────────────────────────

def test_the_queue_is_a_page_not_a_sheet_over_the_art(phone):
    _mount(phone, _data(view={"kind": "queue", "id": ""}))
    assert phone.query_selector(".hb-mus2-qlayer") is None
    assert phone.query_selector(".hb-mus2-now") is None, "nothing half-covered under it"
    assert len(phone.query_selector_all(".hb-mus2-tr[data-idx]")) == 3
    phone.click(".hb-mus2-back")
    assert phone.evaluate("() => window.__calls.at(-1)") == ["open_view", {"kind": "now"}]


def test_search_never_opens_on_the_query_that_is_playing(phone):
    _mount(phone, _data(view={"kind": "search", "id": ""}))
    assert phone.input_value(".hb-mus2-sinp") == ""
    assert "Nada para" not in phone.inner_text(".hb-mus2-scroll")
    # a search he made himself, with results, stays as he left it
    d = _data(view={"kind": "search", "id": ""})
    d["browse"] = {"search": {"query": "bossa", "tracks": RECENT[2:3]}}
    _mount(phone, d)
    assert phone.input_value(".hb-mus2-sinp") == "bossa"


def test_continue_listening_hints_it_scrolls_and_shows_whole_titles(phone):
    _mount(phone, _data(view={"kind": "library", "id": ""}))
    geo = phone.evaluate("""() => { const s = document.querySelector('.hb-mus2-shelf'), c = getComputedStyle(s);
        const n = document.querySelector('.hb-mus2-shelf .hb-mus2-plname');
        return {scrolls: s.scrollWidth > s.clientWidth, mask: (c.maskImage || c.webkitMaskImage || '').includes('gradient'),
                peek: [...s.children].some(k => { const r = k.getBoundingClientRect();
                                                  return r.left < s.getBoundingClientRect().right && r.right > s.getBoundingClientRect().right; }),
                wrap: getComputedStyle(n).whiteSpace}; }""")
    assert geo["scrolls"] and geo["mask"] and geo["peek"], geo
    assert geo["wrap"] == "normal", "titles wrap to two lines instead of «/ork & Jazz Pian»"


# ── the desktop does not move ──────────────────────────────────────────────────────────────────────────────
# Geometry measured on origin/main (1431ca974) before the phone pass, with an artist and no art so the two rule-3
# fixes (no placeholder line, no baked bars) leave the boxes where they were.

_DESK_SNAPSHOT = {
    (1280, 900): {".hb-mus2-side": [36, 50, 200, 767], ".hb-mus2-headfix": [236, 50, 708, 47],
                  ".hb-mus2-nowart": [430, 221, 320, 320], ".hb-mus2-bar": [36, 817, 1248, 87]},
    (468, 540): {".hb-mus2-headfix": [36, 50, 436, 41], ".hb-mus2-nowart": [142, 105, 225, 225],
                 ".hb-mus2-bar": [36, 457, 436, 87]},
}


@pytest.mark.parametrize("size", list(_DESK_SNAPSHOT))
def test_the_desktop_layout_is_unchanged(_browser, size):
    page = _open(_browser, phone=False)
    d = _data(view={"kind": "now", "id": ""})
    d["yt"] = {**d["yt"], "artist": "Cafe Music BGM", "art": ""}
    _mount(page, d, desk=size)
    got = page.evaluate("""(sels) => Object.fromEntries(sels.map(s => { const e = document.querySelector(s);
        if(!e) return [s, null]; const r = e.getBoundingClientRect();
        return [s, [r.left, r.top, r.width, r.height].map(Math.round)]; }))""", list(_DESK_SNAPSHOT[size]))
    page.context.close()
    assert got == _DESK_SNAPSHOT[size]


# ── the card never pans sideways, and Search raises no keyboard (a phone session, 2026-11-26) ────────────────

_LONG = "Grandes Exitos Remasterizados Edicion Especial De Aniversario Con Canciones Ineditas"


def _found():
    """A search that came back full: songs, more artists than fit in a row, albums with names longer than a card."""
    return _data(yt={}, queue={"items": [], "editable": True, "source": "youtube"}, view={"kind": "search", "id": ""},
                 browse={"search": {"query": "w1", "tracks": [_t(f"{_LONG} {i}", "Artist", _ART) for i in range(6)],
                                    "artists": [{"id": f"a{i}", "name": f"Artist Number {i}", "art": _ART,
                                                 "source": "youtube"} for i in range(8)],
                                    "albums": [{"id": f"al{i}", "name": f"{_LONG} {i}", "artist": _LONG.replace(" ", "\u00a0"), "year": "2001",
                                                "art": _ART, "source": "youtube"} for i in range(6)]}})


_PAN = """() => {
  const sc = document.querySelector('.hb-mus2-scroll');
  const out = [...sc.querySelectorAll('*')].filter(e => !e.closest('.hb-mus2-faces, .hb-mus2-shelf, .hb-mus2-filters'))
    .filter(e => e.getBoundingClientRect().right > innerWidth + 1).map(e => e.className);
  sc.scrollLeft = 500;                       // a focus or a scrollIntoView does this; a finger cannot undo it
  const frame = ['.hb-mus2-root', '.hb-mus2', '.hb-mus2-body', '.hb-mus2-main'].map(s => {
    const e = document.querySelector(s); e.scrollLeft = 500; return e.scrollLeft; });
  return {wide: sc.scrollWidth - sc.clientWidth, out: out.slice(0, 5), panned: sc.scrollLeft, frame};
}"""


@pytest.mark.parametrize("kind", ["search", "album"])
def test_nothing_in_the_card_pans_sideways(phone, kind):
    data = _found()
    if kind == "album":
        data["view"] = {"kind": "album", "id": "al0"}
        data["browse"]["album"] = {"album": {"id": "al0", "name": _LONG, "artist": _LONG, "year": "2001", "art": _ART},
                                   "tracks": [_t(f"{_LONG} {i}", _LONG, _ART) for i in range(9)]}
    _mount(phone, data)
    geo = phone.evaluate(_PAN)
    assert geo["wide"] <= 0 and geo["out"] == [], f"{kind}: the content is wider than the card: {geo}"
    assert geo["panned"] == 0 and geo["frame"] == [0, 0, 0, 0], f"{kind}: the card took a sideways scroll: {geo}"


def test_opening_search_on_the_phone_raises_no_keyboard_and_a_desktop_card_is_ready_to_type(phone, _browser):
    """A focused field raises the phone's keyboard: Search opened by its tab — or by the agent while he speaks — does
    not take the focus there. A desktop card, where focus costs nothing, opens ready to type."""
    _mount(phone, _data(yt={}, view={"kind": "search", "id": ""}, browse={}))
    assert phone.evaluate("() => document.activeElement.className") != "hb-mus2-sinp"
    desk = _open(_browser, phone=False)
    try:
        _mount(desk, _data(yt={}, view={"kind": "search", "id": ""}, browse={}), desk=(900, 700))
        assert desk.evaluate("() => document.activeElement.className") == "hb-mus2-sinp"
    finally:
        desk.context.close()


# ── what was found is ONE numbered list: the screen's and the agent's ────────────────────────────────────────

_CANDS = [{"kind": "track", "name": "Song One", "owner": "First Artist", "uri": "x:track:1"},
          {"kind": "track", "name": "Artist Name", "owner": "Somebody Else", "uri": "x:track:2"},
          {"kind": "album", "name": "An Album", "owner": "First Artist", "uri": "x:album:1"}]


def test_the_search_shows_the_numbered_rows_the_agent_reads_and_a_tap_is_the_spoken_pick(phone):
    """«The second one» is said about the screen. The card's first panel is the candidates, numbered as the agent's
    digest numbers them, each with what it is and whose; a tap on row N is `play_result {uri}` of that row (V2-965) — and they stay
    on the Search tab while one of them sounds (the screen was blank while the agent said «it is on your screen»)."""
    data = _found()
    data["browse"]["search"]["candidates"] = _CANDS
    data["browse"]["search"]["chosen"] = ""
    data["yt"] = {"videoId": "VID00000001", "title": "Song One", "paused": False, "cmd_seq": 1, "art": _ART}
    _mount(phone, data)
    rows = phone.eval_on_selector_all(".hb-mus2-found .hb-mus2-tr", """els => els.map(r => [r.dataset.item,
        r.querySelector('.hb-mus2-trn').textContent, r.querySelector('.hb-mus2-trt').textContent,
        (r.querySelector('.hb-mus2-tra') || {}).textContent || ''])""")
    assert [(r[0], r[1], r[2]) for r in rows] == [("1", "1", "Song One"), ("2", "2", "Artist Name"), ("3", "3", "An Album")]
    assert "Somebody Else" in rows[1][3] and "First Artist" in rows[2][3]
    first = phone.evaluate("() => document.querySelector('.hb-mus2-scroll > .hb-mus2-sec').classList.contains('hb-mus2-found')")
    assert first, "the numbered list is the first panel of the screen"
    phone.evaluate("() => document.querySelectorAll('.hb-mus2-found .hb-mus2-trplay')[1].click()")
    assert phone.evaluate("() => window.__calls.slice(-1)[0]") == ["play_result", {"uri": "x:track:2"}]
