"""The files card's viewer is the store's: `open_file` shows a file whichever door asked, and `go_up` closes it.

The viewer was the card's own (`ui.preview`), set only by his double-click: the agent's `open_file` returned a
preview nothing painted, so the card stayed on the folder and `report.open` never moved (its `done_when` could not
hold); and no act closed it — `go_up`, `go_home`, `open_folder` all left the old file over the new folder. The rendered
card, its acts through the real `apply_action`, its report through the real door. An invented PDF. Disarms: `open_file`
that does not file the preview → the card shows nothing; `go_up` that ignores the viewer → the file stays open.
"""
from __future__ import annotations

import importlib
import time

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


def _open(page, data):
    data.apply_action("open_file", {"fileId": "documents/plano.pdf"})
    mount(page, "archivos", {**data.view_data(), "needs_refresh": False, "providers_stale": False,
                             "_rev": state.stamp("archivos")}, DEV, act=True)
    settle(page, "archivos")
    assert _repaint(page, data)[1], "the file did not open"


def test_the_viewer_lives_as_long_as_its_card_a_close_or_a_new_run_ends_it(lib, card_page, monkeypatch):
    """Review P1: the store's preview outlived the card — «open my files» after closing it, or tomorrow after a restart,
    showed yesterday's file. A repaint keeps it; his close (`canvas_closes`, every close's one door) and an engine run
    newer than it (`runtime_ids.boot_wall`) end it. Disarms: `_still_open` blind to the close, or to the run → red."""
    from nucleo import canvas_closes, runtime_ids
    data = lib
    canvas_closes._reset_for_tests()
    _open(card_page, data)
    assert _repaint(card_page, data)[1], "a repaint while the card stays open closed the viewer"
    canvas_closes.note({"id": "archivos", "src": "user"})                       # he closes the card
    assert data.view_data()["preview"] is None and store.load("archivos", {}).get("preview") is None
    clause, viewer = _repaint(card_page, data)
    assert not viewer and clause.endswith(': folder="Documentos"'), (clause, viewer)
    _open(card_page, data)                                                      # opened again after that close: it shows
    monkeypatch.setattr(runtime_ids, "boot_wall", lambda: time.time() + 1)      # the engine starts again
    assert data.view_data()["preview"] is None, "a new run reopened the last run's file"
    canvas_closes._reset_for_tests()


def test_a_viewer_on_a_file_gone_or_behind_another_section_closes(lib, card_page, monkeypatch):
    """Review P2: `refresh` kept the preview of a file deleted outside (a viewer on nothing), and a torrent search or
    download moved the section without closing it — so the next re-read of the library brought the old file back.
    Disarms: refresh that does not look the file up → the viewer stays; `_torrent` closing it only on `show_section` →
    the file comes back after a torrent search."""
    from widgets.archivos import torrents as tor
    data = lib
    _open(card_page, data)
    from library import paths
    (paths.dir_for("document") / "plano.pdf").unlink()                          # deleted outside the card
    assert data.apply_action("refresh", {})["ok"]
    clause, viewer = _repaint(card_page, data)
    assert not viewer and data.view_data()["preview"] is None, "a re-read kept a viewer on a file that is gone"
    (paths.dir_for("document") / "plano.pdf").write_bytes(b"%PDF-1.4\n")
    _open(card_page, data)

    class _Net:
        def catalog(self, q): return {"ok": True, "releases": []}
        def add_magnet(self, m, keep=False): return {"ok": True, "id": "rid1"}
        def active(self): return []
        def available(self): return True
        def unavailable_reason(self): return ""
    monkeypatch.setattr(tor, "_svc", lambda: _Net())
    for act, pay in (("torrent_search", {"query": "night"}), ("torrent_download", {"magnet": "magnet:?xt=urn:btih:A"})):
        assert data.apply_action(act, pay)["ok"], act
        assert data.view_data()["preview"] is None, f"{act} left the section with the viewer open"
        data.apply_action("refresh", {})                                       # back to the library: no old file
        assert not _repaint(card_page, data)[1], f"the file came back after {act}"
        _open(card_page, data)


def test_go_up_with_no_file_open_is_never_read_as_done_by_the_viewer(lib, card_page):
    """Review P3: `report.open absent` holds whenever no file is open, so as an `any` beside the folder it read a
    `go_up` that moved nothing as done. The end state is the folder moving, the one clause that says the act did
    something; the viewer closing stays unconfirmed. Through the real verifier, act and screen step alike.
    Disarm: `any` of `report.open absent` back → the move that did not happen reads met."""
    import json
    import pathlib
    from nucleo.circuit import reported, verify
    data = lib
    man = json.loads((pathlib.Path(data.__file__).parent / "manifest.json").read_text(encoding="utf-8"))
    act_dw = man["actions"]["go_up"]["done_when"]
    assert act_dw == man["protocol"]["targets"]["up"]["done_when"], "the act and its screen step promise two things"
    _repaint(card_page, data)                                             # in a folder, no file open
    clauses = act_dw.get("any") or [act_dw]
    born = [{**c, "dev": DEV, **({"baseline": reported.baseline(c)} if c.get("expect") == "changed" else {})}
            for c in clauses]
    _repaint(card_page, data)                                             # nothing moved
    assert verify.check({"any": born}) is not True, [verify.check_clause(c) for c in born]
