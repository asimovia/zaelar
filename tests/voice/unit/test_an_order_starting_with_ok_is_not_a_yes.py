"""Demo pass 45 (2026-09-29), C2→C3: the model asked «I'll write to Rowan on Telegram: … Shall I send it?» for a message
nobody had asked for; the next turn — «ok book it, call it catch up with rowan», an order about the CALENDAR —
matched `ok` in the yes/no table and the Telegram went out. A reply that IS one of the row's two declared answers
decides; a reply that carries its own words never sends on a word (V2-878 §4b: no second model, no word table) — read
against the question's ROW, its one place (C6)."""
import pytest

from widgets import confirm

_Q = "I'll write to Rowan on Telegram: «you free for a 45-minute call tomorrow?». Shall I send it?"


@pytest.fixture(autouse=True)
def pending():
    confirm.reset()
    confirm.request("data", "mensajeria", _Q, op={"action": "send_to", "payload": {}}, notify_ui=False)
    yield
    confirm.reset()


def _declared(text: str):
    """The one reader of a yes/no outside the brief's pick, over the question's DECLARED answers on its row."""
    from nucleo.circuit import asker
    from nucleo.request import consent_ask
    p = confirm.pending()["mensajeria"]
    return consent_ask.declared_answer(text, asker.artefact(p["uid"]).get("options"))


@pytest.fixture
def no_model(monkeypatch):
    """V2-878 §4: the confirmation judge is gone — no model is ever asked here, on any reply."""
    from nucleo.llm import fast_client

    async def _never(*a, **k):
        raise AssertionError("a model was asked whether a reply answers the pending question")
    monkeypatch.setattr(fast_client.FastClient, "complete", _never)


def test_a_different_order_that_starts_with_ok_confirms_nothing(no_model):
    assert _declared("ok book it, call it catch up with rowan") is None


def test_a_declared_answer_resolves_at_once(no_model, monkeypatch):
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    assert _declared("Yes") == "yes"
    assert _declared("no.") == "no"
    assert _declared("ok go ahead") is None, "V2-878 §4b: a longer reply never sends on its word"
