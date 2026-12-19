"""What he authorises is what runs: the widget's own count, said, kept and counted again at his yes (node 2.1886,
V2-950 P5; tests 31 and the recount).

Seen in sandbox pass 7: a question about emptying a list that was already empty. And nothing tied his yes to HOW MUCH
it authorised: the list could fill (or empty) between the question and the yes, and the act ran on whatever was there.
Now ONE count — the widget's own (`radius` in its `data.py`, read through `confirm_gate.count`):

  · a count of 0 → no question and no row: the receipt says it already is so (`outcome: already`, `done: met`);
  · otherwise the question says it (`{n}` in the act's `confirm_q`) and the row keeps it (`retained.n`);
  · at his yes — read ONCE — it is counted AGAIN by both executors (the inline row's, the worker's) through one
    `consent_ask.recount` before anything runs: the same → it runs, once; changed → nothing runs and the same row asks
    again with the new count (`outcome: asked_again`; 0 now: it already is so, `outcome: already`);
  · the same act asked again with a changed count is asked again with it, never the old question.

Over every action a manifest declares `confirm` or `fans_out`, ES and EN (the count controlled: the widgets' own
counts are tested beside them), plus the agenda's real count over real rows.

Disarms: asking with a count of 0 → red; not counting again at the yes → red; the worker's executor not counting
again, or its row not keeping `n` → red; a second read of his yes → red.
"""
from __future__ import annotations

import asyncio
import json
import pathlib

import pytest

from nucleo.cli import worker_api
from nucleo.conversation_host import acts_widget
from nucleo.request import consent_ask
from widgets import confirm_gate

ENGINE = pathlib.Path(__file__).resolve().parents[4]
ASKED = sorted((p.parent.name, name) for p in ENGINE.glob("widgets/*/manifest.json")
               for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
               if isinstance(spec, dict) and (spec.get("confirm") is True or spec.get("fans_out") is True))
ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}


@pytest.fixture(params=sorted(ANSWERS))
def lang(request, monkeypatch):
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[request.param]))
    return request.param


@pytest.fixture
def card(monkeypatch):
    """The widget's count, set by the test; the act's door, recorded (what runs, with what payload)."""
    from nucleo.acts import data_ops
    from widgets import contract
    state = {"n": 3, "ran": []}
    monkeypatch.setattr(confirm_gate, "count", lambda wid, action, payload: state["n"])
    from widgets import refs                                 # the item each call names reads as its label (P5b)
    monkeypatch.setattr(refs, "label_for", lambda wid, field, item: f"w_{item}" if str(item or "").strip() else "")
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)
    from nucleo.workers import exit_risk                     # the card's own blanks stand in (a trim's stretch…)
    from tests.agent_headless.unit.turn.test_the_question_names_its_facts import _own_blanks
    real = exit_risk._card_values
    monkeypatch.setattr(exit_risk, "_card_values", lambda wid, action, p: {**_own_blanks(wid, action, p),
                                                                         **real(wid, action, p)})

    async def _door(wid, action, payload, **kw):
        state["ran"].append((wid, action))
        return {"ok": True}
    monkeypatch.setattr(data_ops, "dispatch_and_report", _door)
    monkeypatch.setattr(worker_api, "answer_soon",
                        lambda a, t, choice=None, **_k: asyncio.run(worker_api.answer(a, t, choice=choice)))
    return state


def _call(wid: str, action: str) -> dict:
    """A call that names what it acts on (its declared selector): a question names it, or asks «which?» (P5b)."""
    from widgets import refs
    field = refs.id_field_for_action(wid, action)
    return {field: "item1"} if field else {}


def _open(wid: str, action: str) -> list[dict]:
    from nucleo.circuit import asker
    return [a for a in worker_api.open_asks()
            if consent_ask.base((asker.artefact(a["task_id"]).get("retained") or {}).get("widget")) == wid
            and (asker.artefact(a["task_id"]).get("retained") or {}).get("action") == action]


def _yes(lang: str, ask_id: str) -> bool:
    from nucleo.circuit import asked_last
    asked_last.reset()
    import time
    now = time.monotonic()
    asked_last.ours(now, now, True, ask_id)                      # the mouth delivered it last…
    time.sleep(0.002)
    asked_last.began(time.time())                                # …then he spoke
    return asyncio.run(worker_api.answer(ask_id, ANSWERS[lang][0]))


def test_there_are_acts_that_ask():
    assert len(ASKED) >= 10, ASKED


@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_a_count_of_zero_asks_nothing_and_says_it_already_is_so(lang, card, wid, action):
    card["n"] = 0
    got = acts_widget._ask(wid, action, _call(wid, action))
    assert got.status == "ok" and got.data.get("outcome") == "already" and got.data.get("done") == "met", got.data
    assert _open(wid, action) == [], "a count of 0 opened a question"


@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_the_count_said_is_kept_and_his_yes_runs_it_once(lang, card, wid, action):
    got = acts_widget._ask(wid, action, _call(wid, action))
    assert got.status == "ok" and got.data.get("asked"), got.data
    (a,) = _open(wid, action)
    from nucleo.circuit import asker
    assert (asker.artefact(a["task_id"]).get("retained") or {}).get("n") == 3, "the row keeps the count it asked about"
    assert _yes(lang, a["ask_id"]) and card["ran"] == [(wid, action)], card["ran"]


@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_a_count_that_changed_before_his_yes_runs_nothing_and_asks_again(lang, card, wid, action):
    acts_widget._ask(wid, action, _call(wid, action))
    (a,) = _open(wid, action)
    card["n"] = 5                                             # it filled between the question and his yes
    _yes(lang, a["ask_id"])
    assert card["ran"] == [], "what ran was not what he authorised"
    (b,) = _open(wid, action)
    from nucleo.circuit import asker
    assert b["task_id"] == a["task_id"] and b["ask_id"] != a["ask_id"], "the same row asks again"
    assert (asker.artefact(b["task_id"]).get("retained") or {}).get("n") == 5
    assert _yes(lang, b["ask_id"]) and card["ran"] == [(wid, action)], "the new count, authorised, runs once"


@pytest.mark.parametrize("wid,action", ASKED[:4], ids=[f"{w}.{a}" for w, a in ASKED[:4]])
def test_a_count_gone_to_zero_before_his_yes_runs_nothing_and_ends(lang, card, wid, action):
    acts_widget._ask(wid, action, _call(wid, action))
    (a,) = _open(wid, action)
    card["n"] = 0
    _yes(lang, a["ask_id"])
    assert card["ran"] == [] and _open(wid, action) == [], "nothing left to go: no act, no new question"


@pytest.mark.parametrize("wid,action", ASKED[:4], ids=[f"{w}.{a}" for w, a in ASKED[:4]])
def test_the_same_act_asked_again_with_another_count_is_asked_with_it(lang, card, wid, action):
    acts_widget._ask(wid, action, _call(wid, action))
    (a,) = _open(wid, action)
    card["n"] = 7
    acts_widget._ask(wid, action, _call(wid, action))
    (b,) = _open(wid, action)
    from nucleo.circuit import asker
    assert b["task_id"] == a["task_id"] and (asker.artefact(b["task_id"]).get("retained") or {}).get("n") == 7


@pytest.mark.parametrize("lang_code", ["es", "en"])
def test_the_question_says_the_widgets_own_count(monkeypatch, tmp_path, lang_code):
    """The agenda's REAL count over real rows reaches the question's `{n}`: never a parallel count written by hand."""
    from i18n import langs
    from widgets.agenda import data as ag
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(lang_code))
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))      # this test's own agenda
    db = ag.load_db()
    db.setdefault("taskLists", []).append({"id": "l-probe", "name": "Probe"})
    db.setdefault("tasks", []).extend({"id": f"t{i}", "title": f"w{i}", "listId": "l-probe"} for i in range(4))
    store.save("agenda", db)
    n = confirm_gate.count("agenda", "clear_list", {"list": "l-probe"})     # named by its id (V2-965 P2)
    assert n == 4, n
    q = confirm_gate.own_question("agenda", "clear_list", {"list": "l-probe"})
    assert "4" in q, q


# ── the worker's executor counts again too (`_run_retained`), and his yes is read once ──────────────────────────────
def _held(wid: str, action: str) -> dict:
    return {"action": "widget_data", "payload": {"widget_id": wid, "action": action, "payload": _call(wid, action)}}


def _worker_rec():
    from types import SimpleNamespace
    return SimpleNamespace(task_id="t-p5", uid="u-p5", mandate={}, playbook_chosen="errand", heard=[], reading=None)


@pytest.mark.parametrize("wid,action", ASKED[:4], ids=[f"{w}.{a}" for w, a in ASKED[:4]])
def test_a_workers_question_keeps_its_count_and_a_changed_count_at_his_yes_runs_nothing(lang, card, monkeypatch,
                                                                                         wid, action):
    """The worker SAYS the count (`own_question` fills `{n}`): its row keeps it, and its executor counts again at his
    yes — changed → nothing runs and the same row asks again with the new count; gone to 0 → it already is so."""
    from nucleo.cli import worker_api_answer
    asked, ran = [], []
    monkeypatch.setattr(worker_api, "_register_ask", lambda rec, q, **kw: asked.append(kw["retained"]) or f"c{len(asked)}")

    async def _exec(*a, **k):
        ran.append(a)
        return {"ok": True}
    monkeypatch.setattr(worker_api, "_exec_allow", _exec)
    rec = _worker_rec()
    consent_ask.ask_consent("", "widget_data", _held(wid, action)["payload"], "w_q", rec=rec)
    assert asked[0].get("n") == 3, "the worker's row keeps the count its question said"
    card["n"] = 5
    got = asyncio.run(worker_api_answer._run_retained({"retained": asked[0], "uid": "u-p5"}, rec))
    assert ran == [] and got == {"outcome": "asked_again", "ask_id": "c2", "question": got["question"]}, got
    assert asked[1].get("n") == 5, "asked again with the new count"
    card["n"] = 0
    got = asyncio.run(worker_api_answer._run_retained({"retained": asked[1], "uid": "u-p5"}, rec))
    assert ran == [] and got == {"outcome": "already", "done": "met"}, got


def test_his_yes_is_read_once_when_the_count_changed(lang, card, monkeypatch):
    """The organ has ONE reader of his yes: the inline row's answer is decided once, and the recount follows it."""
    from nucleo.cli import worker_api_answer
    from nucleo.circuit import asker
    from nucleo.request import inline_answer
    wid, action = ASKED[0]
    acts_widget._ask(wid, action, _call(wid, action))
    (a,) = _open(wid, action)
    entry = dict(asker.artefact(a["task_id"]))
    reads, real = [], worker_api_answer.decision
    monkeypatch.setattr(worker_api_answer, "decision", lambda *x, **k: reads.append(x) or real(*x, **k))
    card["n"] = 5
    from nucleo.circuit import asked_last
    asked_last.reset()
    import time
    now = time.monotonic()
    asked_last.ours(now, now, True, entry["ask_id"])
    asked_last.began(time.time())
    got = asyncio.run(inline_answer.rerun(a["task_id"], entry, ANSWERS[lang][0]))
    assert got["outcome"] == "asked_again" and got["ask_id"] and card["ran"] == [], got
    assert len(reads) == 1, f"his yes was read {len(reads)} times"
