"""The first-run presentation is owed to the manager as POINTS, and what counts is what was SAID (node 13.133, INI-080).

Mechanism, not instruction: the opener is put in front of the first reply BY CODE (`presentation.present`), so it goes
first and the model — told it is already said — never greets; a point counts only when the model names its id AND the
exact passage of its reply that carries it, and that passage SOUNDED (inside what was heard); only the next
`max_points_per_reply` points in the genome's order are offered, and only offered points count. While points are owed every
run carries the PRESENT block (the declared frame, the opener, the offered points by id and content — never text to
read); a point with `unless` is told already when his state holds that field; an install that heard the old fixed
presentation (its flag, no told ids) owes nothing; with nothing owed no run carries it."""
from __future__ import annotations

import pytest

from nucleo.conversation_host import memory_read, model, record
from nucleo.self import presentation

POINTS = [{"id": "w_who", "tell": "w_who_content"}, {"id": "w_offer", "tell": "w_offer_content"},
          {"id": "w_wake", "tell": "w_wake_content"}, {"id": "w_his_name", "tell": "w_ask_content", "unless": "operator_name"}]
OPENER = "W_hi, I'm W_Zed."


@pytest.fixture
def install(monkeypatch):
    from genome import persona
    from i18n import langs
    from nucleo.self import snapshot
    store: dict = {"stt_language": "en"}
    him: dict = {}
    genome: dict = {"points": POINTS, "max_points_per_reply": 2}
    monkeypatch.setattr("config.settings.get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr("config.settings.update", lambda patch: store.update(patch))
    monkeypatch.setattr(persona, "presentation", lambda: genome)
    monkeypatch.setattr("memory.api.state", lambda: him)
    monkeypatch.setattr(snapshot, "name", lambda: "W_Zed")
    monkeypatch.setattr(langs, "words", lambda key, *a, **k: {"introduction.opener": "W_hi, I'm {name}.",
                                                                      "introduction.opener_named": "W_hi {user}, I'm {name}."}.get(key, ""))
    monkeypatch.setattr(record, "_ingest", lambda said, channel, ref="": None)
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    store["_him"], store["_genome"] = him, genome
    monkeypatch.setattr(presentation, "_declared", {})          # no run of an earlier test is still «in flight»
    return store


def _carried() -> str:
    return " ".join(b.text for b in memory_read._blocks(4000) if b.title == "PRESENT")


def _model_says(text: str, told=(), run: str = "r") -> dict:
    """What the adapter yields for the model's reply: the opener in front by code, its points declared by the run."""
    return presentation.present(run, {"text": text, "told": [{"id": i, "said": s} for i, s in told]}, "W_Zed")


def _sounds(args: dict, run: str = "r", heard: str | None = None) -> None:
    record.MemoryRecord().pair("acct", "w_hello", args["text"] if heard is None else heard, ref=run)


def test_the_run_carries_the_opener_and_the_offered_points_never_a_text_to_read(install):
    got = _carried()
    assert f"«{OPENER}»" in got
    assert "- w_who: w_who_content" in got and "- w_offer: w_offer_content" in got


def test_only_the_next_points_up_to_the_bound_are_offered(install):
    """The model cannot pick favourites: the wake word is never the one that stays out."""
    got = _carried()
    assert "w_wake_content" not in got and "w_ask_content" not in got
    _sounds(_model_says("Nice. A and B.", [("w_who", "A"), ("w_offer", "B")]))
    assert "w_wake_content" in _carried() and "w_who_content" not in _carried()


def test_the_opener_goes_first_by_code_and_never_twice(install):
    args = _model_says("Fine, tell me more.")
    assert args["text"] == f"{OPENER} Fine, tell me more."
    _sounds(args)
    assert presentation.opener("W_Zed") == "" and "W_hi" not in _carried()
    assert _model_says("Next.", run="r2")["text"] == "Next."


def test_an_opener_that_sounded_alone_is_not_a_legacy_install(install):
    """FLAG without told ids is the old install; the opener alone writes the told list too (empty), so it is not."""
    _sounds(_model_says("Fine."))
    assert install[presentation.FLAG] is True and install[presentation.TOLD] == []
    assert [p["id"] for p in presentation.owed()][:1] == ["w_who"]


def test_a_point_counts_when_its_passage_is_in_the_reply_and_sounded(install):
    _sounds(_model_says("The weather is fine. I'm called Zed.", [("w_who", "I'm called Zed.")]))
    assert install[presentation.TOLD] == ["w_who"] and install[presentation.FLAG] is True
    assert "w_who_content" not in _carried() and "w_offer_content" in _carried()


def test_a_point_declared_without_being_said_counts_nothing(install):
    """The model names the id but quotes words its reply does not hold: owed again, never counted."""
    _sounds(_model_says("The weather is fine.", [("w_who", "I'm called Zed.")]))
    assert install[presentation.TOLD] == [] and "w_who_content" in _carried()


def test_a_cut_reply_counts_only_what_sounded(install):
    args = _model_says("Fine. First point. Second point.", [("w_who", "First point."), ("w_offer", "Second point.")])
    _sounds(args, heard=f"{OPENER} Fine. First point.")
    assert install[presentation.TOLD] == ["w_who"] and "w_offer_content" in _carried()


def test_a_reply_cut_before_anything_counts_nothing(install):
    _sounds(_model_says("Fine. First point.", [("w_who", "First point.")]), heard="W_hi")
    assert presentation.TOLD not in install and presentation.FLAG not in install


def test_more_points_than_the_bound_never_count(install):
    """The bound is the offer: three declared, only the two offered count, the third stays owed."""
    told = [("w_who", "P1."), ("w_offer", "P2."), ("w_wake", "P3.")]
    _sounds(_model_says("Fine. P1. P2. P3.", told))
    assert install[presentation.TOLD] == ["w_who", "w_offer"]


def test_a_point_not_offered_this_turn_never_counts(install):
    _sounds(_model_says("Fine. P4.", [("w_wake", "P4.")]))      # offered: who, offer — the wake point is not yet
    assert install[presentation.TOLD] == []


def test_an_id_the_genome_does_not_declare_counts_nothing(install):
    _sounds(_model_says("Fine. X.", [("w_unknown", "X.")]))
    assert install[presentation.TOLD] == []


def test_a_point_his_state_already_holds_is_never_owed(install):
    install["_him"]["operator_name"] = "W_Ann"
    _sounds(_model_says("Fine. A. B.", [("w_who", "A."), ("w_offer", "B.")], run="a"), run="a")
    assert "w_ask_content" not in _carried()
    _sounds(_model_says("Fine. C.", [("w_wake", "C.")], run="b"), run="b")
    assert install[presentation.DONE_FLAG] is True and _carried() == ""


def test_all_told_ends_the_introduction(install):
    install["_genome"]["max_points_per_reply"] = 4
    told = [("w_who", "A."), ("w_offer", "B."), ("w_wake", "C."), ("w_his_name", "D?")]
    _sounds(_model_says("Fine. A. B. C. D?", told))
    assert install[presentation.DONE_FLAG] is True and _carried() == ""


def test_nothing_is_owed_before_his_language_or_after_the_introduction(install):
    install.pop("stt_language")
    assert memory_read._present() == ""
    install.update(stt_language="en", intro_done=True)
    assert memory_read._present() == ""


@pytest.mark.parametrize("said", ["w_hola, ¿quién eres?", "w_hello, who are you?"])
def test_a_line_that_leaves_no_memory_still_settles_it(install, said):
    """The introduction is settled by what was SAID, memory or not (V2-950 T4)."""
    record.unfile(said)
    args = _model_says("Fine. A.", [("w_who", "A.")], run="r1")
    record.MemoryRecord().pair("acct", said, args["text"], ref="r1", channel="typed")
    assert install[presentation.TOLD] == ["w_who"]


def test_another_run_declaring_in_between_never_wipes_a_run_that_has_not_sounded_yet(install):
    """Two batches back to back: each settles by its own ref."""
    a = _model_says("One. A.", [("w_who", "A.")], run="run1")
    b = _model_says("Two. B.", [("w_offer", "B.")], run="run2")
    _sounds(a, run="run1")
    _sounds(b, run="run2")
    assert install[presentation.TOLD] == ["w_who", "w_offer"]


def test_a_run_that_declared_nothing_settles_nothing_and_writes_nothing(install):
    record.MemoryRecord().pair("acct", "w_hello", "W_hi, I'm W_Zed.", ref="never_declared")
    assert presentation.TOLD not in install and presentation.FLAG not in install


def test_nothing_owed_settles_nothing_though_every_reply_carries_told(install):
    install[presentation.DONE_FLAG] = True
    before = dict(install)
    _sounds(_model_says("Fine. A.", [("w_who", "A.")]))
    assert install == before


def test_a_legacy_install_that_heard_the_old_presentation_owes_nothing(install):
    """The old text carried all five points: its flag alone (no told ids) is an install that was told, never again."""
    install.update({presentation.FLAG: True, "intro_offer_told": True})
    assert presentation.owed() == [] and _carried() == ""


def test_the_reset_that_clears_the_flags_owes_it_again(install):
    install.update({presentation.FLAG: True})
    assert presentation.owed() == []
    for k in (presentation.FLAG, presentation.TOLD, presentation.DONE_FLAG):
        install.pop(k, None)
    assert [p["id"] for p in presentation.owed()] == [p["id"] for p in POINTS]


def test_the_bound_is_data_the_schema_and_the_offer_both_read(install):
    install["_genome"]["max_points_per_reply"] = 1
    assert presentation.cap() == 1 and [p["id"] for p in presentation.window()] == ["w_who"]
    del install["_genome"]["max_points_per_reply"]
    assert presentation.cap() == len(POINTS)


def test_the_reply_names_points_from_the_one_declaration_with_the_words_that_carry_each():
    """The `told` the model sees: the genome's ids, each with its `said` passage, at most the declared bound."""
    told = model.ORDERS["reply"]["properties"]["told"]
    assert told["items"]["properties"]["id"]["enum"] == presentation.ids()
    assert set(told["items"]["required"]) == {"id", "said"} and told["maxItems"] == presentation.cap()


def test_a_genome_with_no_points_offers_no_told_field(monkeypatch):
    import importlib
    from genome import persona
    monkeypatch.setattr(persona, "presentation", lambda: {})
    m = importlib.reload(model)
    try:
        assert "told" not in m.ORDERS["reply"]["properties"]
    finally:
        monkeypatch.undo()
        importlib.reload(model)


def test_a_passage_must_be_apart_from_the_others_and_outside_the_opener(install):
    """R1: one short word cannot count every point, nor can a passage that sits in the opener."""
    args = _model_says("Sure thing, then more.", told=[("w_who", "Sure"), ("w_offer", "Sure")])
    assert presentation._declared["r"]["told"] == {"w_who": "Sure"}      # the twin passage is out
    _sounds(args)
    assert install["intro_told"] == ["w_who"]


def test_the_openers_own_words_are_not_a_point(install):
    _model_says("Sure thing.", told=[("w_who", "W_Zed")], run="o")
    assert presentation._declared["o"]["told"] == {}


def test_the_same_words_twice_in_the_reply_count_two_points_apart(install):
    args = _model_says("Yes. Yes.", told=[("w_who", "Yes."), ("w_offer", "Yes.")])
    assert presentation._declared["r"]["told"] == {"w_who": "Yes.", "w_offer": "Yes."}
    assert args["text"].startswith(OPENER)


def test_the_opener_is_in_the_language_of_the_reply(install, monkeypatch):
    from i18n import langs
    seen = []
    monkeypatch.setattr(langs, "words", lambda key, code=None, default=None: seen.append(code) or "{name}.")
    presentation.present("r", {"text": "hola", "lang": "es"}, "W_Zed")
    assert seen == ["es"]


def test_a_stale_declaration_of_a_run_is_cleared_when_it_is_composed_again(install):
    _model_says("one", told=[("w_who", "one")])
    presentation.present("r", {"text": "   "}, "W_Zed")                  # early exit: nothing to carry
    assert "r" not in presentation._declared


def test_a_second_reply_composed_before_the_first_sounds_does_not_greet_again(install, monkeypatch):
    first = _model_says("one", run="a")
    second = _model_says("two", run="b")
    assert first["text"].startswith(OPENER) and OPENER not in second["text"]
    monkeypatch.setattr(presentation, "INFLIGHT_S", 0.0)                 # the first never sounded and expired
    assert _model_says("three", run="c")["text"].startswith(OPENER)


def test_a_reply_that_dies_before_sounding_gives_the_opener_back_at_once(install):
    assert _model_says("one", run="parked")["text"].startswith(OPENER)
    presentation.discard("parked")                                       # held, then dropped: it never sounds
    assert _model_says("two", run="next")["text"].startswith(OPENER)


def _reply_props(install):
    offered = {t["function"]["name"]: t["function"] for t in model.tools_for([])}
    return list(offered["reply"]["parameters"]["properties"]), offered["reply"]["parameters"]["properties"]


def test_the_opener_is_the_first_field_of_the_reply_after_lang_and_before_text(install):
    """One message, not a greeting and then a second one: the model WRITES the opener, `text` continues from it."""
    order, props = _reply_props(install)
    assert order[:3] == ["lang", "opener", "text"] and props["opener"]["enum"] == [OPENER]


def test_nothing_is_offered_to_write_once_the_opener_was_said(install):
    install["intro_presentation_said"] = True
    install["intro_told"] = ["w_who"]
    assert "opener" not in _reply_props(install)[0]


def test_the_opener_the_model_wrote_starts_its_text_once_and_is_not_carried_on(install):
    got = presentation.present("r", {"lang": "en", "opener": OPENER, "text": "Sure, one thing."}, "W_Zed")
    assert got["text"] == f"{OPENER} Sure, one thing." and "opener" not in got
    assert presentation._declared["r"]["opener"] == OPENER


def test_an_opener_the_engine_did_not_offer_is_never_taken_for_the_model_s_own_words(install):
    got = presentation.present("r", {"lang": "en", "opener": "Another greeting entirely.", "text": "Sure."}, "W_Zed")
    assert got["text"] == f"{OPENER} Sure." and "opener" not in got       # the engine's own opener goes first instead


def test_the_opener_greets_him_by_his_name_when_it_is_known_so_the_model_has_no_greeting_left(install):
    install["_him"]["operator_name"] = "W_Alex"
    assert presentation.opener("W_Zed") == "W_hi W_Alex, I'm W_Zed."
    assert "W_hi W_Alex, I'm W_Zed." in _reply_props(install)[1]["opener"]["enum"]
    assert f"«W_hi W_Alex, I'm W_Zed.»" in _carried()


def test_the_opener_does_not_name_him_when_his_name_is_unknown(install):
    assert presentation.opener("W_Zed") == OPENER and "{user}" not in presentation.opener("W_Zed")


def test_the_opener_is_the_one_of_the_replys_language_never_another_the_model_wrote(install, monkeypatch):
    from i18n import langs
    monkeypatch.setattr(langs, "words", lambda key, code=None, default=None: f"{code}-hi {{name}}.")
    got = presentation.present("r", {"lang": "es", "opener": "en-hi W_Zed.", "text": "Claro."}, "W_Zed")
    assert got["text"] == "es-hi W_Zed. Claro."


def test_a_reply_that_wrote_the_opener_is_held_by_the_in_flight_guard_too(install):
    first = presentation.present("a", {"lang": "en", "opener": OPENER, "text": "one"}, "W_Zed")
    second = presentation.present("b", {"lang": "en", "opener": OPENER, "text": "two"}, "W_Zed")
    assert first["text"].startswith(OPENER) and second["text"] == "two"
