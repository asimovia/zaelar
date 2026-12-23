"""INI-103-T7: «take me to X» is the whole trip. In a real drive the voice said «on my way» while nothing guided: the
act read `report.navigation=ready` (a prepared destination) as done, and guidance needed a per-trip consent box and a
Start tap no voice path reached. Now the screen that asked opens the map full screen and guides by itself; the act is
done only when that screen reports `guiding` (or `links`, for the external modes); his location switch is checked in
the engine before a fix reaches a router; «which one?» comes from the geocoder's candidates, never from his words.
Invented places and coordinates. Disarms (named in the tests): a screen that did not ask turning its GPS on; a fix
routed with the switch off; homonyms taken silently, also close by; one place asked about; the same order from
another screen left on the first; a turn not said, or said for another trip; a full screen assumed, not measured."""
from __future__ import annotations

import json
import pathlib

import pytest

from widgets import store
from widgets.map import data as mp, navigation, travel
from tests.browser.unit.widgets.state_card import card_page, mount  # noqa: F401

ENGINE = pathlib.Path(__file__).resolve().parents[4]


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(travel, "_LAST_CALL", {})
    monkeypatch.setattr(mp, "_location_on", lambda: True)
    return mp


def _nominatim(rows):
    def get(url, timeout=None):
        if "nominatim" in url:
            return rows
        if "photon" in url:
            return {"features": []}
        return {"results": []}
    return get


def test_the_act_is_done_only_when_the_asking_screen_guides():
    act = json.loads((ENGINE / "widgets/map/manifest.json").read_text())["actions"]["navigate"]
    wanted = {c["is"] for c in act["done_when"]["any"]}
    assert wanted == {"guiding", "links"}, "a prepared destination must never read as a trip under way"


def test_a_trip_belongs_to_the_screen_that_asked_and_a_repeat_keeps_it(mapa):
    first = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})
    assert first["ok"] and mapa.view_data()["guidance"]["dev"] == "mobile:a"
    again = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})
    assert again["trip"] == first["trip"], "repeating the order must not prepare the trip again"
    assert mapa.view_data()["guidance"]["asked"] == 1, "a repeat is told to the screen, which re-arms if stuck"
    other = mapa.apply_action("navigate", {"destination": "2.5,1.5", "dev": "mobile:a"})
    assert other["trip"] != first["trip"]


def test_the_same_order_from_another_screen_keeps_the_trip_and_moves_it_there(mapa):
    first = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})
    again = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:b"})
    assert again["trip"] == first["trip"] and mapa.view_data()["guidance"]["dev"] == "mobile:b"


def test_a_turn_is_said_once_through_the_out_of_turn_mouth_for_the_current_trip_only(mapa, monkeypatch):
    from nucleo.pulse import say_soon
    said = []
    monkeypatch.setattr(say_soon, "notify_soon", lambda text, **kw: said.append((text, kw["key"], kw)) or True)
    trip = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})["trip"]
    turn = {"trip": trip, "route": 1, "step": 1, "dev": "mobile:a", "text": "En 200 m, Gira a la derecha · Park"}
    assert mp.apply_action("announce", turn)["ok"]
    assert mp.apply_action("announce", {**turn, "route": 2, "text": "En 90 m, Gira a la izquierda"})["ok"]
    assert not mp.apply_action("announce", {**turn, "trip": "old"})["ok"], "another trip's turn"
    assert [k for _t, k, _kw in said] == [f"map:turn:{trip}:1:1", f"map:turn:{trip}:2:1"], "a reroute's step 1 is new"
    assert said[0][2]["ephemeral"] and not said[0][2]["push_"], "a turn worth nothing later is never owed or pushed"
    mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:b"})      # the trip moved to B
    assert not mp.apply_action("announce", {**turn, "route": 3})["ok"], "a late turn from the screen that let go"
    assert mp.apply_action("announce", {**turn, "route": 3, "dev": "mobile:b"})["ok"] and len(said) == 3


def test_no_fix_reaches_a_router_while_his_location_switch_is_off(mapa, monkeypatch):
    trip = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})["trip"]
    sent = []
    monkeypatch.setattr(mp, "_get", lambda url, timeout=None: sent.append(url) or {})
    monkeypatch.setattr(mp, "_location_on", lambda: False)
    got = mp.apply_action("directions", {"trip": trip, "origin": {"lat": 2, "lon": 1}})
    assert got == {"ok": False, "error": "location_off"} and not sent
    assert "location_off" in mp.apply_action("navigate", {"destination": "2.001,1.001"})["status"]


ROWS_FAR = [{"lat": "40.4155", "lon": "-3.7074", "importance": 0.52, "name": "Plaza Inventada",
             "address": {"city": "Villa Norte"}},
            {"lat": "40.9650", "lon": "-5.6640", "importance": 0.47, "name": "Plaza Inventada",
             "address": {"city": "Villa Sur"}}]


def test_homonyms_far_apart_and_as_prominent_ask_which_one(mapa, monkeypatch):
    monkeypatch.setattr(mp, "_get", _nominatim(ROWS_FAR))
    got = mp.apply_action("navigate", {"destination": "plaza inventada"})
    assert got["error"] == "ambiguous_destination"
    assert got["options"] == ["Plaza Inventada, Villa Norte", "Plaza Inventada, Villa Sur"]
    assert not mp.view_data().get("guidance"), "no trip starts on a guess"


def test_two_places_close_by_are_still_two_destinations(mapa, monkeypatch):
    near = {**ROWS_FAR[1], "lat": "40.4300", "lon": "-3.6900", "address": {"city": "Villa Este"}}   # ~2 km away
    monkeypatch.setattr(mp, "_get", _nominatim([ROWS_FAR[0], near]))
    got = mp.apply_action("navigate", {"destination": "plaza inventada"})
    assert got["error"] == "ambiguous_destination" and "Plaza Inventada, Villa Este" in got["options"]


@pytest.mark.parametrize("second", [
    {"lat": "40.9650", "lon": "-5.6640", "importance": 0.20, "address": {"city": "Villa Sur"}},   # less prominent
    {"lat": "40.4170", "lon": "-3.7060", "importance": 0.51, "address": {"city": "Villa Norte"}},  # the same place
])
def test_one_clear_place_starts_and_says_its_name_and_locality(mapa, monkeypatch, second):
    monkeypatch.setattr(mp, "_get", _nominatim([ROWS_FAR[0], {**second, "name": "Plaza Inventada"}]))
    got = mp.apply_action("navigate", {"destination": "plaza inventada"})
    assert got["ok"] and got["destination"] == "Plaza Inventada, Villa Norte", got


def test_the_installation_names_its_router_and_a_failing_one_falls_to_the_next(monkeypatch):
    monkeypatch.setattr(navigation, "ROUTERS", {"osrm": "https://a.example/", "other": "https://b.example/"})
    monkeypatch.setenv("ZAELAR_MAP_ROUTER", "other")
    assert navigation.routers() == ["other", "osrm"]
    monkeypatch.setenv("ZAELAR_MAP_ROUTER", "unknown")
    assert navigation.routers() == ["osrm", "other"]
    tried = []

    def directions(origin, target, get, provider):
        tried.append(provider)
        if provider == "osrm":
            raise OSError("down")
        return {"ok": True}
    monkeypatch.setattr(navigation, "directions", directions)
    assert navigation.route({}, {}, None) == {"ok": True, "provider": "other"} and tried == ["osrm", "other"]


_TRIP = {"name": "Garden", "lat": 2.001, "lon": 1.001, "trip": "t1"}


def _render(pg, dev, fix_error="", route_error=""):
    pg.evaluate("""([trip, fixError, routeError]) => {
      window.fix = null; window.full = 0; window.phases = [];
      window.__ctx.state = patch => { if(patch.navigation) window.phases.push(patch.navigation); };
      window.__ctx.fullscreen = () => { window.full++; };
      window.__ctx.device = async () => ({ watchLocation(cb) {
        window.fix = cb; if(fixError) setTimeout(() => cb({error: fixError}), 10); return () => {}; } });
      window.acts = [];
      window.__ctx.action = async (n, p) => (window.acts.push([n, p]), routeError ? {ok:false, error:routeError} : {ok:false});
      window.__mod.render(document.getElementById('w'), {places:[], guidance:trip}, window.__ctx);
    }""", [{**_TRIP, "dev": dev}, fix_error, route_error])
    pg.wait_for_timeout(250)


@pytest.mark.parametrize("covers", [True, False])
def test_the_asking_screen_reports_whether_the_map_really_covers_it(card_page, covers):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:car")
    pg.evaluate("""covers => { window.reported = [];
      window.__ctx.state = patch => { if('fullscreen' in patch) window.reported.push(patch.fullscreen); };
      window.__ctx.fullscreen = () => { if(covers) Object.assign(document.getElementById('w').style,
        {position:'fixed', inset:'0', width:'100vw', height:'100vh'}); };
      window.__ctx.device = async () => ({ watchLocation() { return () => {}; } });
      window.__mod.render(document.getElementById('w'), {places:[], guidance:{name:'Garden', lat:2, lon:1,
        trip:'t2', dev:'mobile:car'}}, window.__ctx);
    }""", covers)
    pg.wait_for_timeout(700)
    assert pg.evaluate("reported.at(-1)") is covers, "guiding proves the guidance, never the full screen"


def test_a_screen_that_did_not_ask_guides_only_on_a_tap_there(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "desktop:home")
    _render(pg, "mobile:car")
    assert not pg.evaluate("() => !!window.fix"), "a screen that did not ask must not turn its GPS on"
    assert pg.evaluate("() => window.full") == 0 and pg.evaluate("phases.at(-1)") == "elsewhere"
    pg.get_by_role("button", name="Guide here").click(timeout=1500)
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    assert pg.evaluate("() => window.acts[0]") == ["navigate", {"destination": "2.001,1.001", "dev": "desktop:home"}], \
        "his tap claims the trip for this screen, by the same order"


@pytest.mark.parametrize("fix_error,route_error,phase", [
    ("denied", "", "no_permission"), ("unavailable", "", "no_position"), ("", "location_off", "location_off")])
def test_each_reason_it_cannot_guide_is_reported_as_it_is(card_page, fix_error, route_error, phase):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:car")
    _render(pg, "mobile:car", fix_error, route_error)
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    assert pg.evaluate("() => window.full") == 1, "the screen that asked takes its screen"
    if not fix_error:
        pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
        pg.wait_for_timeout(200)
    assert pg.evaluate("phases.at(-1)") == phase
    assert "guiding" not in pg.evaluate("phases")
    assert pg.get_by_role("button", name="Resume").is_visible()


_ROUTE = """{ok:true, route:'r1', distance:220, duration:60, steps:[
  {type:'depart', name:'Road', points:[[1,2],[1,2.001]]},
  {type:'turn', modifier:'right', name:'Park', points:[[1,2.001],[1.001,2.001]]},
  {type:'arrive', name:'', points:[[1.001,2.001]]}]}"""


def _guide(pg, dev):
    pg.evaluate("""([trip, route]) => {
      window.fix = null; window.stopped = 0; window.said = [];
      window.__ctx.device = async () => ({ watchLocation(cb) { window.fix = cb; return () => { window.stopped++; }; } });
      window.__ctx.action = async (name, p) => name === 'announce' ? (window.said.push(p), {ok:true}) : eval('(' + route + ')');
      window.draw = d => window.__mod.render(document.getElementById('w'), {places:[], guidance:d}, window.__ctx);
      window.draw(trip);
    }""", [{**_TRIP, "dev": dev}, _ROUTE])
    pg.wait_for_timeout(250)


def test_the_trip_moves_to_the_screen_that_repeats_the_order(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("t => window.draw(t)", {**_TRIP, "dev": "mobile:b"})      # B asked again: same trip, B guides
    pg.wait_for_timeout(250)
    assert pg.evaluate("() => window.stopped") == 1, "the screen that no longer guides releases its GPS"
    assert pg.get_by_role("button", name="Guide here").is_visible()


def test_each_turn_is_said_once_as_he_nears_it(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    for lat in (2, 2.00002, 2.00004):
        pg.evaluate("lat => window.fix({lat, lon:1, accuracy:4})", lat)
        pg.wait_for_timeout(150)
    said = pg.evaluate("() => window.said")
    assert [(s["trip"], s["step"]) for s in said] == [("t1", 1)], said
    assert "Park" in said[0]["text"]


_REROUTE = """{ok:true, route:'r2', distance:160, duration:40, steps:[
  {type:'depart', name:'Lane', points:[[1.002,2.0005],[1.002,2.001]]},
  {type:'turn', modifier:'left', name:'Garden Road', points:[[1.002,2.001],[1.001,2.001]]},
  {type:'arrive', name:'', points:[[1.001,2.001]]}]}"""


def test_a_reroute_says_its_own_first_turn(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    pg.evaluate("""([first, second]) => { let n = 0;
      window.__ctx.action = async (name, p) => name === 'announce' ? (window.said.push(p), {ok:true})
        : eval('(' + (n++ ? second : first) + ')'); }""", [_ROUTE, _REROUTE])
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
    pg.wait_for_timeout(200)
    pg.evaluate("() => { const real = Date.now; Date.now = () => real() + 13000; }")   # past the reroute interval
    pg.evaluate("() => window.fix({lat:2.0005, lon:1.002, accuracy:4})")          # off the road: a new route
    pg.wait_for_timeout(300)
    pg.evaluate("() => window.fix({lat:2.00055, lon:1.002, accuracy:4})")
    pg.wait_for_timeout(200)
    said = pg.evaluate("() => window.said")
    assert [(s["route"], s["step"], s["dev"]) for s in said] == [("r1", 1, "mobile:a"), ("r2", 1, "mobile:a")], said
    assert "Park" in said[0]["text"] and "Garden Road" in said[1]["text"]


def test_a_first_fix_off_the_road_starts_guiding_from_the_nearest_road(card_page):
    """Indoors, 79 m from the road and no new fix: the route starts at the road and guidance starts, never «routing»."""
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2, lon:1.00071, accuracy:8})")             # ~79 m east of the road
    pg.wait_for_timeout(300)
    assert pg.evaluate("() => document.querySelector('.mapguide').dataset.phase") == "guiding"
    assert [s["step"] for s in pg.evaluate("() => window.said")] == [1]
    pg.evaluate("t => window.draw(t)", {**_TRIP, "dev": "mobile:a"})           # he repeats the order
    pg.wait_for_timeout(200)
    assert pg.evaluate("() => document.querySelector('.mapguide').dataset.phase") == "guiding"


def test_a_to_b_each_first_turn_sounds_through_the_real_notice_ledger(mapa, monkeypatch):
    """A says its step 1; the trip moves to B, whose own first route also starts at step 1 with another turn. The
    route id is the engine's, one per calculation, so the ledger never takes B's turn for A's repeat."""
    import asyncio
    from nucleo import runstate
    from nucleo.pulse import notices, say_soon
    from voice import proactive
    said = []

    async def voice(title, text, **kw):
        said.append(text)
        return True
    monkeypatch.setattr(proactive, "notify", voice)
    monkeypatch.setattr(notices, "push", lambda row: 0)
    monkeypatch.setattr(notices, "_targets", lambda: [])
    monkeypatch.setattr(notices, "someone_looking", lambda now=None: True)
    monkeypatch.setattr(runstate, "stopped", lambda: False)
    monkeypatch.setattr(navigation, "route", lambda origin, target, get: {"ok": True, "steps": []})

    async def trip():
        t = mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": "mobile:a"})["trip"]
        for dev, text in (("mobile:a", "In 200 m, turn right"), ("mobile:b", "In 90 m, turn left")):
            mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": dev})
            route = mapa.apply_action("directions", {"trip": t, "origin": {"lat": 2, "lon": 1}})["route"]
            assert mapa.apply_action("announce", {"trip": t, "route": route, "step": 1, "dev": dev, "text": text})["ok"]
            await asyncio.gather(*list(say_soon._SOON))
    from concurrent.futures import ThreadPoolExecutor             # its own loop: the browser suite runs one here
    with ThreadPoolExecutor(1) as pool:
        pool.submit(asyncio.run, trip()).result()
    assert said == ["In 200 m, turn right", "In 90 m, turn left"], said


# ── what the Tester's end-to-end run found (INI-103-T7, real services in a busy engine) ────────────────────────────

def test_a_place_service_that_never_answered_is_said_as_down_never_as_no_such_place(mapa, monkeypatch):
    def down(url, timeout=None):
        raise TimeoutError("handshake")
    monkeypatch.setattr(mp, "_get", down)
    got = mp.apply_action("navigate", {"destination": "museo inventado"})
    assert got["error"] == "places_unreachable" and got["say"] == "widgets.map.say_unreachable", got
    monkeypatch.setattr(mp, "_get", _nominatim([]))                 # it answered: nothing by that name
    mp.travel._LAST_CALL.clear()
    got = mp.apply_action("navigate", {"destination": "museo inventado"})
    assert got["error"] == "unknown_place" and got["say"] == "widgets.map.say_unknown_place", got


@pytest.mark.parametrize("lang", ["es", "en"])
def test_every_state_the_map_says_is_a_sentence_in_both_languages(lang):
    pack = json.loads((ENGINE / f"i18n/genesis/{lang}/ui.json").read_text())
    for key in ("say_unknown_place", "say_unreachable", "say_ambiguous"):
        line = pack[f"widgets.map.{key}"]
        assert line and "_" not in line, (lang, key)
    assert "{options}" in pack["widgets.map.say_ambiguous"]
    assert pack["widgets.map.router_down"] != pack["widgets.map.no_route"], "the service down is not «no route»"


ROWS_TWINS = [{"lat": "37.8882", "lon": "-4.7794", "importance": 0.61, "name": "Córdoba",
               "address": {"city": "Córdoba", "state": "Andalucía", "country": "España"}},
              {"lat": "-31.4135", "lon": "-64.1811", "importance": 0.60, "name": "Córdoba",
               "address": {"city": "Córdoba", "state": "Córdoba", "country": "Argentina"}}]


def test_two_places_of_one_name_each_carry_what_tells_them_apart(mapa, monkeypatch):
    monkeypatch.setattr(mp, "_get", _nominatim(ROWS_TWINS))
    got = mp.apply_action("navigate", {"destination": "córdoba"})
    assert got["error"] == "ambiguous_destination"
    assert len(set(got["options"])) == 2 and all(o != "Córdoba" for o in got["options"]), got["options"]
    assert got["say_args"]["options"] == " · ".join(got["options"])


def _manifest(wid):
    return json.loads((ENGINE / f"widgets/{wid}/manifest.json").read_text())


def test_navegador_has_one_owner_the_map_in_the_gps_sense():
    """The operator's decision (INI-103-T7): the web browser is only the workers' tool. Its manifest says so once
    (`used_by: workers`); the manager's index, his words, the shortcut and the manager's acts never offer it, so
    «navegador» is the map alone. The workers' index still lists it, whole."""
    from widgets import brief, runtime
    assert runtime.workers_only(_manifest("navegador")) and not runtime.workers_only(_manifest("map"))
    manager = {l.split(" — ", 1)[0] for l in brief.index()}
    workers = {l.split(" — ", 1)[0] for l in brief.index(workers=True)}
    assert "navegador" not in manager and "map" in manager and {"navegador", "map"} <= workers
    from nucleo.workers.prompts import catalog
    assert "· navegador — " in catalog._widgets(), "the workers' own family still offers the web browser"
    assert "«el navegador»" in next(l for l in brief.index() if l.startswith("map — "))
    for said in ("abre el navegador", "el navegador", "abre el navegador web"):
        assert runtime.identify(said)["match"] in ("map", None), said
    assert runtime.identify("abre el navegador")["match"] == "map"
    from nucleo.conversation_host import shortcut
    for lang in ("es", "en"):
        tree = json.loads((ENGINE / f"i18n/genesis/{lang}/shortcut.json").read_text())
        named = [r["args"].get("widget") for r in shortcut.rows(tree).values()]
        assert "navegador" not in named and "map" in named, f"{lang}: the shortcut never names a workers-only widget"


def test_the_manager_cannot_act_on_or_read_the_workers_browser():
    from nucleo.conversation_host import acts_widget, tools_read
    got = acts_widget._widget_target({"widget": "navegador", "action": "open", "payload": {"url": "https://example.org"}})
    assert getattr(got, "status", "") == "failed", got
    assert tools_read._widget({"widget": "navegador", "question": "what is open"}).data["reason"] == "no_such_widget"
    assert "navegador" not in tools_read._widget({"widget": "nothing-here", "question": "x"}).data["widgets"]


def _routes(pg, answers):
    """The screen's router answers in this order (a JS literal each), the last one repeated."""
    pg.evaluate("""answers => { let n = 0; window.asked = 0;
      window.__ctx.action = async (name, p) => name === 'announce' ? (window.said.push(p), {ok:true})
        : name === 'road_ahead' ? {ok:true, items:[]}          // the road ahead is its own door, not the router
        : (window.asked++, eval('(' + answers[Math.min(n++, answers.length - 1)] + ')')); }""", answers)


def _phase(pg):
    return pg.evaluate("() => document.querySelector('.mapguide').dataset.phase")


def test_a_router_that_did_not_answer_is_asked_again_by_itself_once(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    _routes(pg, ["{ok:false, error:'router_unreachable'}", _ROUTE])
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
    pg.wait_for_function("() => document.querySelector('.mapguide').dataset.phase === 'guiding'", timeout=4000)
    assert pg.evaluate("() => window.asked") == 2


def test_two_misses_wait_for_him_and_repeating_the_order_asks_again(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    _routes(pg, ["{ok:false, error:'router_unreachable'}", "{ok:false, error:'router_unreachable'}", _ROUTE])
    pg.evaluate("() => { window.reported = []; window.__ctx.state = p => { window.reported.push(p); }; }")
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
    pg.wait_for_function("() => document.querySelector('.mapguide').dataset.phase === 'router_down'", timeout=4000)
    assert pg.evaluate("() => window.asked") == 2, "once more by itself, never in a loop"
    said = pg.evaluate("() => window.said")
    assert [s["text"] for s in said] == ["The route service isn't answering. Ask me again to retry."], said
    assert [p["navigation"] for p in pg.evaluate("() => window.reported") if "navigation" in p][-1] == "router_down"
    pg.evaluate("t => window.draw(t)", {**_TRIP, "dev": "mobile:a", "asked": 1})        # he says it again
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
    pg.wait_for_function("() => document.querySelector('.mapguide').dataset.phase === 'guiding'", timeout=4000)


def test_a_real_no_route_is_not_asked_again(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    _routes(pg, ["{ok:false, error:'no_route'}", _ROUTE])
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
    pg.wait_for_timeout(2600)
    assert _phase(pg) == "no_route" and pg.evaluate("() => window.asked") == 1, "a real «no route» is never re-asked"
    assert not pg.evaluate("() => window.said"), "and it is no «service down»"


def test_repeating_the_order_while_it_guides_keeps_the_guidance(card_page):
    pg = card_page
    mount(pg, "map", {"places": []}, "mobile:a")
    _guide(pg, "mobile:a")
    pg.wait_for_function("() => !!window.fix", timeout=2000)
    pg.evaluate("() => window.fix({lat:2, lon:1, accuracy:4})")
    pg.wait_for_timeout(250)
    pg.evaluate("() => { window.fix = null; }")
    pg.evaluate("t => window.draw(t)", {**_TRIP, "dev": "mobile:a", "asked": 1})
    pg.wait_for_timeout(250)
    assert _phase(pg) == "guiding" and pg.evaluate("() => window.fix") is None, "no second watch, no restart"
