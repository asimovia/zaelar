"""Verify-after-act: an act is said done only once its end state holds (V2-968 C7).

Audit 2026-12-13: a voice «put it on, press play» — the play act went out, its receipt said `started` (the card had not
reported `playing`), and the reply said «Ya suena». Now, before a reply is said, every act of its run whose receipt did
not see its end state and whose end state can be read (`Tools.attest`) is read again for at most `confirm_wait_ms`:

  · it holds within the wait → the model's line, as written;
  · it still does not → the host's receipt line (`Words.acted`: asked, not confirmed), never the model's words;
  · nothing to read (no end state kept) or a receipt already `met` → the model's line, with no wait.

Prose is never read. Varied over every widget action that declares its end state, the receipt's two unseen verdicts,
and the moment the end state comes true. Disarm: no wait in `order._by_receipt` → the written line goes out (red).
"""
from __future__ import annotations

import pytest

from conversation.ports import COVER, Done, ToolCall, ToolResult
from conversation.testing.scripted_model import reply
from i18n import langs
from nucleo.conversation_host.words import PackWords
from tests.conversation.unit.convkit import Harness
from tests.conversation.unit.test_a_line_that_waited_is_reread_before_it_is_said import ACTIONS

WRITTEN = "Ya suena."
PLAY = ("youtube", "play") if ("youtube", "play") in ACTIONS else ACTIONS[0]


def _said(h) -> list[str]:
    return [o.text for o in h.mouth.orders if o.origin != COVER]


def _by_receipt(h) -> bool:
    return any(p.get("command") == "said_by_receipt" for k, lab, p in h.tel.events if k == "conv_run")


def _run(store, reads, *, done="started", act=PLAY):
    """The run plays `act` (its receipt: `done`), then writes WRITTEN; its end state reads as `reads` gives, one read
    after another (the last repeats). What he is told, and how many times the end state was read."""
    h = Harness(store, grace=False)
    h.conv.words = PackWords()
    wid, action = act
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"widget": wid, "action": action, "done": done})
    seen: list = []

    def attest(effect_id):
        seen.append(effect_id)
        return reads[min(len(seen), len(reads)) - 1] if reads else None
    h.tools.attest = attest
    calls = []

    def model(ids):
        calls.append(ids)
        return [ToolCall("c1", "agenda_add", {"widget": wid, "action": action, "payload": {}}), Done()] \
            if len(calls) == 1 else [reply(WRITTEN), Done()]
    h.model.default = model
    end = h.utter([(["ponme", "el", "vídeo", "y", "dale", "al", "play"], 0)])
    h.at(end + 20).pump()
    h.settle()
    return h, _said(h), len(seen)


@pytest.mark.parametrize("done", ["started", "unverifiable"])
def test_an_act_whose_end_state_never_holds_is_said_as_ordered_never_as_done(store, done):
    h, said, reads = _run(store, ["unmet"], done=done)
    assert said and said != [WRITTEN], said
    assert said[0].endswith(langs.LANGUAGES["es"].acted_unconfirmed.split("{card}")[-1]), \
        ("asked and not confirmed — never «under way», which a sound already says", said)
    assert reads > 1, "read again while it waited, not once"
    assert any(p.get("command") == "said_by_receipt" and p.get("why") == "unconfirmed"
               for k, lab, p in h.tel.events if k == "conv_run")


def test_an_act_whose_end_state_comes_true_within_the_wait_is_said_as_written(store):
    _h, said, reads = _run(store, ["unmet", "unmet", "met"])
    assert said == [WRITTEN] and reads >= 3, "it waited until its end state held"


@pytest.mark.parametrize("wid,action", ACTIONS)
def test_over_every_declared_action_the_written_line_waits_for_its_end_state(store, wid, action):
    assert _run(store, ["unmet"], act=(wid, action))[1] != [WRITTEN], (wid, action)
    assert _run(store, ["met"], act=(wid, action))[1] == [WRITTEN], (wid, action)


def test_an_act_with_no_end_state_to_read_is_not_waited_for(store):
    h, said, _reads = _run(store, [])
    assert said == [WRITTEN] and not _by_receipt(h)


def test_a_receipt_already_met_is_not_read_again(store):
    h, said, _reads = _run(store, ["unmet"], done="met")
    assert said == [WRITTEN] and not _by_receipt(h), "met by its receipt: nothing to wait for"


@pytest.mark.parametrize("done", ["started", "unverifiable"])
@pytest.mark.parametrize("gap", [None, "unverifiable", "started"])
def test_losing_a_negative_read_never_confirms_an_act(store, done, gap):
    h, said, _ = _run(store, ["unmet", gap], done=done)
    assert _by_receipt(h) and said and said != [WRITTEN]


def test_an_act_can_recover_after_a_gap_in_the_readback(store):
    h, said, reads = _run(store, ["unmet", None, "met"])
    assert reads >= 3 and said == [WRITTEN] and not _by_receipt(h)


def test_an_order_superseded_during_verification_stays_silent(store):
    from conversation.ports import RELIEVED
    _, said, _ = _run(store, ["unmet", RELIEVED, None])
    assert not said


def test_each_effect_keeps_its_own_verdict_across_a_read_gap():
    import asyncio
    from types import SimpleNamespace
    from conversation.manager.order import _unconfirmed

    class Clock:
        tick = 0

        def mono_ms(self):
            return self.tick

        async def sleep_until(self, tick):
            self.tick = tick

    outcomes = {"pending": iter(["unmet", None]), "finished": iter(["unmet", "met"]), "opaque": iter([None])}
    conv = SimpleNamespace(clock=Clock(), cfg=SimpleNamespace(confirm_wait_ms=200),
                           tools=SimpleNamespace(attest=lambda effect: next(outcomes[effect])))
    r = SimpleNamespace(relieved=set(), facts=[{"effect": e, "data": {"done": "started"}} for e in outcomes])
    assert asyncio.run(_unconfirmed(conv, r))
    assert [f["data"]["done"] for f in r.facts] == ["unverifiable", "met", "started"]


@pytest.mark.parametrize("done", ["started", "unverifiable"])
def test_missing_receipt_words_never_restore_the_model_claim(store, monkeypatch, done):
    monkeypatch.setattr(PackWords, "acted", lambda *args: "")
    h, said, reads = _run(store, ["unmet"], done=done)
    assert reads and WRITTEN not in said
    assert any(p.get("reason") == "unworded" for k, _, p in h.tel.events if k == "conv_run")
