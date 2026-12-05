"""The first-run presentation is a line the engine OWES him, never an order to the turn's model (node 13.133, V2-929,
INI-083 H9).

Measured 2026-12-05 (lab ES, session d43f22dd): the state told the model to say the presentation «beside whatever else
you answer»; on the first turn «Pon una reunión con Tony el jueves a las 10» the model's one step was a reply with the
presentation alone, no act, and his order closed answered and undone. Now the first answered batch hands it ONCE to the
one ledger of owed lines (`notices.notify`), which says it right after that reply; while it is owed the state only
tells the model that the engine says it, never to say it. The question for his name rides only when his name is not
known.

Disarms (each turns this red): settle it only when a reply names the agent → an order's reply leaves it owed and the
next run carries it again; hand it to the model to say → the PRESENT block orders it; hand it twice → said twice;
ask his name when it is known; stamp it before the ledger took it → a refused hand-over is lost (#576 X1).
"""
from __future__ import annotations

import pytest

from nucleo.conversation_host import memory_read, record
from nucleo.self import presentation

PACK = {"es": {"introduction.presentation": "Soy {name}. W_te escucho siempre.", "introduction.ask_name": "¿Cómo te llamas?"},
        "en": {"introduction.presentation": "I'm {name}. W_I listen all the time.", "introduction.ask_name": "What's your name?"}}
ORDER = {"es": ("w_Pon una reunión con Tony el jueves a las 10", "w_Hecha: jueves a las 10."),
         "en": ("w_Put a meeting with Tony on Thursday at 10", "w_Done: Thursday at 10.")}


@pytest.fixture(params=["es", "en"])
def install(request, monkeypatch):
    from i18n import langs
    from nucleo.pulse import notices
    from nucleo.self import snapshot
    code = request.param
    store: dict = {"stt_language": code, "lang": code, "him": {}}
    sent: list = []
    taken = {"answer": {"id": 1, "state": "shown", "channel": "screen", "duplicate": False}}
    monkeypatch.setattr("config.settings.get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr("config.settings.update", lambda patch: store.update(patch))
    monkeypatch.setattr(snapshot, "name", lambda: "W_Zed")
    monkeypatch.setattr(langs, "words", lambda key, *a, **k: PACK[code].get(key, ""))
    monkeypatch.setattr("memory.api.state", lambda: store["him"])
    monkeypatch.setattr(record, "_ingest", lambda said, channel, ref="": None)
    monkeypatch.setattr("memory.api.write", lambda *a, **k: None)

    async def notify(title, text, **kw):
        sent.append((text, kw))
        if isinstance(taken["answer"], Exception):
            raise taken["answer"]
        return dict(taken["answer"])
    monkeypatch.setattr(notices, "notify", notify)
    store["_taken"] = taken
    return store, sent, code


def _pair(said: str, answered: str, **kw) -> None:
    """A batch recorded on the engine's loop, as the manager records it."""
    import asyncio

    async def go():
        record.MemoryRecord().pair("acct", said, answered, **kw)
        await asyncio.sleep(0)
    asyncio.run(go())


def _carried() -> str:
    return " ".join(b.text for b in memory_read._blocks(4000) if b.title == "PRESENT")


def test_the_model_is_told_the_engine_says_it_never_to_say_it(install):
    from nucleo.conversation_host.declared import declared
    _s, _sent, code = install
    block = _carried()
    assert PACK[code]["introduction.presentation"].replace("{name}", "W_Zed") in block
    frame = declared()["presentation"]
    assert block.startswith(frame) and "never say it yourself" in frame and "beside" not in frame


def test_an_order_on_the_first_turn_leaves_it_owed_once_right_after_the_reply(install):
    store, sent, code = install
    said, reply = ORDER[code]
    _pair(said, reply, ref="r1")          # the reply names nobody: the order's own answer
    assert len(sent) == 1 and store[presentation.FLAG] is True and store[presentation.OFFER_FLAG] is True
    text, kw = sent[0]
    assert text == f"{PACK[code]['introduction.presentation'].replace('{name}', 'W_Zed')} " \
                   f"{PACK[code]['introduction.ask_name']}"
    assert kw["key"].startswith("presentation:") and kw["asks_"] is False
    assert _carried() == ""                                              # no later run carries it
    _pair(said, reply, ref="r2")
    assert len(sent) == 1                                                # owed once


@pytest.mark.parametrize("greeting", ["w_hola", "w_hello"])
def test_a_greeting_alone_owes_it_the_same_way(install, greeting):
    _store, sent, _code = install
    _pair(greeting, "w_¡Hola!", ref="r1")
    assert len(sent) == 1


def test_his_name_known_it_does_not_ask_it(install):
    store, sent, code = install
    store["him"] = {"operator_name": "W_Marc"}
    _pair(*ORDER[code], ref="r1")
    assert PACK[code]["introduction.ask_name"] not in sent[0][0]


def test_nothing_is_owed_before_his_language_or_after_the_introduction(install):
    store, sent, _code = install
    store.pop("stt_language")
    assert memory_read._present() == ""
    store.update(stt_language="en", intro_done=True)
    assert memory_read._present() == ""
    _pair("w_hi", "w_hi", ref="r1")
    assert sent == []


def test_off_a_loop_it_is_not_handed_and_the_next_batch_owes_it(install):
    """A record handed over off a loop (a sweep in a thread) never opens a loop of its own for it."""
    store, sent, code = install
    record.MemoryRecord().pair("acct", *ORDER[code], ref="r1")
    assert sent == [] and not store.get(presentation.FLAG)
    _pair(*ORDER[code], ref="r2")
    assert len(sent) == 1


def test_a_line_that_leaves_no_memory_still_owes_it(install):
    """The introduction is settled by the batch answered, memory or not (V2-950 T4): a line that asked to leave no
    memory (`ingest: false`, the text door every test speaks through) returned before it."""
    _store, sent, code = install
    said = ORDER[code][0]
    record.unfile(said)
    _pair(said, ORDER[code][1], ref="r1", channel="typed")
    assert len(sent) == 1 and _carried() == ""


@pytest.mark.parametrize("refusal", [{"id": None, "state": "", "channel": "", "duplicate": False},
                                     RuntimeError("w_ledger down")], ids=["not_taken", "raised"])
def test_a_hand_over_the_ledger_did_not_take_is_not_stamped_and_stays_owed(install, refusal):
    """The flags are stamped when the ledger ACCEPTS it, never before (#576 X1, the Advisor): a refused or failed
    hand-over leaves it owed, and the next answered batch hands it again."""
    store, sent, code = install
    store["_taken"]["answer"] = refusal
    _pair(*ORDER[code], ref="r1")
    assert len(sent) == 1 and not store.get(presentation.FLAG) and not store.get(presentation.OFFER_FLAG)
    store["_taken"]["answer"] = {"id": 2, "state": "shown", "channel": "screen", "duplicate": False}
    _pair(*ORDER[code], ref="r2")
    assert len(sent) == 2 and store[presentation.FLAG] is True


def test_while_a_hand_over_is_in_flight_it_is_never_handed_twice(install):
    """Not stamped until the ledger answers, so `_PENDING` is what keeps a second batch from handing it again."""
    import asyncio
    store, sent, code = install

    async def go():
        gate = asyncio.Event()
        from nucleo.pulse import notices
        real = notices.notify

        async def slow(title, text, **kw):
            await gate.wait()
            return await real(title, text, **kw)
        notices.notify = slow
        try:
            assert presentation.owe("W_Zed") is True
            await asyncio.sleep(0)
            assert presentation.owe("W_Zed") is False and not store.get(presentation.FLAG)
            gate.set()
            await asyncio.gather(*presentation._PENDING)
        finally:
            notices.notify = real
    asyncio.run(go())
    assert len(sent) == 1 and store[presentation.FLAG] is True
