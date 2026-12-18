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
        chapter = act("write_chapter", {"book_id": bid, "title": title, "lines": [{"text": title}]})["chapter_id"]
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
    result = stories.apply_action("create", {"title": "The lake", "brief": "private"})
    assert result["ok"], result
    bid = result["book_id"]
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
        last = act("write_chapter", {"book_id": bid, "title": title, "lines": [{"text": title}]})["chapter_id"]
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
    monkeypatch.setattr(stories.runtime_ids, "_PROCESS", "new")      # a new process
    assert stories.view_data()["job"]["status"] == "error"
    assert stories.view_data()["progress"]["words"] == 2


def test_book_render_checkpoints_and_reuses_each_chapter(stories, monkeypatch):
    jobs, spoken = [], []
    monkeypatch.setattr(stories, "_start", jobs.append)
    async def render(lines, *args, **kwargs):
        spoken.append(lines[0]["text"])
        return dict(rel=str(len(spoken)), src="/audio", credits={"speech": stories.audio.provider()})
    monkeypatch.setattr(stories.audio, "render", render)
    act = stories.apply_action
    bid = act("create", {"title": "Seasons"})["book_id"]
    for title in ("Spring", "Fall"):
        cid = act("write_chapter", dict(book_id=bid, title=title, lines=[dict(text=title)]))["chapter_id"]
    for expected in (["Spring", "Fall"], ["Spring", "Fall", "Autumn"]):
        assert act("render_audio", dict(book_id=bid))["ok"]
        asyncio.run(jobs.pop())
        assert spoken == expected
        assert len(stories.view_data()["book"]["tracks"]) == 2
        assert act("render_audio", dict(book_id=bid))["job"]["status"] == "ready"
        assert not jobs
        assert act("write_chapter", dict(book_id=bid, chapter_id=cid, replace=True,
                                         lines=[dict(text="Autumn")]))["ok"]


def test_storage_full_preserves_previous_manuscript(stories, monkeypatch, tmp_path):
    import errno
    from widgets import store
    act = stories.apply_action
    bid = act("create", {"title": "Safe"})["book_id"]
    assert act("open_book", {"book_id": bid})["ok"]                   # the hand opens what it made
    def full(*args):
        raise OSError(errno.ENOSPC, "disk full")
    monkeypatch.setattr(store.os, "replace", full)
    result = act("write_chapter", dict(book_id=bid, title="New", lines=[dict(text="Unwritten")]))
    assert not result["ok"] and result["code"] == "out_of_space"
    assert not list(tmp_path.glob("*.tmp"))
    assert stories.view_data()["book"]["chapters"] == []


def test_missing_catalog_is_reported_before_synthesis(stories, monkeypatch):
    monkeypatch.setenv("ZAELAR_TTS", "absent")
    act = stories.apply_action
    bid = act("create", {"title": "No voice"})["book_id"]
    assert act("open_book", {"book_id": bid})["ok"]
    assert stories.view_data()["options"]["error"] == "no_voice_catalog"
    assert act("write_chapter", dict(book_id=bid, lines=[dict(text="Draft")]))["ok"]
    assert act("render_audio", dict(book_id=bid))["code"] == "no_voice_catalog"


def test_hand_actions_accept_host_metadata_and_use_session_language(stories, monkeypatch):
    from i18n import langs
    from widgets.server_api import widget_action
    monkeypatch.setattr(langs, "current_code", lambda: "es")

    async def by_hand(action, **payload):
        response = await widget_action("stories", dict(action=action, payload=payload))
        result = json.loads(response.body)
        assert result["ok"], result
        return result

    bid = asyncio.run(by_hand("create", title="Sunrise"))["book_id"]
    asyncio.run(by_hand("write_chapter", book_id=bid, lines=[dict(text="Daybreak")]))
    asyncio.run(by_hand("open_book", book_id=bid))
    assert stories.view_data()["book"]["lang"] == "es"


def test_full_disk_during_document_export_and_audio_checkpoint(stories, monkeypatch, tmp_path):
    import errno
    from library import paths
    from widgets import store

    monkeypatch.setattr(paths, "root", lambda: tmp_path / "library")
    act = stories.apply_action
    bid = act("create", {"title": "Safe"})["book_id"]
    assert act("write_chapter", dict(book_id=bid, lines=[dict(text="Original")]))["ok"]
    def full(*args):
        raise OSError(errno.ENOSPC, "full")
    with monkeypatch.context() as patch:
        patch.setattr(store.os, "replace", full)
        assert act("export_text", dict(book_id=bid))["code"] == "out_of_space"
        assert not any(p.is_file() for p in paths.root().rglob("*"))
    jobs = []
    monkeypatch.setattr(stories, "_start", jobs.append)
    async def render(*args, **kwargs):
        return {"rel": "complete.wav", "src": "/audio"}
    monkeypatch.setattr(stories.audio, "render", render)
    assert act("render_audio", dict(book_id=bid))["ok"]
    monkeypatch.setattr(store, "save", full)
    asyncio.run(jobs.pop())
    assert act("inspect", dict(book_id=bid))["job"]["code"] == "out_of_space"
    assert stories.view_data()["progress"]["words"] == 1


# The identity class (§20): a book and a chapter are stored objects, minted by `runtime_ids.new_id`; the ids a desk
# already holds (uuid hex, the form before the standard) are opaque — kept byte for byte, read with no prefix asked.
OLD_BOOK, OLD_CHAPTER = "9f0c2d1e4b5a46c8a1e2f3d4c5b6a7e8", "0a1b2c3d4e5f40718293a4b5c6d7e8f9"


def _old_desk(stories):
    db = stories._load()
    db["books"] = [dict(id=OLD_BOOK, title="Old", profile="story", lang="en", brief="", minutes=5, cast={},
                        music="", final=False, scope=OLD_CHAPTER, revision="5d41402abc4b2a76b9719d911017c592",
                        tracks={OLD_CHAPTER: {"rel": "old.wav", "src": "/old"}},
                        chapters=[dict(id=OLD_CHAPTER, title="One", lines=[{"text": "Once.", "speaker": "narrator"}],
                                       notes=[], summary="", question="")])]
    db.update(book_id=OLD_BOOK, chapter_id=OLD_CHAPTER)
    stories._save(db)


def _new_process(stories, monkeypatch):
    monkeypatch.setattr(stories.runtime_ids, "_PROCESS", stories.runtime_ids.process_token() + "x")


def test_a_new_chapter_in_an_old_book_is_minted_and_the_old_one_still_resolves(stories, monkeypatch):
    from nucleo import runtime_ids
    _old_desk(stories)
    act = stories.apply_action
    got = act("write_chapter", {"book_id": OLD_BOOK, "title": "Two", "lines": [{"text": "Twice."}]})
    assert got["ok"] and runtime_ids.kind_of(got["chapter_id"]) == "chp", got
    _new_process(stories, monkeypatch)
    view = stories.view_data()
    assert [c["chapter_id"] for c in view["chapters"]] == [OLD_CHAPTER, got["chapter_id"]]
    old = act("inspect", {"book_id": OLD_BOOK, "chapter_id": OLD_CHAPTER})
    assert old["ok"] and old["track"] == {"rel": "old.wav", "src": "/old"} and old["lines"][0]["text"] == "Once."
    assert act("open_book", {"book_id": OLD_BOOK, "chapter_id": OLD_CHAPTER})["chapter_id"] == OLD_CHAPTER
    assert stories.view_data()["track"] == {"rel": "old.wav", "src": "/old"}
    assert act("inspect", {"book_id": OLD_BOOK, "chapter_id": "2"})["chapter_id"] == got["chapter_id"]


def test_a_new_book_beside_an_old_one_is_minted_and_the_old_book_still_opens(stories, monkeypatch):
    from nucleo import runtime_ids
    _old_desk(stories)
    act = stories.apply_action
    new = act("create", {"title": "Fresh", "outline": ["A", "B"]})
    assert new["ok"] and runtime_ids.kind_of(new["book_id"]) == "bok", new
    chapters = [c["id"] for c in new["progress"]["chapters"]]
    assert len(set(chapters)) == 2 and all(runtime_ids.kind_of(c) == "chp" for c in chapters)
    _new_process(stories, monkeypatch)
    assert [b["book_id"] for b in stories.view_data()["books"]] == [OLD_BOOK, new["book_id"]]
    opened = act("open_book", {"book_id": OLD_BOOK})
    assert opened["ok"] and opened["book_id"] == OLD_BOOK and opened["chapter_id"] == OLD_CHAPTER
    assert stories.view_data()["track"] == {"rel": "old.wav", "src": "/old"}
    assert act("inspect", {"book_id": new["book_id"], "chapter_id": chapters[1]})["chapter_id"] == chapters[1]


def _restart_with_the_same_stamp(stories, monkeypatch):
    """A new process whose boot stamp happens to be the last one's, its counters back at zero: the case a short stamp
    plus a counter could not tell from the process before."""
    rt = stories.runtime_ids
    monkeypatch.setattr(rt, "_BOOT", rt.boot_id())
    monkeypatch.setattr(rt, "_seqs", {})
    monkeypatch.setattr(rt, "_PROCESS", rt.secrets.token_hex(16))


def test_a_restart_with_the_same_stamp_clears_the_session_and_refuses_the_stale_render(stories, monkeypatch):
    rt = stories.runtime_ids
    with monkeypatch.context() as m:                                  # the door itself: no token repeats across it
        earlier = {rt.request_token() for _ in range(3)}
        _restart_with_the_same_stamp(stories, m)
        assert not earlier & {rt.request_token() for _ in range(3)}
    act = stories.apply_action
    bid = act("create", {"title": "Sea"})["book_id"]
    cid = act("write_chapter", {"book_id": bid, "title": "Tide", "lines": [{"text": "Low"}]})["chapter_id"]
    before = stories._load()["books"][0]["chapters"][0]["revision"]
    jobs = []
    monkeypatch.setattr(stories, "_start", jobs.append)
    db = stories._load()
    db.update(playing=True, reading={"ids": ["x"], "at": 0, "on": True, "token": "t"},
              job={"id": "j", "status": "rendering"})
    stories._save(db)
    _restart_with_the_same_stamp(stories, monkeypatch)
    view = stories.view_data()
    assert view["playing"] is False and view["reading"] == {} and view["job"]["status"] == "error", view

    async def render(*args, **kwargs):
        return {"rel": "stale.wav", "src": "/stale"}
    monkeypatch.setattr(stories.audio, "render", render)
    assert act("render_audio", {"book_id": bid})["ok"]              # renders the draft saved before the restart
    assert act("write_chapter", {"book_id": bid, "chapter_id": cid, "lines": [{"text": "High"}]})["ok"]
    assert stories._load()["books"][0]["chapters"][0]["revision"] != before         # the first edit after it is a new revision
    asyncio.run(jobs.pop())
    v = stories.view_data(); assert not v["track"] and v["job"]["status"] == "error", (v["track"], v["job"])
