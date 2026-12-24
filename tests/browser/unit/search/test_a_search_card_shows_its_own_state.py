"""A card opened from the catalog shows ITS current state or an empty one — never a foreign search (V2-877 #12).

Search opened from the apps catalog showed a weather search for Soria, in Spanish, under a
«Searching…» that never stopped: `view_data("")` treated «no request» as «the weather», and «no place» as one
operator's home town (a module constant), and the card's header kept saying «Searching…» after every source had
answered. Three halves of one class — stale or foreign state shown as current:

  · no request → an EMPTY card: nothing fetched, the one line that says so and the request that fills it;
  · a weather question with no place in the words → the place from HIS state (`here`, then `location`), else an
    honest question — never a town of ours;
  · the header ends: «Done» once the sources resolved, and a deadline after which the card says the search did
    not finish instead of spinning for ever.

Disarm: make `run("")` fall through to the weather branch again → red (a network fetch is attempted).
"""
from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys

import pytest

from tests.waiting import until_sync

_ENGINE = pathlib.Path(__file__).resolve().parents[4]


def _no_network(monkeypatch):
    from widgets.search import data as d
    calls = []
    monkeypatch.setattr(d, "_get", lambda url, timeout=6.0: calls.append(url) or (_ for _ in ()).throw(OSError("off")))
    return d, calls


def test_no_request_is_an_empty_card_and_fetches_nothing(monkeypatch):
    d, calls = _no_network(monkeypatch)
    out = d.view_data("")
    assert out["kind"] == "empty" and not out["sources"] and not out["conclusion"], out
    assert calls == [], f"an app opened with no request searched something: {calls}"


@pytest.mark.parametrize("state, place", [({}, ""), ({"location": "Porto"}, "Porto"),
                                          ({"location": "Porto", "here": {"place": "Lyon"}}, "Lyon")])
def test_a_weather_question_without_a_place_uses_his_place_or_asks(monkeypatch, state, place):
    d, calls = _no_network(monkeypatch)
    import memory.api as memory
    monkeypatch.setattr(memory, "state", lambda: dict(state))
    out = d.view_data("what's the weather like")
    if not place:
        assert out.get("needs") == "place" and calls == [], f"no place known: it asks, it never picks a town: {out}"
    else:
        assert out["location"] == place and calls and all("Soria" not in u for u in calls), (out, calls)


def _listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        return True
    except OSError:
        return False


@pytest.fixture(scope="module")
def page():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                           cwd=_ENGINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until_sync(lambda: _listening(port), "the static server to accept connections", timeout_s=10)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            pg = b.new_page(viewport={"width": 393, "height": 852})
            pg.goto(f"http://127.0.0.1:{port}/widgets/search/")
            pg.set_content("<div id='w'></div>")
            pg.evaluate("""async (src) => { const mod = await import(src);
                window.__render = (d) => mod.render(document.getElementById('w'), d, {close(){}, lang: 'en'}); }""",
                        f"http://127.0.0.1:{port}/widgets/search/widget.js")
            yield pg
            b.close()
    finally:
        srv.terminate(); srv.wait(timeout=10)


def _state(pg):
    return pg.evaluate("""() => { const w = document.getElementById('w'); const scan = w.querySelector('.scan');
        return {cls: w.className, text: w.innerText,
                spinning: !!scan && getComputedStyle(scan).display !== 'none'}; }""")


def test_the_empty_card_has_no_spinner_and_names_the_request(page):
    page.evaluate("(d) => window.__render(d)", {"kind": "empty", "sources": [], "conclusion": ""})
    v = _state(page)
    assert not v["spinning"] and "Searching" not in v["text"], v
    assert "Search the web for" in v["text"], v


def test_the_header_ends_when_the_sources_have_answered(page):
    page.evaluate("(d) => window.__render(d)", {"kind": "web", "query": "coffee", "conclusion": "Found two.",
                  "sources": [{"title": "a.example", "status": "ok", "lines": ["x"]},
                              {"title": "b.example", "status": "fail", "lines": ["y"]}]})
    assert _state(page)["spinning"], "while the sources resolve, the app says it is working"
    page.wait_for_timeout(2400)
    v = _state(page)
    assert "done" in v["cls"] and not v["spinning"] and "Searching" not in v["text"], v
    assert "Found two." in v["text"], v


@pytest.mark.parametrize("query,city", [("What's the weather in Lisbon?", "Lisbon"),
                                        ("WEATHER IN São Paulo!", "São Paulo"),
                                        ("Weather for Lisbon", "Lisbon"),
                                        ("Weather in Lisbon tomorrow morning", "Lisbon"),
                                        ("Météo à Lyon", "Lyon"),
                                        ("Tiempo en A Coruña", "A Coruña")])
def test_an_explicit_place_precedes_the_saved_place(monkeypatch, query, city):
    d, calls = _no_network(monkeypatch)
    monkeypatch.setattr(d, "_his_place", lambda: "Elsewhere")
    out = d.view_data(json.dumps({"kind": "weather", "query": query, "place": city}))
    assert out["location"] == city and out["query"] == query
    assert calls and all("Elsewhere" not in url for url in calls)


@pytest.mark.parametrize("query", ["solar panels", "consoles", "calories"])
def test_fragments_do_not_invoke_location_services(monkeypatch, query):
    d, calls = _no_network(monkeypatch)
    monkeypatch.setattr(d, "_his_place", lambda: pytest.fail("unexpected location read"))
    d.view_data(query)
    assert calls and all("duckduckgo" in url for url in calls)


def test_an_undeclared_action_cannot_issue_a_query(monkeypatch):
    d, calls = _no_network(monkeypatch)
    assert d.apply_action("unknown", {"q": "books"})["ok"] is False
    assert not calls


def test_a_web_request_never_reads_location_from_the_caption(monkeypatch):
    d, calls = _no_network(monkeypatch)
    monkeypatch.setattr(d, "_his_place", lambda: pytest.fail("unexpected location read"))
    out = d.view_data(json.dumps({"kind": "web", "query": "weather stations"}))
    assert out["kind"] == "web" and calls


def test_the_card_renders_the_caption_without_the_request_envelope(page, monkeypatch):
    d, calls = _no_network(monkeypatch)
    out = d.view_data(json.dumps({"kind": "weather", "query": "Météo à Lyon", "place": "Lyon"}))
    page.evaluate("(d) => window.__render(d)", out)
    text = _state(page)["text"]
    assert calls and "Météo à Lyon" in text and "kind" not in text


def test_legacy_text_still_carries_its_place(monkeypatch):
    d, calls = _no_network(monkeypatch)
    assert d.view_data("tiempo en Madrid")["location"] == "Madrid"
    assert calls


def test_malformed_structured_requests_do_not_leak_into_web_search(monkeypatch):
    d, calls = _no_network(monkeypatch)
    for q in ('{"kind":', '{"kind":"weather","query":"today","place":42}'):
        assert d.view_data(q)["kind"] == "empty"
    assert not calls


def test_the_widget_data_route_passes_the_explicit_place(monkeypatch):
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from widgets import server_api
    _, calls = _no_network(monkeypatch)
    q = json.dumps({"kind": "weather", "query": "Weather for Lisbon", "place": "Lisbon"})
    with ThreadPoolExecutor(1) as pool:  # the module browser owns the event loop in this thread
        out = json.loads(pool.submit(asyncio.run, server_api.widget_data("search", q=q)).result().body)
    assert calls and out["location"] == "Lisbon" and out["query"] == "Weather for Lisbon"


@pytest.mark.parametrize("place", ["Frankfurt/Oder", "São José " + "do Vale " * 7 + "Norte"])
def test_the_explicit_place_reaches_both_sources_intact(monkeypatch, place):
    from urllib.parse import parse_qs, unquote, urlsplit

    d, calls = _no_network(monkeypatch)
    monkeypatch.setattr(d, "_his_place", lambda: pytest.fail("unexpected location read"))
    out = d.view_data(json.dumps({"kind": "weather", "query": "Weather", "place": place}))
    path, lookup = map(urlsplit, calls)
    assert len(path.path.split("/")) == 2 and unquote(path.path[1:]) == place
    assert parse_qs(lookup.query)["name"] == [place]
    assert out["location"] == place


@pytest.mark.parametrize("place", ["Nice", "São Tomé & Príncipe"])
def test_a_web_lookup_preserves_the_place_separately_from_the_caption(monkeypatch, place):
    from urllib.parse import parse_qs, urlsplit

    d, calls = _no_network(monkeypatch)
    monkeypatch.setattr(d, "_his_place", lambda: pytest.fail("unexpected location read"))
    out = d.view_data(json.dumps({"kind": "web", "query": "nice hotels", "place": place}))
    url, = calls
    assert parse_qs(urlsplit(url).query) == {"q": [f"nice hotels {place}"]}
    assert out["query"] == "nice hotels"


@pytest.mark.parametrize("code", ["en", "fr"])
def test_the_place_is_looked_up_in_his_language(monkeypatch, code):
    """Both weather sources ask in the UI language; the geocoder asked in Spanish for every speaker (V2-980-T15).
    Disarm: put `language=es` back in `_src_open_meteo` → red for both codes."""
    from urllib.parse import parse_qs, urlsplit
    from i18n import runtime as rt
    d, calls = _no_network(monkeypatch)
    monkeypatch.setattr(rt, "active_code", lambda: code)
    d.view_data(json.dumps({"kind": "weather", "query": "Weather", "place": "Lyon"}))
    lookup = next(urlsplit(u) for u in calls if "geocoding" in u)
    assert parse_qs(lookup.query)["language"] == [code]
