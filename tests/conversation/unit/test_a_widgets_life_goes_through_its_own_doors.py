"""A widget's life and pictures go through their own doors (node 13.130, INI-078 F2 step 7): building one is no
act of this door (it is a task, `start_task`); deleting or restoring one asks his yes on its row through the one
asker, the question the language pack's own line; a name it opens by goes through `widgets.aliases`; a widget no
manifest declares is never touched."""
from __future__ import annotations

from nucleo.conversation_host import acts_life


def test_delete_and_restore_ask_on_their_row_and_build_is_no_act_of_this_door(monkeypatch):
    from widgets import read as widget_read
    from nucleo.request import consent_ask
    from widgets import lifecycle
    asked = []
    monkeypatch.setattr(widget_read, "resolve", lambda named, text="": "w_notes" if named == "w_my_notes" else None)
    monkeypatch.setattr(lifecycle, "restore_candidates", lambda t: ["w_notes"] if t else [])
    monkeypatch.setattr(consent_ask, "ask_consent", lambda w, k, p, q, **kw: asked.append((w, k, kw.get("kind"))) or
                        ("row1", "a1"))
    assert acts_life.run("delete", {"widget": "w_my_notes"}).data["waits_for"] == "his yes"
    assert acts_life.run("restore", {"widget": "w_my_notes"}).status == "ok"
    assert asked == [("w_notes", "delete", "delete"), ("w_notes", "restore", "restore")]
    assert acts_life.run("delete", {"widget": "w_nothing"}).status == "failed" and len(asked) == 2
    assert acts_life.run("build", {"request": "w_a_tracker"}).status == "rejected"


def test_a_name_a_widget_opens_by_goes_through_its_aliases(monkeypatch):
    from widgets import read as widget_read
    from widgets import aliases
    monkeypatch.setattr(widget_read, "resolve", lambda named, text="": "w_notes")
    monkeypatch.setattr(aliases, "add", lambda w, a: {"ok": True, "added": a})
    got = acts_life.run("alias", {"widget": "w_notes", "alias": "w_jotter"})
    assert got.status == "ok" and got.data == {"widget": "w_notes", "alias": "w_jotter", "added": "w_jotter"}


def test_restore_asks_only_for_a_unique_named_widget(tmp_path, monkeypatch):
    import json
    from widgets import lifecycle, paths
    from nucleo.request import consent_ask
    monkeypatch.setattr(paths, "BUILTIN_ROOT", str(tmp_path))
    monkeypatch.setattr(lifecycle, "restorable_ids", lambda: ["art", "chart"])
    monkeypatch.setattr(lifecycle.runtime, "catalog", lambda: [{"id": "custom", "name": "Art Shop"}])
    asked = []
    monkeypatch.setattr(consent_ask, "ask_consent", lambda w, *a, **k: asked.append(w) or ("row", "ask"))
    for wid, alias in [("art", "café"), ("chart", "graph")]:
        (tmp_path / wid).mkdir()
        (tmp_path / wid / "manifest.json").write_text(json.dumps({"id": wid, "aliases": [alias, "board"]}))
    (tmp_path / "gallery").mkdir()
    (tmp_path / "gallery" / "manifest.json").write_text(json.dumps({"id": "gallery", "name": "Art Gallery"}))

    def restore(name):
        return acts_life.run("restore", {"widget": name})

    for name in ("board", "restore art and chart"):
        result = restore(name)
        assert result.status == "failed" and set(result.data["candidates"]) == {"art", "chart"}
    monkeypatch.setattr(lifecycle, "restorable_ids", lambda: ["art"])
    assert restore("restore art and chart").status == "failed"
    assert restore("restore art shop").status == "failed"
    assert restore("restore art gallery").status == "failed"
    monkeypatch.setattr(lifecycle, "restorable_ids", lambda: ["art", "chart"])
    assert restore("party").status == "failed"
    assert not asked
    for name in ("chart", "restore graph", "restaura el cafe"):
        assert restore(name).status == "ok"
    assert asked == ["chart", "chart", "art"]
