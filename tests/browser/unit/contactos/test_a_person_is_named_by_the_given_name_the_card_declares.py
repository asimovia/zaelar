"""A person is identified by the given name the contacts card declares for the row (INI-083 #565, Tester round 2).

Measured on #565 (`514c2b22c`, ES lab): «Cambia el teléfono de Tony» with Tony Ferrán, Toni Vidal and Antonio Ruiz on file
did not act. The identity door took only a row's exact full name, so «Tony» named no row and came back as rows that
only look like it, and the model asked «¿Cuál de los tres?». On main it changed Tony Ferrán's number. The class: the card
did not declare how a person is called alone. Its index now declares each person's given name as one of the row's
names (`digest.given`), so «Tony» is Tony Ferrán by identity; two people of one given name are homonyms (asked, with
their hints); a company is never called by its first word.

Disarm: `digest.given` → "" and the single-given-name cases go red (`not_a_row`).
"""
from __future__ import annotations

import pytest

from widgets import refs


@pytest.fixture
def ct(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    from widgets.contactos import data as d
    for name, kind in (("Tony Ferrán", None), ("Toni Vidal", None), ("Antonio Ruiz", None), ("Lucy Hart", None),
                       ("Flores del Sur", "company")):
        d.apply_action("add_contact", {"name": name, **({"kind": kind} if kind else {})})
    return d


def _id(ct, name):
    return next(c["id"] for c in ct.load_db()["contacts"] if c["name"] == name)


@pytest.mark.parametrize("said,who", [("Tony", "Tony Ferrán"), ("toni", "Toni Vidal"), ("Lucy", "Lucy Hart"),
                                      ("Antonio", "Antonio Ruiz")])
def test_a_given_name_one_person_has_is_that_person(ct, said, who):
    r = refs.resolve("contactos", "update_contact", "", {"contactId": said, "phone": "600000000"})
    assert r.ok and r.payload["contactId"] == _id(ct, who), (said, r.needs, r.candidates)


def test_two_people_of_one_given_name_are_homonyms_and_asked(ct):
    ct.apply_action("add_contact", {"name": "Tony Baker"})
    r = refs.resolve("contactos", "update_contact", "", {"contactId": "Tony", "phone": "600000000"})
    assert not r.ok and r.needs == "ambiguous" and {x["label"] for x in r.rows} >= {"Tony Ferrán", "Tony Baker"}, r.rows


def test_a_company_is_not_called_by_its_first_word(ct):
    r = refs.resolve("contactos", "update_contact", "", {"contactId": "Flores", "phone": "600000000"})
    assert not r.ok, (r.needs, r.payload)
