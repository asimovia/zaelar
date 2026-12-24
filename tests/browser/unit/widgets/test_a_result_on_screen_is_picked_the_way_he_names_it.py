"""A result on screen is picked the way he names it — its number, its name or words of it (V2-861).

The music card was the measured case (a list named among five: «not this one» had nothing to pick from). A survey of
every card the same day found the same gap in three more: the results sheet's `choose` took only the EXACT title, the
file explorer listed what a search found with no numbers and `open_file` needed an id, and the photo gallery's search
told the brain only the year counts. Each now numbers what it shows and resolves a spoken reference through the same
rule (`widgets/result_refs.py` for the explorer; for the sheet, its `ref_index` alias resolved to the row's id by
`refs.resolve`, V2-965).
Disarm: `_a_choose` storing the id as given → `choose` by number goes red; the explorer's `ref_index` without `no`
→ the explorer test goes red.
"""
from __future__ import annotations

import pytest


@pytest.fixture
def stores(monkeypatch, tmp_path):
    import widgets.store as store
    monkeypatch.setattr(store, "_path", lambda wid: str(tmp_path / f"{wid}.json"))
    monkeypatch.setattr(store, "_legacy_path", lambda wid: str(tmp_path / f"{wid}_legacy.json"))
    return tmp_path


def test_the_sheet_chooses_a_row_by_its_number_or_words_and_keeps_its_real_title(stores):
    from widgets.results import data as results
    assert results.apply_action("present", {"title": "Hotels", "choosable": True, "items": [
        {"title": "Hotel Arts Barcelona"}, {"title": "Casa Fuster"}, {"title": "Hotel Neri"}]})["ok"]
    from widgets import refs
    said = refs.resolve("results", "choose", "2", {})                  # his number: the sheet's alias for the row id
    by_number = results.apply_action("choose", said.payload)
    assert by_number["ok"] and results.view_data()["chosen"] == "Casa Fuster", "the app marks the row it is"
    near = refs.resolve("results", "choose", "neri", {})               # words of it: the caller picks the row's id
    assert not near.ok and near.rows[0]["item"] == "Hotel Neri"
    by_words = results.apply_action("choose", {"url": near.rows[0]["item"]})
    assert by_words["ok"] and by_words["chosen"] == "Hotel Neri"
    assert not results.apply_action("choose", {"url": "Ritz"})["ok"], "a row that is not there is refused"


ENTRIES = [{"id": "f1", "name": "Contratos", "kind": "folder"},
           {"id": "d1", "name": "Contrato alquiler 2025.pdf", "kind": "file"},
           {"id": "d2", "name": "Factura luz octubre.pdf", "kind": "file"}]


def test_the_explorer_opens_the_row_he_names_by_number_or_name(monkeypatch):
    """V2-965: the explorer's acts name a row by its id; the number the digest prints or the row's name is the alias
    its `ref_index` publishes, in screen order, and `refs.resolve` turns into that id — the card reads no place."""
    from widgets import refs
    from widgets.archivos import data as files
    monkeypatch.setattr(files, "_load", lambda: {"provider": "local", "entries": ENTRIES})
    assert refs.resolve("archivos", "open_file", "3", {}).payload == {"fileId": "d2"}
    assert refs.resolve("archivos", "open_file", "Factura luz octubre.pdf", {}).payload == {"fileId": "d2"}
    assert refs.resolve("archivos", "open_folder", "1", {}).payload == {"folderId": "f1"}
    assert refs.resolve("archivos", "open_file", "", {"fileId": "d1"}).payload == {"fileId": "d1"}, "an id stays"
    assert not refs.resolve("archivos", "open_file", "1", {}).ok, "a folder is not opened as a file"


def test_the_explorer_digest_numbers_what_it_shows(monkeypatch):
    from widgets.archivos import data as files
    monkeypatch.setattr(files, "_load", lambda: {"provider": "local", "query": "contrato", "entries": ENTRIES})
    d = files.prompt_digest()
    assert "1. 📁 Contratos" in d and "3. · Factura luz octubre.pdf" in d and "open_file{fileId: número o nombre}" in d


def test_the_gallery_digest_numbers_what_a_search_found(monkeypatch):
    from widgets.fotos import data as photos
    monkeypatch.setattr(photos, "_load", lambda: {
        "connected": True, "total": 40, "years": [{"year": 2024, "count": 40}],
        "active_filter": {"from": "", "to": "", "label": "Marrakech"},
        "items": [{"id": "p1", "filename": "IMG_0101.jpg", "taken_at": "2024-04-02T10:00:00Z"},
                  {"id": "p2", "filename": "IMG_0102.jpg", "taken_at": "2024-04-03T11:00:00Z"}]})
    d = photos.prompt_digest()
    assert "SEARCH ON SCREEN (label «Marrakech», 2 photos)" in d and "2. IMG_0102.jpg — 2024-04-03" in d
