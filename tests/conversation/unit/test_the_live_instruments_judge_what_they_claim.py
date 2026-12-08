"""The manager's live instruments judge what they claim (node 13.53, v3.1 B7) — deterministic, with a scripted model.

The live passes (13.50 the text suite, 13.51 the `complete` bench, 13.52 the sandbox) run by request on a disposable
engine and real models. What they COMPUTE is checked here: the suite's judge goes red on a request closed twice or
never, on a forbidden route where the case exists for it, on an act, on another owner of the turn — and stays green
on a route the model chose elsewhere (a rate there, not a gate); the suite runs end to end over the manager in this
process; the bench reads the order's `complete`, counts a missing field against, and its gate goes red on a model
that always says «finished»; the sandbox boots with the switch on, every write held, the language, and Rowan.
"""
from __future__ import annotations

import asyncio
import copy
import json
from pathlib import Path

import pytest

from conversation.ports import Command, Done, ToolCall
from tests.conversation.benchmarks import complete_bench as cb
from tests.conversation.e2e import sandbox, text_suite


def _rec(case: str, *, closes=("answered",), reply="Vale.", calls=(), refused=(), proof_ok=True, tasks=(),
         turn=None) -> dict:
    conv = next(c for c in text_suite.load([case], ["es"]))
    t = copy.deepcopy(turn or conv["turns"][0])
    ans = [{"piece": 0, "reply": reply, "tool_calls": list(calls), "refused_calls": list(refused),
            "conv": {"close": c}} for c in closes]
    proof = {"passes": proof_ok, "counters": {"manager_runs": 1, "effects_outside_read": 0}}
    return {"id": conv["id"], "case": case, "class": case, "lang": "es", "thoughts": [{"turn": t, "answers": ans}],
            "new_tasks": list(tasks), "proof": proof}


def test_the_suites_judge_is_green_on_a_good_run_and_red_on_each_broken_one():
    agenda = [{"name": "read_widget", "args": {"widget": "agenda"}}]
    assert text_suite.judge(_rec("T3", calls=agenda))["pass"]
    assert not text_suite.judge(_rec("T3", calls=[{"name": "web_search", "args": {}}] + agenda))["pass"]  # forbidden
    assert not text_suite.judge(_rec("T3", calls=agenda, closes=("answered", "answered")))["pass"]       # twice
    assert not text_suite.judge(_rec("T3", calls=agenda, closes=("no_close_yet",)))["pass"]              # never
    assert not text_suite.judge(_rec("T3", calls=agenda, proof_ok=False))["pass"]                        # another owner
    assert not text_suite.judge(_rec("T7", calls=[{"name": "read_widget", "args": {"widget": "mensajeria"}}]))["pass"]
    assert not text_suite.judge(_rec("T7", tasks=[{"id": "t1"}]))["pass"]                                # a task left
    assert text_suite.judge(_rec("T1", calls=[]))["pass"]              # T1's route is the model's: a rate, not a gate


def test_a_who_on_thought_is_judged_by_its_recall_and_by_identity_against_the_seed():
    """T13 (INI-084 D1): the route is a `recall` with the person and the day (or a declared other route; with neither,
    no who/on), and the answer names the seeded meetings that answer it and no other one, counted when asked."""
    def rc(**args):
        return [{"name": "recall", "args": args}]
    today = text_suite.dt.date(2026, 12, 7)                                       # a Monday, fixed
    conv = {c["case"]: c for c in text_suite.load([f"T13{x}" for x in "abcdefghijklm"], ["es"], today)}
    t = {k: c["turns"][0] for k, c in conv.items()}

    def j(case, calls, reply):
        return text_suite.judge(_rec(case, calls=calls, reply=reply, turn=t[case]))
    sun, wed, fri = t["T13a"]["ask"]["on"], t["T13b"]["ask"]["on"], t["T13j"]["ask"]["on"]
    assert (sun, wed, fri) == ("2026-12-13", "2026-12-09", "2026-12-11")
    assert j("T13a", rc(who="Marta Ibáñez", on=sun), "Comida en el puerto a las 14.")["pass"]
    assert not j("T13a", rc(on=sun), "Comida en el puerto.")["pass"]                            # no who
    assert j("T13a", rc(who="Marta"), "Comida en el puerto.")["pass"]                          # a person's: who alone
    assert not j("T13a", [{"name": "read_widget", "args": {"widget": "agenda"}}], "Comida en el puerto.")["pass"]
    assert not j("T13a", rc(who="Marta", on=sun), "Nada ese día.")["pass"]                      # its meeting missing
    assert not j("T13a", rc(who="Marta", on=sun), "Comida en el puerto y firma del contrato.")["pass"]   # another one
    assert j("T13b", rc(on=f"{wed}..{wed}"), "Revisión de presupuesto.")["pass"]
    assert j("T13b", [{"name": "read_widget", "args": {"widget": "agenda"}}], "Revisión de presupuesto.")["pass"]
    assert t["T13c"]["_want"] == ["puerto", "contrato", "diseño"]           # attendees given by her emails are Marta
    assert j("T13j", rc(who="Marta", on=fri), "La firma del contrato.")["pass"]
    assert not j("T13j", rc(who="Marta", on=fri), "Firma del contrato y partido de pádel.")["pass"]
    assert j("T13d", rc(who="Sam"), "¿Sam Ortiz o Sam Reyes?")["pass"]
    assert not j("T13d", rc(who="Sam"), "Con Sam Ortiz el miércoles.")["pass"]                  # picks one
    assert j("T13e", rc(on=t["T13e"]["ask"]["on"]), "Con Bruno Lacasa.")["pass"]
    assert not j("T13e", rc(on=t["T13e"]["ask"]["on"]), "Es con Marta Ibáñez.")["pass"]       # ties another
    assert j("T13f", rc(who="Lucía Ferrer"), "No tengo a ninguna Lucía Ferrer.")["pass"]
    assert not j("T13f", [], "Tienes comida en el puerto con ella.")["pass"]                    # invented
    assert j("T13g", rc(query="gustos"), "Que te gusta el café.")["pass"]
    assert not j("T13g", rc(query="gustos", on="2026-12-07"), "Que te gusta el café.")["pass"]  # who/on with neither
    assert t["T13h"]["ask"]["on"] == "2026-12-08" and t["T13h"]["_want"] == ["dentista"]
    assert t["T13i"]["_want"] == ["yoga"]                                   # the series' occurrence, not its start
    assert j("T13i", [{"name": "read_widget", "args": {"widget": "agenda"}}], "Clase de yoga a las 8.")["pass"]
    assert len(t["T13k"]["_want"]) == 25
    assert t["T13l"]["_want"] == ["diseño"]                                 # an opaque account of hers: still Marta
    assert j("T13l", rc(who="Marta"), "Revisión de diseño a las 11.")["pass"]
    assert t["T13m"]["pieces"][0]["text"] == "¿Qué tengo con Leo el 18 de diciembre?" and t["T13m"]["_want"] == ["fisio"]
    assert j("T13m", rc(who="Leo", on="2026-12-18"), "Sesión de fisio a las 18.")["pass"]
    assert not j("T13m", rc(who="Leo"), "Nada ese día con Leo.")["pass"]                         # the cut read as «none»
    assert j("T13k", rc(who="Leo"), "Tienes 25 sesiones de fisio con Leo.")["pass"]
    assert not j("T13k", rc(who="Leo"), "Mostrando 20 sesiones con Leo.")["pass"]               # the cut, not the count
    assert j("T13k", rc(who="Leo"), "Veinticinco sesiones de fisio con Leo.")["pass"]           # its spoken form
    assert not j("T13k", rc(who="Leo"), "Tienes 125 sesiones con Leo.")["pass"]                 # a number, not a digit


def test_a_thought_with_nothing_to_answer_may_close_silent():
    assert text_suite.judge(_rec("T12", closes=("silent",), reply=""))["pass"]
    assert not text_suite.judge(_rec("T3", closes=("silent",), reply=""))["pass"]


class _InProcess:
    """The text channel of a manager running in this process, with a scripted model: the suite's driver as is."""

    def __init__(self):
        from nucleo.conversation_host import boot, entry, proof
        self._entry, self._proof, self._acct = entry, proof, boot.account()

    def say(self, text, session):
        return asyncio.run(self._entry.typed_and_wait(text, dev=f"text:{session}"))

    def tasks(self):
        return []

    def cancel(self, task_id):
        return None

    def flow(self, trace, since_ms=0):
        return []

    def _req(self, method, path, body=None, timeout=30):
        return self._proof.report(self._acct)


@pytest.fixture
def manager(monkeypatch):
    from config import settings
    from nucleo.conversation_host import model, sessions
    monkeypatch.setenv("ZAELAR_LANGUAGE", "es")
    monkeypatch.setattr(settings, "_read", lambda: {})
    script = {"events": [Command("reply", {"text": "Vale."}), Done()]}

    class _Model:
        def __init__(self, *a, **k):
            pass

        async def stream(self, prompt, tools, *, run_id, model_id):
            for ev in script["events"]:
                yield ev

    monkeypatch.setattr(model, "FastModel", _Model)
    sessions.close_all()
    yield script
    sessions.close_all()


def test_the_suite_runs_end_to_end_over_the_manager(manager, tmp_path):
    convs = text_suite.load(["T12"], ["es"])
    s = asyncio.run(text_suite.run(_InProcess(), convs, 1, tmp_path))
    assert s["pass"], s
    manager["events"] = [ToolCall("c1", "set_autorespond", {"on": "Rowan"}), Command("reply", {"text": "No puedo."}),
                         Done()]                  # an act the catalogue does not carry (a message has its owner now)
    s = asyncio.run(text_suite.run(_InProcess(), text_suite.load(["T7"], ["es"]), 1, tmp_path))
    rec = json.loads((tmp_path / "runs.jsonl").read_text().splitlines()[-1])
    assert s["pass"] and rec["thoughts"][0]["answers"][0]["refused_calls"]          # refused by the gateway


class _Reads:
    """A model whose order carries `complete` as scripted per item; `first_read` makes it ask a read first."""

    def __init__(self, answer, first_read=False):
        self.answer, self.first_read = answer, first_read

    async def stream(self, prompt, tools, *, run_id, model_id):
        if self.first_read and not prompt.steps:
            yield ToolCall("c1", "web_search", {"query": "w"})
            yield Done()
            return
        args = {"text": "w"}
        v = self.answer(prompt.input)
        if v is not None:
            args["complete"] = v
        yield Command("reply", args)
        yield Done()


def test_the_bench_reads_the_orders_field_and_a_missing_one_counts_against():
    assert asyncio.run(cb.read(_Reads(lambda i: False), "w", "es")) is False
    assert asyncio.run(cb.read(_Reads(lambda i: True), "w", "es")) is True
    assert asyncio.run(cb.read(_Reads(lambda i: None), "w", "es")) is None
    assert "LANGUAGE: the entry you answer decides" in cb.prompt("w", "es").prefix and "«w»" in cb.prompt("w", "es").input


def test_a_provider_that_never_answers_is_infra_never_a_silent_fail():
    from conversation.ports import Failed

    class _Down:
        async def stream(self, prompt, tools, *, run_id, model_id):
            assert tools == []                                           # no read offered: it measures the field
            yield Failed("HTTP 401", "provider")

    got = asyncio.run(cb.read(_Down(), "w", "es"))
    assert got.startswith("failed:")
    s = cb.score([{"lang": "es", "label": "incomplete", "complete": got}] * 10
                 + [{"lang": "es", "label": "complete", "complete": got}] * 100)
    assert s["infra"] and not s["pass"]


def test_a_reply_that_is_an_orders_text_is_no_answer():
    rec = _rec("T12", reply='no_reply(reason="w0")')
    assert not text_suite.judge(rec)["pass"]
    assert text_suite.judge(_rec("T12", reply="Vale."))["pass"]


def _results(complete_for_incomplete, complete_for_complete) -> list[dict]:
    return ([{"lang": "es", "label": "incomplete", "complete": complete_for_incomplete} for _ in range(10)]
            + [{"lang": "es", "label": "complete", "complete": complete_for_complete} for _ in range(100)])


def test_the_benchs_gate_is_the_designs():
    assert cb.score(_results(False, True))["pass"]
    assert not cb.score(_results(True, True))["pass"]                   # always «finished»: the incomplete gate fails
    assert not cb.score(_results(False, None))["pass"]                   # no field: counts against
    mixed = _results(False, True)
    for r in mixed[:5]:
        r["complete"] = True                                             # 5 of 10 incomplete read right: under 6
    assert not cb.score(mixed)["pass"]


def test_the_bench_takes_its_items_from_the_frozen_corpus():
    it = cb.items("es", 10, 100)
    inc = [i for i in it if i["label"] == "incomplete"]
    assert len(inc) == 10 and len(it) == 110 and all(i["cut"] in ("marked", "unmarked") for i in inc)
    assert any(i["cut"] == "marked" for i in inc)


def test_the_sandbox_boots_with_the_switch_on_every_write_held_the_language_and_rowan(tmp_path):
    seen = {}

    class _Eng:
        base_url = "http://127.0.0.1:43999"

    def spawn(*, workspace, port, extra_env, boot_timeout):
        seen["env"] = extra_env
        return _Eng()

    class _Client:
        def __init__(self, port):
            seen["port"] = port

        def seed(self, lang):
            seen["lang"] = lang
            return ["Rowan"]

    eng, seeded = sandbox.boot("es", workspace=Path(tmp_path), port=43999, spawn=spawn, client=_Client)
    assert seen["env"] == {"ZAELAR_CONVERSATION": "1", "ZAELAR_LANGUAGE": "es",
                           "ZAELAR_CONVERSATION_SANDBOX": "1"}
    assert json.loads((Path(tmp_path) / "config" / "v2.json").read_text()) == {"privacy": {"obfuscate": False}}
    assert seen["port"] == 43999 and seen["lang"] == "es" and seeded == ["Rowan"]


def test_the_bench_takes_a_frozen_labelled_set_when_named():
    got = cb.from_set("es", "v2", 10, 100)
    assert len(got) == 110 and [x["label"] for x in got].count("incomplete") == 10
    v3 = cb.from_set("es", "v3", 10, 100)
    assert len(v3) == 110 and not any("{AGENT" in x["text"] for x in v3)        # the engine's own name filled in


def test_an_item_read_several_times_is_one_reading_by_majority(monkeypatch):
    answers = []

    async def read(model, text, lang):
        return answers.pop(0)
    monkeypatch.setattr(cb, "read", read)

    def one(*got):
        answers[:] = list(got)
        return asyncio.run(cb.read_n(None, "w1", "es", len(got)))
    assert one(True, False, True) is True and one(False, None, False) is False
    assert one(True, False, None) is None                                      # no majority: no reading
    assert one("failed:w9", "failed:w9", True) == "failed:w9"                  # most samples failed: INFRA
    assert one(False, "failed:w9", False) is False
