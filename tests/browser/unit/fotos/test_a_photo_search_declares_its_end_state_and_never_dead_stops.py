"""The photo gallery declares the end state of each move and never dead-stops on its provider (operator, 2026-11-08).

  · `search` / `pick` / `more` / `clear_search` / `label_batch` declare `done_when` on fields the view carries as VALUES —
    a key the view omits reads «unverifiable», never unmet, so the applied filter travels as `filter_key` ("" with no
    search on screen) and the last batch's name as `last_batch_label`.
  · Google Photos is a PREFERENCE: with the connector package missing, `search` still answers from what was imported;
    `pick` with nothing connected OFFERS what works without Google (local images, the files card) beside the connect
    path, in the agent's language, instead of a bare `needs_connect` stop.
"""
from __future__ import annotations

import importlib
import json
import pathlib

import pytest

_ENGINE = pathlib.Path(__file__).resolve().parents[4]
_ITEMS = [{"id": "p1", "filename": "marruecos_01.jpg", "taken_at": "2025-04-02", "provider": "google-photos"},
          {"id": "p2", "filename": "playa.jpg", "taken_at": "2024-08-10", "provider": "google-photos"}]


@pytest.fixture()
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    from nucleo import workspace
    from widgets import store as wstore
    importlib.reload(workspace)
    importlib.reload(wstore)
    from widgets.fotos import data as mod
    importlib.reload(mod)
    yield mod
    importlib.reload(workspace)
    importlib.reload(wstore)


class _Svc:
    def __init__(self, connected=True, items=None, pick=None, has_more=False):
        self.connected, self.items, self.has_more = connected, list(items or []), has_more
        self.pick = pick or {"ok": True, "picker_uri": "https://photos.google.com/picker/s1"}
        self.pending = False

    def status(self):
        return {"ok": True, "app_configured": True, "connected": self.connected, "session_pending": self.pending}

    def start_session(self):
        if self.pick.get("ok"):
            self.pending = True
        return dict(self.pick)

    def poll_session(self):
        return {"ok": True, "pending": self.pending, "ready": False}

    def list_page(self, offset=0, size=120):
        sl = self.items[offset:offset + 1]
        return {"items": sl, "next_offset": offset + len(sl), "has_more": offset + len(sl) < len(self.items),
                "total": len(self.items)}

    def years(self):
        return []

    def find(self, date_from="", date_to="", label=""):
        hits = [it for it in self.items if label.lower() in it["filename"]]
        return {"ok": True, "count": len(hits), "items": hits}


def _actions() -> dict:
    return json.loads((_ENGINE / "widgets" / "fotos" / "manifest.json").read_text(encoding="utf-8"))["actions"]


def _dw(action, payload):
    from nucleo.circuit import spec
    return spec.render("fotos", action, payload)


def test_every_declared_end_state_reads_a_key_the_view_writes_as_a_value(data):
    view = data.view_data()
    for action in ("search", "pick", "more", "clear_search", "label_batch"):
        dw = _actions()[action].get("done_when")
        assert dw and dw.get("widget") == "fotos", action
        assert dw["field"].split(".", 1)[0] in view, f"{action}: «{dw['field']}» is not in the view"
    assert view["filter_key"] == "" and view["query"] == "", "no search on screen is a VALUE, never a missing key"


def test_a_search_is_met_only_once_its_query_is_on_screen(data, monkeypatch):
    from nucleo.circuit import verify
    monkeypatch.setattr(data, "_svc", lambda: _Svc(items=_ITEMS))
    assert verify.check(_dw("search", {"label": "marruecos"})) is False, "nothing searched yet: unmet, not unreadable"
    assert data.apply_action("search", {"label": "marruecos"})["ok"]
    assert verify.check(_dw("search", {"label": "marruecos"})) is True
    assert verify.check(_dw("clear_search", {})) is False, "a filter is on"
    assert data.apply_action("clear_search", {})["ok"]
    assert verify.check(_dw("clear_search", {})) is True


def test_a_picker_that_opened_and_a_page_that_loaded_are_met(data, monkeypatch):
    from nucleo.circuit import verify
    svc = _Svc(items=_ITEMS)
    monkeypatch.setattr(data, "_svc", lambda: svc)
    data.apply_action("refresh", {})
    more = _dw("more", {})
    pick = _dw("pick", {})
    assert verify.check(pick) is False
    assert data.apply_action("pick", {})["ok"] and verify.check(pick) is True
    assert data.apply_action("more", {})["ok"] and verify.check(more) is True


def test_a_search_answers_from_what_was_imported_with_no_connector(data, monkeypatch):
    from connectors.photos import store as pstore
    monkeypatch.setattr(data, "_svc", lambda: None)
    monkeypatch.setattr(pstore, "filter_items", lambda a, b, q, d=None: [it for it in _ITEMS if q in it["filename"]])
    out = data.apply_action("search", {"label": "marruecos"})
    assert out["ok"] is True and out["source"] == "local", out
    assert [m["id"] for m in out["matches"]] == ["p1"]
    assert data.view_data()["query"] == "marruecos"
    assert data.apply_action("pick", {})["ok"] is False, "the picker itself still needs the connector"


@pytest.mark.parametrize("lang, words", [("es", ["Conectores", "imágenes", "Archivos"]),
                                         ("en", ["Connectors", "images", "Files"])])
def test_a_pick_with_nothing_connected_offers_the_alternatives(data, monkeypatch, lang, words):
    from i18n import langs
    monkeypatch.setattr(langs, "current_code", lambda: lang)
    monkeypatch.setattr(data, "_svc", lambda: _Svc(connected=False, pick={
        "ok": False, "error": "Google Photos no está conectado todavía", "needs_connect": True}))
    out = data.apply_action("pick", {})
    assert out["ok"] is False and out["needs_connect"] is True, "the connect path stays"
    targets = {(a.get("widget") or a.get("tool"), a.get("action")) for a in out["alternatives"]}
    assert {("imagenes", "local"), ("archivos", "open_folder"), ("show_panel", None)} <= targets
    for w in words:
        assert w in out["message"], (w, out["message"])


@pytest.mark.parametrize("offline", [False, True])
@pytest.mark.parametrize("next_query", ["café azul", "  sun   path  "])
def test_the_applied_filter_distinguishes_index_keys(data, monkeypatch, offline, next_query):
    from connectors.photos import store
    from nucleo.circuit import verify
    items = [{"id": str(i), "filename": name + ".jpg"}
             for i, name in enumerate(("cafe azul", "café azul", "sun path"))]
    monkeypatch.setattr(store, "load", lambda: {"items": {it["id"]: it for it in items}})
    monkeypatch.setattr(data, "_svc", lambda: None if offline else _Svc(items=items))
    assert data.apply_action("search", {"label": "cafe azul"})["matches"][0]["id"] == "0"
    goal = _dw("search", {"label": next_query})
    assert verify.check(goal) is False
    result = data.apply_action("search", {"label": next_query})
    assert [it["id"] for it in result["matches"]] == ["1" if next_query == "café azul" else "2"]
    assert verify.check(goal) is True
    assert verify.check({"widget": "fotos", "field": "query", "is": result["filter"]["label"].upper()}) is True
    assert data.apply_action("search", {"label": "unmatched"})["matches"] == []
    assert verify.check(goal) is False
    assert verify.check(_dw("search", {"label": "unmatched"})) is True


def test_a_label_over_the_limit_is_refused_and_attests_nothing(data, monkeypatch):
    from nucleo.circuit import verify
    monkeypatch.setattr(data, "_svc", lambda: _Svc(items=[]))
    limit = "x" * data._QUERY_LIMIT
    out = data.apply_action("search", {"label": limit + "y"})
    assert out["ok"] is False and out["error"] == "label_too_long" and data.view_data()["filter_key"] == ""
    assert _dw("search", {"label": limit + "y"}) is None, "a search the card refuses has no end state to meet"
    assert data.apply_action("search", {"label": limit})["ok"] and verify.check(_dw("search", {"label": limit})) is True


def test_a_pick_by_voice_says_it_opens_on_his_tap_and_the_card_carries_the_button(data, monkeypatch):
    """A browser opens a window only inside a tap: asked by voice, `pick` never claims the picker opened."""
    monkeypatch.setattr(data, "_svc", lambda: _Svc(items=_ITEMS))
    out = data.apply_action("pick", {})
    assert out["ok"] is True and out["opens"] == "on_tap" and "taps" in out["detail"]
    assert data.view_data()["picker_url"] == "https://photos.google.com/picker/s1"
    monkeypatch.setattr(data, "_svc", lambda: _Svc(items=_ITEMS, pick={"ok": True, "picker_uri": "javascript:x"}))
    data.apply_action("pick", {})
    assert data.view_data()["picker_url"] == "", "only an https address becomes a link on the card"


def test_a_v1_filter_is_read_as_its_label_and_days(data):
    from widgets import store
    store.save("fotos", {"active_filter": {"date_from": "2025-01-01", "date_to": "2025-12-31", "label": "Marruecos",
                                           "query": "fotos de Marruecos el año pasado"}, "items": []})
    view = data.view_data()
    assert view["filter_key"] == "2025-01-01|2025-12-31|Marruecos" and view["query"] == "Marruecos"
    assert data.view_data() == view, "a second read is the same"
