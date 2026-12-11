"""A row named with the decoration the sheet printed beside it is still that row (node 4.240).

Demo pass 63, S3 (2026-09-30): «open the one that's the best deal» over the compare view arrived as
`detail {title: "KTC H27P22S — $254.98"}` — the line the compare view shows, title and price — and the sheet
answered «no encuentro ese resultado» twice, while the turn said «Done.».

Since V2-965 the act names its row by its stable id (`url`); words are the alias the sheet publishes in `ref_index`,
and `refs.resolve` never guesses from them: a decorated title is not a row, so the rows that look like it go back to
the caller, the named row first, and the caller sends its id.
"""
import pytest

from widgets import refs, store
from widgets.results import data as sheet

ITEMS = [{"title": "Samsung ViewFinity S7 27in 4K", "url": "https://shop.invalid/s7"},
         {"title": "KTC H27P22S", "url": "https://shop.invalid/ktc"}, {"title": "LG 27UP650K-W"}]


@pytest.fixture(autouse=True)
def _sheet(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    assert sheet.apply_action("present", {"items": ITEMS})["ok"]


def _first(said: str) -> str:
    got = refs.resolve("results", "detail", said, {})
    assert not got.ok and got.needs == refs.NOT_A_ROW, got.needs
    return got.rows[0]["item"]


def test_the_title_with_its_price_resolves_to_the_row():
    assert _first("KTC H27P22S — $254.98") == "https://shop.invalid/ktc"
    assert _first("LG 27UP650K-W · $299") == "LG 27UP650K-W", "a row with no page is named by its title"
    assert sheet.apply_action("detail", {"url": "https://shop.invalid/ktc"})["detail"] == "KTC H27P22S"


def test_a_reference_that_contains_a_whole_title_names_it_first():
    assert _first("the KTC H27P22S one, cheapest") == "https://shop.invalid/ktc"


def test_nothing_is_guessed():
    assert refs.resolve("results", "detail", "Dell U2723QE — $399", {}).ok is False
    assert sheet.apply_action("detail", {"url": "KTC"})["ok"] is False, "words are not an id: the handler never guesses"


def test_the_maps_reader_of_sheet_rows_still_reads_the_decoration():
    """`_find` is the map's reader of a sheet's rows («pin the KTC one»): the same decoration names the same row."""
    assert sheet._find(ITEMS, "KTC H27P22S — $254.98")["title"] == "KTC H27P22S"
    assert sheet._find(ITEMS, "the KTC H27P22S one, cheapest")["title"] == "KTC H27P22S"
    assert sheet._find(ITEMS, "Dell U2723QE — $399") is None
