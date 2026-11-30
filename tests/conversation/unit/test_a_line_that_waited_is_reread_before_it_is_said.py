"""A line that waited is re-read before it is said (node 13.201, V2-950 A4).

A reply waits — for its grace, or for his voice to close — and what it asserts may change in that time: he stops the
song it says is playing, the screen refuses what it says was set. The turn's door (`say._publish`) re-reads the facts
the line asserts (`r.facts`: each act that landed, with its reservation) through the host's `Tools.attest` right
before it is said, and never a word of the line:

  · every fact as its receipt said → the line as it is;
  · a fact a later order of his changed (`relieved`) and none otherwise → nothing is said, the request closes;
  · a fact that reads otherwise now → the line is redone from the facts as they read now (`Words.acted`), in the
    language of HIS words — never the line the model wrote; with no words for it, nothing (`unworded`, not `relieved`);
  · only a DONE fact is re-read: one that came out `started` may only have risen, and its line stands.

Over EVERY widget action that declares its end state (`done_when` in its manifest), the three outcomes each. The host's
half (`HostTools.attest` over each class of end state) is `tests/agent_headless/unit/test_attest_reads_an_act_now.py`.

Disarms: drop the re-read in `say._publish` → the written line is said over a fact that moved (red); re-read every
fact, not only the done ones → a `started` act read now as `unmet` redoes a line still true (red).
"""
from __future__ import annotations

import pytest

from conversation.ports import COVER, RELIEVED, Done, ToolCall, ToolResult
from conversation.manager.say import UNWORDED
from conversation.testing.scripted_model import reply
from i18n import langs
from nucleo.circuit import spec
from nucleo.conversation_host.words import PackWords
from tests.conversation.unit.convkit import Harness
from widgets import runtime


def _declared() -> list[tuple[str, str]]:
    """Every widget action whose manifest declares its end state."""
    return [(w["id"], a) for w in runtime.catalog()
            for a, s in (spec._manifest(w["id"]).get("actions") or {}).items()
            if isinstance(s, dict) and isinstance(s.get(spec.TEMPLATE_KEY), (dict, list))]


ACTIONS = _declared()


def _tail(code: str) -> str:
    """The language's own words for an act that is not confirmed — the line after the card's name."""
    return langs.LANGUAGES[code].acted_unconfirmed.split("{card}")[-1]


def _said(h) -> list[str]:
    """What he was told — the cover line said while the act worked answers nothing, and is not counted."""
    return [o.text for o in h.mouth.orders if o.origin != COVER]
WRITTEN = "w9"
ES = tuple("ponlo en marcha ahora mismo, que lo necesito para la reunión de esta tarde".split())
EN = ("could", "you", "please", "start", "that", "for", "me", "right", "now")


def _waits_then(store, wid: str, action: str, now: str | None, words=ES, done: str = "met",
                words_port=True) -> tuple[Harness, list[str]]:
    """His words; the run acts on `wid:action` (its receipt: `done`), its reply waits its grace, and meanwhile the act
    reads as `now`. What he is told."""
    h = Harness(store)
    h.conv.words = PackWords() if words_port else None
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"widget": wid, "action": action, "done": done})
    calls = []

    def model(ids):
        calls.append(ids)
        return [ToolCall(f"c{len(calls)}", "agenda_add", {"widget": wid, "action": action, "payload": {}}), Done()] \
            if len(calls) == 1 else [reply(WRITTEN), Done()]
    h.model.default = model
    end = h.utter([(list(words), 0)])
    h.at(end + 20).pump()
    assert _said(h) == [] and h.tools.calls, "the reply waits its grace, its act landed"
    if now is not None:
        h.tools.now[h.tools.calls[-1][2]] = now
    h.settle()
    return h, _said(h)


def test_every_declared_action_is_counted():
    assert len(ACTIONS) > 100, len(ACTIONS)


@pytest.mark.parametrize("wid,action", ACTIONS)
def test_a_fact_as_it_was_is_said_as_written(store, wid, action):
    _h, said = _waits_then(store, wid, action, "met")
    assert said == [WRITTEN], (wid, action, said)


@pytest.mark.parametrize("wid,action", ACTIONS)
def test_a_fact_he_changed_since_says_nothing(store, wid, action):
    h, said = _waits_then(store, wid, action, RELIEVED)
    assert said == [], (wid, action, said)
    assert any(lab == "stopped" and p.get("reason") == RELIEVED for k, lab, p in h.tel.events if k == "conv_close")


@pytest.mark.parametrize("wid,action", ACTIONS)
def test_a_fact_that_moved_is_said_as_it_reads_now(store, wid, action):
    _h, said = _waits_then(store, wid, action, "unmet")
    assert said and said != [WRITTEN], (wid, action, said)
    assert said[0].endswith(_tail("es")), (wid, action, said)       # «not confirmed», in the language of his words


@pytest.mark.parametrize("wid,action", ACTIONS)
def test_a_fact_still_started_is_never_reread_and_its_line_stands(store, wid, action):
    """Only a done fact can have fallen since: one that came out `started`, read now without waiting, reads `unmet` —
    still running, not undone — and its line is said as written."""
    h, said = _waits_then(store, wid, action, "unmet", done="started")
    assert said == [WRITTEN], (wid, action, said)


def test_a_fact_that_moved_with_no_words_for_it_is_not_said_and_not_called_relieved(store):
    wid, action = ACTIONS[0]
    h, said = _waits_then(store, wid, action, "unmet", words_port=False)
    assert said == [], said
    why = [p.get("reason") for k, lab, p in h.tel.events if k == "conv_close" and lab == "stopped"]
    assert why == [UNWORDED], why


def test_in_english_the_line_is_redone_in_his_language_with_the_account_in_spanish(store, monkeypatch):
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec("es"))
    wid, action = ACTIONS[0]
    _h, said = _waits_then(store, wid, action, "unmet", words=EN)
    assert said[0].endswith(_tail("en")) and not said[0].endswith(_tail("es")), said


def test_a_line_that_never_waited_is_not_reread(store):
    """A reply said at once (no grace, his voice closed) asserts what its receipts said a moment ago: nothing to re-read."""
    h = Harness(store, grace=False)
    h.conv.words = PackWords()
    wid, action = ACTIONS[0]
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"widget": wid, "action": action, "done": "met"})
    calls = []

    def model(ids):
        calls.append(ids)
        return [ToolCall("c1", "agenda_add", {"widget": wid, "action": action, "payload": {}}), Done()] \
            if len(calls) == 1 else [reply(WRITTEN), Done()]
    h.model.default = model
    h.tools.before = lambda name: h.tools.now.update({"_": "unmet"})
    end = h.utter([(["w1", "w2"], 0)])
    h.at(end + 20).pump()
    h.settle()
    assert _said(h) == [WRITTEN]
    assert not any(p.get("command") == "reread" for k, lab, p in h.tel.events if k == "conv_run")


def test_a_line_said_at_once_over_a_fact_a_later_order_moved_says_nothing(store):
    """INI-042 H4: an EARLIER run said «it plays» after his later «stop» had paused it. A reply said at once (no grace)
    still reads whether a later order of his moved what its act did (`relieved`): then nothing is said. Disarm: re-read
    only lines that waited → the written line is said (red)."""
    h = Harness(store, grace=False)
    h.conv.words = PackWords()
    wid, action = ACTIONS[0]
    h.tools.answers["agenda_add"] = ToolResult("ok", data={"widget": wid, "action": action, "done": "met"})
    calls = []

    def model(ids):
        calls.append(ids)
        if len(calls) == 1:
            return [ToolCall("c1", "agenda_add", {"widget": wid, "action": action, "payload": {}}), Done()]
        h.tools.now[h.tools.calls[-1][2]] = RELIEVED      # his later order moved that widget while this run answered
        return [reply(WRITTEN), Done()]
    h.model.default = model
    end = h.utter([(["w1", "w2"], 0)])
    h.at(end + 20).pump()
    h.settle()
    assert _said(h) == []
    assert any(lab == "stopped" and p.get("reason") == RELIEVED for k, lab, p in h.tel.events if k == "conv_close")


def test_a_started_fact_he_changed_since_says_nothing(store):
    """A `started` fact may only have risen — unless a later order of his moved it: «it is starting» over his stop is
    never said. Disarm: re-read only done facts → the written line is said (red)."""
    wid, action = ACTIONS[0]
    _h, said = _waits_then(store, wid, action, RELIEVED, done="started")
    assert said == [], said
