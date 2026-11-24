"""NOW is his local time, with its zone named and its offset (node 13.105, V2-941, v3.1 B7l — live on a text-only
engine: «what time is it?» at 08:54 CET was answered «7:54»).

The prompt's NOW block took the zone from a field the manager never filled: every time it gave was UTC. The `Clock`
port now says the local zone at an instant (`zone(now_ms)`: offset and name — summer time included), the host's clock
reads the same local time the old turn reads, and NOW writes it with its name and offset; the times of his entries in
INPUT use the same zone. A clock with no zone is UTC, said as UTC.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone

from conversation.ports import Done
from conversation.testing.scripted_model import reply
from nucleo.conversation_host.clock import SystemClock
from tests.conversation.unit.convkit import Harness

#: 2026-11-20 07:54 UTC — 08:54 in Madrid (CET, UTC+01:00)
AT = int(datetime(2026, 11, 20, 7, 54, tzinfo=timezone.utc).timestamp() * 1000)


def test_the_prompt_says_his_local_time_with_its_zone(store):
    h = Harness(store, grace=False)
    h.clock.wall0, h.clock._zone = AT, (60, "CET")
    h.model.default = lambda ids: [reply("w1"), Done()]
    h.typed("w0", 0)
    h.settle(2000)
    state = h.model.calls[0].prompt.state
    assert "Fri 2026-11-20 08:54 CET (UTC+01:00)" in state and "07:54" not in state
    assert "· 01:00:00]" in h.model.calls[0].prompt.input               # his entry (sealed at 0 UTC), same zone


def test_a_clock_with_no_zone_says_utc(store):
    h = Harness(store, grace=False)
    h.clock.wall0 = AT
    c = h.clock                                                            # the port's zone is optional
    h.conv.clock = type("Bare", (), {"now_ms": lambda self: c.now_ms(), "mono_ms": lambda self: c.mono_ms(),
                                     "sleep_until": lambda self, t: c.sleep_until(t)})()
    h.model.default = lambda ids: [reply("w1"), Done()]
    h.typed("w0", 0)
    h.settle(2000)
    assert "07:54 UTC (UTC+00:00)" in h.model.calls[0].prompt.state


def test_the_hosts_clock_reads_the_local_zone_summer_time_included():
    before = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Madrid"
    time.tzset()
    try:
        july = int(datetime(2026, 7, 1, 12, tzinfo=timezone.utc).timestamp() * 1000)
        assert SystemClock().zone(AT) == (60, "CET") and SystemClock().zone(july) == (120, "CEST")
    finally:
        if before is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = before
        time.tzset()


# INI-042 #54 — on a hosted machine the process zone is UTC: at 16:51 in Madrid the agent said «son las 15:51». His
# zone has ONE source: the screen he holds says it when it opens the stream (`/events?tz=`), the settings keep it as
# the account's last known zone and apply it to the process, so every local time — the manager's clock, a naive
# `now()`, `astimezone()` — reads his time. Unknown → the machine's zone.
import asyncio  # noqa: E402

import pytest  # noqa: E402

#: (zone, offset at AT in minutes, name at AT) — a European zone and one that is not
ZONES = [("Europe/Madrid", 60, "CET"), ("America/Los_Angeles", -480, "PST"), ("Asia/Tokyo", 540, "JST")]


@pytest.fixture
def utc_host(tmp_path, monkeypatch):
    """A hosted machine: the process in UTC and no zone kept for him yet."""
    from config import settings
    monkeypatch.setattr(settings, "SETTINGS_FILE", tmp_path / "settings.json")
    before = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    time.tzset()
    yield settings
    os.environ["TZ"] = before or ""
    if before is None:
        os.environ.pop("TZ", None)
    time.tzset()


@pytest.mark.parametrize("zone,offset,name", ZONES)
def test_the_zone_his_screen_says_is_the_one_every_local_time_reads(utc_host, zone, offset, name):
    from server.voice_api import events
    asyncio.run(events(dev="web:t", tz=zone))                 # his screen opens the stream from where he is
    assert SystemClock().zone(AT) == (offset, name)           # the manager's NOW
    local = datetime.fromtimestamp(AT / 1000).astimezone()    # any naive local time in the engine
    assert local.utcoffset().total_seconds() // 60 == offset and local.tzname() == name
    assert utc_host.user_zone() == zone                       # kept as his last known zone


@pytest.mark.parametrize("zone,offset,name", ZONES)
def test_after_a_restart_his_last_known_zone_holds_until_a_screen_says_another(utc_host, zone, offset, name):
    utc_host.note_zone(zone)
    os.environ["TZ"] = "UTC"                                  # a new process on the hosted machine
    time.tzset()
    utc_host.load_into_env()
    assert SystemClock().zone(AT) == (offset, name)


def test_a_zone_that_is_not_one_changes_nothing(utc_host):
    for bad in ("", "Mars/Olympus", "../../etc/passwd", "Europe/Madrid;rm", "x" * 80):
        assert utc_host.note_zone(bad) is False
    assert SystemClock().zone(AT) == (0, "UTC") and utc_host.user_zone() == ""


def test_the_screen_says_its_zone_when_it_opens_the_stream():
    from pathlib import Path
    sse = (Path(__file__).resolve().parents[3] / "frontend/app/services/sse.js").read_text(encoding="utf-8")
    assert "resolvedOptions().timeZone" in sse and '"&tz="' in sse


# A screen that is not his — a support view or a test harness opening his agent under `?zaelar_client=`, or a browser a
# program drives — says where IT is, not where he is: his zone is written only by his own screens (V2-939's facts).
@pytest.mark.parametrize("client,auto", [("support-view", ""), ("", "1"), ("harness", "1")])
def test_a_screen_that_is_not_his_never_moves_his_zone(utc_host, client, auto):
    from server.voice_api import events
    asyncio.run(events(dev="web:his", tz="Europe/Madrid"))                    # his screen, from where he is
    asyncio.run(events(dev="web:other", tz="Asia/Tokyo", client=client, auto=auto))
    assert utc_host.user_zone() == "Europe/Madrid" and SystemClock().zone(AT) == (60, "CET")
    assert utc_host.note_zone("Asia/Tokyo", client=client, automated=auto == "1") is False


def test_the_screen_says_whether_it_is_his_when_it_opens_the_stream():
    from pathlib import Path
    root = Path(__file__).resolve().parents[3] / "frontend/app/services"
    sse, api = ((root / f).read_text(encoding="utf-8") for f in ("sse.js", "api.js"))
    assert '"&client="' in sse and '"&auto=1"' in sse and "CLIENT_TAG" in sse and "AUTOMATED" in sse
    assert "export const AUTOMATED = " in api and "navigator.webdriver === true" in api
