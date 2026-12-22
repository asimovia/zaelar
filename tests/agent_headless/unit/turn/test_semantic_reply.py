"""Approval belongs to one invocation and one unchanged presentation."""
import pytest

from conversation.manager import before_model
from nucleo.circuit import asked_last, asker
from nucleo.request import consent_ask
from tests.agent_headless.unit.turn.test_current_answer_scope import ASKED, _say, clock, lang, door


@pytest.mark.parametrize("words,result,expected", [
    ("Escribe sobre el tipo de cambio: «Cambio de planes»", "edit:Cambio", "unknown"),
    ("Send the letter with «Send it instead»", "edit:Send it instead", "unknown"),
    ("Put this in an appendix and title it «append»", "edit:append", "unknown"),
    ("Instead of that, use the other venue", "edit: Instead of that", "edit"),
    ("Mejor a las seis", "edit: Mejor a las seis", "edit"),
    ("Make it six", "edit: Make it six", "edit"),
    ("那个怎么样了", "aside:那个", "aside"),
    ("それはどうですか", "aside:それ", "aside"),
    ("แก้ไขเวลา", "edit:แก้ไข", "edit"),
    ("Corrige la cifra", "edit: Corrige la cifra", "edit"),
    ("Appendix: «append»", "edit:", "unknown"),
])
def test_revision_requires_the_same_unquoted_span(words, result, expected):
    assert consent_ask.revision_scope(words, result) == expected


@pytest.mark.parametrize("text,options,expected", [
    ("Sí.", ["Sí", "No"], "yes"), ("Si", ["Sí", "No"], None),
    ("Yes?", ["Yes", "No"], None), ("“Yes”", ["Yes", "No"], None),
    ("No", ["No", "No"], None), ("Yes", ["Yes"], None),
    ("Yes", ["Yes", "No", "Later"], None), ("はい。", ["はい", "いいえ"], "yes"),
    ("Si\u0301", ["Sí", "No"], "yes"), ("Yes...", ["Yes", "No"], None)])
def test_only_a_unique_whole_label_is_literal(text, options, expected):
    assert consent_ask.declared_answer(text, options) == expected


@pytest.mark.parametrize("case", ["approve", "veto", "unknown", "wrong_generation", "cut", "no_evidence"])
def test_semantic_reply(clock, lang, case):
    uid, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    _say(clock, aid, endpoint="left")
    clock.t += 1
    asked_last.began(clock.t)
    entry = asker.artefact(uid)
    text = ("Adelante, mándalo" if lang == "es" else "Go ahead, send it") if case == "approve" else (
        "Sí, pero espera" if lang == "es" else "Yes, but wait")
    state = dict(iv="iv", run="run", words=text, origin=(round(clock.t * 1000), "left"), typed=True)
    token = before_model.observation.set(state)
    async def judge():
        return (case if case in ("veto", "unknown") else "clear", 0)

    import asyncio
    gen = "old" if case == "wrong_generation" else entry["gen"]
    if case not in ("no_evidence", "cut"):
        state["assessments"] = {"call": (aid, gen, "yes", judge())}
    try:
        proof = asyncio.run(before_model.assess("call", case == "cut"))
        approval = before_model.answer.set(proof)
        try:
            assert consent_ask.interpreted(dict(key=uid, ask_id=aid), entry, text, "yes", "answers") == (
                "yes" if case == "approve" else "retry")
            if proof:
                before_model.answer.set(proof._replace(reading="changes", judge="edit"))
                assert consent_ask.interpreted(dict(key=uid, ask_id=aid), entry, text, "", "changes") == (
                    "retry" if case == "wrong_generation" else "")
            assert asyncio.run(before_model.assess("call", False)) is None
        finally:
            before_model.answer.reset(approval)
    finally:
        before_model.observation.reset(token)


@pytest.mark.parametrize("case", ["clear", "veto", "timeout", "wrong", "replace", "missing", "cut", "no", "status"])
def test_from_stream_to_delivery(clock, lang, door, monkeypatch, case):
    import asyncio
    from conversation.ports import PromptParts, ToolCall, ToolSpec
    from conversation.types import EffectClass
    from nucleo.conversation_host import acts_tasks, model, routing
    from nucleo.switchboard import board
    uid, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    _say(clock, aid, endpoint="left")
    clock.t += 1
    entry = asker.artefact(uid)
    text = "Adelante, mándalo" if lang == "es" else "Go ahead, send it"
    if case == "no":
        text = "Mejor no" if lang == "es" else "Please don't"
    if case == "status":
        text = "¿Ya lo enviaste?" if lang == "es" else "Did it go through?"
    state = dict(iv="iv", run="run", words=text, calls={}, origin=(round(clock.t * 1000), "left"), typed=True)
    monkeypatch.setitem(routing._last, "said", text)
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: None)
    target = dict(key=uid, state=board.WAITING, ask_id=aid, question="First?", gen=entry["gen"])
    monkeypatch.setattr(board, "open_processes", lambda: [target])

    class Client:
        async def stream(self, messages, *, on_tool_call, **kw):
            args = {"task": uid, "reads": "answers", "is": "yes", "judge": "clear"}
            if case != "missing":
                args["reading"] = {"status": "not_an_answer", "no": "no"}.get(case, "yes")
            if case == "no":
                args["is"] = "other"
            on_tool_call("task_say", args)
            yield ""

        async def complete(self, messages, **kw):
            await asyncio.sleep(0)
            if case == "timeout":
                raise TimeoutError
            if case == "replace":
                assert asker.ask(uid, {**entry, "question": "Next?"})
            return "veto" if case == "veto" else "clear"

    async def drive():
        port = model.FastModel(client=Client(), spec="from-map")
        tool = ToolSpec("task_say", {"properties": {}}, effect_class=EffectClass.WRITE)
        events = [e async for e in port.stream(PromptParts("p", "", (), text), [tool], run_id="run", model_id="")]
        call, = [e for e in events if isinstance(e, ToolCall)]
        assert "reading" not in call.args
        proof = await before_model.assess(call.call_id if case != "wrong" else "other", case == "cut")
        token = before_model.answer.set(proof)
        try:
            await asyncio.to_thread(acts_tasks.run, "say", call.args)
        finally:
            before_model.answer.reset(token)
        assert before_model.answer.get() is None

    token = before_model.observation.set(state)
    try:
        asyncio.run(drive())
    finally:
        before_model.observation.reset(token)
    assert door == ([(aid, text, int(case == "no"))] if case in ("clear", "no") else [])


@pytest.mark.parametrize("case", ["duplicate", "changed", "pending"])
def test_screen_pick_checks_the_open_generation(monkeypatch, case):
    from nucleo.cli import worker_api_asks as asks
    monkeypatch.setattr(asks, "open_asks", lambda **kw: [dict(task_id="row", ask_id="q", gen="one")])
    entry = dict(ask_id="q", gen="two" if case == "changed" else "one", state="pending",
                 options=["A", "A" if case == "duplicate" else "B"])
    monkeypatch.setattr(asks, "_artefact", lambda uid: entry)
    assert asks.screen_pick("row", "q", "A") == ((entry, 0) if case == "pending" else None)


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_voice_checks_overlap_before_skipping_a_statement(clock, offset):
    _say(clock, "question", endpoint="left")
    clock.t += 1
    _say(clock, "", endpoint="left")
    seen = asked_last.bound(origin=(round((clock.t + offset) * 1000), "left"), questions=True)
    assert (seen or {}).get("ask_id") == ("question" if offset >= 0 else None)


@pytest.mark.parametrize("case", ["edit", "separate", "timeout", "unexpected", "amend", "aside_task", "aside_status", "aside_unknown", "quoted", "invented", "bare", "clarify_data", "clarify_pair", "clarify_fragments", "clarify_wrong", "clarify_ambiguous", "consent_data", "consent_fragments", "clarify", "clarify_conflict", "clarify_incomplete", "clarify_cut", "broken_span", "mixed", "no_judge", "omitted", "conflict", "contradiction", "early_yes", "wrong_task", "replace", "cut", "literal", "clipped", "hidden", "two", "batch", "multiline", "unread", "empty", "inline_open"])
def test_a_revision_can_precede_speech_but_permission_cannot(clock, lang, door, monkeypatch, case):
    import asyncio
    from conversation.ports import PromptParts, ToolCall, ToolSpec
    from conversation.types import EffectClass
    from nucleo.conversation_host import acts_tasks, model, open_block, routing
    from nucleo.switchboard import board

    uid, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    entry = dict(asker.artefact(uid), inline=False)
    monkeypatch.setattr(asker, "artefact", lambda key: entry if key == uid else {})
    if case == "broken_span":
        from nucleo.workers import exit_review
        def unavailable(*a):
            raise RuntimeError("unavailable")
        monkeypatch.setattr(exit_review, "cites_instruction", unavailable)
    if case.startswith("clarify"):
        entry.update(retained={}, action="ask_user", consent="", kind="clarify", decides="")
        assert asker.kind_of(entry) != asker.KIND_CONSENT
    row = dict(id=uid, num=7, state="waiting", ask_id=aid, ask="First?\nSecond" if case == "multiline" else "First?")
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: row)
    def processes():
        if not state.get("rendered") and case == "unread":
            raise RuntimeError("unavailable")
        if not state.get("rendered") and case == "empty":
            return []
        rows = [dict(key=uid, state=board.WAITING, ask_id=aid, gen=entry["gen"], question=row["ask"])]
        if case == "inline_open":
            rows.append(dict(key="other", question="Other?", ask_id="other"))
        return rows
    monkeypatch.setattr(board, "open_processes", processes)
    text = ("Sí" if lang == "es" else "Yes") if case == "literal" else "Add the second paragraph"
    if case.startswith("aside_"):
        text = "How is that going?" if case == "aside_status" else "Prepare a second report"
    if case in ("clarify_data", "clarify_pair", "clarify_fragments", "clarify_wrong", "clarify_ambiguous", "consent_data", "consent_fragments"):
        text = "#7 a las cinco" if lang == "es" else "#7 at five"
    if case == "clarify_wrong":
        text = text.replace("#7", "#8")
    if case == "clarify_ambiguous":
        text = "a las cinco" if lang == "es" else "at five"
    if case == "quoted":
        text = "Write a note saying «Add the second paragraph»"
    monkeypatch.setitem(routing._last, "said", text)
    state = dict(iv="iv", run="run", words=text, calls={}, origin=(round(clock.t * 1000), "left"), typed=True)

    class Client:
        async def complete(self, messages, **kw):
            if case == "timeout":
                raise TimeoutError
            if case != "early_yes":
                import json
                expected = {"words": text}
                if case == "quoted":
                    expected["evidence"] = ["Write a note saying ", ""]
                assert json.loads(messages[-1]["content"]) == expected
            return {"aside_task": "separate", "aside_unknown": "unknown", "aside_status": "aside:that",
                    "separate": "separate", "unexpected": "clear", "mixed": "unknown", "bare": "edit",
                    "clarify_conflict": "separate", "clarify": "separate", "invented": "edit:replace the earlier task"}.get(case, "edit: Add the second paragraph")

        async def stream(self, messages, *, on_tool_call, **kw):
            if case == "replace":
                entry["gen"] = "new-generation"
            if case == "amend":
                on_tool_call("start_task", {"amends": "#7", "request": text})
                yield ""
                return
            if case.startswith("aside_"):
                on_tool_call("task_say", {"task": "#7", "reads": "neither", "reading": "not_an_answer"})
                yield ""
                return
            if case in ("clarify_data", "clarify_pair", "clarify_fragments", "clarify_wrong", "clarify_ambiguous", "consent_data", "consent_fragments"):
                on_tool_call("task_say", {"task": "#7", "reads": "answers", "reading": "gives"})
                yield ""
                return
            early = case == "early_yes"
            args = {"task": "#8" if case == "wrong_task" else "#7", "reading": "yes" if early else "changes"}
            if case in ("omitted", "contradiction"):
                args["is"] = "other" if case == "omitted" else "yes"
            else:
                args["reads"] = "answers" if early or case in ("conflict", "clarify_conflict", "clarify_incomplete", "clarify_cut") else "changes"
            if case == "clarify_incomplete":
                args["input_complete"] = False
            on_tool_call("task_say", args)
            yield ""

    async def drive():
        from nucleo import queue
        view = {o: {"running": [], "pending": [], "waiting": []} for o in queue.OWNERS}
        lane = view[next(o for o in queue.OWNERS if o != queue.CONVERSATION)]
        lane["waiting"].append(row)
        if case in ("two", "clarify_pair", "clarify_ambiguous"):
            lane["waiting"].append(dict(row, num=8, id="second", ask_id="other"))
        if case == "hidden":
            lane["running"] = [dict(num=i+10, state="running", id=str(i)) for i in range(open_block.MAX_LINES)]
        if case in ("clarify_fragments", "consent_fragments"):
            state.update(iv=None, origin=None, first_ms=round(clock.t * 1000))
        if case == "batch":
            state["iv"] = None
        monkeypatch.setattr(queue, "view", lambda: view)
        monkeypatch.setattr(queue, "recent", lambda now: [])
        monkeypatch.setattr(open_block, "_timed", lambda: [])
        monkeypatch.setattr(open_block, "_live", lambda: {})
        shown = open_block.text(clock.t)
        state["rendered"] = True
        if case == "clipped":
            shown = shown[:10]
        tool = ToolSpec("task_say", {"properties": {}}, effect_class=EffectClass.WRITE)
        if case == "no_judge":
            monkeypatch.setattr(model, "_question", lambda *a: ("", None))
        port = model.FastModel(client=Client(), spec="from-map")
        events = [e async for e in port.stream(PromptParts("p", shown, (), text), [tool], run_id="run", model_id="")]
        call, = [e for e in events if isinstance(e, ToolCall)]
        token = before_model.answer.set(await before_model.assess(call.call_id, case in ("cut", "clarify_cut")))
        try:
            if case == "amend":
                assert before_model.answer.get() == before_model.Answer(aid, entry["gen"], text, "changes", "edit")
                assert call.args == {"amends": "#7", "request": text}
                return
            if case == "aside_status":
                assert before_model.answer.get().judge == "aside"
                assert consent_ask.interpreted(row, entry, text, "", "neither") == ""
                return
            result = await asyncio.to_thread(acts_tasks.run, "say", call.args)
            if case in ("clarify_incomplete", "clarify_cut", "aside_unknown", "broken_span", "timeout", "unexpected", "mixed", "no_judge", "bare", "quoted", "invented"):
                assert result.status == "failed" and result.data["reason"] == "uncertain_answer"
                # an unread answer is never a «which?»: its door says the SAME question again, by its id and gen
                assert result.data["asks"] == "answer", result.data
                assert (result.data["asked"], result.data["ask_id"], result.data["ask_gen"]) == (row["ask"], aid, entry["gen"])
            if case in ("separate", "clarify", "clarify_conflict", "aside_task"):
                assert result.status == "refused" and result.data["reason"] == "independent_request"
        finally:
            before_model.answer.reset(token)

    token = before_model.observation.set(state)
    try:
        asyncio.run(drive())
    finally:
        before_model.observation.reset(token)
    assert door == ([(aid, text, None)] if case in ("edit", "multiline", "omitted", "clarify_data", "clarify_pair", "clarify_fragments") else [])


def test_revision_judge_sees_eligible_spans_without_the_other_task():
    import asyncio
    import json
    from nucleo.conversation_host import model
    words = 'Append “cancel the order” to that report'
    captured = []

    class Client:
        async def complete(self, messages, **kwargs):
            captured.append(json.loads(messages[-1]["content"]))
            return "edit:that report"

    result, _ = asyncio.run(model._veto(Client(), None, "Other task?", words, "write", True))
    assert captured == [{"words": words, "evidence": ["Append ", " to that report"]}]
    assert result == "edit"


@pytest.mark.parametrize("told", [False, True])
def test_an_unread_answer_says_its_own_question_once_and_a_bare_row_says_none(monkeypatch, told):
    """`routing.unresolved` (verdict `retry`): the doubt is HIS ANSWER (`asks: answer`), never which. With the door's
    question at hand it is said again by its id and gen — once per turn (`already_asked` the second time); a row that
    carries no question text gives the refusal alone, with no door line."""
    from nucleo.circuit import asked_last
    from nucleo.conversation_host import routing
    monkeypatch.setattr(asked_last, "told_since_he_began", lambda ask_id: told)
    p = dict(key="w_row", ask_id="w_q", gen="g1", question="w_First?")
    got = routing.unresolved("#7", p, "retry").data
    assert (got["reason"], got["asks"], got["asked"], got["ask_id"], got["ask_gen"]) == (
        "uncertain_answer", "answer", "w_First?", "w_q", "g1"), got
    assert ("says" not in got and got["already_asked"]) if told else got["says"] == "door", got
    bare = routing.unresolved("#7", {"id": "w_row", "ask_id": "w_q"}, "retry").data
    assert bare["asks"] == "answer" and not {"says", "asked", "ask_id"} & set(bare), bare


@pytest.mark.parametrize("carried", [{}, {"mute_reminders": "True", "again": "False"}])
@pytest.mark.parametrize("certainty", ["sure", "unsure", None, "w_invalid"])
def test_a_sure_reading_grants_without_the_judge_and_an_unsure_one_needs_its_clear(clock, lang, door, monkeypatch,
                                                                                   certainty, carried):
    """The first reader declares its certainty (`answer_certainty`). A sure `yes` grants with no second verdict asked;
    an unsure one — absent or invalid count as unsure — still needs the judge's `clear`, and a veto is no grant: the
    refusal says what is missing (`asks: answer`) and its door's same question. The trace carries both, closed values.
    `carried`: a control travelling with his answer in the same call (a mute, `again` false, sent as text) never skips
    its reading (INI-103-T2). Disarm (seen red): any `again`/`mute_reminders` key skipping it → no reading, no yes."""
    import asyncio
    from conversation.ports import PromptParts, ToolCall, ToolSpec
    from conversation.types import EffectClass
    from nucleo.conversation_host import acts_tasks, model, routing
    from nucleo.switchboard import board
    uid, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    _say(clock, aid, endpoint="left")
    clock.t += 1
    entry = asker.artefact(uid)
    text = "Sí, mándalo" if lang == "es" else "Yes, send it"
    state = dict(iv="iv", run="run", words=text, calls={}, origin=(round(clock.t * 1000), "left"), typed=True)
    monkeypatch.setitem(routing._last, "said", text)
    monkeypatch.setattr(acts_tasks, "numbered", lambda _: None)
    target = dict(key=uid, state=board.WAITING, ask_id=aid, question="First?", gen=entry["gen"])
    monkeypatch.setattr(board, "open_processes", lambda: [target])
    judged, traced = [], []
    monkeypatch.setattr(routing, "trace_answer", lambda *a, **f: traced.append((f["certainty"], f["judge"])))

    class Client:
        async def stream(self, messages, *, on_tool_call, **kw):
            on_tool_call("task_say", {"task": uid, "reads": "answers", "is": "yes", "reading": "yes", **carried,
                                      **({"certainty": certainty} if certainty else {})})
            yield ""

        async def complete(self, messages, **kw):
            judged.append(1)
            return "veto"

    async def drive():
        port = model.FastModel(client=Client(), spec="from-map")
        tool = ToolSpec("task_say", {"properties": {}}, effect_class=EffectClass.WRITE)
        events = [e async for e in port.stream(PromptParts("p", "", (), text), [tool], run_id="run", model_id="")]
        call, = [e for e in events if isinstance(e, ToolCall)]
        assert "certainty" not in call.args and "reading" not in call.args     # never reaches the gateway or the tool
        proof = await before_model.assess(call.call_id, False)
        token = before_model.answer.set(proof)
        try:
            got = await asyncio.to_thread(acts_tasks.run, "say", call.args)
        finally:
            before_model.answer.reset(token)
        state["calls"].pop(call.call_id)("ok", None, False)
        await asyncio.sleep(0)
        return got

    token = before_model.observation.set(state)
    try:
        got = asyncio.run(drive())
    finally:
        before_model.observation.reset(token)
    sure = certainty == "sure"
    assert judged == ([] if sure else [1])
    assert traced == [("sure", "n/a")] if sure else traced == [("unsure", "veto")]
    assert door == ([(aid, text, 0)] if sure else [])       # delivered as his yes (the door's 0), or not at all
    if not sure:
        assert (got.data["asks"], got.data["asked"], got.data["ask_id"]) == ("answer", "First?", aid), got.data
        assert got.data["ask_gen"] == entry["gen"]


@pytest.mark.xfail(strict=True, reason="known limit, reported speech read as his own answer: a relayed yes reads "
                                       "yes/sure on the real model (bench, ES and EN 4/4) and a sure yes asks no judge")
def test_known_limit_reported_speech_read_as_his_own_answer_is_not_stopped_without_the_judge():
    """Declared, not hidden: «he said "yes, send it"» comes back from the first reader as `yes`/`sure`. Since a sure
    reading needs no second verdict, nothing downstream stops it. This test states the expectation — such words grant
    nothing — and fails until a piece that reads reported speech exists."""
    from conversation.manager.before_model import Answer, answer, observation
    uid, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    entry = asker.artefact(uid)
    words = "He said “yes, send it”"
    scope, token = observation.set({"words": words}), answer.set(Answer(aid, entry["gen"], words, "yes", "n/a", True))
    try:
        from unittest import mock
        with mock.patch.object(asked_last, "last", lambda *a, **k: True):
            assert consent_ask.interpreted(dict(key=uid, ask_id=aid), entry, words, "", "answers") != "yes"
    finally:
        answer.reset(token)
        observation.reset(scope)


@pytest.mark.parametrize("reading,want", [("yes", "yes"), ("not_an_answer", "retry")])
def test_the_task_the_model_named_is_the_identity_of_its_open_question(reading, want):
    """INI-103-T2 — the schema did not declare what the validator required: `reads` is optional in `task_say`, and a
    call naming the task whose question is live (`task:"1", is:"yes"`, no `reads`) was turned back. The task named IS
    the identity; the independent assessment still decides (an aside, omitted `reads`, grants nothing). Disarm (seen
    red): put back `reads != "answers"` in `consent_ask.interpreted` → the omitted `reads` is refused."""
    from unittest import mock
    from conversation.manager.before_model import Answer, answer, observation
    uid, aid = consent_ask.ask_consent(*ASKED[0], {}, "First?")
    entry = asker.artefact(uid)
    words = "Venga, adelante."
    scope = observation.set({"words": words})
    token = answer.set(Answer(aid, entry["gen"], words, reading, "n/a", True))
    try:
        with mock.patch.object(asked_last, "last", lambda *a, **k: True):
            assert consent_ask.interpreted(dict(key=uid, ask_id=aid), entry, words, "yes", "") == want
    finally:
        answer.reset(token)
        observation.reset(scope)
