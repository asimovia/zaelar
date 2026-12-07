"""Words to a row that waits on his answer reach it only as an answer, a change, or one of its declared answers
(INI-083 N14).

Measured: while a row waited on his answer, `task_say` handed it anything — «¿cómo va?» reached a free question as
his answer. Now the manager gives ONE verdict on his words to a waiting row (`reads`: answers · changes · neither) and
the delivery door (`switchboard.act.deliver`) takes them only with `answers` or `changes`, or when they ARE one of the
question's declared answers (by identity). Neither, or no verdict (doubt): nothing reaches it and its question comes
back to the model. A question with no declared options uses the same verdict. The row's state decides, never his
words. ES and EN. Disarm: the gate in `deliver` removed → «how is it going?» is taken as his answer.
"""
from __future__ import annotations

import pytest

from nucleo.circuit import asker
from nucleo.cli import worker_api
from nucleo.conversation_host import acts_tasks, routing
from nucleo.switchboard import board

FREE = {"es": "¿A las 9:00 o a las 9:30?", "en": "9:00 or 9:30?"}
NOT_AN_ANSWER = {"es": ["¿cómo va?", "¿me estabas preguntando algo?"],
                 "en": ["how is it going?", "were you asking me something?"]}
AN_ANSWER = {"es": "a las nueve y media", "en": "at half past nine"}
YES = {"es": "sí", "en": "yes"}


@pytest.fixture
def waiting(monkeypatch):
    taken: list = []
    monkeypatch.setattr(worker_api, "answer_soon", lambda a, t, **k: taken.append((a, t, k.get("changes"))) or True)
    monkeypatch.setattr("nucleo.conversation_host.route.asked_once", lambda: ("", 0.0))

    def ask(lang: str, question: str, options=None):
        monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
        p = {"key": "r-1", "dispatch": "", "title": "a table", "state": board.WAITING, "question": question,
             "ask_id": "ask-1", "since": 1}
        monkeypatch.setattr(board, "open_processes", lambda: [p])
        monkeypatch.setattr(asker, "artefact", lambda key: {"ask_id": "ask-1", "question": question,
                                                            **({"options": options} if options else {})})

        def say(words: str, **verdict):
            monkeypatch.setitem(routing._last, "said", words)
            return acts_tasks._say({"task": "r-1", **verdict})
        return say
    return taken, ask


@pytest.mark.parametrize("lang", sorted(FREE))
@pytest.mark.parametrize("verdict", [{"reads": "neither"}, {}])          # neither, or no verdict (doubt)
def test_words_that_do_not_answer_reach_nothing_and_its_question_comes_back(waiting, lang, verdict):
    taken, ask = waiting
    say = ask(lang, FREE[lang])
    for words in NOT_AN_ANSWER[lang]:
        r = say(words, **verdict)
        assert r.status == "failed" and r.data["asked"] == FREE[lang] and r.data["delivered"] is False, r.data
    assert taken == [], "words that answer nothing reached the waiting row"


@pytest.mark.parametrize("lang", sorted(FREE))
def test_his_answer_and_his_change_reach_it_by_the_managers_verdict(waiting, lang):
    taken, ask = waiting
    say = ask(lang, FREE[lang])
    assert say(AN_ANSWER[lang], reads="answers").status == "ok"
    assert say(AN_ANSWER[lang], reads="changes").status == "ok"
    assert taken == [("ask-1", AN_ANSWER[lang], False), ("ask-1", AN_ANSWER[lang], True)]


@pytest.mark.parametrize("lang", sorted(YES))
def test_one_of_its_declared_answers_is_taken_whatever_the_verdict(waiting, lang):
    taken, ask = waiting
    say = ask(lang, "Shall I?")
    assert say(YES[lang]).status == "ok" and taken == [("ask-1", YES[lang], False)]
    opts = ["la de las 9:30", "la de las 9:00"] if lang == "es" else ["the 9:30 one", "the 9:00 one"]
    say = ask(lang, FREE[lang], options=opts)                               # declared options, by identity
    assert say(opts[0], reads="neither").status == "ok" and taken[-1] == ("ask-1", opts[0], False)
