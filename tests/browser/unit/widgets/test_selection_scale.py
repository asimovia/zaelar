"""Tests for PROGRESSIVE WIDGET SELECTION (V2-085) — the guarantee that the prompt is **O(K), not O(N)**.

The contract defended here, and which must be deliberately broken for these tests to fail:

  1. Expanding the catalog does NOT bloat the turn. A "¿qué hora es?" with 10,000 widgets costs the same as with 100.
  2. Trimming the catalog is NOT amnesia: the widget the operator NAMES is promoted into the prompt even if it is at
     position 9,999 (the `named` layer, via `runtime.rank` — name/alias, V2-082).
  3. OPEN widgets are never trimmed (they are the operator's screen) and take precedence over everything else (V2-078).
  4. When some of the catalog is left out, the prompt SAYS SO — so the model does not deny capabilities that exist or
     invent ids, and knows that `show_widget`/`widget_data` resolve the name against the full catalog.
  5. `GET /widgets` returns a compact INDEX, not the full manifests.
"""
import json

import pytest

from widgets import brief, runtime, selection


def _fake_catalog(n: int) -> list[dict]:
    """N synthetic widgets with distinctive names/aliases (`contador <i>`) and a declared action."""
    return [{"id": f"w{i:05d}", "title": f"Widget número {i}", "name": f"contador {i}",
             "aliases": [f"contador {i}"],
             "whenToUse": f"Cuenta y muestra la métrica número {i} del operador en tiempo real.",
             "actions": {"add": {"desc": "añade", "payload": {"v": 1}}}}
            for i in range(n)]


@pytest.fixture
def catalog(monkeypatch):
    """Install a synthetic catalog of size N, skipping the disk scan and its mtime-based caches."""
    def _install(n: int):
        cat = _fake_catalog(n)
        monkeypatch.setattr(runtime, "_signature", lambda: ("synthetic", n))
        monkeypatch.setitem(runtime._cache, "sig", ("synthetic", n))
        monkeypatch.setitem(runtime._cache, "list", cat)
        monkeypatch.setitem(runtime._index, "sig", None)     # the alias index is rebuilt from this catalog
        return cat
    return _install


# ── 5. The endpoint returns an index, not manifests ──────────────────────────────────────────────────────────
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
