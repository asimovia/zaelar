"""A question asked again in another session is answered, and he always hears something (node 13.55, v3.1 B7c).

The tester's live passes: the model closed a question silently as «already answered» because the same question had
been asked in an EARLIER session of the account — a person asking again on another day would be ignored. The session
before the last long silence reaches the model folded in TIMELINE, one line per episode with its clock time — history,
never its turns; the prefix declares INPUT as what is answered now, each entry on its own. And never silence: two rounds of text with no order, or a run that
reads to its cap, are told ONCE that it could not be done (INI-103-T2), counted, and the turn ends — never «say it
again».
"""
from __future__ import annotations

from conversation.ports import Done, TextDelta, ToolCall
from conversation.testing.scripted_model import reply
from tests.conversation.unit.convkit import Harness

HOUR = 3_600_000


class _Words:
    def line(self, key, near=""):
        return {"unverified_fact": "w_unverified"}.get(key, "")


def _conversation(h) -> list[str]:
    return [t.text for t in h.model.calls[-1].prompt.conversation]


def test_the_same_question_in_a_later_session_is_answered_and_the_earlier_one_is_history(store):
    h = Harness(store, grace=False)
    h.typed("w1", 1000)
    h.at(2000).pump()
    h.typed("w1", 2 * HOUR)
    h.at(2 * HOUR + 1000).pump()
    assert len(h.mouth.orders) == 2                                        # both answered
    earlier = _conversation(h)                         # the earlier session folded whole: one line, never its turns
    assert len(earlier) == 1 and earlier[0].startswith("TIMELINE · earlier today\n") and "he: «w1»" in earlier[0], earlier
    assert "«w1»" in h.model.calls[-1].prompt.input                        # what is answered now


def test_within_one_session_nothing_is_marked(store):
    h = Harness(store, grace=False)
    h.typed("w1", 1000)
    h.at(2000).pump()
    h.typed("w2", 60_000)
    h.at(61_000).pump()
    assert _conversation(h) and not any("earlier today" in t for t in _conversation(h))


def _commands(h):
    return [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]


def _told_once(h, reason):
    """Never silence: the line that it could not be done, said once by voice (his voice); the turn ends."""
    assert [(o.text, o.origin) for o in h.mouth.orders] == [(f"failed:{reason}", "notice")]
    assert [lab for lab, _ in h.closes()] == ["recovered"] and list(h.owed.rows) == ["conv:failed:r_iv_000001"]


def test_two_rounds_of_text_with_no_order_are_told_once(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.default = lambda ids: [TextDelta("w8"), Done()]
    h.utter([(["w1"], 0)])
    _told_once(h, "no_order")
    assert _commands(h)[-1] == "no_order"


def test_a_run_that_reads_to_its_cap_is_told_once(store):
    h = Harness(store, grace=False)
    h.conv.words = _Words()
    h.model.default = lambda ids: [ToolCall("c", "market_data", {"q": "w1"}), Done()]
    h.utter([(["w1"], 0)])
    _told_once(h, "max_steps")
    assert len(h.model.calls) == h.conv.cfg.max_steps
    assert "max_steps" in _commands(h)


def test_the_prefix_declares_input_as_now_and_the_states_language_apart():
    from nucleo.conversation_host import prefix
    lines = dict(x.split(": ", 1) for x in prefix.build([], native="English", name="English").splitlines())
    assert lines["INPUT"].startswith("the entries to answer now, each on its own whatever TIMELINE holds")
    assert "TIMELINE: today, folded, then said (ours as heard) and what ended" in lines["INPUT"]
    assert "another language than the conversation's" in lines["INPUT"]               # STATE's notes: not the reply's
    assert "English (English) only for an entry with no words" in lines["LANGUAGE"]   # the fallback, and when it applies
