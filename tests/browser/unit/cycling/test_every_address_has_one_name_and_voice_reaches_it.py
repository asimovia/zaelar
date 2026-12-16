"""V2-961 §12.1 + §12.3 (L1) — every address of the cycling widget has ONE name, and voice reaches it during a ride.

An address's name is the bundle's `name_<address>` — the strip, the live pages and the digest read that key, so there
is no table of names and no word for two things: the home is «Inicio» / «Home», «Rodar» / «Riding» is only the live
data page. With a ride on, every address is a valid `show` target and `part` alone opens that live page; the digest
says, every turn, the page on screen by its name and the three live pages by theirs.
"""
from __future__ import annotations

import json
import os
import re

from tests.browser.unit.cycling.conftest import ride_samples
from widgets.cycling import told

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
ADDRESSES = ("menu", "history", "segments", "stats", "setup", "data", "map", "ghost")


def _bundle(lang):
    with open(os.path.join(ROOT, "i18n", "genesis", lang, "ui.json"), encoding="utf-8") as f:
        return json.load(f)


def test_no_two_addresses_share_a_name_in_any_language():
    langs = sorted(os.listdir(os.path.join(ROOT, "i18n", "genesis")))
    for lang in langs:
        b = _bundle(lang)
        names = {a: b.get(f"widgets.cycling.name_{a}", "").strip().lower() for a in ADDRESSES}
        assert all(names.values()), (lang, names)
        assert len(set(names.values())) == len(ADDRESSES), (lang, names)
    es, en = _bundle("es"), _bundle("en")
    assert (es["widgets.cycling.name_menu"], es["widgets.cycling.name_data"]) == ("Inicio", "Rodar")
    assert (en["widgets.cycling.name_menu"], en["widgets.cycling.name_data"]) == ("Home", "Riding")


def test_the_strip_and_the_live_pages_read_the_same_names():
    """The JS names an address by `name_<address>` and by nothing else: no second key, no synonym table."""
    with open(os.path.join(ROOT, "widgets", "cycling", "js", "nav.js"), encoding="utf-8") as f:
        nav = f.read()
    with open(os.path.join(ROOT, "widgets", "cycling", "js", "live.js"), encoding="utf-8") as f:
        live = f.read()
    tabs = re.findall(r'view: "(\w+)", key: "(\w+)"', nav)
    pages = re.findall(r'\["(\w+)", "(name_\w+)", "', live)
    assert tabs and pages and all(k == f"name_{v}" for v, k in tabs + pages), (tabs, pages)
    assert "topbar(" not in live                       # the live screen has no bar and no title of its own
    for view, js in (("history", "history"), ("segments", "segments_list"), ("stats", "stats"), ("setup", "setup")):
        with open(os.path.join(ROOT, "widgets", "cycling", "js", f"{js}.js"), encoding="utf-8") as f:
            src = f.read()                             # each section's own title reads its address's name
        assert f'tt("name_{view}", null,' in src and f'tt("{view if view != "history" else "rides"}", null,' not in src, js


def _ride(cyc, monkeypatch):
    import time as _time
    now = [1_800_000_000_000.0]
    monkeypatch.setattr(_time, "time", lambda: now[0] / 1000.0)
    assert cyc.apply_action("start", {})["ok"] and cyc.apply_action("claim", {"owner": "phone"})["ok"]
    cur = cyc._load()["current"]
    batch, _, _ = ride_samples(cur["warmup_until_ms"] + 1000, 60)
    assert cyc.apply_action("samples", {"owner": "phone", "samples": batch})["ok"]
    now[0] = cur["warmup_until_ms"] + 61_000


def test_with_a_ride_on_every_address_is_a_target_and_a_part_alone_is_the_live_page(cyc, monkeypatch):
    _ride(cyc, monkeypatch)
    for part in ("map", "ghost", "data"):
        r = cyc.apply_action("show", {"part": part})
        assert (r["ok"], r["view"], r["part"]) == (True, part, None), r            # an old `part` alone: its page
        assert cyc.apply_action("show", {"view": part})["view"] == part           # the page's one address
    for view in ("menu", "history", "segments", "stats", "setup"):
        assert cyc.apply_action("show", {"view": view})["view"] == view
    assert cyc.apply_action("show", {"view": "recording", "part": "map"})["view"] == "map"   # an old link, taken silently


def test_without_a_ride_a_live_page_says_no_ride_is_on(cyc):
    for p in ({"part": "map"}, {"view": "recording", "part": "ghost"}):
        r = cyc.apply_action("show", p)
        assert r["ok"] is False and r["error"] == "no_ride", r
    assert cyc.apply_action("show", {"view": "recording"})["view"] == "menu"      # the screen alone: Home, as before


def test_the_digest_says_the_page_on_screen_and_the_live_pages_every_turn(cyc, monkeypatch):
    _ride(cyc, monkeypatch)
    from i18n import runtime as rt
    for lang, here, pages in (("en", "Map", ("Riding", "Map", "Ghost")), ("es", "Mapa", ("Rodar", "Mapa", "Fantasma"))):
        monkeypatch.setattr(rt, "active_code", lambda lang=lang: lang)
        assert cyc.apply_action("show", {"part": "map"})["ok"]
        d = told.prompt_digest()
        assert f"Page on screen: «{here}»" in d and all(f"«{p}»" in d for p in pages), d
        assert cyc.apply_action("show", {"view": "menu"})["ok"]
        home = "Home" if lang == "en" else "Inicio"
        assert f"Page on screen: «{home}»" in told.prompt_digest()


def test_show_declares_its_addresses_as_the_screens_it_may_open(cyc):
    """The model is handed the address ids themselves (a value set): «home» is refused naming them, never guessed."""
    from widgets import field_types
    from widgets.cycling import data
    assert field_types.declared("cycling", "show")["view"] == data.views()


def test_a_show_with_a_part_alone_owes_the_screen_its_door_opens(cyc, monkeypatch):
    """Its end state («the card shows it») is rendered over the screen the door opens, never left unrenderable."""
    from nucleo.circuit import spec
    _ride(cyc, monkeypatch)
    got = spec.render("cycling", "show", {"part": "map"})
    assert got and got["all"][0].get("is") == "map", got
    assert spec.render("cycling", "show", {"view": "stats"})["all"][0].get("is") == "stats"


def test_the_names_live_only_in_the_bundle_and_the_digest_says_them(cyc, monkeypatch):
    """The manifest keeps ids and what each screen holds; the names are said by the digest from the bundle, ride or no
    ride (one owner, no second copy)."""
    from i18n import runtime as rt
    with open(os.path.join(ROOT, "widgets", "cycling", "manifest.json"), encoding="utf-8") as f:
        desc = json.load(f)["actions"]["show"]["desc"]
    for lang in ("en", "es"):
        b = _bundle(lang)
        words = [b[f"widgets.cycling.name_{a}"] for a in ADDRESSES]
        assert not [w for w in words if re.search(rf"\b{re.escape(w)}\b", desc)], (lang, desc)
        monkeypatch.setattr(rt, "active_code", lambda lang=lang: lang)
        d = told.prompt_digest()
        assert all(f"«{b[f'widgets.cycling.name_{a}']}» (show view {a})" in d for a in told.sections()), d


def test_every_named_page_has_one_address_with_its_key(cyc, monkeypatch):
    """V2-961 H+I: a page the bundle names (`name_<key>`) is reached by ONE declared address with that key — `show`
    view <key> — and no page is declared twice. Named «Ghost» but declared only as `recording` + part ghost, the model
    called `show {view: ghost}` first and was refused two or three times a turn. Disarmed (a live page declared as a
    part again): red."""
    import json as _json
    from i18n import runtime as rt
    man = _json.loads(open(os.path.join(ROOT, "widgets", "cycling", "manifest.json"), encoding="utf-8").read())
    types = man["actions"]["show"]["types"]
    named = {k.split("name_", 1)[1] for k in _bundle("en") if k.startswith("widgets.cycling.name_") and k != "widgets.cycling.name_ph"}
    assert named <= set(types["view"]), named - set(types["view"])
    assert not set(told.PARTS["recording"]) & set(types["part"]), "a live page declared both as a view and as a part"
    assert "recording" not in types["view"]                                        # the mode, never an address
    _ride(cyc, monkeypatch)
    for lang in ("en", "es"):
        monkeypatch.setattr(rt, "active_code", lambda lang=lang: lang)
        d = told.prompt_digest()
        assert all(f"(show view {k})" in d for k in told.PARTS["recording"]), d
        assert "part ghost" not in d and "(part " not in d, d


def test_show_needs_the_reported_row_and_part_even_on_the_right_screen(cyc, monkeypatch):
    from nucleo.circuit import spec, verify
    from widgets import state_render
    from tests.browser.unit.cycling.conftest import straight_track
    from tests.browser.unit.cycling.test_segments_keep_their_prs import _saved
    first = _saved(cyc, straight_track(80), "Monday")
    second = _saved(cyc, straight_track(80), "Monday")
    assert cyc.apply_action("create_segment", {"ride": first, "name": "Hill", "from_km": .3, "to_km": 1.5})["ok"]
    hill = cyc._load()["segments"][0]["id"]
    fields = {}
    monkeypatch.setattr(state_render, "read", lambda *args: {"surfaces": [{"fields": fields}]})
    for payload, view, row, part in (
        ({"ride": "last", "part": "charts"}, "ride", first, "charts"),
        ({"ride": second}, "ride", second, "figures"),
        ({"segment": "Hill", "part": "trend"}, "segment", hill, "trend"),
        ({"view": "stats", "part": "year"}, "stats", "", "year"),
        ({"view": "setup"}, "setup", "", "bikes"),
        ({"view": "segments", "part": "new"}, "segments", "", "new"),
        ({"view": "history"}, "history", "", ""),
    ):
        goal = spec.render("cycling", "show", {**payload, "row_id": "wrong"})
        fields.update(screen=view, shown="Monday" if view == "ride" else "Hill", row_id=str(row), part=part)
        assert verify.check(goal) is True, goal
        fields["row_id"] = str(first if row == second else second)
        assert verify.check(goal) is False, goal
        fields.update(row_id=str(row), part="wrong")
        assert verify.check(goal) is False, goal


def test_the_voice_protocol_covers_every_public_handler_and_only_those(cyc):
    from widgets import validator, validator_protocol
    assert validator.static_problem(os.path.join(ROOT, "widgets", "cycling"), "cycling") is None
    with open(os.path.join(ROOT, "widgets", "cycling", "manifest.json"), encoding="utf-8") as f:
        man = json.load(f)
    assert validator_protocol.problem(man) is None
    acts, protocol = man["actions"], man["protocol"]
    assert set(acts) == set(cyc.ACTIONS)
    public = {k for k, v in acts.items() if not v.get("internal")}
    assert public == {a["to"] for a in protocol["acts"].values()} | {t["via"] for t in protocol["targets"].values()}
    from nucleo.circuit import spec
    assert cyc.apply_action("start", {})["ok"]
    for k in sorted(public):
        assert acts[k]["desc"] and spec.render("cycling", k, acts[k]["payload"]), k
    assert {"hr_zone_min", "hr_zone_max"} <= acts["start"]["payload"].keys()
    assert {"ride", "name"} <= acts["redo_segment"]["payload"].keys()
    assert set(acts["show"]["types"]["part"]) == {p for k, parts in told.PARTS.items() if k != "recording" for p in parts}
    assert protocol["acts"]["bike"]["to"] == "set_bike"
    assert acts["set_bike"]["payload"]["unassigned"] is False
    assert protocol["acts"]["readiness"]["to"] == "readiness"
    assert {"lat", "lng", "lon", "force"} <= acts["readiness"]["payload"].keys()


def test_readiness_uses_lon_only_when_lng_is_absent(cyc, monkeypatch):
    from widgets.cycling import readiness

    seen = []
    monkeypatch.setattr(readiness, "compute", lambda db, lat, lng: seen.append((lat, lng)) or {})
    for coords in ({"lon": -3.5}, {"lng": 0, "lon": -3.5}):
        assert cyc.apply_action("readiness", {"force": True, "lat": 42.5, **coords})["ok"]
    assert seen == [(42.5, -3.5), (42.5, 0)]
