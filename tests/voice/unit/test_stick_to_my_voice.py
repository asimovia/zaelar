"""«Stick to my voice» (V2-651 F1): with the switch on, a turn of ANOTHER voice never reaches the brain.

The browser judges every speech segment against the voice it enrolled first and, while the switch is on, sends each
verdict to the voice process (`zaelar-speaker`) with the switch itself (`zaelar-voicelock`). The attention gate asks
`voice_lock.admit()` before any judge or model. Pinned here:
  · the decision: enrolled voice → kept; another voice → dropped; no enrolment, switch off, or no verdict → kept
    (2026-11-21: failing closed waits for a classifier measured on labelled sessions — never deaf meanwhile);
  · a verdict is consumed by the turn that reads it, and one from an earlier utterance does not vote;
  · the gate drops the turn before the attention judge runs, and does not file it as reclaimable room noise;
  · the data channel carries both topics to the module.
Disarms: the decision that keeps everything, and the gate that never asks — each turns a case red.
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from voice import voice_lock as VL


@pytest.fixture(autouse=True)
def _clean():
    VL.set_state(False, False)
    yield
    VL.set_state(False, False)


def _run(coro):
    return asyncio.run(coro)


# ── the decision, pure ───────────────────────────────────────────────────────────────────────────────────────────
def test_the_enrolled_voice_passes_and_another_is_dropped():
    assert VL.decide(on=True, enrolled=True, labels=["operator"]) == (True, "operator")
    assert VL.decide(on=True, enrolled=True, labels=["other"]) == (False, "other_voice")
    assert VL.decide(on=True, enrolled=True, labels=["known:ana"]) == (False, "other_voice"), \
        "a known household voice is still not HIS voice"
    assert VL.decide(on=True, enrolled=True, labels=["other", "operator"]) == (True, "operator"), \
        "any segment of his keeps the turn: he spoke over the TV"


def test_no_enrolment_or_switch_off_filters_nothing():
    assert VL.decide(on=True, enrolled=False, labels=["other"]) == (True, "no_enrollment")
    assert VL.decide(on=False, enrolled=True, labels=["other"]) == (True, "off")
    assert VL.decide(on=True, enrolled=True, labels=[]) == (True, "no_verdict"), \
        "no verdict stays OPEN until a classifier is measured: today's put some of his own orders at 16"
    assert VL.decide(on=True, enrolled=False, labels=[]) == (True, "no_enrollment"), "no voice yet: never deaf"
    assert VL.decide(on=False, enrolled=True, labels=[]) == (True, "off"), "off: anyone"


# ── the state the data channel feeds ─────────────────────────────────────────────────────────────────────────────
def test_admit_reads_the_turns_verdicts_and_consumes_them():
    VL.set_state(True, True)
    VL.note_verdict("other", now=100.0)
    assert _run(VL.admit(onset=99.8, now=101.0, grace_s=0)) == (False, "other_voice")
    VL.note_verdict("operator", now=102.0)
    assert _run(VL.admit(onset=101.9, now=103.0, grace_s=0)) == (True, "operator")
    assert VL.state()["pending"] == 0, "a verdict is consumed by the turn that read it"


def test_a_verdict_older_than_the_utterance_does_not_vote():
    VL.set_state(True, True)
    VL.note_verdict("other", now=50.0)
    assert _run(VL.admit(onset=60.0, now=61.0, grace_s=0)) == (True, "no_verdict")


def test_a_late_verdict_inside_the_grace_still_decides():
    VL.set_state(True, True)

    async def late():
        async def send():
            await asyncio.sleep(0.15)
            VL.note_verdict("other")
        task = asyncio.create_task(send())
        out = await VL.admit(onset=0.0, grace_s=0.6)
        await task
        return out
    assert _run(late()) == (False, "other_voice")


def test_the_enroll_label_carries_no_verdict_and_off_clears():
    VL.set_state(True, True)
    VL.note_verdict("enroll", now=10.0)
    assert VL.state()["pending"] == 0
    VL.note_verdict("other", now=10.0)
    VL.set_state(False, True)
    assert VL.state()["pending"] == 0, "turning the switch off forgets what was heard under it"
    VL.set_state(True, True)
    VL.note_verdict("operator", now=11.0)
    VL.set_state(True, False)
    assert VL.state()["pending"] == 0, "a voice being re-learned voids what was judged against the old one"


def test_the_disarm_a_decision_that_keeps_everything_lets_the_tv_through(monkeypatch):
    monkeypatch.setattr(VL, "decide", lambda **_k: (True, "off"))
    assert VL.decide(on=True, enrolled=True, labels=["other"])[0] is True, "the mutation landed"
    VL.set_state(True, True)
    VL.note_verdict("other", now=1.0)
    assert _run(VL.admit(onset=0.9, now=2.0, grace_s=0))[0] is True   # the TV gets through: the guard is the decision


# ── the wire ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_data_channel_feeds_the_lock():
    from voice.engine.pipeline import agent_events

    def pkt(topic, body):
        return SimpleNamespace(topic=topic, data=json.dumps(body).encode("utf-8"))
    kw = dict(_emit=lambda *a, **k: None, _json=json, _wake={}, session=None)
    agent_events._on_data(pkt("zaelar-voicelock", {"on": True, "enrolled": True}), **kw)
    agent_events._on_data(pkt("zaelar-speaker", {"label": "other", "dist": 11.2}), **kw)
    st = VL.state()
    assert st == {"on": True, "enrolled": True, "pending": 1}, st
    assert VL.admit_now()[1] == "other_voice" and VL.judged() == [{"label": "other", "dist": 11.2}], \
        "the distance rides with the verdict, for the ear's log"


# ── calibration (INI-078 item 4): the threshold is read from three labelled sessions, never assumed ──

def _rows(alone, tv, both=()):
    return ([{"calib": "alone", "cos": c} for c in alone] + [{"calib": "tv", "cos": c} for c in tv]
            + [{"calib": "both", "cos": c} for c in both])


def test_calibration_proposes_the_threshold_that_keeps_his_voice():
    his = [0.55 + 0.01 * i for i in range(40)]           # 0.55 … 0.94
    tv = [0.05 + 0.01 * i for i in range(40)]            # 0.05 … 0.44
    out = VL.calibrate(_rows(his, tv, both=[0.2, 0.7]))
    assert out["threshold"] == 0.55 and out["his_kept"] == 1.0 and out["tv_pass"] == 0.0, out
    assert out["both_pass"] == 0.5 and out["n"] == {"alone": 40, "tv": 40, "both": 2}, out


def test_calibration_proposes_nothing_from_too_little_or_voices_that_overlap():
    assert VL.calibrate(_rows([0.8] * 5, [0.1] * 40))["threshold"] is None, "five of his segments are not a number"
    overlap = VL.calibrate(_rows([0.3 + 0.01 * i for i in range(40)], [0.3 + 0.01 * i for i in range(40)]))
    assert overlap["threshold"] is None and "not separable" in overlap["reason"], overlap


def test_calibration_reads_the_labelled_rows_of_the_session_log(tmp_path):
    log = tmp_path / "s.jsonl"
    lines = [{"kind": "client", "label": "🎙️ speaker", "calib": "tv", "cos": 0.12},
             {"kind": "client", "label": "🎙️ speaker", "calib": None, "cos": 0.9},       # unlabelled: not read
             {"kind": "transcript", "calib": "alone", "cos": 0.9},                        # not the browser's row
             {"kind": "client", "label": "🎙️ speaker", "calib": "alone", "cos": 0.81}]
    log.write_text("\n".join(json.dumps(x) for x in lines) + "\nnot json\n", encoding="utf-8")
    rows = VL.calibration_rows([str(log), str(tmp_path / "missing.jsonl")])
    assert [(r["calib"], r["cos"]) for r in rows] == [("tv", 0.12), ("alone", 0.81)], rows
