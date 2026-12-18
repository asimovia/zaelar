"""A flow the pulse's sweep closes stays closed: the id it reads from the events table is the id its close is stored
under, with the stored payloads tagged or not (`bus/log.payload_fields` is what the tagger never rewrites), and a
client telemetry row is never a flow (`server/voice_api.client_log` keeps it under its own field; the correlation
column takes only a string). Real flows still close once; a live task and an open question still keep theirs open
(`test_loop.py`)."""
import asyncio
import time

import pytest

import bus
from memory import db as memdb
from nucleo.pulse import loop as nloop
from nucleo.pulse import sparks

# Two flow ids that share their first characters and that the tagger, by their shape, would read as free text
# (spaces, a run of digits) — what a trace id of an unexpected shape looks like when it reaches the column.
_KEYS = ("flow 1734567890123 seq 4 route", "flow 1734567890123 seq 4 cut")


@pytest.fixture(params=[True, False], ids=["obfuscated", "plain"])
def wired(request, tmp_path, monkeypatch):
    from bus import log as _log
    from config import privacy
    from observability import identity
    from voice import observer, trace

    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setattr(privacy, "observability", lambda: True)
    monkeypatch.setattr(privacy, "obfuscate", lambda: request.param)
    memdb.reset_db()
    memdb.get_db()
    bus.reset()
    _log._conn = None
    _log.detach(bus)
    _log.attach(bus)
    identity.end_session("test")
    observer.clear_log()
    trace.adopt("")
    yield
    identity.end_session("test")
    observer.clear_log()
    trace.adopt("")
    _log.detach(bus)
    _log._conn = None
    memdb.reset_db()
    bus.reset()


async def _noop(title, text):
    return None


def _loop():
    gate = sparks.SparkGate(daily_max=0, min_gap_s=0, prob=0.0, clock=lambda: 0.0, rng=lambda: 1.0)
    return nloop.OrchestratorLoop(spark_gate=gate, deliver=_noop, consolidate_every_s=1e9)


def _sweep(lp, at: float) -> None:
    from bus import log
    log.drain()                                          # the sweep reads what the bus has written
    lp._last_stale_flow_check = 0.0                      # each call is a sweep of its own, not a throttled repeat
    asyncio.run(lp._supervise_stale_flows(at))
    log.drain()


def _flows(sid: str) -> dict:
    from bus import log
    from observability import flows
    log.drain()
    return {f["corr_id"]: f for f in flows.flows(limit=200, session_id=sid)}


def _open(key: str) -> None:
    from voice import observer
    observer.emit("trace", "turno", text="a turn", extra={"trace": key})


def test_two_sweeps_leave_one_close_per_flow(wired):
    from observability import identity
    for key in _KEYS:
        _open(key)
    sid = identity.session_id()
    before = _flows(sid)
    assert set(before) == {k[:64] for k in _KEYS}
    lp = _loop()
    late = time.time() + lp._stale_flow_secs + 1
    _sweep(lp, late)
    _sweep(lp, late + lp._stale_flow_check_every_s + 1)
    after = _flows(sid)
    assert set(after) == set(before), "a close stored under another key opens a flow of its own"
    assert all(f["ended_events"] == 1 for f in after.values()), "each flow is closed once, and its close counts"


def test_a_flow_of_another_session_is_left_to_its_own(wired):
    from observability import identity
    _open(_KEYS[0])
    first = identity.session_id()
    identity.end_session("test")
    _open(_KEYS[1])
    second = identity.session_id()
    lp = _loop()
    _sweep(lp, time.time() + lp._stale_flow_secs + 1)
    assert _flows(second)[_KEYS[1]]["ended_events"] == 1
    assert _flows(first)[_KEYS[0]]["ended_events"] == 0, "a sweep closes only its own session's flows"


def test_a_client_telemetry_row_opens_no_flow(wired):
    from observability import identity
    from server import voice_api
    from voice import observer
    sid = identity.session_id()                          # the session is open, as in a live conversation
    row = {"step": "route", "out": "bt_hfp", "at": 1734567890123, "seq": 36}
    asyncio.run(voice_api.client_log({"label": "audio", "text": "route bt_hfp #36", "trace": row}))
    observer.emit("client", "audio", text="an older shape", extra={"trace": row})
    assert _flows(sid) == {}, "a telemetry row is no flow"
    kept = [e for e in observer.debug_events(kind="client") if e.get("audio")]
    assert kept and kept[0]["audio"]["step"] == "route", "the row is kept, under its own field"
