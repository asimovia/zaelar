"""widgets/voice_note.py — a recording turned into the voice-note format a platform declares (V2-955 M4b).

A browser records webm/opus (Chrome) or mp4 (Safari); WhatsApp and Telegram only draw a voice note for OGG/Opus.
The upload door (`widgets/uploads.py`) calls `convert` ONLY when a card asked for it on that upload (the recorder does, an attached mp3
never does) and its manifest allows it (`"uploads": {"voice_note": true}`). The target is read from the platform's
declared ability (`connectors/catalog/<p>.json` → `abilities.voice_note`), never written here.

ffmpeg runs as its own process with an argument list (no shell), `-nostdin`, local files only, OUR temp path in and
a name WE chose out — nothing from the upload's filename or type reaches the command — with a timeout and a size
and duration cap, awaited without blocking the loop. Any failure, or no ffmpeg on this host, returns None: the
original stays and leaves as plain audio, and the card tells him. The temp output is removed on every path.
"""
from __future__ import annotations

import asyncio
import logging
import os
import secrets
import shutil
ID_PREFIXES = {"up_": "legacy: a voice note, in the form of an upload"}  # its ids' kinds (runtime_ids)

logger = logging.getLogger("zaelar.widgets.voice_note")

#: Declared format → (extension, ffmpeg output arguments). A format a platform declares and this table lacks is
#: not converted (plain audio), never guessed.
FORMATS = {
    "ogg/opus": (".ogg", ["-c:a", "libopus", "-b:a", "32k", "-ac", "1", "-ar", "48000", "-application", "voip",
                          "-f", "ogg"]),
}
MAX_IN_BYTES = 16 * 1024 * 1024        # a recording larger than this is not a voice note
MAX_SECONDS = 15 * 60                   # the longest note kept; longer audio is cut at this length
TIMEOUT_S = 30.0


def target(platform: str) -> str:
    """The voice-note format `platform` declares, or ""."""
    from widgets.messages import abilities
    return str(abilities.of(platform).get("voice_note") or "")


def _remove(path: str) -> None:
    """Remove a temp file of ours; one already gone is nothing to do, one that will not go is said."""
    if not os.path.exists(path):
        return
    try:
        os.remove(path)
    except OSError as e:
        logger.warning(f"voice note: a temp file stayed behind: {type(e).__name__}")


async def convert(src: str, platform: str) -> str | None:
    """Convert `src` (our own saved upload) into `platform`'s voice-note format, next to it. Returns the new file's
    path — and removes the original — or None, with the original untouched."""
    spec = FORMATS.get(target(platform))
    if not spec:
        logger.info(f"voice note for {platform!r} left as audio: no format declared")
        return None
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        logger.info(f"voice note for {platform!r} left as audio: no ffmpeg on this host")
        return None
    try:
        if os.path.getsize(src) > MAX_IN_BYTES:
            return None
    except OSError as e:
        logger.warning(f"voice note: the recording is unreadable: {type(e).__name__}")
        return None
    ext, out_args = spec
    folder = os.path.dirname(src)
    out = os.path.join(folder, f"up_{secrets.token_hex(6)}_voice-note{ext}")
    tmp = out + ".part"
    args = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-protocol_whitelist", "file",
            "-i", "file:" + src, "-t", str(MAX_SECONDS), "-vn", "-sn", "-dn", *out_args, "-y", "file:" + tmp]
    try:
        proc = await asyncio.create_subprocess_exec(*args, stdin=asyncio.subprocess.DEVNULL,
                                                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    except OSError as e:
        logger.warning(f"voice note: ffmpeg could not start: {e!r}")
        return None
    try:
        try:
            _out, err = await asyncio.wait_for(proc.communicate(), TIMEOUT_S)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            logger.warning(f"voice note: ffmpeg took over {TIMEOUT_S:.0f} s; left as audio")
            return None
        if proc.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
            logger.warning(f"voice note: ffmpeg failed ({proc.returncode}): {(err or b'')[-300:]!r}")
            return None
        os.replace(tmp, out)
        _remove(src)
        return out
    finally:
        _remove(tmp)
