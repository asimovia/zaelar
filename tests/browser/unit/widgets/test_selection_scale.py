"""`GET /widgets` returns a compact INDEX, not the full manifests, and the state never swallows the whole catalog."""
import json

import pytest

from widgets import runtime


# ── The endpoint returns an index, not manifests ──────────────────────────────────────────────────────────
def test_widgets_index_is_much_smaller_than_full_manifests():
    from widgets import server_api
    cat = runtime.catalog()
    if not cat:
        pytest.skip("sin catálogo real en este entorno")
    full = len(json.dumps(cat, ensure_ascii=False))
    idx = len(json.dumps([server_api._index_row(w) for w in cat], ensure_ascii=False))
    assert idx * 3 < full, f"el índice no está comprimiendo nada (índice {idx} vs manifests {full})"


def test_index_row_keeps_identity_and_drops_payload_schemas():
    from widgets import server_api
    row = server_api._index_row({"id": "x", "title": "X", "name": "equis", "aliases": ["equis", "ex"],
                                 "whenToUse": "P" * 500, "actions": {"a": {"payload": {"k": 1}}},
                                 "usage": "prosa larga"})
    assert row["id"] == "x" and row["name"] == "equis" and "ex" in row["aliases"]
    assert "actions" not in row and "usage" not in row          # load on demand: /widgets/{id}/manifest
    assert len(row["whenToUse"]) <= server_api._INDEX_PURPOSE_MAX


# ── The state never swallows the entire catalog ─────────────────────────────────────────────────────────────
def test_state_widget_registry_is_capped(tmp_path, monkeypatch):
    from memory import state
    monkeypatch.setattr(state, "read", lambda: {})
    written: dict = {}
    monkeypatch.setattr(state, "write", lambda cur: written.update(cur))
    rows = state.set_widget_registry([{"id": f"w{i}", "name": f"n{i}", "aliases": []} for i in range(5000)])
    assert len(rows) == state._REGISTRY_CAP + 1                 # prefix + marker
    assert rows[-1]["_truncated"] is True and rows[-1]["total"] == 5000
