"""Out of credit is a state of the LEASE, never of ⏻ (INI-089).

THE FAILURE. With no Energy lease, the fuse (`lease_renewal._blow_fuse`) called `runstate.stop(src="energy_lease")` —
the same switch as the person's ⏻. That stop froze workers, suspended the producing widgets, cut the background ticks
and refused every widget action that produces, so an account out of credit could not even stop a running activity by
hand. Pressing ⏻ started the agent, the next paid question had no lease, the fuse blew again and stopped it: ⏻ bounced.
The boot lease being refused did the same, so the account was born stopped.

THE CLASS. «Out of credit» was wired to the agent's power switch. Any widget, any account, any language.

WHAT IS PINNED HERE:
  · a denied lease leaves `runstate` running; the out-of-credit state is recorded; ⏻ off/on does not bounce;
  · the gate decides by the DECLARED spend family (`nucleo/energy/families.py`): a kind that thinks is refused and
    marks the state; a service kind (`search`, `embed`) is refused quietly; an undeclared kind thinks (fail closed);
  · a widget action through the one funnel (`widgets/server_api._dispatch`) works with no lease, and none hangs;
  · `/api/chat` and the voice token answer `no_credit`, never `stopped`;
  · migration: a STOP persisted by the old fuse is undone at boot; one the person made never is;
  · an early renewal answered no spends what the lease still holds before going out of credit;
  · a COURTESY lot the endpoint lends (`courtesy: {granted, left}`) is said once and ends the free bar;
  · RATCHET: nothing under `nucleo/energy` switches `runstate`, and no widget asks the lease;
  · DISARM: the old fuse (stop through `runstate`) turns the first test red.
"""
from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path

import httpx
import pytest

from nucleo.energy import families, limits as account_limits, lease as energy_lease

ENGINE = Path(__file__).resolve().parents[4]


class _Resp:
    def __init__(self, body):
        self.status_code = 200
        self._body = body

    def json(self):
        return self._body


class _Client:
    def __init__(self, body):
        self.body = body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None, headers=None):
        return _Resp(self.body)


def _denying_client(*a, **kw):
    class _C:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, json=None, headers=None):
            return _Resp({"ok": False, "error": "insufficient_balance", "balance": 0})
    return _C()


@pytest.fixture
def runstate(monkeypatch, tmp_path):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))   # never the operator's switch
    from nucleo import runstate as rs
    rs._reset_for_tests()
    monkeypatch.setattr(rs, "_persist", lambda value, src: rs._state.update({"value": value, "src": src}))
    from observability import identity
    monkeypatch.setattr(identity, "end_session", lambda *a, **k: {})
    monkeypatch.setattr(identity, "begin_session", lambda *a, **k: {})
    yield rs
    rs._reset_for_tests()


@pytest.fixture
def no_credit(monkeypatch):
    """A cloud machine whose lease endpoint answers no — the real fuse, with only its retry loop held."""
    energy_lease._reset_for_tests()
    account_limits._exhausted.update(reason=None, at=0.0)
    monkeypatch.setattr(energy_lease, "_persist", lambda: None)
    monkeypatch.setattr(energy_lease, "_start_retry", lambda: None)
    monkeypatch.setattr(energy_lease, "_gauge_from_lease", lambda data: None)
    monkeypatch.setattr(energy_lease, "enabled", lambda: True)
    monkeypatch.setenv("CONTROL_PLANE_URL", "https://lease.example.test")
    monkeypatch.setattr(httpx, "AsyncClient", _denying_client)
    energy_lease._loaded = True
    yield
    energy_lease._reset_for_tests()
    account_limits._exhausted.update(reason=None, at=0.0)


def _deny():
    assert asyncio.run(energy_lease._request("boot")) is False


# ── the class: out of credit never touches ⏻ ─────────────────────────────────────────────────────────────────

def test_a_denied_lease_leaves_the_agent_running_and_power_does_not_bounce(runstate, no_credit):
    _deny()
    assert not runstate.stopped(), "running out of credit stopped the agent: that is ⏻'s switch, not the lease's"
    assert account_limits.exhausted()["reason"] == energy_lease.CAUSE_DENIED, "the out-of-credit state was not recorded"
    # ⏻ is the person's: off, then on — and a thinking question right after must not switch it off again.
    asyncio.run(runstate.stop("operator"))
    asyncio.run(runstate.start("operator"))
    assert energy_lease.check("llm") is False
    assert energy_lease.check("worker") is False and runstate.blocks_new_work(who="test") is True
    assert not runstate.stopped(), "⏻ bounced: a refused thinking call switched the agent off again"


def test_a_service_kind_is_refused_quietly_and_a_thinking_one_marks_the_state(no_credit):
    assert energy_lease.check("search") is False and energy_lease.check("embed") is False
    assert account_limits.exhausted() is None, "a refused search marked the whole account out of credit"
    assert energy_lease.check("decision") is False
    assert account_limits.exhausted() is not None


def test_an_undeclared_kind_thinks():
    assert families.thinks("a_kind_added_next_year") and families.thinks("")
    assert not families.thinks("search") and not families.thinks("embed")
    assert all(families.thinks(k) for k in ("llm", "worker", "decision", "agent", "voice"))


def test_an_early_renewal_denied_spends_what_the_lease_still_holds(no_credit):
    """Half spent, the renewal is answered no: the 25 Energy still in the lease were granted and are spent first —
    out of credit begins when they run out, never while the lease holds Energy."""
    import time
    energy_lease._state.update({"lease_id": "L1", "granted": 50.0, "spent": 25.0,
                                "expires_at": time.time() + 1800, "at": time.time(), "cause": None})
    assert asyncio.run(energy_lease._request("half_spent")) is True
    assert energy_lease.remaining() == 25.0 and energy_lease.allowed()
    assert account_limits.exhausted() is None, "a lease with Energy left was put out of credit"
    energy_lease._state["spent"] = 50.0
    assert asyncio.run(energy_lease._request("exhausted")) is False
    assert account_limits.exhausted()["reason"] == energy_lease.CAUSE_DENIED


def test_a_courtesy_lot_is_said_once_and_the_bar_stays_normal(no_credit, monkeypatch):
    from voice import observer
    said = []
    monkeypatch.setattr(observer, "emit", lambda kind, label, text="", role="", extra=None, **k: said.append(
        (kind, label, dict(extra or {}))))
    account_limits._exhausted.update(reason=energy_lease.CAUSE_DENIED, at=1.0)
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: _Client({
        "ok": True, "lease_id": "C1", "energy": 50.0, "ttl_s": 1800, "courtesy": {"granted": 50, "left": 1}}))
    assert asyncio.run(energy_lease._request("exhausted")) is True
    assert account_limits.exhausted() is None, "a courtesy lot is a lease: the free bar must not stay"
    assert [e for e in said if e[1] == "courtesy"] == [("energy", "courtesy", {"courtesy": 50.0, "courtesy_left": 1})]
    said.clear()
    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: _Client(
        {"ok": True, "lease_id": "L2", "energy": 50.0, "ttl_s": 1800}))
    assert asyncio.run(energy_lease._request("half_spent")) is True
    assert not [e for e in said if e[1] == "courtesy"], "an ordinary lease was announced as a courtesy lot"


# ── what keeps working by hand ───────────────────────────────────────────────────────────────────────────────

def test_a_widget_action_works_without_a_lease_and_none_hangs(runstate, no_credit):
    from widgets import server_api
    from widgets.timer import data as timer
    _deny()
    timer.apply_action("reset", {})
    try:
        async def go():
            set_ = await asyncio.wait_for(server_api._dispatch("timer", "set", {"seconds": 600}), 5)
            reset = await asyncio.wait_for(server_api._dispatch("timer", "reset", {}), 5)
            return set_, reset
        set_, reset = asyncio.run(go())
        assert set_.get("ok") is True and reset.get("ok") is not False, (set_, reset)
        assert timer.view_data()["running"] is False, "the stop by hand did not reach the card"
    finally:
        timer.apply_action("reset", {})


def _body(resp) -> dict:
    return json.loads(resp.body.decode("utf-8"))


def test_chat_and_voice_answer_no_credit_not_stopped(runstate, no_credit, monkeypatch):
    from server import livekit_api, screens_api
    _deny()
    r = asyncio.run(screens_api.chat(text="hola", dev="", cid=""))
    assert r.status_code == 402 and _body(r) == {"ok": False, "reason": "no_credit"}
    t = livekit_api.token()
    assert t.status_code == 402 and _body(t) == {"error": "no_credit"}


# ── migration of the old fuse's stop ─────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("src,undone", [(energy_lease.STOP_SRC, True), ("operator", False)])
def test_a_stop_left_by_the_old_fuse_is_undone_at_boot(runstate, no_credit, monkeypatch, src, undone):
    asyncio.run(runstate.stop(src))
    started = []

    async def _start(src=""):
        started.append(src)
    monkeypatch.setattr(runstate, "start", _start)

    async def go():
        task = energy_lease.start_at_boot()
        await task
        await asyncio.sleep(0)
    asyncio.run(go())
    assert started == ([energy_lease.STOP_SRC] if undone else []), "the person's own stop must never be undone"


# ── ratchets ─────────────────────────────────────────────────────────────────────────────────────────────────

def _product_files(prefix: str):
    out = subprocess.run(["git", "ls-files", f"{prefix}*.py"], cwd=ENGINE, capture_output=True, text=True).stdout
    return [p for p in out.split() if p]


def test_nothing_in_the_energy_package_switches_the_agent_off():
    offenders = [p for p in _product_files("nucleo/energy/")
                 if re.search(r"runstate\.stop\(", (ENGINE / p).read_text(encoding="utf-8"))]
    assert offenders == [], f"out of credit switched ⏻ again: {offenders}"


def test_no_widget_asks_the_lease():
    """A widget spends only through a declared door (a model, a search key); deciding by the lease itself is how one
    stops working by hand without credit."""
    offenders = [p for p in _product_files("widgets/")
                 if re.search(r"energy\.lease|energy_lease|lease_gate", (ENGINE / p).read_text(encoding="utf-8"))]
    assert offenders == [], offenders


# ── DISARM ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_disarm_the_old_fuse_reds_the_class_test(runstate, no_credit, monkeypatch):
    from nucleo.energy import lease_renewal
    real = lease_renewal._blow_fuse

    def old_fuse(*, verdict=False):          # the old fuse's effect: the switch thrown, by the lease
        runstate._state.update({"value": runstate.STOPPED, "src": energy_lease.STOP_SRC})
        real(verdict=verdict)
    monkeypatch.setattr(energy_lease, "_blow_fuse", old_fuse)
    with pytest.raises(AssertionError):
        test_a_denied_lease_leaves_the_agent_running_and_power_does_not_bounce(runstate, None)


def test_while_the_boot_lease_is_pending_voice_and_chat_say_starting(runstate, no_credit):
    """Boot asked and nobody answered yet: a refusal now is «wait», never «no credit» — a 402 sent the page's
    voice into a loop that opened and closed the microphone. The state is not marked either."""
    from server import livekit_api, screens_api
    energy_lease._booting = True
    try:
        t = livekit_api.token()
        assert t.status_code == 503 and _body(t) == {"error": "voice_starting"}
        r = asyncio.run(screens_api.chat(text="hola", dev="", cid=""))
        assert r.status_code == 503 and _body(r)["reason"] == "starting"
        assert account_limits.exhausted() is None
    finally:
        energy_lease._booting = False
    t = livekit_api.token()
    assert t.status_code == 402 and _body(t) == {"error": "no_credit"}, "with no request pending it is out of credit"
