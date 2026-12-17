"""Stories crosses the native doors and survives a new session."""
import asyncio
import json
from pathlib import Path

import pytest


@pytest.fixture
def stories(tmp_path, monkeypatch):
    from widgets import store
    from widgets.stories import data
    monkeypatch.setattr(store, "data_dir", lambda wid: str(tmp_path))
    return data


def test_native_contract(stories):
    from widgets import validator
    folder = Path(stories.__file__).parent
    assert validator.static_problem(str(folder), "stories") is None
    manifest = json.loads((folder / "manifest.json").read_text())
    assert set(manifest["actions"]) == set(stories.ACTIONS)
    assert manifest["collections"]["books"]["record"]["text"] == ["title", "profile"]
    assert {k: type(v).__name__ for k, v in stories.view_data().items()} == json.loads(
        (folder / "golden.json").read_text())["view_data_shape"]


def test_resume_the_right_life_and_never_export_private_notes(stories, monkeypatch):
    act = stories.apply_action
    first = act("create", {"title": "Roots", "profile": "memoir", "outline": ["Beginnings"]})
    bid = first["book_id"]
    chapter = first["progress"]["chapters"][0]["id"]
    payload = {"book_id": bid, "chapter_id": chapter, "notes": "private",
               "lines": [{"text": "My first home."}], "question": "Which room?"}
    assert act("write_chapter", payload)["ok"]
    other = act("create", {"title": "A play"})["book_id"]
    assert not act("write_chapter", dict(payload, book_id=other))["ok"]
    assert not act("open_book", {"book_id": "missing"})["ok"]
    assert act("open_book", {"book_id": bid})["progress"]["chapters"][0]["question"] == "Which room?"
    assert stories.view_data()["book"]["chapters"][0]["notes"] == ["private"]
    from library import index
    saved = []
    monkeypatch.setattr(index, "save_text", lambda name, text: saved.append(text) or {"ok": True, "rel": name})
    assert act("export_text", {"book_id": bid})["ok"]
    assert "private" not in saved[0] and "My first home." in saved[0]


def test_audio_follows_the_selected_scope_and_edit_invalidates_it(stories, monkeypatch):
    act = stories.apply_action
    bid = act("create", {"title": "Two"})["book_id"]
    for title in ("Dawn", "Dusk"):
        assert act("write_chapter", {"book_id": bid, "title": title, "lines": [{"text": title}]})["ok"]
    chapter = stories.view_data()["chapter_id"]
    jobs = []
    monkeypatch.setattr(stories, "_start", jobs.append)
    async def render(lines, *args, **kwargs):
        assert [row["text"] for row in lines] == ["Dusk"]
        return {"rel": "track.wav", "src": "/track"}
    monkeypatch.setattr(stories.audio, "render", render)
    assert act("render_audio", {"book_id": bid, "chapter_id": chapter})["ok"]
    asyncio.run(jobs.pop())
    assert stories.view_data()["track"]["rel"] == "track.wav"
    assert act("play")["ok"]
    assert act("pause")["ok"]
    assert act("resume")["ok"]
    assert act("write_chapter", {"book_id": bid, "chapter_id": chapter, "lines": [{"text": "Night"}]})["ok"]
    assert not act("play")["ok"]


def test_discovery_and_memory_use_the_real_catalog(stories):
    from widgets import runtime, refs, contract
    from nucleo.memory_agent import records
    assert runtime.get("stories")["origin"] == "builtin"
    bid = stories.apply_action("create", {"title": "The lake", "brief": "private"})["book_id"]
    assert records.declared_with_ids("stories")[0][-1] == "book_id"
    entries = records._entries("stories", "books", records.declared_with_ids("stories")[0][2])
    assert [(e["id"], e["text"]) for e in entries] == [(bid, "The lake · story")]
    p = {"book_id": bid, "title": "Waves", "lines": [{"text": "Blue"}]}
    assert refs.resolve_ids("stories", "write_chapter", p).ok
    assert contract.guard("stories", "write_chapter", p) is None


def test_live_walk_resumes_at_interruption_and_respects_chapter_end(stories, monkeypatch):
    from nucleo.conversation_host import voice_mouth
    jobs, heard = [], []
    monkeypatch.setattr(stories, "_start", jobs.append)
    monkeypatch.setattr(voice_mouth, "live", lambda: True)

    async def passage(text):
        heard.append(text)
        return "cut" if len(heard) == 2 else "played"

    monkeypatch.setattr(voice_mouth, "passage", passage)
    act = stories.apply_action
    bid = act("create", {"title": "Night"})["book_id"]
    for title in ("Stars", "Moon"):
        assert act("write_chapter", {"book_id": bid, "title": title, "lines": [{"text": title}]})["ok"]
    last = stories.view_data()["chapter_id"]
    assert act("read", {"book_id": bid})["ok"]
    asyncio.run(jobs.pop())
    assert heard == ["Stars", "Moon"] and not stories.view_data()["reading"]["on"]
    assert act("resume")["ok"]
    asyncio.run(jobs.pop())
    assert heard == ["Stars", "Moon", "Moon"] and not stories.view_data()["reading"]
    assert act("read", {"book_id": bid, "chapter_id": last})["ok"]
    asyncio.run(jobs.pop())
    assert heard == ["Stars", "Moon", "Moon", "Moon"]


def test_brain_can_write_and_resume_an_outlined_chapter(stories):
    from widgets.server_api import brain_action

    async def work():
        book = await brain_action("stories", "create", {"title": "Clouds", "profile": "child",
                                                       "lang": "es", "outline": ["One", "Two"]})
        assert book["ok"], book
        ids = dict(book_id=book["book_id"], chapter_id=book["chapter_id"])
        draft = await brain_action("stories", "write_chapter", dict(ids, lines=[{"text": "Blue sky"}]))
        assert draft["ok"], draft
        assert draft["progress"]["words"] == 2
        opened = await brain_action("stories", "inspect", ids)
        assert opened["ok"] and opened["lines"][0]["text"] == "Blue sky", opened
    asyncio.run(work())


def test_render_cannot_claim_a_new_revision_or_survive_restart_as_busy(stories, monkeypatch):
    act = stories.apply_action
    bid = act("create", {"title": "Sky"})["book_id"]
    row = act("write_chapter", {"book_id": bid, "title": "Clouds", "lines": [{"text": "Blue"}]})
    jobs = []
    monkeypatch.setattr(stories, "_start", jobs.append)

    async def render(*args, **kwargs):
        return {"rel": "old.wav", "src": "/old"}
    monkeypatch.setattr(stories.audio, "render", render)
    assert act("render_audio", {"book_id": bid})["ok"]
    assert act("write_chapter", {"book_id": bid, "chapter_id": row["chapter_id"],
                                 "lines": [{"text": "Grey"}]})["ok"]
    asyncio.run(jobs.pop())
    assert not stories.view_data()["track"]
    assert stories.view_data()["job"]["status"] == "error"
    assert act("render_audio", {"book_id": bid})["ok"]
    jobs.pop().close()
    monkeypatch.setattr(stories, "_SESSION", "new")
    assert stories.view_data()["job"]["status"] == "error"
    assert stories.view_data()["progress"]["words"] == 2
