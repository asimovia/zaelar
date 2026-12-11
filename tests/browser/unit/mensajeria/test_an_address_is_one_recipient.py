"""An address is an identity (V2-965): several contacts that share one address or one number are ONE recipient.

Live, three contacts held the same mail address (one of them named by the address itself): a `send_to` to that
address was refused with `several_people` — the address's words were read as names, and the contacts it reaches
were counted as other people. Where a send goes is the address; asking «which of them?» cannot change it.

Varied: the address said (three contacts, one named by the address), a number said (three contacts, one phone), the
name said of a person whose namesake shares her address. Two people one name fits, with DIFFERENT addresses, are
still asked which one. The order records the address, never one of the contacts it reaches (CRIT-T2b: never a
pick). Invented people only.

Disarm: drop the shared-place reading (`several.places` answers nothing) → the number case goes red; read the
address's words as names again → the address case goes red.
"""
from __future__ import annotations

import pytest

from widgets.mensajeria import data as md  # noqa: F401 — the card first (its actions import it back)
from widgets.messages.outbound import targets

ADDR = "avery.stone@example.com"


@pytest.fixture
def directory(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_LANGUAGE", "en")
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.contactos import data as cd
    return cd


def _add(cd, name: str, **fields) -> None:
    assert cd.apply_action("add_contact", {"name": name, **fields}).get("ok"), name


def _to(who: str, **kw) -> dict:
    return targets.resolve_target({"contact": who, "text": "hello", **kw})


def test_three_contacts_with_one_address_are_one_recipient(directory):
    for name in ("Avery Stone", ADDR, "Avery"):
        _add(directory, name, email=ADDR)
    t = _to(ADDR)
    assert t.get("ok") and t["platform"] == "email" and t["to"] == ADDR, t
    assert t["contactId"] == "" and t["name"] == ADDR, t      # the order names the address, never one picked contact


def test_three_contacts_with_one_number_are_one_recipient(directory):
    for name in ("Blake Moss", "Blake", "Moss Home"):
        _add(directory, name, phone="+34 600 000 007")
    t = _to("+34600000007", channel="whatsapp")
    assert t.get("ok") and "several_people" not in str(t.get("error") or ""), t


def test_a_namesake_at_the_same_address_is_the_same_person(directory):
    _add(directory, "Casey Reed", email="casey@example.com")
    _add(directory, "Casey Reed Work", email="casey@example.com")
    t = _to("Casey Reed", channel="email")
    assert t.get("ok") and t["to"] == "casey@example.com", t


def test_two_people_with_one_name_and_different_addresses_are_still_asked(directory):
    _add(directory, "Drew Lane", email="drew.one@example.com")
    _add(directory, "Drew Marsh", email="drew.two@example.com")
    t = _to("Drew", channel="email")
    assert t.get("ok") is False and t.get("slot") == "contact" and len(t.get("candidates") or []) == 2, t


def test_disarm_an_address_read_as_names_is_seen(directory, monkeypatch):
    for name in ("Avery Stone", ADDR, "Avery"):
        _add(directory, name, email=ADDR)
    monkeypatch.setattr(targets, "_address_platform", lambda who, card=None: "")
    from widgets.messages.outbound import several
    monkeypatch.setattr(several, "places", lambda c, d: set())
    assert str(_to(ADDR).get("error") or "").startswith("several_people"), "the address test cannot see the refusal"


def test_disarm_a_shared_number_read_as_other_people_is_seen(directory, monkeypatch):
    for name in ("Blake Moss", "Blake", "Moss Home"):
        _add(directory, name, phone="+34 600 000 007")
    from widgets.messages.outbound import several
    monkeypatch.setattr(several, "places", lambda c, d: set())
    t = _to("+34600000007", channel="whatsapp")
    assert t.get("ok") is False, "the number test cannot see the shared number read as several people"
