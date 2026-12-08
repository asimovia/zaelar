"""INI-083: a widget shows his data by READING it, never as a copy in its files. Pass 1 of the navigation fire test
installed a widget whose seed held his places; pass 2 (N1) installed one with his three addresses in `data.py` from a
generic errand row, because the copy check only knew what a widget-playbook row had been handed.

Two pieces hold it now. Inside the check his declared reads answer sentinel rows (`widgets/check/sentinel.py`), with
every field his holders declare as his; and the install door itself (`widgets/install.copied`, run by `install.install`
on every path) refuses a draft that carries his RECORDS (read through `rows.select`): one value of a field its
collection declares identifying on its own (`"identifying"`: an address, a phone, each keyed by its OWNER, which says
whether a value names anyone: a door number does not), or two values of one row (`"his"`).
The identity is the record, never the shape of a value: no word count, no guessing at digits or «@». It names
file:line and the holder, never the value. Not covered, and said: a lone full name with no other datum of that person.

Varied: ES, EN and Chinese (a script without spaces); an address copied WITHOUT its label; `data.py` and an escaped
seed file; his address and a fragment of it keyed by its owner; two values of one row vs one value each of two rows; installed through the door with no task at all (the
errand and CLI paths are the same call); the widget's own shipped vocabulary (a groups collection that declares nothing
of his); a value inside a longer word; a scan cut by its budget.
"""
from __future__ import annotations

import json
import os

import pytest

from widgets import access, his_data, install
from widgets.check import data, sentinel

NAMES = {"es": ("Nora Ruiz", "Calle de la Peña 3"), "en": ("Ivy Chen", "12 Elm Street")}

_READS = '''
from widgets import access


def view_data(q=""):
    rows = access.of("zzseed").rows("contacts.read", "contacts")
    return {"names": [r.get("name") for r in rows]}
'''
_COPY = '''
def view_data(q=""):
    return {"names": [%r]}
'''


def _widget(root, py: str, uses: list[str], seed: dict | None = None) -> str:
    folder = os.path.join(str(root), "zzseed")
    os.makedirs(folder, exist_ok=True)
    man = {"id": "zzseed", "title": "Seed zz", "keywords": ["seed zz"], "screens": "shared", "uses": uses}
    files = {"manifest.json": json.dumps(man), "data.py": py, "__init__.py": "",
             "requirements.json": json.dumps({"requirements": [{"id": "names", "what": "his names", "fit": "rails", "by": "said request"}]}),
             "widget.js": "export function render(el, d){ el.textContent = JSON.stringify(d); }\n"}
    if seed is not None:
        files["seed.json"] = json.dumps(seed)                 # escaped: «ñ» as \\u00f1, still his value
    for name, text in files.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
            fh.write(text)
    return folder


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_a_widget_that_declares_his_contacts_shows_what_it_read_and_a_copy_fails(tmp_path, lang, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    reads = data.run(_widget(tmp_path / "a", _READS, ["contacts.read"]), "zzseed", {})
    assert not reads.get("problems"), reads
    assert sentinel.reached(reads["evidence"]["returned"])
    copy = data.run(_widget(tmp_path / "b", _COPY % NAMES[lang][0], ["contacts.read"]), "zzseed", {})
    assert any(sentinel.MARK in p and "contacts.read" in p for p in copy["problems"]), copy


@pytest.fixture
def his(monkeypatch):
    """His contacts holder: names and addresses declared his, groups (the widget's own vocabulary) declared nothing."""
    store = {"contacts": [], "groups": [{"groupId": "g1", "name": "font family"}, {"groupId": "g2", "name": "Close Friends"}]}
    spec = {"contacts": {"id": "contactId", "label": "name",
                         "his": ["name", "aliases", "address", "city", "phones.value"],
                         "identifying": {"address": "keys.address_key", "phones.value": "keys.phone_key"},
                         "parts": {"address": "city"}},
            "groups": {"id": "groupId", "label": "name"}}
    monkeypatch.setattr(access, "holders", lambda: {"contactos"})
    monkeypatch.setattr("widgets.rows.declared", lambda wid: spec if wid == "contactos" else {})
    monkeypatch.setattr("widgets.rows.select", lambda wid, coll, where: [dict(r) for r in store.get(coll, [])])
    return store


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_an_address_copied_without_its_label_is_refused_at_the_door(tmp_path, his, lang):
    name, address = NAMES[lang]
    his["contacts"].append({"contactId": "c1", "name": name, "address": address, "phones": [{"value": "+34 600 111 222"}]})
    said, cut = his_data.copied(_widget(tmp_path, _COPY % f"casa: {address}", ["contacts.read"]))
    assert said.startswith("data.py:") and "contactos" in said and address not in said and not cut, said
    assert his_data.copied(_widget(tmp_path / "seed", _READS, ["contacts.read"], seed={"p": [{"x": address}]}))[0].startswith(
        "seed.json"), "an escaped seed still carries his value"
    assert his_data.copied(_widget(tmp_path / "clean", _READS, ["contacts.read"])) == ("", False)


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_every_install_is_held_to_it_whatever_row_asked(tmp_path, his, lang):
    """No task, no playbook: the door itself refuses (a generic errand and the CLI reach this same call)."""
    his["contacts"].append({"contactId": "c1", "name": NAMES[lang][0], "address": NAMES[lang][1]})
    res = install.install(_widget(tmp_path, _COPY % NAMES[lang][1], ["contacts.read"]))
    assert not res["ok"] and "contactos" in res["error"] and "nothing was installed" in res["error"]


def test_what_the_widget_ships_is_not_his(tmp_path, his):
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz", "status": "active"})
    css = "export function render(el){ el.style.cssText = 'font family: serif'; el.dataset.g = 'Close Friends'; }\n"
    folder = _widget(tmp_path, _READS, ["contacts.read"])
    with open(os.path.join(folder, "widget.js"), "w", encoding="utf-8") as fh:
        fh.write(css)
    assert his_data.copied(folder) == ("", False)


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_a_value_is_matched_as_a_whole_word_only(tmp_path, his, lang):
    address = NAMES[lang][1]
    his["contacts"].append({"contactId": "c1", "name": NAMES[lang][0], "address": address})
    assert his_data.copied(_widget(tmp_path, _COPY % f"{address}0", []))[0] == ""
    assert his_data.copied(_widget(tmp_path / "w", _COPY % f"({address})", []))[0]


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_two_values_of_one_row_are_his_record_and_a_lone_name_is_not(tmp_path, his, lang):
    """The identity is the record: his name with his alias is that person; a name alone, or one value each of two
    people, names nobody in particular — the gap the door says it leaves (the check's sentinel covers a shown copy)."""
    name = NAMES[lang][0]
    his["contacts"].append({"contactId": "c1", "name": name, "aliases": ["Nori"], "phones": [{"value": "+34600111222"}]})
    his["contacts"].append({"contactId": "c2", "name": "Lola Vega", "aliases": ["Lolita"]})
    assert his_data.copied(_widget(tmp_path, _COPY % name, []))[0] == ""                       # a lone full name
    assert his_data.copied(_widget(tmp_path / "two", _COPY % f"{name} (Lolita)", []))[0] == ""   # one of each of two
    assert his_data.copied(_widget(tmp_path / "one", _COPY % f"{name} (Nori)", []))[0].startswith("data.py:")
    assert his_data.copied(_widget(tmp_path / "p", _COPY % "+34600111222", []))[0].startswith("data.py:")


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_two_values_make_his_record_only_from_two_declared_fields(tmp_path, his, lang):
    """INI-083 A4: two values of one row are his record when they come from two DIFFERENT declared fields (his name and
    the door number of his address, which alone names no place). Two values of ONE field are judged each by its own
    key: two short service numbers, or two cities of his row, name nobody alone and so nobody together either."""
    his["contacts"].append({"contactId": "c1", "name": NAMES[lang][0], "address": "5D", "city": ["Sevilla", "Cádiz"],
                            "phones": [{"value": "112"}, {"value": "016"}]})
    assert his_data.copied(_widget(tmp_path, _COPY % f"{NAMES[lang][0]}, puerta 5D", []))[0].startswith("data.py:")
    assert his_data.copied(_widget(tmp_path / "svc", _COPY % "112 or 016", []))[0] == ""
    assert his_data.copied(_widget(tmp_path / "city", _COPY % "Sevilla y Cádiz", []))[0] == ""


def test_a_script_without_spaces_is_read_by_the_same_record(tmp_path, his):
    """Han runs words together: a value of his stands at any position, and the same two rules hold."""
    his["contacts"].append({"contactId": "c1", "name": "王小明", "aliases": ["老王"], "address": "北京市朝阳区建国路8号"})
    assert his_data.copied(_widget(tmp_path, _COPY % "去北京市朝阳区建国路8号的路线", []))[0].startswith("data.py:")
    assert his_data.copied(_widget(tmp_path / "two", _COPY % "王小明的朋友老王", []))[0].startswith("data.py:")
    assert his_data.copied(_widget(tmp_path / "lone", _COPY % "王小明的路线", []))[0] == ""


def test_whether_one_value_identifies_is_its_owners_key(tmp_path, his, monkeypatch):
    """The owner keys its own values (`identifying`: field -> its function): a fragment of his address that names no
    place («5D», a door) is no record of his, his full address is; a key that cannot be read counts every value
    (the door refuses more, never less)."""
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz", "address": "5D"})
    his["contacts"].append({"contactId": "c2", "name": "Lola Vega", "address": "Calle de la Peña 3"})
    assert his_data.copied(_widget(tmp_path, _COPY % "grid 5D", []))[0] == ""
    assert his_data.copied(_widget(tmp_path / "full", _COPY % "Calle de la Peña 3", []))[0].startswith("data.py:")
    spec = {"contacts": {"his": ["address"], "identifying": {"address": "keys.no_such_key"}}}
    monkeypatch.setattr("widgets.rows.declared", lambda wid: spec)
    assert his_data.copied(_widget(tmp_path / "closed", _COPY % "grid 5D", []))[0].startswith("data.py:")


def test_a_scan_cut_by_its_budget_says_so(tmp_path, his):
    his["contacts"].extend({"contactId": f"c{n}", "name": f"Person {n:03d}"} for n in range(50))
    records, cut = his_data.his_records(budget_s=-1)
    assert cut and records == []


def test_the_check_hands_every_field_declared_his(his):
    row = sentinel.rows("contactos", "contacts")[0]
    assert row["address"].startswith(sentinel.MARK) and row["phones"][0]["value"].startswith(sentinel.MARK)


@pytest.mark.parametrize("city, street", [("Sevilla", "Calle de la Peña 3"), ("Los Angeles", "12 Elm Street"),
                                          ("北京市", "北京市朝阳区建国路8号")])
def test_an_address_that_is_a_city_of_his_rows_names_no_one(tmp_path, his, monkeypatch, city, street):
    """INI-083 A1: an `address` equal to a `city` his rows name (the row's own field) is a locality many share, keyed
    "" by its owner (`contactos/keys.address_key`); a draft naming his city installs, his street address is still his."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "data"))
    rows = [{"contactId": "c1", "name": "Nora Ruiz", "address": city, "city": city},
            {"contactId": "c2", "name": "Lola Vega", "address": street, "city": city}]
    store.save("contactos", {"contacts": rows})
    his["contacts"].extend(rows)
    assert his_data.copied(_widget(tmp_path, _COPY % f"weather in {city}", []))[0] == ""
    assert his_data.copied(_widget(tmp_path / "street", _COPY % street, []))[0].startswith("data.py:")


@pytest.mark.parametrize("field, stored, written", [
    ("address", "Plaza de Olavide", "plaza de Olavide, Madrid"),        # case, and more after it
    ("address", "Calle de la Peña 3", "CALLE  DE LA PENA 3"),            # case, spacing, an accent dropped
    ("address", "12 Elm Street", "12 elm   street, apt 4"),
    ("address", "Plaza de Olávide, Madrid", "Plaza de Olávide,Madrid"),   # N13 pass 5: a comma with no space
    ("address", "12 Elm Street, Springfield", "12-Elm-Street/Springfield"),
    ("phones", "+34 600 111 222", "call 600111222 today"),               # a phone in another format
    ("phones", "+34600111222", "tel: 600 11 12 22"),
])
def test_a_value_copied_in_another_form_is_the_same_value(tmp_path, his, field, stored, written):
    """INI-083 N13: the door compares by the forms a value compares by — its owner's key (`identifying`) and the folded
    text — never the spelling it is stored with (pass 3: «plaza de Olavide, Madrid» passed against «Plaza de…»)."""
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz",
                            **({"phones": [{"value": stored}]} if field == "phones" else {"address": stored})})
    assert his_data.copied(_widget(tmp_path, _COPY % written, []))[0].startswith("data.py:"), (stored, written)
    assert his_data.copied(_widget(tmp_path / "other", _COPY % "plaza mayor 9, call 600999888", []))[0] == ""


def _rows(his, n: int) -> None:
    his["contacts"].extend({"contactId": f"c{i}", "name": f"Person {i}", "address": f"Calle Numero {i} {i % 50}",
                            "phones": [{"value": f"+34 6{i:08d}"}]} for i in range(n))


def _minified(folder, size: int = 1_000_000) -> str:
    """One line of code, as a minified bundle or a re-dumped JSON is: the pass reads its clock inside it."""
    words = ("render", "value", "items", "state", "width", "color", "margin", "button")
    line = ";".join(f'var {words[i % 8]}{i}="{words[(i * 7) % 8]} {i % 10}"' for i in range(size // 20))[:size]
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "widget.js"), "w", encoding="utf-8") as fh:
        fh.write(line)
    return str(folder)


class _Clock:
    """A clock that moves one second each time it is read: the pass's budget counted in readings, not in the machine's
    load."""
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        self.t += 1.0
        return self.t


def test_a_pass_that_cannot_finish_refuses_the_draft_even_inside_one_line(tmp_path, his, monkeypatch):
    """INI-083 N13 R1: what was not compared is never taken as clean — a cut pass refuses, and its clock is read inside
    a line (a minified bundle is one): it stops after a few readings, never at the end of the line."""
    _rows(his, 200)
    records = his_data.his_records()
    monkeypatch.setattr(his_data, "his_records", lambda budget_s=None: records)
    spans, asked = his_data._spans, []

    def counted(toks, most):
        for run in spans(toks, most):
            asked.append(1)
            yield run
    monkeypatch.setattr(his_data, "_spans", counted)
    monkeypatch.setattr(his_data, "time", _Clock())
    why, cut = his_data.copied(_minified(tmp_path / "one", 1_000_000), budget_s=4.5)
    assert cut and "could not be compared" in why
    assert len(asked) < 5 * 4096, f"{len(asked)} runs asked: the clock was not read inside the line"


def test_the_door_refuses_when_his_records_cannot_be_read_in_time(tmp_path, his, monkeypatch):
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz", "address": "Calle de la Peña 3"})
    monkeypatch.setattr(his_data, "SCAN_BUDGET_S", -1.0)
    res = install.install(_widget(tmp_path, _READS, ["contacts.read"]))
    assert not res["ok"] and "could not be compared" in res["error"] and "nothing was installed" in res["error"]


def test_the_pass_grows_with_the_draft_never_faster(tmp_path, his):
    """The pass is linear in the draft, in one line too (a slice of a long line copied at every word made one megabyte
    take 30 s): four times the text takes about four times as long — measured as a ratio, so a loaded machine slows both
    sides alike. Its budget is sized by the largest folder a widget may have (`PASS_BUDGET_S`, CODE_BYTES)."""
    import time
    _rows(his, 1000)

    def best(size):
        folder = _minified(tmp_path / str(size), size)
        took = []
        for _ in range(3):
            t0 = time.monotonic()
            assert his_data.copied(folder, budget_s=600) == ("", False)
            took.append(time.monotonic() - t0)
        return min(took)
    small, big = best(250_000), best(1_000_000)
    assert big < 8 * small, f"{big:.2f}s for four times the {small:.2f}s text: the pass is not linear"


def test_a_key_that_fails_on_a_stored_value_counts_that_value_alone(tmp_path, his, monkeypatch):
    """INI-083 N13 R2: the owner's key raising on a STORED value fails closed — that value counts alone, by its text
    form; on a draft's run it names nothing."""
    from widgets.contactos import keys

    def boom(v):
        raise ValueError("unreadable")
    monkeypatch.setattr(keys, "address_key", boom)
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz", "address": "5D"})
    assert his_data.copied(_widget(tmp_path, _COPY % "grid 5D", []))[0].startswith("data.py:")
    assert his_data.copied(_widget(tmp_path / "other", _COPY % "grid 7B", []))[0] == ""


@pytest.mark.parametrize("stored, city, written, alone", [
    ("Plaza Mayor, Cercedilla", "Cercedilla", "plaza Mayor de Cercedilla", "la plaza Mayor"),
    ("12 Elm Street, Springfield", "Springfield", "12 elm street in Springfield", "12 Elm Street"),
])
def test_an_address_is_its_place_and_its_city_and_together_they_are_his(tmp_path, his, monkeypatch, stored, city,
                                                                         written, alone):
    """INI-083 N13 (pass 4): «plaza Mayor de Cercedilla», his «Plaza Mayor, Cercedilla» as he dictated it, installed —
    the owner's key is the whole stored spelling. Its owner declares that an address carries its row's city
    (`parts`); the rest, the place, is a value of his that names nobody alone, and with the city it is his record by
    the two-field rule. The whole spelling still identifies alone; the place alone and the city alone are no record
    (declared limits: the place alone, abbreviations). Disarm: `parts` not read → the place is no value → red."""
    from widgets.contactos import keys
    monkeypatch.setattr(keys, "_cities", lambda: {keys.model.norm(city)})
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz", "address": stored, "city": city})
    assert his_data.copied(_widget(tmp_path / "both", _COPY % written, []))[0], "the place and its city are his record"
    assert his_data.copied(_widget(tmp_path / "whole", _COPY % stored, []))[0], "the whole spelling identifies alone"
    assert his_data.copied(_widget(tmp_path / "place", _COPY % alone, []))[0] == "", "the place alone names nobody"
    assert his_data.copied(_widget(tmp_path / "city", _COPY % f"weather in {city}", []))[0] == ""


def test_the_contacts_owner_declares_that_an_address_carries_its_city():
    import json as _json
    from pathlib import Path
    spec = _json.loads(Path("widgets/contactos/manifest.json").read_text(encoding="utf-8"))["collections"]["contacts"]
    assert access.parts(spec) == {"address": "city"} and {"address", "city"} <= set(access.his_fields(spec))


def test_the_declared_limits_of_a_place_hold_as_written(tmp_path, his, monkeypatch):
    """#629 R1: the limits are written, so they are measured: a city named twice loses its FIRST occurrence; an
    address that carries more than its city keeps that more in its place."""
    from widgets.contactos import keys
    monkeypatch.setattr(keys, "_cities", lambda: {"madrid", "cercedilla"})
    his["contacts"] += [{"contactId": "c1", "name": "Nora Ruiz", "address": "Calle Madrid 5, Madrid", "city": "Madrid"},
                        {"contactId": "c2", "name": "Lola Vega", "address": "Plaza Mayor, Cercedilla (Madrid)",
                         "city": "Cercedilla"}]
    places = {v for r in his_data.his_records()[0] for v, f in r["fields"].items() if "address-city" in f}
    assert places == {"calle 5 madrid", "plaza mayor madrid"}, places
    assert his_data.copied(_widget(tmp_path, _COPY % "plaza Mayor de Cercedilla", []))[0] == "", "a declared limit"


@pytest.fixture
def shipped(tmp_path, his, monkeypatch):
    """A widget that came with the engine and carries, in its own code, an address one of his rows also holds; the
    draft of a change to it is taken from where it is installed (`install.draft`)."""
    installed = _widget(tmp_path / "catalog", _COPY % "Calle de la Peña 3", [])
    monkeypatch.setattr("widgets.paths.dir_for", lambda wid: installed if wid == "zzseed" else None)
    return installed


def _draft_of(tmp_path, name: str) -> str:
    return install.draft("zzseed", str(tmp_path / name))["folder"]


def _write(folder: str, name: str, text: str) -> None:
    with open(os.path.join(folder, name), "a", encoding="utf-8") as fh:
        fh.write(text)


@pytest.mark.parametrize("lang", sorted(NAMES))
def test_the_copy_door_judges_what_the_draft_wrote_never_what_it_inherited(tmp_path, shipped, his, lang):
    """INI-083 K1-K2: a draft of a shipped widget inherits its code; a value of his in that code is the shipped
    piece's, not a copy this build made. The door judges the lines the draft WROTE against its base, read where the
    widget is installed at the revision `.base` names; a record needs at least one value the draft wrote."""
    name, address = NAMES[lang]
    his["contacts"].append({"contactId": "c1", "name": name, "aliases": ["Nori"], "address": "Calle de la Peña 3"})
    his["contacts"].append({"contactId": "c2", "name": "Lola Vega", "address": address})
    untouched = _draft_of(tmp_path, "untouched")
    _write(untouched, "data.py", "\nLABEL = 'ok'\n")
    assert his_data.copied(untouched) == ("", False)                         # inherited alone never refuses
    wrote = _draft_of(tmp_path, "wrote")
    _write(wrote, "data.py", f"\nHOME = {address!r}\n")
    assert his_data.copied(wrote)[0].startswith("data.py:")                  # what it wrote is judged
    paired = _draft_of(tmp_path, "paired")
    _write(paired, "data.py", "\nWHO = 'Nori'\n")                            # one written value + one inherited
    assert his_data.copied(paired)[0].startswith("data.py:")
    in_seed = _draft_of(tmp_path, "seed")
    _write(in_seed, "seed.json", json.dumps({"home": address}))
    assert his_data.copied(in_seed)[0].startswith("seed.json")               # a new file is all its own writing


def test_a_base_that_moved_since_the_draft_was_taken_judges_every_line(tmp_path, shipped, his):
    """K1 fails closed: when the installed widget is no longer the revision `.base` names, nothing is inherited."""
    his["contacts"].append({"contactId": "c1", "name": "Nora Ruiz", "address": "Calle de la Peña 3"})
    draft = _draft_of(tmp_path, "moved")
    assert his_data.copied(draft) == ("", False)
    _write(shipped, "widget.js", "// a later release\n")
    assert his_data.copied(draft)[0].startswith("data.py:")
