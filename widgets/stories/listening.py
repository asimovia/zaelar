"""Background listening and export. A superseded operation cannot claim a newer draft."""
from uuid import uuid4

from .. import store
from . import audio, data


async def mix(job, book, rows):
    lines = [line for c in rows for line in c["lines"]]
    title = book["title"] + (" - " + rows[0]["title"] if job["chapter_id"] else "")
    try:
        roles = [line for c in book["chapters"] for line in c["lines"]]
        cast = audio.cast_for(roles, book["lang"], book["cast"], book["music"])
        track = await audio.render(lines, book["lang"], cast, book["music"], title=title)
    except Exception as exc:
        # Never put provider payloads (which can include private prose) on the face.
        track, error = None, type(exc).__name__
    with store.mutating(data.WIDGET_ID):
        db = data._load()
        if db["job"].get("id") != job["id"]:
            return
        current = data._book(db, book["id"])
        if not track:
            db["job"].update(status="error", error=error)
        elif current.get("revision") != book.get("revision"):
            db["job"].update(status="error", error="Draft changed")
        else:
            current.setdefault("tracks", {})[job["chapter_id"]] = track
            db["job"].update(status="ready")
        store.save(data.WIDGET_ID, db)


def stop(db):
    db["playing"] = False
    if db["reading"].get("on"):
        from nucleo.conversation_host import voice_mouth
        db["reading"]["on"] = False
        voice_mouth.stop()


def read(db, rows, start):
    if not rows or any(not row["lines"] for row in rows):
        raise ValueError("Write each requested chapter before reading")
    stop(db)
    db["reading"] = dict(ids=[c["id"] for c in rows], at=0)
    return resume(db, start)


def resume(db, start):
    from nucleo.conversation_host import voice_mouth
    if not voice_mouth.live():
        raise ValueError("No live voice. Use render_audio for a track.")
    token = uuid4().hex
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
        book = data._book(db)
        passages = [(c["id"], text) for c in book["chapters"] if c["id"] in r["ids"]
                    for line in c["lines"] for text in audio._phrases(line["text"])]
        text = None
        if r["at"] >= len(passages):
            db["reading"] = {}
        elif r["on"]:
            db["chapter_id"], text = passages[r["at"]]
        store.save(data.WIDGET_ID, db)
        return text


async def _walk(token):
    from nucleo.conversation_host import voice_mouth
    outcome = "start"
    while text := _step(token, outcome):
        try:
            outcome = await voice_mouth.passage(text)
        except Exception:
            _step(token, "failed")
            raise
