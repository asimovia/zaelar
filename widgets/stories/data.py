"""One private writing desk. Only titles and profiles enter the agent's record index."""
from __future__ import annotations

import asyncio
import errno
import threading

from nucleo import runtime_ids

from .. import store
from . import audio, writing
from . import listening

WIDGET_ID = "stories"
_failed_job = {}


def _load():
    db = store.load(WIDGET_ID, dict(books=[], book_id="", chapter_id="", playing=False,
                                   seq=0, rev=0, job={}, reading={}, saved_rel=""), version=1)
    if db["job"].get("id") in _failed_job:
        code = _failed_job[db["job"]["id"]]
        db["job"].update(status="error", error=code, code=code)
    if db.get("session") != runtime_ids.process_token():      # a new process: nothing is playing or being read
        db.update(session=runtime_ids.process_token(), playing=False, reading={})
        if db["job"].get("status") == "rendering":
            db["job"] = dict(status="error", error="Interrupted")
    return db


def _book(db, key=None):
    key = db["book_id"] if key is None else key
    for book in db["books"]:
        if book["id"] == key:
            return book
    raise ValueError("Choose a book_id from books")


def _chapters(book, key):
    if not key:
        return book["chapters"]
    for i, chapter in enumerate(book["chapters"], 1):
        if str(key) in (chapter["id"], str(i)):
            return [chapter]
    raise ValueError("Choose a chapter_id in this book")


def _track(book):
    return book.get("tracks", {}).get(book.get("scope", ""), {})


def view_data(q=""):
    db = _load()
    book = _book(db) if db["book_id"] else {}
    books = [dict(book_id=b["id"], id=b["id"], title=b["title"], profile=b["profile"]) for b in db["books"]]
    return dict(books=books, profiles=writing.PROFILES, book=book,
                chapters=[dict(chapter_id=c["id"], title=c["title"]) for c in book.get("chapters", [])],
                progress=writing.progress(book) if book else {}, track=_track(book),
                options=audio.options(book["lang"]) if book else {},
                **{k: db[k] for k in ("book_id", "chapter_id", "job", "playing", "reading", "seq", "rev", "saved_rel")})


def ref_index():
    view = view_data()
    return [dict(id=row[field], field=field, label=row["title"], no=i)
            for field, rows in (("book_id", view["books"]), ("chapter_id", view["chapters"]))
            for i, row in enumerate(rows, 1)]


def prompt_digest():
    v = view_data()
    progress = v["progress"]
    return (f"Books (first 12): {v['books'][:12]}. Open: {v['book_id']}, chapter {v['chapter_id']}. "
            f"Words {progress.get('words', 0)}/{progress.get('target_words', 0)}. Next: {progress.get('next_chapter', '')}. "
            f"Audio: {v['job'].get('status', '')}.")[:1200]


def _select(db, book, chapter=""):
    if db["book_id"] != book["id"]:
        listening.stop(db)
        db.update(reading={}, saved_rel="")
    if book.get("scope") != chapter:
        db["playing"] = False
        book["scope"] = chapter
    db.update(book_id=book["id"], chapter_id=chapter)
    return _saved(book, chapter)


def _saved(book, chapter):
    """What a write answers: the ids, the progress and the plan. Saving never opens: the screen is his (`open_book`)."""
    return dict(book_id=book["id"], chapter_id=chapter, progress=writing.progress(book),
                plan=writing.PROFILES[book["profile"]])


def _invalidate(db, book, chapter):
    """An edit makes stale only what came from that chapter: its track and its render (its own revision), and the
    live reading or the track of it on the open book. What sounds from another book or chapter goes on."""
    book.get("tracks", {}).pop(chapter["id"], None)
    chapter["revision"] = runtime_ids.request_token()
    if db["book_id"] != book["id"]:
        return
    if db["reading"].get("chapter") == chapter["id"]:  # the chapter under the reading's cursor; another goes on
        listening.stop(db)
        db["reading"] = {}
    elif book.get("scope") == chapter["id"]:
        db["playing"] = False
    db["saved_rel"] = ""


def _a_create(db, p):
    book = writing.create(**p, taken={b["id"] for b in db["books"]})
    db["books"].append(book)
    return _saved(book, writing.progress(book)["next_chapter"])


def _a_open_book(db, p):
    book = _book(db, p.get("book_id"))
    key = p.get("chapter_id") or writing.progress(book)["next_chapter"]
    chapters = _chapters(book, key)
    return _select(db, book, chapters[0]["id"] if chapters else "")


def _a_write_chapter(db, p):
    book = _book(db, p.pop("book_id"))
    key = p.pop("chapter_id", None)
    if key is not None and not any(c["id"] == key for c in book["chapters"]):
        raise ValueError("Use a chapter_id from this book")
    chapter = writing.update(book, chapter=key, **p)
    if p.get("lines") or p.get("title"):
        _invalidate(db, book, chapter)
    return _saved(book, chapter["id"])


def _a_inspect(db, p):
    book = _book(db, p.get("book_id"))
    rows = _chapters(book, p.get("chapter_id"))
    start = max(0, int(p.get("offset", 0)))
    chapter = rows[0] if rows else {}
    tracks = book.get("tracks", {})
    return dict(job=db["job"], track=tracks.get(chapter.get("id"), {}), tracks=tracks,
                brief=book["brief"], progress=writing.progress(book), chapter_id=chapter.get("id"),
                notes=chapter.get("notes", []), lines=chapter.get("lines", [])[start:start+12],
                total_lines=len(chapter.get("lines", [])), options=audio.options(book["lang"]))


def _a_export_text(db, p):
    from library import index
    book = _book(db, p.get("book_id"))
    rows = _chapters(book, p.get("chapter_id"))
    if not any(c["lines"] for c in rows):
        raise ValueError("Write the text first")
    parts = ["# " + book["title"]]
    for c in rows:
        parts.append("## " + c["title"])
        parts.extend(line["text"] for line in c["lines"])
    result = index.save_text(book["title"] + ".md", "\n\n".join(parts))
    if result.get("errno") == errno.ENOSPC:
        raise OSError(errno.ENOSPC, "out_of_space")
    if result["ok"]:
        db["saved_rel"] = result["rel"]
    return result


def _a_configure_audio(db, p):
    book = _book(db, p["book_id"])
    opts = audio.options(book["lang"])
    cast, music = p.get("cast", book["cast"]), p.get("music", book["music"])
    if not isinstance(cast, dict) or any(v not in opts["voices"] for v in cast.values()):
        raise ValueError("Use a role to voice mapping from options.voices")
    if music != "" and music not in opts["music"]:
        raise ValueError("Choose from options.music")
    if (cast, music) != (book["cast"], book["music"]):
        if db["book_id"] == book["id"]:
            db["playing"] = False                       # its tracks are gone; a live reading is the voice's, not theirs
        book.update(cast=cast, music=music, tracks={}, revision=runtime_ids.request_token())
    return _saved(book, db["chapter_id"] if db["book_id"] == book["id"] else "")


def _start(coro):
    try:
        asyncio.get_running_loop().create_task(coro)
    except RuntimeError:
        threading.Thread(target=asyncio.run, args=(coro,), daemon=True, name="stories").start()


def _a_render_audio(db, p):
    if db["job"].get("status") == "rendering":
        raise ValueError("Audio already rendering")
    book = _book(db, p["book_id"])
    rows = _chapters(book, p.get("chapter_id"))
    if not rows or any(not c["lines"] for c in rows):
        raise ValueError("Write each selected chapter before rendering")
    opts = audio.options(book["lang"])
    if opts["error"]:
        return dict(ok=False, error=opts["error"], code=opts["error"], provider=opts["provider"])
    listening.stop(db)
    _select(db, book, rows[0]["id"])
    seat = opts["provider"]
    pending = [row for row in rows if book.get("tracks", {}).get(row["id"], {}).get("credits", {}).get("speech") != seat]
    job = dict(id=runtime_ids.request_token(), book_id=book["id"], provider=seat, chapters=[c["id"] for c in rows],
               remaining=len(pending), status="rendering" if pending else "ready")
    db["job"] = job
    if pending:
        _save(db)
        _failed_job.clear()
        _start(listening.mix(job, book, pending))
    return dict(job=job, track=_track(book))


def _a_read(db, p):
    book = _book(db, p.get("book_id"))
    rows = _chapters(book, p.get("chapter_id"))
    listening.check(rows)                               # a read that cannot start leaves what sounds alone
    _select(db, book, rows[0]["id"])
    return listening.read(db, rows, _start)


def _a_play(db, p):
    if not _track(_book(db)):
        raise ValueError("Render the selected text first")
    listening.stop(db)
    db.update(reading={}, playing=True, seq=db["seq"]+1)
    return {}


def _a_pause(db, p):
    listening.stop(db)
    return {}


def _a_resume(db, p):
    if db["reading"].get("on"):
        return {}
    if db["reading"]:
        return listening.resume(db, _start)
    if not _track(_book(db)):
        raise ValueError("No track to resume")
    db["playing"] = True
    return {}


def _a_ended(db, p):
    if p.get("seq") == db["seq"]:
        db["playing"] = False
    return {}


ACTIONS = {name[3:]: fn for name, fn in list(globals().items()) if name.startswith("_a_")}


def _save(db):
    db["rev"] += 1
    store.save(WIDGET_ID, db)


def storage_error(exc):
    return "out_of_space" if exc.errno == errno.ENOSPC else "storage_error"


def apply_action(action, payload=None):
    with store.mutating(WIDGET_ID):
        try:
            db = _load()
            from .. import runtime
            fields = runtime.get(WIDGET_ID)["actions"][action]["payload"]
            result = ACTIONS[action](db, {k: v for k, v in (payload or {}).items() if k in fields})
            if action != "inspect" and result.get("ok", True) and not result.get("job", {}).get("remaining"):
                _save(db)
            return {"ok": True, **result}
        except OSError as exc:
            return dict(ok=False, code=storage_error(exc), error=storage_error(exc))
        except (KeyError, ValueError, TypeError) as exc:
            return {"ok": False, "error": str(exc)}
