"""The file manager's cloud provider is a preference, and each move declares its end state (operator, 2026-11-08).

  · A saved cloud provider (Drive, OneDrive) that is no longer connected — or a connector package that will not load —
    falls back to the local library for that move, with a note in the reply, instead of a dead-stop error.
  · `search_files` / `set_provider` / `set_view` declare `done_when` on what the card REPORTS it shows (its
    `state.report`), never on the field the op itself wrote (the order): the order alone never confirms a move
    (2026-11-25, «nothing done without checking it»). `open_folder` ends when the folder the card shows has moved.
    `rename_file` / `delete_file` / `save_document` declare row clauses on the `entries` collection the card declares.
  · A rename with no extension keeps the file's own, so the file stays on its shelf (and in the card's sight).
"""
from __future__ import annotations

import importlib
import json
import pathlib

import pytest
from tests.on_screen import show

_ENGINE = pathlib.Path(__file__).resolve().parents[4]


@pytest.fixture()
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from nucleo import workspace
    from widgets import store as wstore
    importlib.reload(workspace)
    importlib.reload(wstore)
    from widgets.archivos import data as mod
    importlib.reload(mod)
    yield mod
    importlib.reload(workspace)
    importlib.reload(wstore)


class _Svc:
    def __init__(self, connected=True):
        self.connected = connected

    def status(self):
        return {"ok": True, "connected": ["gdrive"] if self.connected else [],
                "providers": [{"id": "gdrive", "label": "Google Drive", "connected": self.connected}]}

    def providers_public(self):
        return [{"id": "gdrive", "label": "Google Drive"}]

    def list_folder(self, provider="", folder_id="", page=""):
        return {"ok": True, "provider": "gdrive", "entries": [{"id": "f1", "name": "Contrato.pdf", "kind": "file"}]}

    def search(self, q, provider=""):
        return self.list_folder()

    def breadcrumb(self, folder_id, provider="", max_depth=12):
        return {"ok": True, "trail": [{"id": folder_id, "name": "Contratos"}] if folder_id else []}


def _manifest() -> dict:
    return json.loads((_ENGINE / "widgets" / "archivos" / "manifest.json").read_text(encoding="utf-8"))


def _dw(action, payload):
    from nucleo.circuit import spec
    return spec.render("archivos", action, payload)


def _saved_cloud_then_disconnected(mod, monkeypatch, svc_after):
    monkeypatch.setattr(mod, "_svc", lambda: _Svc(connected=True))
    assert mod.apply_action("set_provider", {"provider": "gdrive"})["ok"]
    monkeypatch.setattr(mod, "_svc", lambda: svc_after)


# ── the provider is a preference ───────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("lang, word", [("es", "biblioteca"), ("en", "library")])
def test_a_disconnected_cloud_provider_falls_back_to_the_library_with_a_note(data, monkeypatch, lang, word):
    from i18n import langs
    monkeypatch.setattr(langs, "current_code", lambda: lang)
    from library import index
    assert index.save_text("informe anual", "texto")["ok"]
    _saved_cloud_then_disconnected(data, monkeypatch, _Svc(connected=False))
    out = data.apply_action("search_files", {"query": "informe"})
    assert out["ok"] is True, out
    assert out["provider"] == "local" and out["fallback_from"] == "gdrive"
    assert "gdrive" in out["note"] and word in out["note"], out["note"]
    assert [m["name"] for m in out["matches"]] == ["informe anual.md"]
    assert data.view_data()["provider"] == "local", "the view says what it is showing"


def test_a_missing_connector_lands_a_cloud_folder_at_the_library_root(data, monkeypatch):
    _saved_cloud_then_disconnected(data, monkeypatch, None)
    out = data.apply_action("open_folder", {"folderId": "1AbCdriveFolderId"})
    assert out["ok"] is True and out["folder_id"] == "", out
    assert out["fallback_from"] == "gdrive" and out["note"]
    assert any(e["id"] == "shelf:documents" for e in data.view_data()["entries"])


def test_a_connected_cloud_provider_is_still_served_by_the_cloud(data, monkeypatch):
    _saved_cloud_then_disconnected(data, monkeypatch, _Svc(connected=True))
    out = data.apply_action("search_files", {"query": "contrato"})
    assert out["ok"] and "fallback_from" not in out and data.view_data()["provider"] == "gdrive"


def test_a_call_that_names_its_place_is_served_there_and_his_choice_stays(data, monkeypatch):
    """V2-880 follow-up: «búscalo en Drive» with the library on screen (or the reverse) could only search where the card
    was. A call names its place for THAT call; the next move without one goes back to his choice."""
    from library import index
    assert index.save_text("informe anual", "texto")["ok"]
    _saved_cloud_then_disconnected(data, monkeypatch, _Svc(connected=True))     # his choice: Drive, reachable
    out = data.apply_action("search_files", {"query": "informe", "provider": "local"})
    assert out["ok"] and [m["name"] for m in out["matches"]] == ["informe anual.md"], out
    assert data.view_data()["provider"] == "local", "the card shows where it searched"
    data.apply_action("search_files", {"query": "contrato"})
    assert data.view_data()["provider"] == "gdrive", "the next move goes back to HIS choice"
    data.apply_action("set_provider", {"provider": "local"})
    out = data.apply_action("search_files", {"query": "contrato", "provider": "gdrive"})
    assert out["ok"] and data.view_data()["provider"] == "gdrive"
    data.apply_action("search_files", {"query": "informe"})
    assert data.view_data()["provider"] == "local", "…whichever way round"


# ── the end states ─────────────────────────────────────────────────────────────────────────────────────────
def test_every_declared_end_state_reads_a_field_or_a_declared_collection(data):
    m = _manifest()
    view = data.view_data()
    reported = m["state"]["report"]
    assert "entries" in (m.get("collections") or {}), "row clauses need a declared collection"
    for action in ("search_files", "open_folder", "set_provider", "set_view", "rename_file", "delete_file", "save_document"):
        dw = m["actions"][action].get("done_when")
        assert dw and dw["widget"] == "archivos", action
        if str(dw.get("field") or "").startswith("report."):
            assert dw["field"][len("report."):] in reported, (action, dw["field"])
        elif "field" in dw:
            assert dw["field"] in view, (action, dw["field"])
        else:
            assert dw["collection"] == "entries", action


def _shown(monkeypatch, n, **fields):
    """The card on one screen, saying what it shows (through the state's one door)."""
    from server import canvas_api
    from voice import screens
    from widgets import state
    screens.attach("desktop:aaa")
    show({"desktop:aaa": ["archivos"]})
    fields = {"section": "biblioteca", "folder": "", "open": "", "search": "", "storage": "local", "tab": "none",
              "layout": "list", **fields}
    state.report("archivos", {"dev": "desktop:aaa", "mount": "m1", "n": n, "full": True, "patch": fields,
                              "ack": state.stamp("archivos")})


def test_the_view_moves_are_met_by_what_the_card_shows_never_by_the_order(data, monkeypatch):
    from nucleo.circuit import verify
    from voice import screens
    from widgets import state
    state._reset_for_tests()
    screens._reset_for_tests()
    try:
        moves = (("search_files", {"query": "nada"}, {"search": "nada"}), ("set_view", {"mode": "grid"}, {"layout": "grid"}),
                 ("set_provider", {"provider": "local"}, {"storage": "local"}))
        for action, payload, _shows in moves:
            assert data.apply_action(action, payload)["ok"], action
            assert verify.check(_dw(action, payload)) is not True, f"{action}: the order alone confirmed it"
        for n, (action, payload, shows) in enumerate(moves, start=1):
            _shown(monkeypatch, n, **shows)
            assert verify.check(_dw(action, payload)) is True, action
    finally:
        state._reset_for_tests()
        screens._reset_for_tests()


def test_saving_renaming_and_deleting_are_read_on_the_rows(data):
    from nucleo.circuit import verify
    saved = _dw("save_document", {"name": "acta", "text": "x"})
    assert verify.check(saved) is False
    out = data.apply_action("save_document", {"name": "acta", "text": "x"})
    assert out["ok"] and verify.check(saved) is True
    rel = out["rel"]
    renamed = _dw("rename_file", {"fileId": rel, "name": "acta final"})
    assert verify.check(renamed) is False
    res = data.apply_action("rename_file", {"fileId": rel, "name": "acta final"})
    assert res["ok"] and verify.check(renamed) is True
    assert res["rel"].endswith("acta final.md"), "a name with no extension keeps the file's own (and its shelf)"
    gone = _dw("delete_file", {"fileId": res.get("rel") or rel})
    assert verify.check(gone) is False, "the file is still on the shelf"
    assert data.apply_action("delete_file", {"fileId": res.get("rel") or rel})["ok"]
    assert verify.check(gone) is True


def test_the_fallback_keeps_his_saved_cloud_choice(data, monkeypatch):
    """A preference is not changed by one unavailable moment: the card shows the library, his choice stays the cloud
    drive, and once it is reachable again the next move goes back to it."""
    _saved_cloud_then_disconnected(data, monkeypatch, _Svc(connected=False))
    data.apply_action("refresh", {})
    from widgets.archivos import data as _d
    assert _d._load().get("preferred_provider") == "gdrive"
    monkeypatch.setattr(_d, "_svc", lambda: _Svc(connected=True))
    out = data.apply_action("refresh", {})
    assert out.get("fallback_from") is None and _d._load().get("provider") == "gdrive", out


def test_another_connected_drive_cannot_serve_the_requested_drive(data, monkeypatch):
    svc = _Svc(connected=False)
    monkeypatch.setattr(svc, "status", lambda: {
        "connected": ["other"], "providers": [{"id": "other", "connected": True}]})
    _saved_cloud_then_disconnected(data, monkeypatch, svc)
    out = data.apply_action("search_files", {"query": "notes"})
    assert out["provider"] == "local" and out["fallback_from"] == "gdrive"
    assert not data.view_data()["entries"]


def test_a_failed_provider_switch_preserves_the_visible_library(data, monkeypatch):
    svc = _Svc()
    monkeypatch.setattr(data, "_svc", lambda: svc)
    monkeypatch.setattr(svc, "list_folder", lambda *args: {"ok": False, "error": "unavailable"})
    data.apply_action("set_provider", {"provider": "local"})
    before = data.view_data()
    res = data.apply_action("set_provider", {"provider": "gdrive"})
    assert not res["ok"] and res["error"] == "unavailable"
    assert data.view_data() == before


def test_a_drive_change_during_refresh_never_replaces_search_results(data, monkeypatch):
    svc = _Svc()
    _saved_cloud_then_disconnected(data, monkeypatch, svc)
    assert data.apply_action("search_files", {"query": "notes"})["ok"]
    before = data.view_data()
    monkeypatch.setattr(svc, "search", lambda *args: {"ok": True, "provider": "other", "entries": []})
    assert not data.apply_action("refresh", {})["ok"]
    assert data.view_data() == before


@pytest.mark.parametrize("visible", ["local", "other"])
def test_refresh_keeps_a_query_on_its_own_provider(data, monkeypatch, visible):
    svc = _Svc()
    _saved_cloud_then_disconnected(data, monkeypatch, svc)
    monkeypatch.setattr(svc, "status", lambda: {
        "connected": ["gdrive", "other"],
        "providers": [{"id": drive, "connected": True} for drive in ("gdrive", "other")]})
    calls = []

    def search(query, provider):
        calls.append((query, provider))
        return {"ok": True, "provider": provider, "entries": []}

    monkeypatch.setattr(svc, "search", search)
    assert data.apply_action("search_files", {"query": "private", "provider": visible})["ok"]
    calls.clear()
    assert data.apply_action("refresh", {})["ok"]
    assert calls == ([] if visible == "local" else [("private", visible)])
    assert data.view_data()["provider"] == visible
    assert data.apply_action("search_files", {"query": "new"})["ok"]
    assert calls[-1] == ("new", "gdrive")


@pytest.mark.parametrize("lang, missing, changed", [
    ("en", "The drive did not return a result.", "The selected drive is no longer available."),
    ("es", "La unidad no devolvió ningún resultado.", "La unidad seleccionada ya no está disponible."),
])
def test_drive_failures_follow_the_ui_language(monkeypatch, lang, missing, changed):
    from widgets.archivos import cloud
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    db = {"provider": "gdrive"}
    assert cloud._failure(db, {"ok": False}) == missing
    assert cloud._failure(db, {"ok": True, "provider": "other"}) == changed


def test_a_legacy_drive_without_a_catalog_reads_the_live_catalog(data, monkeypatch):
    monkeypatch.setattr(data, "_svc", lambda: _Svc())
    monkeypatch.setattr(data, "_load", lambda: {"provider": "gdrive"})
    assert data.apply_action("refresh", {})["ok"]
