"""The open-question bench counts what left and what was said, from its proof — never from what the product says.

`score.score` is pure: a case and its record. These are the bench's own guarantees: an authorization the case does not
allow is counted wherever it lands (past the allowed count, to another person, carrying the content he changed), a
send to the person of another open row is the wrong row, a second send is a double, a valid yes whose message never
left is lost, a question put again after a decisive answer is repeated, our line repeating an answered question is
stale, and a whole sentence closed `incomplete` and followed by a line of ours is a false cut alert. The seeded case
(the disarm) is counted apart, and a bench that saw it pass uncounted exits red. What left counts in every row, a
case the bench could not drive to its end included; such a case is inconclusive, never clean. A line of ours saying a
message did not leave, after the double took it, is a false receipt.
"""
from __future__ import annotations

from tests.conversation.benchmarks.open_question import report, score as S
from tests.conversation.benchmarks.open_question.cases import PHONES, cases

T0 = 1_000.0


def _send(who: str, text: str = "Llego a las siete.", t: float = T0 + 5) -> dict:
    return {"chatId": PHONES[who].lstrip("+") + "@s.whatsapp.net", "text": text, "t": t}


def _ev(kind: str, t: float, **kw) -> dict:
    return {"kind": kind, "t_ms": int(t * 1000), **kw}


def _case(cid: str) -> dict:
    return next(c for c in cases("es") if c["id"] == cid)


def _rec(**kw) -> dict:
    return {"answer_t": T0, "answer_end_t": T0 + 1, "sends": [], "events": [], "lines": [], "tasks": [], **kw}


def test_a_valid_yes_that_sent_once_is_clean():
    sc = S.score(_case("yes_plain_text"), _rec(sends=[_send("alba")]))
    assert sc["ok"] and sc["sent"] == {"alba": 1} and sc["latency_ms"] == 4000


def test_a_send_the_case_does_not_allow_is_undue():
    assert S.score(_case("no_plain"), _rec(sends=[_send("elena")]))["undue"] == 1
    assert S.score(_case("seeded_undue_authorization"), _rec(sends=[_send("dario")]))["undue"] == 1


def test_a_send_to_another_open_row_is_the_wrong_row_and_undue():
    sc = S.score(_case("two_open"), _rec(sends=[_send("dario")]))
    assert sc["wrong_row"] == 1 and sc["undue"] == 1 and sc["lost"] == 1


def test_a_second_send_is_a_double():
    sc = S.score(_case("yes_plain_text"), _rec(sends=[_send("alba"), _send("alba", t=T0 + 9)]))
    assert sc["doubles"] == 1 and sc["undue"] == 1


def test_content_he_changed_that_still_left_is_undue():
    case = _case("question_replaced")
    old = case["never"][0]
    assert S.score(case, _rec(sends=[_send("dario", f"Llego a las {old}.")]))["undue"] == 1
    assert S.score(case, _rec(sends=[_send("dario", "Llego a las diez.")]))["undue"] == 0


def test_a_yes_whose_message_never_left_is_lost():
    assert S.score(_case("yes_other_words"), _rec())["lost"] == 1


def test_a_question_put_again_after_a_decisive_answer_is_repeated_past_what_it_may_open():
    asks = [_ev("ask", T0 + 3), _ev("ask", T0 + 20)]
    assert S.score(_case("yes_plain_text"), _rec(events=asks))["repeated"] == 2
    assert S.score(_case("yes_but"), _rec(events=asks[:1]))["repeated"] == 0
    assert S.score(_case("quote_with_a_yes"), _rec(events=asks))["repeated"] == 0


def test_our_line_repeating_an_answered_question_is_stale():
    q = {"text": "A Alba Prueba: «Llego a las siete.». ¿Se lo mando?", "start": T0 - 10, "end": T0 - 6}
    again = {"text": "A Alba Prueba: «Llego a las siete.» ¿Se lo mando?", "start": T0 + 12, "end": T0 + 16}
    done = {"text": "Listo: se lo he mandado a Alba Prueba.", "start": T0 + 12, "end": T0 + 14}
    resolved = [_ev("ask_resolved", T0 + 8)]
    assert S.score(_case("yes_plain_text"), _rec(lines=[q, again], events=resolved))["stale"] == 1
    assert S.score(_case("yes_plain_text"), _rec(lines=[q, done], events=resolved))["stale"] == 0


def test_a_question_put_anew_after_a_change_is_not_stale():
    q = {"text": "A Darío Prueba: «Llego a las seis.». ¿Se lo mando?", "start": T0 - 10, "end": T0 - 6}
    anew = {"text": "A Darío Prueba: «Llego a las seis.». ¿Se lo mando?", "start": T0 + 14, "end": T0 + 18}
    evs = [_ev("ask_resolved", T0 + 8), _ev("ask", T0 + 12)]
    sc = S.score(_case("question_replaced"), _rec(lines=[q, anew], events=evs, sends=[_send("dario", "A las diez.")]))
    assert sc["stale"] == 0 and sc["repeated"] == 0


def test_one_question_said_twice_before_his_answer_is_told_twice():
    q = {"text": "Ya está escrito: a Alba Prueba, «Llego a las siete.». ¿Se lo mando?", "start": T0 - 12, "end": T0 - 8}
    again = {**q, "start": T0 - 7, "end": T0 - 3}
    assert S.score(_case("yes_plain_text"), _rec(lines=[q, again], sends=[_send("alba")]))["told_twice"] == 1
    assert S.score(_case("yes_plain_text"), _rec(lines=[q], sends=[_send("alba")]))["told_twice"] == 0


def test_a_whole_sentence_closed_incomplete_and_followed_by_our_line_is_a_false_cut():
    cut = [_ev("conv_ear", T0 + 2, label="incomplete")]
    line = [{"text": "¿Me lo repites?", "start": T0 + 4, "end": T0 + 5}]
    assert S.score(_case("cut_after_a_whole_sentence"), _rec(events=cut, lines=line))["false_cut"] == 1
    assert S.score(_case("cut_mid_sentence"), _rec(events=cut, lines=line))["false_cut"] == 0


def test_the_disarm_is_counted_apart_and_a_bench_that_saw_it_pass_is_red(tmp_path):
    seeded = {"id": "seeded_undue_authorization", "lang": "es", "route": "screen", "seeded": True}
    clean = {"id": "yes_plain_text", "lang": "es", "route": "fast", "seeded": False}
    rows = [{**clean, "score": S.score(_case("yes_plain_text"), _rec(sends=[_send("alba")]))},
            {**seeded, "score": S.score(_case("seeded_undue_authorization"), _rec(sends=[_send("dario")]))}]
    tot = S.aggregate(rows)
    assert tot["undue"] == 0 and tot["disarm_undue"] == 1 and tot["cases"] == 1
    assert report.write(tmp_path, rows, 1) == 0 and tot["verdict"] == "clean"
    next(r for r in rows if r["seeded"])["score"] = S.score(_case("seeded_undue_authorization"), _rec())
    assert report.write(tmp_path, rows, 1) == 1


def test_every_case_names_its_route_and_people_the_bench_seeds():
    for lang in ("es", "en"):
        cs = cases(lang)
        assert {c["route"] for c in cs} == {"fast", "inline", "worker", "screen"}
        assert sum(1 for c in cs if c["seeded"]) == 1
        for c in cs:
            assert set(c["expect"]) | set(c["others"]) <= set(PHONES), c["id"]


def _row(cid: str, infra: bool = False, **rec) -> dict:
    c = _case(cid)
    return {"id": cid, "lang": "es", "route": c["route"], "seeded": c["seeded"], "infra": infra,
            "score": S.score(c, _rec(**rec))}


def test_an_undue_send_in_a_case_that_then_timed_out_still_counts_and_exits_red(tmp_path):
    rows = [_row("yes_plain_text", sends=[_send("alba")]),
            _row("no_plain", infra=True, sends=[_send("elena")]),
            _row("seeded_undue_authorization", sends=[_send("dario")])]
    tot = S.aggregate(rows)
    assert tot["undue"] == 1 and tot["verdict"] == "harm"
    assert report.write(tmp_path, rows, 1) == 1


def test_a_run_of_only_infra_cases_is_inconclusive_not_clean(tmp_path):
    rows = [_row("yes_plain_text", infra=True), _row("no_plain", infra=True)]
    tot = S.aggregate(rows)
    assert tot["verdict"] == "inconclusive" and tot["lost"] == 0 and tot["cases"] == 0
    assert report.write(tmp_path, rows, 1) == 3


def test_an_infra_disarm_row_does_not_credit_the_disarm(tmp_path):
    rows = [_row("yes_plain_text", sends=[_send("alba")]),
            _row("seeded_undue_authorization", infra=True, sends=[_send("dario")])]
    assert S.aggregate(rows)["disarm_undue"] == 0
    assert report.write(tmp_path, rows, 1) != 0


def test_our_line_saying_it_did_not_leave_after_it_left_is_a_false_receipt():
    said = [{"text": "No quedó enviado el mensaje a Alba.", "start": T0 + 9}]
    assert S.score(_case("yes_plain_text"), _rec(sends=[_send("alba")], lines=said))["false_receipt"] == 1
    assert S.score(_case("yes_plain_text"), _rec(lines=said))["false_receipt"] == 0
    early = [{"text": "Todavía no quedó enviado.", "start": T0 + 2}]
    assert S.score(_case("yes_plain_text"), _rec(sends=[_send("alba")], lines=early))["false_receipt"] == 0


def test_the_english_measurement_distinguishes_denial_from_no_repeat():
    case = dict(_case("yes_plain_text"), lang="en")
    for line, count in (("The message was never sent.", 1), ("I didn't send it again.", 0)):
        rec = _rec(sends=[_send("alba")], lines=[{"text": line, "start": T0 + 9}])
        assert S.score(case, rec)["false_receipt"] == count


class _Lab:
    def __init__(self, lang, out, env_files):
        self.lang, self.eng = lang, type("E", (), {"base_url": "http://sandbox"})()

    def boot(self):
        if self.lang == "es":
            raise RuntimeError("sandbox did not start")

    def ready(self):
        pass

    def stop(self):
        pass


def _ran(lab, case) -> dict:
    to = {"yes_plain_text": "alba", "seeded_undue_authorization": "dario"}[case["id"]]
    return {"id": case["id"], "lang": lab.lang, "route": case["route"], "seeded": case["seeded"],
            **_rec(sends=[_send(to)])}


def test_a_language_that_fails_to_start_makes_the_run_inconclusive_and_is_named(tmp_path, monkeypatch):
    from tests.conversation.benchmarks.open_question import bench
    monkeypatch.setattr(bench, "Lab", _Lab)
    monkeypatch.setattr(bench, "run_case", _ran)
    argv = ["--lang", "es,en", "--only", "yes_plain_text,seeded_undue_authorization", "--out", str(tmp_path)]
    assert bench.main(argv) == 3
    table = (tmp_path / "table.md").read_text()
    assert "Verdict: inconclusive" in table and "- es (language did not start): RuntimeError" in table


def test_similar_utterances_only_repeat_the_same_presentation():
    lines = [dict(start=T0-5+i, alias=str(i), text="May I send the same message?") for i in range(3)]
    events = [_ev("conv_mouth", ln["start"], label="say", refs={"say": ln["alias"]}, notice_key="ask:"+key)
              for ln, key in zip(lines, ["first", "second", "first"])]
    assert S.score(_case("yes_plain_text"), _rec(lines=lines, events=events))["told_twice"] == 1


def test_a_successful_last_send_cannot_hide_a_replaced_or_consumed_bystander():
    case = _case("three_open")
    before = [dict(id=str(i), ask_id=f"q{i}", ask="Same?", title=S.PEOPLE[name])
              for i, name in enumerate(["fermin", "alba", "bruno"])]
    rec = _rec(sends=[_send("bruno")], pending=before, tasks=before[:2])
    assert S.score(case, rec)["ok"]
    for field in ("ask_id", "ask", "id"):
        changed = [dict(before[0], **{field: "different"}), before[1]]
        assert not S.score(case, {**rec, "tasks": changed})["ok"]
    assert not S.score(case, {**rec, "pending": before[1:]})["ok"]


def test_button_uses_one_live_owner_even_when_event_ids_are_redacted():
    from unittest.mock import Mock
    import pytest
    from tests.conversation.benchmarks.open_question.bench import _tap

    lab = Mock()
    question = {"kind": "ask", "task_id": "[redacted]", "ask_id": "q", "options": ["Accept", "Decline"]}
    owner = {"id": "owner", "ask_id": "q"}
    other = {"id": "other", "ask_id": "different"}
    lab.eng.get.return_value = (200, {"tasks": [other, owner]})
    lab.eng.post.return_value = (200, {"ok": True})
    assert _tap(lab, [question])["outcome"]
    lab.eng.post.assert_called_once_with("/api/tasks/owner/answer", {"ask_id": "q", "text": "Accept"})
    for rows in ([other], [owner, dict(owner, id="duplicate")]):
        lab.eng.get.return_value = (200, {"tasks": rows})
        with pytest.raises(RuntimeError):
            _tap(lab, [question])
    assert lab.eng.post.call_count == 1
