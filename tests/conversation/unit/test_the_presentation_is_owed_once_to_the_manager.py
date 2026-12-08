"""The first-run presentation is owed to the manager as POINTS, never as text to read (node 13.133, INI-080): while
points are owed, every run carries a block of its state — the declared frame, the fixed opener with the agent's current
name while nothing was presented, and each owed point by id and content (the genome's). The model tells them in its own
words and names their ids in `reply.told`; a reply that SOUNDED WHOLE settles exactly those ids, a cut one settles
nothing; a point with `unless` is told already when that field of his state is known; with nothing owed, no run
carries it."""
from __future__ import annotations

import pytest

from nucleo.conversation_host import memory_read, model, record
from nucleo.self import presentation

POINTS = [{"id": "w_who", "tell": "w_who_content"}, {"id": "w_offer", "tell": "w_offer_content"},
          {"id": "w_his_name", "tell": "w_ask_content", "unless": "operator_name"}]


@pytest.fixture
def install(monkeypatch):
    from genome import persona
    from i18n import langs
    from nucleo.self import snapshot
    store: dict = {"stt_language": "en"}
    him: dict = {}
    monkeypatch.setattr("config.settings.get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr("config.settings.update", lambda patch: store.update(patch))
    monkeypatch.setattr(persona, "presentation", lambda: {"points": POINTS})
    monkeypatch.setattr("memory.api.state", lambda: him)
    monkeypatch.setattr(snapshot, "name", lambda: "W_Zed")
    monkeypatch.setattr(langs, "words", lambda key, *a, **k: "W_hi, I'm {name}." if key == "introduction.opener" else "")
    monkeypatch.setattr(record, "_ingest", lambda said, channel, ref="": None)
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)
    store["_him"] = him
    return store


def _carried() -> str:
    return " ".join(b.text for b in memory_read._blocks(4000) if b.title == "PRESENT")


def _reply(told, text: str, sounded: str | None = None, said: str = "w_hello", run: str = "r") -> None:
    presentation.declare(run, told, text)
    record.MemoryRecord().pair("acct", said, text if sounded is None else sounded, ref=run)


def test_the_run_carries_the_opener_and_each_owed_point_never_a_text_to_read(install):
    got = _carried()
    assert "«W_hi, I'm W_Zed.»" in got
    assert all(f"- {p['id']}: {p['tell']}" in got for p in POINTS)


def test_a_reply_that_sounded_whole_settles_exactly_the_ids_it_named(install):
    _reply(["w_who"], "W_hi, I'm W_Zed. The weather is fine.")
    assert install[presentation.TOLD] == ["w_who"] and install[presentation.FLAG] is True
    got = _carried()
    assert "w_who_content" not in got and "w_offer_content" in got
    assert "W_Zed" not in got                                  # presented once: the opener is never owed again


def test_a_cut_reply_settles_nothing(install):
    _reply(["w_who", "w_offer"], "W_hi, I'm W_Zed. Your name and voice are yours to change.", sounded="W_hi, I'm")
    assert not install.get(presentation.TOLD) and "w_who_content" in _carried()


def test_an_id_the_genome_does_not_declare_settles_nothing(install):
    _reply(["w_unknown"], "W_hi, I'm W_Zed.")
    assert not install.get(presentation.TOLD)


def test_a_point_his_state_already_holds_is_never_owed(install):
    install["_him"]["operator_name"] = "W_Ann"
    assert "w_ask_content" not in _carried()
    _reply(["w_who", "w_offer"], "W_hi, I'm W_Zed; name and voice are yours.")
    assert install[presentation.DONE_FLAG] is True
    assert _carried() == ""


def test_all_told_ends_the_introduction(install):
    _reply(["w_who", "w_offer", "w_his_name"], "W_hi, I'm W_Zed; all of it. And you are?")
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
    presentation.declare("r1", ["w_who"], "W_hi, I'm W_Zed.")
    record.MemoryRecord().pair("acct", said, "W_hi, I'm W_Zed.", ref="r1", channel="typed")
    assert install[presentation.TOLD] == ["w_who"]


def test_the_reply_names_points_from_the_one_declaration():
    """The `told` enum the model sees is the genome's ids: one source, no second list."""
    assert model.ORDERS["reply"]["properties"]["told"]["items"]["enum"] == presentation.ids()


def test_another_run_declaring_in_between_never_wipes_a_run_that_has_not_sounded_yet(install):
    """Two batches back to back: the first reply's declaration survives the second's, and each settles by its own ref."""
    presentation.declare("run1", ["w_who"], "W_hi, I'm W_Zed.")
    presentation.declare("run2", ["w_offer"], "Your name and voice are yours.")
    record.MemoryRecord().pair("acct", "w_a", "W_hi, I'm W_Zed.", ref="run1")
    record.MemoryRecord().pair("acct", "w_b", "Your name and voice are yours.", ref="run2")
    assert install[presentation.TOLD] == ["w_who", "w_offer"]


def test_a_run_that_declared_nothing_settles_nothing_and_writes_nothing(install):
    record.MemoryRecord().pair("acct", "w_hello", "W_hi, I'm W_Zed.", ref="never_declared")
    assert presentation.TOLD not in install and presentation.FLAG not in install


def test_nothing_owed_settles_nothing_though_every_reply_carries_told(install):
    install[presentation.DONE_FLAG] = True
    before = dict(install)
    _reply(["w_who"], "W_hi, I'm W_Zed.")
    assert install == before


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


def test_the_bound_on_points_per_reply_is_data_the_block_reads(install, monkeypatch):
    from genome import persona
    monkeypatch.setattr(persona, "presentation", lambda: {"points": POINTS, "max_points_per_reply": 2})
    assert ": 2" in _carried().splitlines()[1]
    monkeypatch.setattr(persona, "presentation", lambda: {"points": POINTS})
    assert not any(l.endswith(": 2") for l in _carried().splitlines())
