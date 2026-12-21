"""V2-851 §11.1 — «7 days, then cancel»: a task waiting for his answer ends at the period HIS rule gives, said once.

The operator's decision (2026-11-05): a task with `waiting_for=user_answer` does not expire before 7 days; at 7 days
from `waiting_since` the pulse closes it through `circuit.settle(cancelled)` with one line by the out-of-turn mouth
(«I closed X because you did not answer»), never silently. The period is a RULE with readers — a `rules` row, scope
`global`, default 7 days from genesis — not a constant: a row of his own wins, and it applies to waits already open.
"""
from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

import pytest

import rules
from memory import db as memdb
from memory import tasks_store as ts
from nucleo import circuit
from nucleo.circuit import ledger as T

DAY = 86400
ENGINE = Path(__file__).resolve().parents[3]


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    rules._reset_for_tests()
    yield
    rules._reset_for_tests()
    memdb.reset_db()


@pytest.fixture
def states(monkeypatch):
    from voice import observer
    seen: list[dict] = []
    real = observer.emit

    def _emit(kind, *a, **k):
        if kind == "task_state":
            seen.append(dict(k.get("extra") or {}))
            return None
        return real(kind, *a, **k)
    monkeypatch.setattr(observer, "emit", _emit)
    return seen


def _waiting(uid, days_ago, waiting_for="user_answer", ask="Which Raquel?"):
    now = int(time.time())
    ts.task_put({"id": uid, "title": "photos for Raquel", "goal": "send Raquel the photos", "state": "running",
                 "created_at": now - 30 * DAY, "started_at": now - 30 * DAY})
    T.waiting(uid, waiting_for, ask=ask, now=now - days_ago * DAY)


# ── the period is a rule ─────────────────────────────────────────────────────────────────────────────────────
def test_the_period_is_a_global_rule_whose_default_is_seven_days(fresh_db):
    genesis = json.loads((ENGINE / "nucleo/genesis.json").read_text(encoding="utf-8"))
    assert genesis["tasks"][T.ANSWER_WAIT_KEY]["global"] == 7
    row = rules.resolve([(0, rules.GLOBAL)])["rules"].get(T.ANSWER_WAIT_KEY)
    assert row and row["source"] == "default" and row["scope"] == "global" and row["value"] == 7
    assert T.answer_wait_s() == 7 * DAY


def test_his_own_row_wins_and_applies_to_the_waits_already_open(fresh_db, states):
    _waiting("ab12cd-1", days_ago=3)
    assert T.expired_waits() == []
    rules.add("global", "pref", T.ANSWER_WAIT_KEY, 2, text="give up on a question after two days")
    assert T.answer_wait_s() == 2 * DAY
    assert [r["id"] for r in T.expired_waits()] == ["ab12cd-1"]


# ── the same rule, by the act the question holds ─────────────────────────────────────────────────────────────
SEND = {"action": "widget_data", "payload": {"widget_id": "mensajeria", "action": "send_to",
                                             "payload": {"contact": "Quinn Ferrer", "text": "on my way"}}}


def _asks(uid, minutes_ago, retained=None):
    from nucleo.circuit import asker
    now = int(time.time())
    ts.task_put({"id": uid, "title": "message for Quinn", "goal": "tell Quinn I am on my way", "state": "running",
                 "created_at": now - DAY, "started_at": now - DAY})
    asker.ask(uid, {"ask_id": f"q-{uid}", "question": "Shall I send it?", "retained": retained or {}})
    row = ts.task_get(uid)                                # asked `minutes_ago`: its clock and its deadline, moved back
    ts.task_patch(uid, waiting_since=row["waiting_since"] - minutes_ago * 60, deadline=row["deadline"] - minutes_ago * 60)


def test_the_question_of_a_messaging_act_waits_ten_minutes(fresh_db, states):
    """A message held for his yes goes stale: its question waits the period the genome gives its DOMAIN (a scope of
    the same rule), any other question the global one. Disarm: `answer_wait_s` reads the global rule only → the
    held message is still open after a day → red."""
    assert round(T.answer_wait_s(cls="messaging.send_new@whatsapp")) == round(T.answer_wait_s(cls="messaging.create_group")) == 600
    assert T.answer_wait_s(cls="calendar.invite") == T.answer_wait_s() == 7 * DAY
    _asks("ab12cd-7", minutes_ago=0, retained=SEND)
    from nucleo.circuit import asker
    assert asker.artefact("ab12cd-7")["event"].startswith("messaging.send"), "the act's event type, kept when it is asked"
    row = ts.task_get("ab12cd-7")
    assert row["deadline"] - row["waiting_since"] == 600, "the row's deadline: what the answer door and a sleeping engine read"
    T.waiting("ab12cd-7", "user_answer", ask="Shall I send it?")              # a beat re-writes the wait
    assert ts.task_get("ab12cd-7")["deadline"] == row["deadline"], "…and never moves its deadline"
    _asks("ab12cd-8", minutes_ago=11, retained=SEND)
    _asks("ab12cd-9", minutes_ago=11)                                         # a question that holds no such act
    closed = T.expired_waits()
    assert [(r["id"], r["minutes"]) for r in closed] == [("ab12cd-8", 10)]
    assert ts.task_get("ab12cd-8")["state"] == "cancelled" and "10 minutes" in ts.task_get("ab12cd-8")["outcome"]
    assert ts.task_get("ab12cd-9")["state"] == "waiting" and ts.task_get("ab12cd-7")["state"] == "waiting"


def test_his_own_row_for_that_kind_of_act_wins(fresh_db, states):
    _asks("ab12cd-10", minutes_ago=11, retained=SEND)
    rules.add("messaging", "pref", T.ANSWER_WAIT_KEY, 1, text="give me a day to confirm a message")
    assert T.answer_wait_s(cls="messaging.send_new@whatsapp") == DAY and T.expired_waits() == []


@pytest.mark.parametrize("lang", ["es", "en"])
def test_a_short_wait_is_said_in_minutes(lang):
    from i18n import langs
    line = str(langs.words("task_wait_expired_minutes", lang) or "")
    assert "{goal}" in line and "{minutes}" in line and "{days}" not in line


# ── the close ────────────────────────────────────────────────────────────────────────────────────────────────
def test_only_a_wait_for_his_answer_past_its_period_is_cancelled_through_settle(fresh_db, states):
    _waiting("ab12cd-2", days_ago=8)
    _waiting("ab12cd-3", days_ago=6)
    _waiting("ab12cd-4", days_ago=30, waiting_for="send_echo", ask="")
    closed = T.expired_waits()
    assert [r["id"] for r in closed] == ["ab12cd-2"] and closed[0]["days"] == 7
    row = ts.task_get("ab12cd-2")
    assert row["state"] == "cancelled" and circuit.ending_of(row["id"])["why"] == "no_answer"
    assert [(e["task_id"], e["state"], e["writer"]) for e in states] == [("ab12cd-2", "cancelled", "settle")]
    assert ts.task_get("ab12cd-3")["state"] == "waiting" and ts.task_get("ab12cd-4")["state"] == "waiting"
    assert T.expired_waits() == [], "a closed wait is closed once"


def test_the_pulse_closes_it_and_says_one_line_keyed_to_the_task(fresh_db, states, monkeypatch):
    from nucleo import dispatch
    from nucleo.pulse import notices
    from nucleo.pulse.loop import OrchestratorLoop
    from voice.engine.core import langs
    said: list[tuple] = []

    async def _notify(title, text, *, key, kind="reminder", **k):
        said.append((text, key, kind))
        return {"id": 1, "state": "spoken", "channel": "voice", "duplicate": False}
    monkeypatch.setattr(notices, "notify", _notify)
    monkeypatch.setattr(dispatch, "sync_state", lambda: None)
    monkeypatch.setattr(dispatch, "active_sessions", lambda: [])
    monkeypatch.setattr(dispatch, "unclosed_uids", lambda: set())
    _waiting("ab12cd-5", days_ago=9)

    async def _noop(*a, **k):
        return None
    asyncio.run(OrchestratorLoop(deliver=_noop)._supervise_workers(time.time()))
    assert ts.task_get("ab12cd-5")["state"] == "cancelled"
    line = langs.current_language().task_wait_expired.format(goal="photos for Raquel", days="7")
    assert said == [(line, "task:ab12cd-5:expired", "info")]


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_line_is_in_both_languages_and_names_the_task(lang):
    pack = json.loads((ENGINE / f"i18n/genesis/{lang}/voice.json").read_text(encoding="utf-8"))
    line = pack["task_wait_expired"]
    assert "{goal}" in line and "{days}" in line


@pytest.mark.parametrize("minutes, days, valid", [(11, 1, True), (2, 1 / 1440, False)])
def test_a_changed_rule_governs_the_door_and_the_atomic_claim(fresh_db, minutes, days, valid):
    from nucleo.circuit import answer_claim, asker
    from nucleo.cli import worker_api_answer as door
    uid = "clock-1"
    _asks(uid, minutes, SEND)
    rules.add("messaging", "pref", T.ANSWER_WAIT_KEY, days, text="new question lifetime")
    entry = dict(asker.artefact(uid), uid=uid)
    reason = door._refusal(entry, entry["ask_id"], None, 0, False, True)
    won, _ = answer_claim.claim(uid, entry["ask_id"], channel="screen")
    assert (reason, won) == (("", True) if valid else (door.EXPIRED, None))


def test_a_question_that_started_an_act_is_not_expired_by_the_pulse(fresh_db):
    from nucleo.circuit import answer_claim
    uid = "clock-2"
    _asks(uid, 0, SEND)
    won, claim = answer_claim.claim(uid, f"q-{uid}", channel="screen")
    assert won
    assert not answer_claim.start(uid, f"q-{uid}", SEND, by=answer_claim.holder(claim))
    assert T.expired_waits(time.time() + DAY) == []
    assert ts.task_get(uid)["state"] == "waiting"


def test_a_replacement_between_sweep_and_settle_keeps_its_own_wait(fresh_db, states, monkeypatch):
    from nucleo.circuit import asker, waits
    uid = "clock-3"
    _asks(uid, 12, SEND)
    settle = waits._settle

    def replace(**kwargs):
        assert asker.ask(uid, {"ask_id": "replacement", "question": "Which one?"})
        return settle(**kwargs)

    monkeypatch.setattr(waits, "_settle", replace)
    assert T.expired_waits() == []
    row = ts.task_get(uid)
    assert row["ask_id"] == "replacement" and row["state"] == "waiting"
    assert asker.artefact(uid)["state"] == "pending"


def test_an_expired_task_cannot_take_a_younger_question(fresh_db):
    from nucleo.circuit import answer_claim
    uid = "clock-4"
    _asks(uid, 1, SEND)
    ts.task_patch(uid, lives_until=int(time.time()) - 1)
    assert answer_claim.claim(uid, f"q-{uid}", channel="screen")[0] is None
    assert [r["id"] for r in T.expired_waits()] == [uid]


def test_the_atomic_claim_rechecks_the_clock_and_a_changed_wait(fresh_db, monkeypatch):
    from nucleo.circuit import answer_claim, waits
    uid = "clock-5"
    _asks(uid, 0, SEND)
    row = ts.task_get(uid)
    assert waits.answer_until(row, {"event": "messaging.send_new"}, row["deadline"]) == row["deadline"]
    move = ts.artifact_move

    def change(*args, **kwargs):
        ts.task_patch(uid, deadline=row["deadline"] - 1)
        return move(*args, **kwargs)

    monkeypatch.setattr(ts, "artifact_move", change)
    assert answer_claim.claim(uid, f"q-{uid}", channel="screen")[0] is None
    monkeypatch.setattr(ts, "artifact_move", move)
    ts.task_patch(uid, deadline=int(time.time()))
    assert answer_claim.claim(uid, f"q-{uid}", channel="screen")[0] is None


def test_an_explicit_deadline_is_not_a_snapshot_of_policy(fresh_db):
    from nucleo.circuit import answer_claim, asker, waits
    uid = "clock-6"
    now = int(time.time())
    ts.task_put({"id": uid, "title": "summary", "state": "running"})
    entry = {"ask_id": "short", "gen": "first", "question": "Which option?", "state": "pending"}
    opening = answer_claim.opening(uid, {}, entry, None, None)
    assert waits.waiting(uid, waits.USER_ANSWER, "short", now=now, deadline=now+120, opening=opening)
    row = ts.task_get(uid)
    assert waits.answer_until(row, asker.artefact(uid), now) == now + 120
    assert not T.expired_waits(now + 119)
    assert [r["id"] for r in T.expired_waits(now + 120)] == [uid]


def test_an_orphan_wait_without_an_artifact_also_expires(fresh_db):
    uid = "clock-7"
    ts.task_put({"id": uid, "title": "summary", "state": "running"})
    assert T.waiting(uid, T.USER_ANSWER, "lost", now=time.time()-8*DAY)
    assert [r["id"] for r in T.expired_waits()] == [uid]


def test_a_pre_upgrade_question_still_uses_the_new_operator_period(fresh_db):
    from nucleo.circuit import asker, answer_claim
    uid = "clock-8"
    _asks(uid, 11, SEND)
    art = asker.artefact(uid)
    del art["wait_seconds"]
    ts.artifact_put(uid, asker.ASK_SLOT, art)
    rules.add("messaging", "pref", T.ANSWER_WAIT_KEY, 1, text="new question lifetime")
    assert T.expired_waits() == []
    assert answer_claim.claim(uid, art["ask_id"], channel="screen")[0] is True


def test_assigning_identity_to_an_old_question_preserves_its_deadline(fresh_db):
    from nucleo.circuit import answer_claim, asker
    uid = "clock-9"
    _asks(uid, 0, SEND)
    art = asker.artefact(uid)
    del art["gen"], art["wait_seconds"]
    ts.artifact_put(uid, asker.ASK_SLOT, art)
    won, claim = answer_claim.claim(uid, art["ask_id"], channel="screen")
    assert won
    ts.task_patch(uid, deadline=int(time.time()) - 1)
    assert answer_claim.start(uid, art["ask_id"], SEND, by=answer_claim.holder(claim)) == answer_claim.GONE


def test_a_lane_lifetime_ends_once_without_an_answer_expiry_notice(fresh_db):
    from nucleo import queue
    from nucleo.circuit import asker
    now = int(time.time())
    uid = queue.add("worker", "research", lives_until=now + 10)
    assert queue.signal(uid, "start", by="owner")
    assert asker.ask(uid, {"uid": uid, "ask_id": "until", "question": "Which option?"})
    assert T.expired_waits(now + 11) == []
    assert [r["id"] for r in queue.expired(now + 11)] == [uid]
    assert T.expired_waits(now + 12) == queue.expired(now + 12) == []
