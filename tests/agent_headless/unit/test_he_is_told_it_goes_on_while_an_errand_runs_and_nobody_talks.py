"""While something he asked for is being worked on and nobody is talking, he is told it goes on (V2-935).

Measured on his engine (2026-11-18): an errand ran six minutes and he heard nothing of it — «you don't even say one
moment, or that you are on it». The pulse now says a short worded line after `FIRST_S` of silence, then after
silences that double up to `MAX_S` (2026-11-22: a random 5–40 s wait said it eight times in three minutes); it names the step the errand reported; it is his to turn
off with a rule of his own (a `voice` row, the genesis knob `still_working_lines`); and a line that could not be said
is dropped — never pushed to his phone, never owed and said when the errand is long over.
"""
from __future__ import annotations

import asyncio

import pytest

import rules
from memory import db as memdb
from nucleo import style_policy
from nucleo.pulse import notices, still_on_it

RUNS = {"id": "2", "uid": "b0-2", "title": "Delete the groups «Book club» and «Shopping list»", "goal": "delete them",
        "phase": "looking for the two groups", "status": "running", "age_s": 300, "waiting_on": "", "paused": False}
NOW = 10_000.0


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    rules._reset_for_tests()
    w = {"last": NOW - 100.0, "voice": True, "he_speaks": False, "we_speak": False, "said": [], "kw": []}
    monkeypatch.setattr(still_on_it, "last_said_at", lambda: w["last"])
    from voice import proactive
    monkeypatch.setattr(proactive, "has_voice", lambda: w["voice"])
    monkeypatch.setattr(proactive, "user_speaking", lambda: w["he_speaks"])
    monkeypatch.setattr(proactive, "bot_speaking", lambda: w["we_speak"])
    monkeypatch.setattr(proactive, "hushed", lambda: False)

    async def spoken(title, text, **kw):
        w["said"].append(text)
        w["kw"].append(kw)
        return w["voice"]
    monkeypatch.setattr(proactive, "notify", spoken)
    still_on_it._said.clear()
    still_on_it._held.clear()
    yield w
    rules._reset_for_tests()
    memdb.reset_db()


def _say(key, **kw):
    return {"still_on_it": "Still on it."}.get(key, "")


def _beat(sessions, now=NOW):
    return asyncio.run(still_on_it.beat(sessions, now, _say))


def test_only_an_errand_being_worked_on_counts(world):
    waits = {**RUNS, "id": "3", "waiting_on": "user"}
    queued = {**RUNS, "id": "4", "status": "queued"}
    paused = {**RUNS, "id": "5", "paused": True}
    assert [s["id"] for s in still_on_it.running([RUNS, waits, queued, paused])] == ["2"]
    assert _beat([waits, queued, paused]) is False and world["said"] == [], "nothing runs: nothing to say"
    held = {**RUNS, "id": "6", "uid": "b0-6", "held": "waiting_host", "held_s": still_on_it.HELD_S - 1}
    assert still_on_it.running([held]) == [] and _beat([held]) is False and world["said"] == [], \
        "not started, and not held long: its row says it waits, no voice"


@pytest.mark.parametrize("why, phase", [("waiting_voice", "the voice goes first — it starts once it settles"),
                                        ("waiting_room", "not started yet — it starts as soon as it can")])
def test_an_errand_held_past_its_bound_is_told_once_that_it_has_not_started(world, monkeypatch, why, phase):
    """V2-968 C8 (audit 2026-12-13: three errands held six minutes, nothing said): told ONCE, as not started and why —
    never as «still on it» — and the gate still starts nothing (T592)."""
    from nucleo import wording
    facts: list = []
    monkeypatch.setattr(wording, "word", lambda fact, **kw: facts.append(fact) or "It has not started yet.")
    held = {**RUNS, "id": "7", "uid": "b0-7", "held": why, "held_s": still_on_it.HELD_S, "phase": phase,
            "status": "queued"}
    assert _beat([held]) is True and world["said"] == ["It has not started yet."]
    assert "NOT started" in facts[0] and phase in facts[0] and "still working" not in facts[0]
    assert _beat([held], NOW + 600) is False and len(world["said"]) == 1, "once, however long it waits"
    world["he_speaks"] = True
    other = {**held, "id": "8", "uid": "b0-8"}
    assert _beat([held, other]) is False, "never over anybody"


def test_after_the_first_silence_he_hears_one_short_line_about_what_he_asked_for(world):
    world["last"] = NOW - 29.0
    assert _beat([RUNS]) is False, "29 s of silence, 30 owed: not yet"
    world["last"] = NOW - 31.0
    assert _beat([RUNS]) is True
    assert world["said"] == ["Still on it."], "the suite's wording double says the language's own line"
    assert world["kw"][0].get("opens_window") is False, "it asks him nothing"
    assert world["kw"][0].get("task_id") == "b0-2", "the line belongs to its row"


def test_the_fact_names_the_step_the_errand_reported(world, monkeypatch):
    from nucleo import wording
    got = {}
    monkeypatch.setattr(wording, "word", lambda fact, **kw: got.update(fact=fact, **kw) or "x")
    still_on_it.line(RUNS, _say)
    assert "looking for the two groups" in got["fact"] and got["about"].startswith("Delete the groups")
    still_on_it.line({**RUNS, "phase": ""}, _say)
    assert "Where it is right now" not in got["fact"], "no step reported: none invented"
    assert got["fallback"] == "Still on it." and got["examples"] == ("Still on it.",)


def test_each_line_doubles_the_silence_before_the_next(world):
    said = []
    for t in range(0, 300):                     # five minutes of one errand, a beat a second, nobody else talking
        now = NOW + t
        if _beat([{**RUNS, "done": len(said)}], now):      # it moves on: each line has a plan step more done
            said.append(t)
            world["last"] = now                 # the line itself is the last thing said
    assert said == [0, 60, 180], "30 s already quiet, then 60, then 120: three lines in five minutes, not fifteen"
    assert still_on_it._wait(9, still_on_it.FIRST_S, still_on_it.cap_s()) == 300.0, "never past his 5 minutes"


def test_how_often_is_his_value_and_zero_is_never(world, monkeypatch):
    """T-pulse-tells-him G2: «not so often» had nowhere to land — the knob was on/off. Now the longest silence is his
    `progress_every_min` (a `voice` row of the rules table; genesis 5); 0 turns the lines off."""
    monkeypatch.setattr(style_policy, "progress_every_min", lambda: 1.0)
    said = []
    for t in range(0, 300):
        if _beat([{**RUNS, "done": len(said)}], NOW + t):
            said.append(t)
            world["last"] = NOW + t
    assert said == [0, 60, 120, 180, 240], "doubling stops at his one minute"
    monkeypatch.setattr(style_policy, "progress_every_min", lambda: 0.0)
    assert _beat([{**RUNS, "uid": "b0-9"}], NOW + 400) is False, "0: never"


def test_a_step_that_has_not_changed_is_not_said_twice(world):
    """An errand that stayed on one step for twenty minutes, its session started again three times, was announced
    with the same words seven times. After its first line it is spoken of again only when it ADVANCED on its declared
    plan (`done`) — also across a wait on him or a new session of the same row. Disarm: the step compare off → a line
    a minute or so."""
    said = []

    def minute(sessions, t0):
        for t in range(t0, t0 + 400):
            if _beat(sessions, NOW + t):
                said.append(t)
                world["last"] = NOW + t
    minute([RUNS], 0)
    assert said == [0], "one line for the step it is at, then nothing while it stays there"
    minute([{**RUNS, "waiting_on": "user"}], 400)               # it asked him something: nothing runs…
    minute([{**RUNS, "id": "7"}], 800)                          # …and the same row goes on in a new session
    assert said == [0], "the same row on the same step, whatever happened to its session"
    minute([{**RUNS, "id": "7", "phase": "deleting 0/5"}, ], 1200)
    minute([{**RUNS, "id": "7", "phase": "deleting 1/5"}], 1600)
    assert said == [0], "a phase that only reworded itself («0/5»→«1/5») is not an advance: never said again"
    minute([{**RUNS, "id": "7", "phase": "deleting 1/5", "done": 1}], 2000)
    assert len(said) == 2, "a plan step done is said once"
    minute([{**RUNS, "id": "7", "phase": "looking for the two groups", "done": 1}], 2400)
    assert len(said) == 2, "the same plan step under other words: not said twice"
    minute([], 2800)
    assert still_on_it._said == {}, "a row that is gone is forgotten"


def test_an_errand_just_born_is_not_announced_before_its_own_silence(world):
    world["last"] = NOW - 500.0                                 # nobody spoke for a long while…
    assert still_on_it.due([{**RUNS, "age_s": 3}], NOW) is None, "…but the errand started 3 s ago"


@pytest.mark.parametrize("flag", ["he_speaks", "we_speak"])
def test_it_never_talks_over_anybody(world, flag):
    world[flag] = True
    assert _beat([RUNS]) is False and world["said"] == []


def test_with_no_voice_session_it_is_painted_on_an_open_interface_else_nothing(world, monkeypatch):
    """T-pulse-tells-him G2: a courtesy of the voice only — no voice, nothing. Now the channel he has: an open
    interface (`voice/screens`) shows it; with none, nothing (never pushed, never owed)."""
    from voice import screens
    world["voice"] = False
    monkeypatch.setattr(screens, "open_screens", lambda: [])
    assert _beat([RUNS]) is False and world["said"] == []
    monkeypatch.setattr(screens, "open_screens", lambda: [{"dev": "tab-1"}])
    assert _beat([RUNS]) is True and len(world["said"]) == 1


def test_a_claimed_courtesy_that_did_not_sound_is_dropped_never_owed(world):
    """G6: the manager's voice claims every line, ephemeral too; one it did not say went back to `owed`, so a stale
    «still on it» surfaced later. Now a claimed ephemeral line that did not sound is `dropped`."""
    from nucleo.pulse import notice_claim
    row = notices._claim("still:b0-2:7", "info", "zaelar", "Still on it.", "", {"ephemeral": True})[0]
    notice_claim.claim_for_voice(row)
    assert notice_claim.release("still:b0-2:7") is False and notices.by_key("still:b0-2:7")["state"] == "dropped"
    row = notices._claim("k-plain", "info", "zaelar", "The report is ready.", "", {})[0]
    notice_claim.claim_for_voice(row)
    assert notice_claim.release("k-plain") is True and notices.by_key("k-plain")["state"] == "owed"


def test_a_line_that_could_not_be_said_is_dropped_never_pushed_nor_owed(world, monkeypatch):
    pushed = []
    monkeypatch.setattr(notices, "push", lambda row: pushed.append(row) or 1)
    world["voice"] = False
    got = asyncio.run(notices.notify("zaelar", "Still on it.", key="still:b0-2:1", task_id="b0-2", kind="info",
                                     ephemeral=True, opens_window=False))
    assert got["state"] == "dropped" and pushed == []
    assert notices.by_key("still:b0-2:1")["state"] == "dropped", "not owed: nothing retries it later"
    owed = asyncio.run(notices.notify("zaelar", "The report is ready.", key="k2", kind="info"))
    assert owed["state"] in ("pushed", "owed"), "an ordinary notice still reaches him"


def test_the_pulse_asks_on_every_tick():
    import inspect

    from nucleo.pulse import workers
    assert "still_on_it.beat(sessions, now, self._say)" in inspect.getsource(workers.WorkersPulse._supervise_workers)
