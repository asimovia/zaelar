"""The files card's viewer is the store's: `open_file` shows a file whichever door asked, and `go_up` closes it.

The viewer was the card's own (`ui.preview`), set only by his double-click: the agent's `open_file` returned a
preview nothing painted, so the card stayed on the folder and `report.open` never moved (its `done_when` could not
hold); and no act closed it — `go_up`, `go_home`, `open_folder` all left the old file over the new folder. The rendered
card, its acts through the real `apply_action`, its report through the real door. An invented PDF. Disarms: `open_file`
that does not file the preview → the card shows nothing; `go_up` that ignores the viewer → the file stays open.
"""
from __future__ import annotations

import importlib

import pytest

from voice import screens
from widgets import state, state_render, store
from tests.browser.unit.widgets.state_card import card_page, click, mount, push, settle  # noqa: F401
from tests.on_screen import show

DEV = "desktop:aaa"


@pytest.fixture
def lib(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from nucleo import workspace
    importlib.reload(workspace)
    importlib.reload(store)
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "store"))
    state._reset_for_tests()
    screens._reset_for_tests()
    from library import paths
    shelf = paths.dir_for("document")
    shelf.mkdir(parents=True, exist_ok=True)
    (shelf / "plano.pdf").write_bytes(b"%PDF-1.4\n")
    from widgets.archivos import data
    assert data.apply_action("open_folder", {"folderId": "documents"})["ok"]
    screens.attach(DEV)
    show({DEV: ["archivos"]})
    yield data
    state._reset_for_tests()
    screens._reset_for_tests()
    importlib.reload(workspace)
    importlib.reload(store)


def _repaint(page, data):
    push(page, {**data.view_data(), "needs_refresh": False, "providers_stale": False, "_rev": state.stamp("archivos")})
    settle(page, "archivos")
    return state_render.clause("archivos", dev=DEV), page.evaluate("() => !!document.querySelector('.arx-lb')")


def test_open_file_by_voice_shows_the_file_and_the_card_reports_it(lib, card_page):
    data = lib
    mount(card_page, "archivos", {**data.view_data(), "needs_refresh": False, "providers_stale": False,
                                  "_rev": state.stamp("archivos")}, DEV, act=True)
    settle(card_page, "archivos")
    r = data.apply_action("open_file", {"fileId": "documents/plano.pdf"})
    assert r["ok"] and r["preview"]["name"] == "plano.pdf", r
    clause, viewer = _repaint(card_page, data)
    assert viewer, "the agent opened a file and the card painted no viewer"
    assert clause.endswith(': folder="Documentos", open="plano.pdf"'), clause
    data.apply_action("refresh", {})                                   # a re-read behind it keeps it open
    assert _repaint(card_page, data)[1], "refresh closed the viewer"


def test_go_up_closes_the_file_and_stays_in_its_folder_and_the_close_button_is_that_act(lib, card_page):
    data = lib
    data.apply_action("open_file", {"fileId": "documents/plano.pdf"})
    mount(card_page, "archivos", {**data.view_data(), "needs_refresh": False, "providers_stale": False,
                                  "_rev": state.stamp("archivos")}, DEV, act=True)
    settle(card_page, "archivos")
    r = data.apply_action("go_up", {})
    assert r == {"ok": True, "closed": "plano.pdf"}, r
    clause, viewer = _repaint(card_page, data)
    assert not viewer and clause.endswith(': folder="Documentos"'), (clause, viewer)
    data.apply_action("open_file", {"fileId": "documents/plano.pdf"})
    assert _repaint(card_page, data)[1]
    click(card_page, ".arx-lb-close")                                  # his ✕ goes through the same act
    clause, viewer = _repaint(card_page, data)
    assert not viewer and clause.endswith(': folder="Documentos"'), (clause, viewer)
    data.apply_action("go_up", {})                                     # nothing open: up is the folder above
    assert _repaint(card_page, data)[0].endswith(": at rest")
