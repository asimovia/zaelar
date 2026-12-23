"""His «quiet» on the route withdraws the turn already waiting and stays HIS setting (V2-980-T2).

Measured (cloud, 2026-12-23): `mute_guidance` landed and was verified, and the turn accepted two seconds before was
still said. A turn the map hands to the out-of-turn mouth stands only while his voice is on: it asserts so
(`detail.asserts`, the card's own tell, `widgets/late_report`), and his mute reports the contrary, so every door that
re-reads a line before saying it (`notice_ask.moot`) drops it. An alert on the road asserts nothing: never withdrawn.
The voice is the map's setting, not the trip's: stopping, a new destination and a restart keep it.
Disarms: a turn armed without its assertion; the mute stored on the trip.
"""
from __future__ import annotations

import pytest

from widgets import store

DEV = "mobile:nav"


@pytest.fixture
def mapa(tmp_path, monkeypatch):
    from nucleo.pulse import say_soon
    from widgets import late_report
    from widgets.map import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(data, "_location_on", lambda: True)
    monkeypatch.setattr(late_report, "_contrary", {})
    store.save("map", {**data._load(), "places": []})
    armed: list = []
    monkeypatch.setattr(say_soon, "notify_soon", lambda text, **k: armed.append((text, k)) or True)
    data.armed = armed
    return data


def _turn(mapa, step, **extra):
    trip = store.load("map")["guidance"]["trip"]
    return mapa.apply_action("announce", {"trip": trip, "route": "r1", "dev": DEV, "step": step,
                                          "text": f"w_turn {step}", **extra})


def _stands(k) -> bool:
    from nucleo import circuit
    return circuit.still_owed_by(((k.get("detail") or {}).get("asserts")))


def test_a_turn_accepted_and_then_muted_is_never_said(mapa):
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    assert _turn(mapa, 1)["ok"]
    (_text, k), = mapa.armed
    assert (k.get("detail") or {}).get("asserts", {}).get("widget") == "map", "THE BUG: the turn asserts nothing"
    assert _stands(k), "a turn with his voice on stands"
    assert mapa.apply_action("mute_guidance", {})["muted"] is True
    assert not _stands(k), "THE BUG: the turn accepted before his mute still stands, and is said"
    assert store.load("map")["guidance"], "the route keeps guiding"


def test_without_the_mute_the_turn_stands_and_an_alert_never_asserts(mapa):
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    assert _turn(mapa, 1)["ok"] and _turn(mapa, 2, kind="alert")["ok"]
    (_t1, turn), (_t2, alert) = mapa.armed
    assert _stands(turn)
    mapa.apply_action("mute_guidance", {})
    assert "detail" not in alert, "an alert on the road is not a turn: his silence never withdraws it"


def test_his_silence_stays_across_stop_a_new_trip_a_reroute_and_a_restart(mapa):
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    mapa.apply_action("mute_guidance", {})
    assert mapa.apply_action("stop_navigation", {})["ok"]
    assert mapa.apply_action("navigate", {"destination": "3.001,1.001", "dev": DEV})["ok"]
    assert _turn(mapa, 1)["muted"] is True and mapa.armed == [], "THE BUG: a new trip spoke again"
    assert _turn(mapa, 1, route="r2")["muted"] is True and mapa.armed == [], "a reroute while muted said its turn"
    assert mapa._load()["muted"] is True and mapa.view_data()["muted"] is True, "a restart reads his setting"
    assert mapa.apply_action("unmute_guidance", {})["muted"] is False
    assert _turn(mapa, 2)["ok"] and [t for t, _k in mapa.armed] == ["w_turn 2"], "«vuelve a hablar» speaks again"


def test_a_mute_kept_on_the_trip_before_is_read_as_his_setting(mapa):
    store.save("map", {**store.load("map"), "guidance": {"trip": "1", "muted": True}})
    assert mapa._load()["muted"] is True


def test_the_state_reads_the_maps_setting_not_the_trips():
    from widgets import runtime
    assert runtime.get("map")["state"]["order"]["muted"] == "muted"


@pytest.mark.parametrize("mute", [True, False])
def test_a_turn_claimed_for_the_mouth_is_not_handed_over_after_his_mute(tmp_path, monkeypatch, mute):
    """The real ledger: the turn reaches the manager's voice (claimed), he mutes, and when the mouth asks for its next
    line — or the state lists what arrived — the turn is not there. Without the mute it is."""
    import asyncio

    from memory import db as memdb
    from nucleo.conversation_host import owed
    from nucleo.pulse import notice_claim, notices, say_soon
    from widgets import late_report
    from widgets.map import data
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    memdb.reset_db(); memdb.get_db()
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(data, "_location_on", lambda: True)
    monkeypatch.setattr(late_report, "_contrary", {})
    monkeypatch.setattr(notice_claim, "held_for_the_manager", lambda: True)
    store.save("map", {**data._load(), "places": []})
    rows: list = []

    async def run():
        assert data.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
        trip = store.load("map")["guidance"]["trip"]
        monkeypatch.setattr(say_soon, "notify_soon", lambda text, **k: rows.append(asyncio.ensure_future(
            notices.notify(k.pop("title"), text, **k))) or True)
        data.apply_action("announce", {"trip": trip, "route": "r1", "dev": DEV, "step": 1, "text": "w_turn right"})
        got = await rows[0]
        assert got["state"] == "claimed", got
        if mute:
            data.apply_action("mute_guidance", {})
        return got
    try:
        got = asyncio.run(run())
        arrived = [o.text for o in owed.NoticesOwed().arrived("")]
        line = owed.NoticesOwed().next("w")
        if mute:
            assert arrived == [] and line is None, "THE BUG: the mouth still had the turn after his mute"
            assert notices.get(got["id"])["state"] == "dropped"
        else:
            assert arrived == ["w_turn right"] and line is not None and line.text == "w_turn right"
    finally:
        memdb.reset_db()


@pytest.mark.parametrize("ends, act, payload", [
    (True, "stop_navigation", {}),
    (False, "clear", {}),                                                    # the pins only: the trip stays (V2-980-T3)
    (True, "navigate", {"destination": "3.001,1.001", "dev": DEV}),
    (False, "navigate", {"destination": "2.001,1.001", "dev": DEV}),         # the same order repeated: the same trip
    (False, "navigate", {"destination": "2.001,1.001", "dev": "desktop:other"}),   # another screen takes it
    (False, "add", {"places": [{"name": "w_pin", "lat": 2.5, "lon": 1.5}]}),
])
def test_a_trip_that_ends_or_is_replaced_withdraws_its_waiting_turn(mapa, ends, act, payload):
    """A turn stands while ITS trip is guided: stop, clear or another destination withdraw it, in the one place that
    sees the trip change (`apply_action`); the same trip kept withdraws nothing."""
    assert mapa.apply_action("navigate", {"destination": "2.001,1.001", "dev": DEV})["ok"]
    trip = store.load("map")["guidance"]["trip"]
    assert _turn(mapa, 1)["ok"]
    (_text, k), = mapa.armed
    mapa.apply_action(act, payload)
    kept = (store.load("map").get("guidance") or {}).get("trip") == trip
    assert kept is not ends, (act, payload)
    why = "left the old trip's turn standing" if ends else "withdrew the turn of the trip kept"
    assert _stands(k) is not ends, f"THE BUG: {act} {why}"
