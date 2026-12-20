"""Background listening and export. A superseded operation cannot claim a newer draft."""
import asyncio

from nucleo import runtime_ids

from .. import store
from . import audio, data


def _checkpoint(job, book, chapter, track=None, error=""):
    with store.mutating(data.WIDGET_ID):
        db = data._load()
        if db["job"].get("id") != job["id"]:
            return False
        current = data._book(db, book["id"])
        now = next((c for c in current["chapters"] if c["id"] == chapter["id"]), {})
        if current.get("revision") != book.get("revision") or now.get("revision") != chapter.get("revision"):
            error = "Draft changed"
        if error:
            db["job"].update(status="error", error=error, code=error)
        else:
            current.setdefault("tracks", {})[chapter["id"]] = track
            db["job"]["remaining"] -= 1
            if not db["job"]["remaining"]:
                db["job"]["status"] = "ready"
        try:
            data._save(db)
        except OSError as exc:
            data._failed_job[job["id"]] = data.storage_error(exc)
            return False
        return not error


async def mix(job, book, rows):
    """Checkpoint each chapter before paying for the next one."""
    seat, chapter = job["provider"], rows[0]
    try:
        roles = [line for c in book["chapters"] for line in c["lines"]]
        cast = audio.cast_for(roles, book["lang"], book["cast"], book["music"], seat)
        for chapter in rows:
            title = book["title"] + " - " + chapter["title"]
            track = await audio.render(chapter["lines"], book["lang"], cast, book["music"], title=title, seat=seat)
            if not _checkpoint(job, book, chapter, track):
                return
    except asyncio.CancelledError:
        _checkpoint(job, book, chapter, error="Interrupted")
        raise
    except Exception as exc:
        # Never put provider payloads (which can include private prose) on the face.
        disk = isinstance(exc, OSError) and not isinstance(exc, TimeoutError)
        error = data.storage_error(exc) if disk else type(exc).__name__
        _checkpoint(job, book, chapter, error=error)


def stop(db):
    db["playing"] = False
    if db["reading"].get("on"):
        from nucleo.conversation_host import voice_mouth
        db["reading"]["on"] = False
        voice_mouth.stop()


def check(rows):
    """Whether these chapters can be read live NOW; raises before anything that sounds is touched."""
    if not rows or any(not row["lines"] for row in rows):
        raise ValueError("Write each requested chapter before reading")
    _live()


def _live():
    from nucleo.conversation_host import voice_mouth
    if not voice_mouth.live():
        raise ValueError("No live voice. Use render_audio for a track.")


def read(db, rows, start):
    check(rows)
    stop(db)
    db["reading"] = dict(ids=[c["id"] for c in rows], chapter=rows[0]["id"], at=0)
    return resume(db, start)


def resume(db, start):
    _live()
    token = runtime_ids.request_token()
    db["reading"].update(on=True, token=token)
    start(_walk(token))
    return dict(reading=db["reading"])


def _step(token, outcome):
    with store.mutating(data.WIDGET_ID):
        db = data._load()
        r = db["reading"]
        if not r.get("on") or r["token"] != token:
            return None
        if outcome == "played":
            r["at"] += 1
        if outcome != "played" and outcome != "start":
            r["on"] = False
        text = _passage(data._book(db), r)
        if text is None:
            db["reading"] = {}
        elif r["on"]:
            db["chapter_id"] = r["chapter"]
        store.save(data.WIDGET_ID, db)
        return text if r.get("on") else None


def _passage(book, r):
    """The passage under the cursor — (its chapter, a position INSIDE it) — read from the text as it is now, so an
    edit of another chapter neither repeats nor skips anything; past a chapter's end the cursor moves to the next."""
    chapters = {c["id"]: c for c in book["chapters"]}
    ids = [i for i in r["ids"] if i in chapters]
    r.setdefault("chapter", ids[0] if ids else "")
    while r["chapter"] in ids:
        phrases = [t for line in chapters[r["chapter"]]["lines"] for t in audio._phrases(line["text"])]
        if r["at"] < len(phrases):
            return phrases[r["at"]]
        nxt = ids.index(r["chapter"]) + 1
        r["chapter"], r["at"] = (ids[nxt] if nxt < len(ids) else ""), 0
    return None


async def _walk(token):
    from nucleo.conversation_host import voice_mouth
    outcome = "start"
    while text := _step(token, outcome):
        try:
            outcome = await voice_mouth.passage(text)
        except Exception:
            _step(token, "failed")
            raise
