"""His EXACT answer to a WORKER's held act is taken by the host, as our own one-step question's is (node 2.1887,
V2-950 P6-ext).

The host's exact-answer path (`routing.answered`) only took rows marked `consent == "ask_consent"` — the questions
the manager's own gate asks. A worker's held act is consent too (`asker.kind_of`: an act retained for his yes), so
his bare «yes» to it still went to the model, which re-routes it (the four-question loop P6 closed for our own rows).
Now the filter is the one reader of a question's kind, and the line said comes from what the door noted: his no →
nothing done (its own line, `said_no`), never a cover; his yes → the acknowledgement, the worker telling how it ends.

The question reaches him through the pulse as an owed notice keyed `ask:<ask_id>`; the mouth notes that key as the
question it voices (`mouth._ours` → `ask_of`) — the join this test drives, so «the last question he was told» is the
worker's own.

Over every action a manifest declares `confirm` or `fans_out`, held by a worker, ES and EN.

Disarms: the old filter (`consent == "ask_consent"`) → his yes goes to the model (red); a cover line on his no → red;
`kind_of` not telling a worker's own question from its held act → red.
"""
from __future__ import annotations

import asyncio
import json
import pathlib
from types import SimpleNamespace

import pytest

from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.circuit import asked_last
from nucleo.conversation_host import routing
from nucleo.request import consent_ask
from tests.agent_headless.unit.heard import he_speaks

ENGINE = pathlib.Path(__file__).resolve().parents[4]
ASKED = sorted((p.parent.name, name) for p in ENGINE.glob("widgets/*/manifest.json")
               for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
               if isinstance(spec, dict) and (spec.get("confirm") is True or spec.get("fans_out") is True))
ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}
SAID = {"es": ("Sí.", "No."), "en": ("Yes.", "No.")}


@pytest.fixture(params=sorted(ANSWERS))
def lang(request, monkeypatch):
    from i18n import langs
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[request.param]))
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(request.param))
    asked_last.reset()
    yield request.param
    asked_last.reset()


@pytest.fixture
def worker(monkeypatch):
    """A worker's row, its act run through the real answer door: `_exec_allow` recorded, its session never resumed."""
    from memory import tasks_store as ts
    from nucleo import queue
    from nucleo.cli import worker_api_resume
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda uid, e: None)
    ran, rows = [], []

    async def _exec(action, payload, rec):
        ran.append((action, payload))
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))

    def _row():
        tid = queue.add("worker", "w_errand", goal="w_errand")
        queue.signal(tid, "start", by="pulse")
        rows.append(tid)
        return SimpleNamespace(task_id=f"t-{tid}", uid=tid, mandate={}, playbook_chosen="errand", heard=[], reading=None,
                               native_sid="")
    yield SimpleNamespace(ran=ran, row=_row)
    for tid in rows:
        ts.task_forget(tid)
    worker_api._ACTS.clear()


def _relayed(ask_id: str, line: str = "w_question") -> None:
    """The pulse relays its question as an owed notice keyed by it; the mouth says that line and notes it — then he
    speaks (P3)."""
    from nucleo.conversation_host import mouth
    from nucleo.pulse import notices
    import time
    time.sleep(0.002)
    mouth._ours(time.monotonic(), True, notices.identity(line, key=f"ask:{ask_id}", ask_id=ask_id))
    he_speaks()


def _held(worker, wid: str, action: str) -> tuple[str, str]:
    rec = worker.row()
    row, ask_id = consent_ask.ask_consent("", "widget_data", {"widget_id": wid, "action": action, "payload": {}},
                                          f"w_{action}?", rec=rec)
    assert row and ask_id, (wid, action)
    _relayed(ask_id)
    assert asked_last.last(ask_id), "the relayed question is not the last one he was told"
    return row, ask_id


def test_there_are_acts_that_ask():
    assert len(ASKED) >= 10, ASKED


@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_his_exact_yes_to_a_workers_held_act_is_the_hosts_and_runs_it_once(lang, worker, wid, action):
    _held(worker, wid, action)
    line = routing.answered(SAID[lang][0])
    assert line, "his exact yes to the worker's question went to the model"
    assert [a for a, _p in worker.ran] == ["widget_data"], worker.ran
    assert routing.answered(SAID[lang][0]) is None and len(worker.ran) == 1, "a second yes ran it again"


@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_his_exact_no_is_noted_runs_nothing_and_is_said_as_not_done(lang, worker, wid, action):
    from i18n import langs
    from nucleo.circuit import asker
    row, _ask = _held(worker, wid, action)
    line = routing.answered(SAID[lang][1])
    assert worker.ran == [] and asker.artefact(row).get("declined") is True, asker.artefact(row)
    spec = langs.spec(lang)
    assert spec.said_no and line == spec.said_no, (line, spec.said_no)   # its own line: never a lost answer's


@pytest.mark.parametrize("words", ["sí, mándalo", "yes, send it"])
def test_words_that_are_not_its_answer_go_to_the_model(lang, worker, words):
    _held(worker, *ASKED[0])
    assert routing.answered(words) is None and worker.ran == []


def test_a_workers_own_question_is_not_the_hosts(lang, worker):
    from nucleo.cli import worker_api_asks
    rec = worker.row()
    ask_id = worker_api_asks._register_ask(rec, "w_which_one?", options=consent_ask.yes_no())   # `ask_user`: clarify
    _relayed(ask_id)
    assert routing.answered(SAID[lang][0]) is None, "a worker's own question is its dialogue, never the host's yes"


def test_another_line_of_ours_after_the_question_displaces_it(lang, worker):
    import time
    _held(worker, *ASKED[0])
    time.sleep(0.002)
    now = time.monotonic()
    asked_last.ours(now, now, True, "")                   # we said something else after it (C13c)
    he_speaks()
    assert routing.answered(SAID[lang][0]) is None and worker.ran == []


@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_his_yes_is_said_as_the_act_under_way_never_done_nor_an_echo(lang, worker, wid, action):
    """INI-083 N3: his yes was answered «Hecho, va.» before the act ran, three times, and nothing was installed. His yes
    to ANY held act (sends among them) is said as that act under way (`acted_running`); how it ended is its receipt's.
    INI-042 H2: never a cover picked by its likeness to his «Sí.». Disarms: a fixed «done» line → red; `cover.cover_line`
    again → red."""
    from i18n import langs
    from nucleo.conversation_host import cover
    _held(worker, wid, action)
    cover_said = []
    real = cover.cover_line
    import unittest.mock as um
    with um.patch.object(cover, "cover_line", lambda *a, **k: cover_said.append(a) or real(*a, **k)):
        line = routing.answered(SAID[lang][0])
    pack = langs.spec(lang)
    running, done = (x.split("{card}")[-1].strip() for x in (pack.acted_running, pack.acted_done))
    assert line and running in line and done not in line, (line, running)
    assert cover_said == [], "the ack was chosen by its likeness to his words"
