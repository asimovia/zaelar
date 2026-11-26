"""«Add five of them» with rows listed queues the first five: a count is a pick, not a question back (node 2.269)."""
from widgets.youtube import data  # noqa: F401 — the store first: it owns the import order
from widgets.youtube import actions


def test_a_count_queues_the_first_rows_listed(monkeypatch):
    monkeypatch.setattr(actions._d.store, "save", lambda *a, **k: None)
    db = {"search_results": [{"videoId": f"v{i}", "title": f"t{i}"} for i in range(1, 7)], "list": []}
    r = actions._a_add_results("add_results", {"count": 3}, db)
    assert r["ok"] and [it["videoId"] for it in db["list"]] == ["v1", "v2", "v3"]


def test_no_pick_at_all_still_asks_which(monkeypatch):
    monkeypatch.setattr(actions._d.store, "save", lambda *a, **k: None)
    db = {"search_results": [{"videoId": "v1", "title": "t1"}], "list": []}
    assert actions._a_add_results("add_results", {}, db)["error"] == "no_items"
