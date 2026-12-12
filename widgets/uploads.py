"""widgets/uploads.py — the card upload door's body (`POST /widgets/{id}/upload`, routed in `widgets/server_api.py`).

A file the operator picked in a card (a photo or a document to send) is saved into THAT widget's data dir, so its
asset route can show it and its actions can name it. The name is generated (`up_<random>_` + the sanitized
original), so nothing about the path comes from the browser. The body is written to disk in chunks and stops AT the
cap (413, nothing left behind) — never held whole in memory.

`voice_note=<platform>` (V2-955 M4b) asks to turn a recording into the voice-note format that platform declares
(`widgets/voice_note.py`); honoured only for a manifest with `"uploads": {"voice_note": true}` and an audio upload,
and the recording is then named by us. The answer says `voice_note: true|false` — false keeps the original, which
leaves as plain audio.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import secrets
ID_PREFIXES = {"upl": "an upload or a voice note", "up_": "legacy: an upload"}  # its ids' kinds (runtime_ids)

UPLOAD_MAX_BYTES = 64 * 1024 * 1024        # a phone video; more than that is not a message attachment
_CHUNK = 1024 * 1024


async def save(wid: str, allowed, file, voice_note: str = "") -> tuple[int, dict]:
    """(status, answer) for `file` sent to card `wid`, whose manifest's `uploads` declaration is `allowed`."""
    from widgets import store as _wstore
    if not allowed:
        return 403, {"error": "this widget does not take uploads"}
    mime = (file.content_type or "").lower()
    kind = ("image" if mime.startswith("image/") else "video" if mime.startswith("video/")
            else "audio" if mime.startswith("audio/") else "document")
    asked = str(voice_note or "").strip().lower()
    convert = bool(asked and re.fullmatch(r"[a-z0-9_-]{1,32}", asked) and isinstance(allowed, dict)
                   and allowed.get("voice_note") and kind == "audio")
    # A recording to convert is named by US (nothing of the upload's name reaches ffmpeg); anything else keeps its
    # sanitized original after the generated prefix.
    base = ("voice-note" + (".m4a" if "mp4" in mime else ".ogg" if "ogg" in mime else ".weba")) if convert else \
        (re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(file.filename or "file"))[-80:].lstrip(".") or "file")
    name = f"up_{secrets.token_hex(6)}_{base}"
    path = os.path.join(_wstore.data_dir(wid), name)
    from widgets import budget as _budget
    if full := _budget.container(wid, _wstore.data_dir(wid), int(getattr(file, "size", 0) or 0)):
        return 413, {"error": full}
    part, size, kept = path + ".part", 0, False
    try:
        with open(part, "wb") as f:
            while chunk := await file.read(_CHUNK):
                size += len(chunk)
                if size > UPLOAD_MAX_BYTES:
                    return 413, {"error": "file too large", "max_bytes": UPLOAD_MAX_BYTES}
                await asyncio.to_thread(f.write, chunk)
        if not size:
            return 400, {"error": "empty file"}
        os.replace(part, path)
        kept = True
    finally:
        if not kept and os.path.exists(part):
            try:
                os.remove(part)
            except OSError as e:
                logging.getLogger("zaelar.widgets.uploads").warning(f"an upload's partial file stayed: {type(e).__name__}")
    out = {"name": name, "url": f"/widgets/{wid}/asset/{name}", "type": kind, "size": size,
           "original": file.filename or base}
    if convert:
        from widgets import voice_note as _vn
        made = await _vn.convert(path, asked)
        if made:
            vname = os.path.basename(made)
            out.update(name=vname, url=f"/widgets/{wid}/asset/{vname}", size=os.path.getsize(made),
                       original="voice-note" + os.path.splitext(vname)[1])
        out["voice_note"] = bool(made)
    return 200, out
