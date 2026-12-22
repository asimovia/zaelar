"""INI-103-T5 — what the contacts widget READS of a person carries the identity its own acts ask for.

Measured on an installed build: asked for a person's card, the model read three people (name, aliases, phones,
no id), then called `show_contact {name}` — refused, the act names a person by `contactId` — and guessed a
`show_view {view}` — refused again. The contract was right; the read left the model nothing but a made-up field.

The class: a widget's read must hand over the field its acts name a row by (`ref` in the manifest). Every row a
read returns — the record of one person, each of several, the short rows of a long list, the digest — carries it.
And a result the circuit could not verify is never said as a card opened: `show_view` stays `unverifiable`
(its `done_when_unreadable`), and the receipt line says so (CRIT-CT18). Synthetic directory, never his own.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from widgets import store
from widgets.contactos import data as contactos

_MANIFEST = json.loads((Path(contactos.__file__).parent / "manifest.json").read_text())


def _person(cid, name, **more):
    return {"id": cid, "kind": "person", "name": name, "phone": "", "email": "", "notes": "", "groups": [],
            "favorite": False, "channels": [], **more}


@pytest.fixture(autouse=True)
def _directory(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    store._last_hash.clear()
    people = [_person("c1", "Cryptonite", phone="+34600000001"),
              _person("c2", "Ariadna Uno", phone="+34600000002"), _person("c3", "Ariadna Dos", phone="+34600000003")]
    people += [_person(f"c{i}", f"Relleno Número {i}") for i in range(10, 40)]
    store.save("contactos", {"_v": 1, "contacts": people, "next_id": 100})


def _ref_key():
    """The field the card's own act names a person by, read from the contract rather than written here."""
    act = _MANIFEST["actions"]["show_contact"]
    assert "{contactId}" in json.dumps(act["done_when"]) and "contactId" in act["payload"]
    return "contactId"


def test_one_person_read_carries_the_id_show_contact_asks():
    out = contactos.read_query("enséñame la ficha de Cryptonite")
    assert f"[{_ref_key()} c1]" in out, out


def test_each_of_several_carries_its_own_id():
    out = contactos.read_query("la ficha de Ariadna")
    assert "[contactId c2]" in out and "[contactId c3]" in out, out


def test_nobody_is_no_row_and_no_id():
    assert contactos.read_query("la ficha de Zebedeo Inexistente") == ""


def test_the_digest_rows_carry_the_id_too():
    digest = contactos.prompt_digest()
    assert "Cryptonite [contactId c1]" in digest, digest


def test_an_unverifiable_view_is_never_said_as_a_card_opened(monkeypatch):
    from nucleo import wording
    from nucleo.conversation_host.words import PackWords
    monkeypatch.setattr(wording, "word", lambda *a, **k: k["fallback"])
    monkeypatch.setattr(PackWords, "line", lambda self, key, near="": key)
    assert "done_when" not in _MANIFEST["actions"]["show_view"], "show_view cannot be verified: it says so"
    act = {"act": "widget_action", "args": {"widget": "contactos", "action": "show_view"},
           "data": {"done": "unverifiable"}}
    assert PackWords().acted([act], rest="") == "acted_unconfirmed"


def test_a_view_the_same_card_then_confirmed_is_said_by_the_confirmed_act(monkeypatch):
    """INI-103-T5: a filtered view (unverifiable) then the card opened (met) is ONE receipt: the met one — never
    «asked, not confirmed» over what the screen confirmed. A view alone still says it is unconfirmed (above)."""
    from nucleo import wording
    from nucleo.conversation_host.words import PackWords
    monkeypatch.setattr(wording, "word", lambda *a, **k: k["fallback"])
    monkeypatch.setattr(PackWords, "line", lambda self, key, near="": key)
    view = {"act": "widget_action", "args": {"widget": "contactos", "action": "show_view"}, "data": {"done": "unverifiable"}}
    card = {"act": "widget_action", "args": {"widget": "contactos", "action": "show_contact"}, "data": {"done": "met"}}
    said = PackWords().acted([view, card], rest="")
    assert "acted_unconfirmed" not in said and said, said
    failed = {"act": "widget_action", "args": {"widget": "contactos", "action": "show_contact"}, "data": {"done": "unmet"}}
    for pair in ([card, failed], [failed, card]):          # A confirmed, B failed — either order: both are said
        assert PackWords().acted(pair, rest="").split() == [{"met": "acted_navigation", "unmet": "acted_unconfirmed"}[
            a["data"]["done"]] for a in pair], pair
    assert "acted_unconfirmed" in PackWords().acted([card, view], rest=""), "a view after the card is its own: said"
    other = {"act": "widget_action", "args": {"widget": "agenda", "action": "show_day"}, "data": {"done": "unverifiable"}}
    assert "acted_unconfirmed" in PackWords().acted([other, card], rest=""), "another card's view is not replaced"


def test_the_card_act_asks_for_the_id_as_the_read_writes_it():
    """The read's `[contactId …]` and the act's own words are one: «the one the read brings in brackets, never a name»."""
    from widgets.contactos import model
    told = _MANIFEST["actions"]["show_contact"]["payload"]["contactId"]
    assert model.ref({"id": "c1"}).split(" ")[0] in told and "nombre" in told
    act = _MANIFEST["actions"]["show_contact"]
    assert list(act["payload"]) == ["contactId"] and "ÚNICO argumento es contactId" in act["desc"], act["desc"]
    assert "más de una persona, no abras ninguna: pregunta cuál, con los nombres" in act["desc"], "the owner declares it"


@pytest.mark.parametrize("lang,word", [("es", "pantalla"), ("en", "screen")])
def test_a_verified_screen_act_is_said_as_done_in_plain_words(lang, word):
    line = json.loads((Path(contactos.__file__).parents[2] / f"i18n/genesis/{lang}/voice.json").read_text())["acted_navigation"]
    assert "{card}" in line and word in line.lower()
    assert not any(w in line.lower() for w in ("confirmad", "confirmed", "acción", "action")), line


def test_a_name_view_with_several_people_asks_which(monkeypatch):
    """Two people answer to the name: the view shows them and asks which (`contract.ASKS_WHICH`), naming them."""
    from widgets.contactos import views
    from widgets.contactos import data as _d
    db = {"contacts": [{"id": "c6", "name": "Sara Uno", "kind": "person"}, {"id": "c7", "name": "Sara Dos", "kind": "person"},
                       {"id": "c8", "name": "Bruno", "kind": "person"}]}
    one = {"contacts": db["contacts"][1:]}
    monkeypatch.setattr(_d.store, "save", lambda *a, **k: None)
    for state, asks in ((db, True), (one, False)):
        got = views._a_show_view("show_view", {"query": "Sara"}, "", state, state["contacts"], 0)
        assert (got.get("asks") == "which") is asks, got
        if asks:
            assert sorted(got["candidates"]) == ["Sara Dos", "Sara Uno"]


def test_a_field_the_act_does_not_take_is_refused_with_the_fields_it_does():
    """The operator's choice (b), INI-103-T5: one tool; a field the act does not declare is refused at the door with
    the act's declared fields as data, and they reach the model whole, so it corrects in the same step."""
    from widgets import contract
    from nucleo.conversation_host.acts_widget import receipt
    for invented in ("query", "name"):
        got = contract.model_keys("contactos", "show_contact", {invented: "Alba"})
        assert got["error"] == contract.FIELD_UNKNOWN and got["fields"] == ["contactId"], got
        assert receipt("contactos", got, False)["fields"] == ["contactId"]
    assert contract.model_keys("contactos", "show_contact", {"contactId": "c1"}) is None
