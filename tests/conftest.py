"""Suite-root conftest.py — ISOLATION guarantees that apply to ALL tests.

## The agent starts RUNNING in every test (V2-092)

Since the global switch (`nucleo/runstate.py`) exists, “is the agent stopped?” governs real paths:
background cycles do not call `tick()`, crons do not fire, no new work is opened, and the widgets they
produce refuse to start. That switch **is persisted in the operator's database**, so without this fixture
the suite would depend on an ENVIRONMENTAL state: running the tests with ⏻ off in the real session caused
`test_background.py::test_scheduler_ticks_a_passive_widget` to fail, and the failure did not point to anything in
the test — it really happened on 2026-08-13, while the feature itself was being built.

The cache is kept IN PROCESS (nothing is written to any database), so a test that wants to stop the agent still
can — call `runstate.stop()` and it takes precedence (see `tests/agent_headless/unit/test_runstate.py`, which also uses its
own temporary database).
"""
from __future__ import annotations

import sys

import pytest


@pytest.fixture(autouse=True)
def _agente_en_marcha(monkeypatch):
    """…and with a language (V2-765): a missing language also reads as STOPPED, and whether the workspace the
    suite runs against has one is exactly the kind of environmental state this fixture exists to remove. The
    gate's own tests turn it back on with `ZAELAR_LANGUAGE_GATE=1`."""
    from nucleo import runstate
    monkeypatch.setenv("ZAELAR_LANGUAGE_GATE", "0")
    runstate._state.update({"value": runstate.RUNNING, "at": 0.0, "src": "test"})
    yield
    runstate._reset_for_tests()


@pytest.fixture(autouse=True)
def _no_line_of_ours_is_carried_over():
    """Each test starts with no line of ours said and no run recorded: `conversation_host.route` keeps the last line
    we said and which run was shown it as process state, and a test that said one decided what OPEN showed in the
    next (the class of `_no_screen_is_open`)."""
    from nucleo.conversation_host import route
    route.reset()
    yield


@pytest.fixture(autouse=True)
def _no_screen_is_open():
    """Each test starts with NO screen open and nobody in front of one. `voice.screens` is the process's registry of
    open screens and his presence; a test that attached or touched one left it for the next, and whatever reads
    presence (`notices.someone_looking`) then answered by the ORDER the suite ran in (2026-12-05: a notice said
    `shown` instead of `owed`). A test that needs a screen opens its own."""
    from voice import screens
    screens._reset_for_tests()
    yield
    screens._reset_for_tests()


def _in_the_suites_workspace(root) -> bool:
    """Is `root` the temp workspace the root conftest made for this run (never one a runner pointed at)?"""
    import os
    from pathlib import Path
    made = (os.environ.get("ZAELAR_TEST_WORKSPACE") or "").strip()
    return bool(made) and Path(root).resolve() == Path(made).resolve()


@pytest.fixture(autouse=True)
def _no_daemon_is_configured():
    """Each test starts with NO local daemon configured. The daemon keeps its port and token in `daemon.json` under the
    workspace, which the suite shares: a daemon test that measured its browser wrote one there, with the default port,
    and every later test that asks the loopback daemon (`daemon_link.sync`) then reached whatever listens on that port
    on this machine — the operator's own daemon — and answered by the ORDER the suite ran in (2026-12-05: a sign-in
    window opened on the real daemon, not the test's). A test that needs a daemon configures its own. It deletes ONLY
    inside the temp workspace the root conftest created (`ZAELAR_TEST_WORKSPACE`): a runner pointed at a real
    workspace keeps its daemon."""
    from nucleo import workspace
    if _in_the_suites_workspace(workspace.root()):
        (workspace.root() / "config" / "daemon" / "daemon.json").unlink(missing_ok=True)
    if "daemon.config" in sys.modules:
        sys.modules["daemon.config"].reset_cache()
    yield


@pytest.fixture(autouse=True)
def _reranker_deja_de_depender_de_la_maquina():
    """The LOCAL reranker downloads its HuggingFace model, and the suite claimed to be “offline” without being so (2026-08-23).

    `memory/rerank.py::_cfg()` reads `config/v2.py` FIRST and only falls back to the environment if there is no config. That is the product
    rule —“the store OVERRIDES `.env`”— and is NOT changed here. The problem is that this file is
    GITIGNORED: it is the config for EACH machine. On the operator's machine `rerank_provider='local'` was set without the model in
    cache, so `MEMORY_RERANK=off` did not turn anything off and any test that reached the reranker started
    DOWNLOADING. Measured: the memory suite went from 34 s to hanging **without a line of test code changing**, and three
    pytest processes became blocked waiting for one another on the file lock.

    What fails silently is the expensive part: a test that claims to be deterministic and reaches the network does not report an error, it
    hangs — or worse, measures something else. So INSIDE the suite the environment wins, and by default the reranker is
    off. A test that genuinely wants to measure it sets `MEMORY_RERANK` and takes precedence.

    PRODUCTION precedence remains exactly as it was: this lives only in conftest.

    ⚠️ It does NOT use `monkeypatch`, and this is not a style preference: requesting it here instantiates that fixture at the MOST
    OUTER level of the entire suite, so its patches are undone AFTER the teardown of any module fixture.
    Measured when it was introduced: `test_session_rotation.py` became ERROR because its own `_clean`
    called, on exit, the function that the test had patched to blow up — a root-conftest fixture cannot reorder
    the lifecycle of the others. Saving and restoring by hand does not affect that order.
    """
    import os
    from memory import rerank

    previo_env = os.environ.get("MEMORY_RERANK")
    os.environ["MEMORY_RERANK"] = previo_env if previo_env is not None else "off"
    real_cfg = rerank._cfg

    def _el_entorno_manda_en_la_suite() -> dict:
        return {**real_cfg(), "rerank_provider": os.environ["MEMORY_RERANK"]}

    rerank._cfg = _el_entorno_manda_en_la_suite
    try:
        yield
    finally:
        rerank._cfg = real_cfg
        if previo_env is None:
            os.environ.pop("MEMORY_RERANK", None)
        else:
            os.environ["MEMORY_RERANK"] = previo_env


@pytest.fixture(autouse=True)
def _the_video_api_is_never_asked_with_a_real_key():
    """The video door asks the YouTube Data API first when `YOUTUBE_API_KEY` is set (INI-090 S5). Inside the suite
    the key is hidden, so a test that drives the video card reads the page double it installed, never the API with
    the key of whoever runs it. A test that means the API sets the key itself (`monkeypatch.setenv`) and fakes the
    transport. No `monkeypatch` here, for the same reason as the fixtures below."""
    import os
    held = os.environ.pop("YOUTUBE_API_KEY", None)
    try:
        yield
    finally:
        os.environ.pop("YOUTUBE_API_KEY", None)
        if held is not None:
            os.environ["YOUTUBE_API_KEY"] = held


@pytest.fixture(autouse=True)
def _cloud_embeddings_never_reach_the_network():
    """The embeddings titular became a PAID provider (V2-501) — and that turned half the suite into its
    customer without anyone deciding so.

    Measured 2026-08-30, the moment the table changed: three autodetection tests in `test_embeddings.py`
    started failing with `assert 'cloud' == 'fastembed'`. They were not broken: they probed the new rung, and
    since the operator's machine DOES have `OPENAI_API_KEY` in its environment, the probe went out to the
    internet and came back with a real vector. That is the worst shape of this failure: the tests neither hang
    nor complain, they simply measure the network of whoever runs them — green on a laptop with a key, red in
    CI without one, and a bill nobody asked for.

    So INSIDE the suite the cloud backend behaves like an unavailable provider, a path the module already knows
    how to walk (returning `None` = "did not answer" → defer the vector, never change the space). A test that
    genuinely wants to measure it patches `_cloud_embed` itself, or sets `ZAELAR_TEST_EMBED_CLOUD=1` to let the
    real call through.

    No `monkeypatch`, for the same reason as the reranker fixture above: requesting it here instantiates it at
    the outermost level and its patches are undone AFTER any module fixture's teardown.
    """
    import os
    from memory import embeddings as emb

    if os.environ.get("ZAELAR_TEST_EMBED_CLOUD") == "1":
        yield
        return
    # The GENUINE function, captured once. Re-reading `emb._cloud_embed` per test captured whatever the previous
    # test left there: a test that monkeypatches `_cloud_embed` is undone by monkeypatch AFTER this fixture
    # restores, so the attribute comes back as this fixture's own stub — and the next test's `_REAL_CLOUD_EMBED`
    # was a lambda returning None (V2-778 F6-43: the metering test went red only when run after the outage test).
    real = getattr(emb, "_GENUINE_CLOUD_EMBED", None)
    if real is None:
        real = emb._cloud_embed
        emb._GENUINE_CLOUD_EMBED = real
    # Kept reachable by hand for the one test that DOES have to measure the real function (with `urlopen`
    # patched, no network): without this the original is unreachable while the fixture is installed.
    emb._REAL_CLOUD_EMBED = real
    emb._cloud_embed = lambda texts, *, timeout=None: None
    try:
        yield
    finally:
        emb._cloud_embed = real


@pytest.fixture(autouse=True)
def _jev_never_reaches_the_network_and_starts_closed():
    """The decision model is a PAID remote API, and inside the suite it behaves like the embeddings above: a test
    that fires a turn brief without faking the transport used to go out to the internet with the operator's real
    key (measured 2026-09-28: six real calls in one run of `tests/voice/unit`).

    That was invisible while the provider answered fast. The day it went slow those calls timed out, three in a row
    opened the module's circuit breaker — which is process-global — and twelve Jev tests further down the run read
    «disabled» and failed, while each one passed on its own.

    So: the endpoint is a closed local port — a call that was not faked fails at once, offline and unbilled, the
    way an unreachable provider fails (every test that means to talk to Jev fakes the transport already) — and the
    breaker starts closed for every test. `ZAELAR_TEST_JEV_LIVE=1` lets the real call through. Set and restored by
    hand, without `monkeypatch`, for the ordering reason given on the reranker fixture."""
    import os
    from nucleo import jev

    saved_endpoint, saved_breaker = jev.ENDPOINT, dict(jev._breaker)
    jev._breaker.update({"fails": 0, "open_until": 0.0})
    if os.environ.get("ZAELAR_TEST_JEV_LIVE") != "1":
        jev.ENDPOINT = "http://127.0.0.1:9/v1/systemone"
    try:
        yield
    finally:
        jev.ENDPOINT = saved_endpoint
        jev._breaker.clear()
        jev._breaker.update(saved_breaker)


@pytest.fixture(autouse=True)
def _composers_never_reach_the_network(monkeypatch):
    """A finished errand's spoken line (`spoken_delivery.line`) and its turn into the session's language
    (`spoken_lang`) are small PAID model calls. Inside the suite they compose nothing, so a delivery is its summary —
    measured twice (2026-09-29, 2026-11-25): on a machine with a model configured the delivery was rewritten by a real
    call. Tests of the composers turn them back on and fake the client. `ZAELAR_TEST_LLM_LIVE=1` lets them through."""
    import os
    if os.environ.get("ZAELAR_TEST_LLM_LIVE") != "1":
        from i18n import spoken_lang
        from nucleo.workers import spoken_delivery
        monkeypatch.setattr(spoken_delivery, "LIVE", False)
        monkeypatch.setattr(spoken_lang, "LIVE", False)


@pytest.fixture(autouse=True)
def _a_worded_line_never_reaches_the_network(monkeypatch):
    """`nucleo/wording.py` hands every fact the engine says to a PAID model (V2-933). Inside the suite it answers
    nothing, so each line is its plain fallback — deterministic, offline. The tests of the wording itself give it
    their own model (`wording._ask`)."""
    try:
        from nucleo import wording
        monkeypatch.setattr(wording, "_ask", lambda system, user, seat: "")
    except Exception:  # noqa: BLE001 — a tree without the module has nothing to keep offline
        pass


@pytest.fixture(autouse=True)
def _the_asked_reader_never_reaches_the_network(monkeypatch):
    """`nucleo/request/asked.py` reads with a PAID model whether he asked for the work an act starts (V2-950). Inside
    the suite it reads every call as his order — the contract the suite's acts were written for — offline; the tests
    of the reader give it their own verdicts (`asked._ask`)."""
    try:
        from nucleo.request import asked
        monkeypatch.setattr(asked, "_ask", lambda system, user: asked.REQUESTED)
    except Exception:  # noqa: BLE001 — a tree without the module has nothing to keep offline
        pass


@pytest.fixture(autouse=True)
def _the_spec_ledger_starts_empty():
    """V2-776 L1 keeps the open end states in one in-process ledger (`nucleo.circuit.spec._OPEN`); a test that dispatched a
    data-op left its spec open, and every later brief asked an `end_state` question it never expected — measured
    2026-09-30, a wide voice run went red in files that pass alone."""
    import sys
    mod = sys.modules.get("nucleo.circuit.spec")
    if mod is not None:
        mod.reset()
    yield
    mod = sys.modules.get("nucleo.circuit.spec")
    if mod is not None:
        mod.reset()


@pytest.fixture(autouse=True)
def _the_worker_envelope_measures_a_roomy_host(monkeypatch):
    """The worker envelope admits by the host's MEASURED free memory and, since V2-867, with no deadline: a test that
    commissions a worker on a machine near the floor waited for room that the test never controls — measured
    2026-11-09, `test_the_pulse_beat_writes_the_workers_state_into_its_row` red at 20 % free, green at 22 %. Every
    test starts on a roomy host with no shed held and nothing admitted; a test of the envelope patches its own."""
    from nucleo.workers import envelope
    monkeypatch.setattr(envelope, "measured", lambda: (16 * 2 ** 30, 12 * 2 ** 30))
    monkeypatch.setattr(envelope, "_sheds", {})
    monkeypatch.setattr(envelope, "_admitted", {})
    yield


@pytest.fixture(autouse=True)
def _the_alert_lights_start_dark():
    """`voice.health_state` is one in-process table of amber lights; a test that noted a provider failure for real
    left `worker_tools` amber, and the next test that reads the alerts panel found an error it never caused —
    measured 2026-10-28, `test_provider_failover` red after `test_a_source_outcome_outlives_the_errand`, green alone."""
    import sys

    def _dark():
        lights = getattr(sys.modules.get("voice.health_state"), "_errors", None)
        if isinstance(lights, dict):          # a test may have put a double in its place; leave that one alone
            lights.clear()
    _dark()
    yield
    _dark()


@pytest.fixture(autouse=True)
def _the_provider_chain_starts_rested():
    """`nucleo.llm.provider_chain` keeps its cooldowns in `memory.kv` (they outlive a process on purpose); a test that
    noted a provider failure for real left the stand-in parked, and the next test that paints the FlashBrain box found
    no stand-in — measured 2026-11-07, `test_the_flash_brain_box_names_its_primary_and_its_stand_in_while_healthy` red
    after `test_what_was_said_survives_a_failed_turn`, green alone. Only a chain that HOLDS something is written."""
    import sys

    def _rest():
        pc = sys.modules.get("nucleo.llm.provider_chain")
        if pc is None:
            return
        for name in ("_slow_streak", "_relay_turns"):
            d = getattr(pc, name, None)
            if isinstance(d, dict):
                d.clear()
        store = getattr(pc, "_store", None)
        try:
            store._load()
            if getattr(store, "_cooldown", None):
                store.clear()
        except Exception:  # noqa: BLE001 — a test may have put a double in its place; leave that one alone
            pass
    _rest()
    yield
    _rest()


@pytest.fixture(autouse=True)
def _the_assistant_starts_unrenamed():
    """`voice.attention` caches the assistant's spoken name for the PROCESS (a rename reaches the wake word at once);
    a test whose turn renamed it — or refreshed a state that held a name — left every later test talking to a renamed
    agent, and since 3.206 a renamed agent is never offered the name and the voice — measured 2026-11-13, the three
    first-turn offer tests red after `tests/agent_headless/unit/turn/test_one_menu_for_every_reader.py`, green alone."""
    import sys

    def _unrename():
        st = getattr(sys.modules.get("voice.attention"), "_state", None)
        if isinstance(st, dict):
            st["assistant_name"] = ""
    _unrename()
    yield
    _unrename()


@pytest.fixture(autouse=True)
def _no_widget_import_has_escaped():
    """`widgets.hooks` records each module of a widget made for the user that came into the engine by another road
    (`host.health()["escaped"]`): a test that imported one by hand leaves it there for the next (INI-083 #557 n1)."""
    import sys
    rec = getattr(sys.modules.get("widgets.hooks"), "_escaped", None)
    if isinstance(rec, dict):
        rec.clear()
    yield


@pytest.fixture(autouse=True)
def _the_mouth_starts_unhushed():
    """`voice.proactive.hush()` silences every out-of-band line for 20 s of WALL time (a stop order, V2-752); a test
    that hushed left the next tests in that window mute — measured 2026-11-07, `test_nucleo_speak_acc_drop` red after
    `tests/agent_headless/unit/turn`, green alone."""
    import sys

    def _unhush():
        mark = getattr(sys.modules.get("voice.proactive"), "_hushed_at", None)
        if isinstance(mark, list) and mark:
            mark[0] = 0.0
    _unhush()
    yield
    _unhush()


@pytest.fixture(autouse=True)
def _the_errand_registries_start_empty():
    """The errands a sentence can NAME include the ones just asked (`flash.escalate._tasks`, for 90 s) and the ones
    just ended (`workers.ended._ENDED_SESSIONS`, up to 15 min for a delivery) — `nucleo/errands/named.py`. Both are
    process-global, so a test that escalated or ended a session left errands every later test's sentence could name:
    measured 2026-10-11, two `turn/` files passed alone and failed in their folder. Cleared per test, only when the
    modules are already loaded (importing them here would change what the suite imports)."""
    import sys
    esc, ended = sys.modules.get("nucleo.acts.errand"), sys.modules.get("nucleo.workers.ended")
    nav = sys.modules.get("widgets.navegador.tasks")    # the browser's live tasks: «the first active one» was a stranger's
    # A module another test's thread is still IMPORTING is in `sys.modules` without its registry yet: nothing to clear
    for registry in (getattr(esc, "_tasks", None), getattr(ended, "_ENDED_SESSIONS", None), getattr(nav, "_tasks", None)):
        if registry is not None:
            registry.clear()
    yield


@pytest.fixture(autouse=True)
def _the_network_probe_never_reaches_the_network(monkeypatch):
    """`nucleo.net_probe.back()` connects to the model table's hosts so the status can drop a network-class failure
    once the network answers (2026-10-20). Inside the suite it says «still down»: a test that recorded a failure must
    see it, whatever the machine's Wi-Fi is doing. Tests of the probe itself patch the socket, not this."""
    from nucleo import net_probe
    monkeypatch.setitem(net_probe._cache, "at", float("inf"))
    monkeypatch.setitem(net_probe._cache, "ok", False)


@pytest.fixture(autouse=True)
def _the_daemon_release_probe_never_reaches_the_network(monkeypatch):
    """`/api/daemon/status` reads the newest release's `update-manifest.json` in the background to learn whether its
    installers are signed (V2-869 §5). Inside the suite it reads nothing; the tests of that mechanism fill the cache
    or call the reader with a fake URL opener."""
    from server import daemon_downloads
    monkeypatch.setattr(daemon_downloads, "LIVE", False)
    monkeypatch.setattr(daemon_downloads, "_signed_cache", {"at": 0.0, "base": "", "signed": {}, "busy": False})


@pytest.fixture(autouse=True)
def _a_sheets_pictures_never_reach_the_network(monkeypatch):
    """Every `present`/`append` hands the rows still without a picture to `widgets.results.media`, whose default
    fetcher is the open web (V2-840 H4). Inside the suite it fetches nothing: the tests of that mechanism inject
    their own fetcher, which runs whatever this flag says."""
    from widgets.results import media
    monkeypatch.setattr(media, "LIVE", False)
