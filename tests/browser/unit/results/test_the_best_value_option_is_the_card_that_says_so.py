"""«Open the best value option» opens the card whose badge says BEST VALUE.

Measured 2026-09-27: the sheet's monitors carry the badges «Best value», «Best reviewed», «Cheapest»; the model passed
the sentence and the detail failed. Since V2-965 the act names its row by its stable id; the badge is a name the row
DECLARES in `ref_index` (`also`), so the badge said resolves to that id by identity, and a sentence around it puts that
card first among the rows the caller picks from. A number is the sheet's printed one (`no`).
"""
import pytest

from widgets import refs, store
from widgets.results import data

ITEMS = [{"title": "Samsung ViewFinity S7 (S70H)", "badge": "Best value", "url": "https://shop.invalid/s7"},
         {"title": "LG 27US500-W Ultrafine", "badge": "Best reviewed", "url": "https://shop.invalid/lg"},
         {"title": "Philips 27E1N1800A", "badge": "Cheapest", "url": "https://shop.invalid/ph"}]


@pytest.fixture(autouse=True)
def _sheet(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    assert data.apply_action("present", {"items": ITEMS})["ok"]


def test_the_badge_he_names_finds_its_card():
    assert refs.resolve("results", "detail", "best value", {}).payload["url"] == "https://shop.invalid/s7"
    near = refs.resolve("results", "detail", "Open the cheapest option.", {})
    assert near.rows[0]["item"] == "https://shop.invalid/ph"


def test_titles_and_numbers_resolve_to_the_rows_id():
    assert refs.resolve("results", "detail", "LG 27US500-W Ultrafine", {}).payload["url"] == "https://shop.invalid/lg"
    assert refs.resolve("results", "detail", "3", {}).payload["url"] == "https://shop.invalid/ph"
    # #775 (identity S1): the printed number travels as `pos`; the same number left bare in the id key is not an id
    assert refs.resolve_ids("results", "detail", {}, pos=2).payload["url"] == "https://shop.invalid/lg"
    bare = refs.resolve_ids("results", "detail", {"url": "2"})
    assert bare.ok is False and bare.needs == "untyped" and bare.payload["url"] == "2", bare


def test_nothing_named_is_still_nothing():
    assert refs.resolve("results", "detail", "the one with the red stand", {}).ok is False


def test_detail_reads_the_row_by_its_id():
    got = data.apply_action("detail", {"url": "https://shop.invalid/lg"})
    assert got.get("ok") and got["detail"].startswith("LG"), got


def test_the_maps_reader_of_sheet_rows_still_reads_the_badge():
    """`_find` is the map's reader of a sheet's rows: the badge he names, a title, a number."""
    assert data._find(ITEMS, "", "Open the best value option.")["title"].startswith("Samsung")
    assert data._find(ITEMS, "", "2")["title"].startswith("LG")
    assert data._find(ITEMS, "", "the one with the red stand") is None
