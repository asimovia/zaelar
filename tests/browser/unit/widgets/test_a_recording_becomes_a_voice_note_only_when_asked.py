"""The upload door turns a recording into the platform's voice-note format ONLY when the card asks (V2-955 M4b).

A browser records webm/opus or mp4; WhatsApp and Telegram draw a voice note only for OGG/Opus. The recorder's upload
asks (`voice_note=<platform>`), the manifest allows it (`"uploads": {"voice_note": true}`), the target comes from the
platform's declared ability. An mp3 he attaches is never touched. No ffmpeg, a failure or a timeout keep the
original, which leaves as plain audio, and the answer says so. The body goes to disk in chunks and stops at the cap
with nothing left behind — for every card, not only this one. Nothing from the upload's name reaches ffmpeg.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

FFMPEG = shutil.which("ffmpeg")


@pytest.fixture
def door(tmp_path, monkeypatch):
    from widgets import server_api, store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    app = FastAPI()
    app.include_router(server_api.router)
    return TestClient(app), store, server_api


def _webm(tmp_path) -> bytes:
    out = tmp_path / "rec.webm"
    subprocess.run([FFMPEG, "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-c:a", "libopus", str(out)], check=True)
    return out.read_bytes()


def _files(store):
    return sorted(os.listdir(store.data_dir("mensajeria")))


@pytest.mark.skipif(not FFMPEG, reason="no ffmpeg on this host: the fallback is tested below")
def test_the_recorders_upload_leaves_as_ogg_opus_and_the_original_goes(door, tmp_path):
    c, store, _ = door
    r = c.post("/widgets/mensajeria/upload", data={"voice_note": "whatsapp"},
               files={"file": ("nota-de-voz.weba", _webm(tmp_path), "audio/webm")})
    got = r.json()
    assert r.status_code == 200 and got["voice_note"] is True, got
    assert got["name"].endswith("_nota-de-voz.ogg") and got["url"].endswith(got["name"])
    assert _files(store) == [got["name"]], "the original and any partial output are gone"
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0",
                            os.path.join(store.data_dir("mensajeria"), got["name"])], capture_output=True, text=True)
    assert probe.stdout.strip() == "opus"


def test_an_audio_he_attaches_is_never_touched(door, monkeypatch):
    c, store, _ = door
    from widgets import voice_note
    called = []
    monkeypatch.setattr(voice_note, "convert", lambda *a: called.append(a))
    r = c.post("/widgets/mensajeria/upload", files={"file": ("cancion.mp3", b"ID3xx", "audio/mpeg")})
    assert r.status_code == 200 and "voice_note" not in r.json() and not called
    assert r.json()["name"].endswith("_cancion.mp3")


@pytest.mark.parametrize("uploads", [True, {"voice_note": False}, {}])
def test_a_card_whose_manifest_does_not_allow_it_is_not_converted(door, monkeypatch, uploads):
    c, store, server_api = door
    from widgets import voice_note
    monkeypatch.setattr(server_api.runtime, "get", lambda wid: {"uploads": uploads})
    monkeypatch.setattr(voice_note, "convert", lambda *a: pytest.fail("converted without the manifest's permission"))
    r = c.post("/widgets/mensajeria/upload", data={"voice_note": "whatsapp"},
               files={"file": ("n.weba", b"\x1aE\xdf\xa3", "audio/webm")})
    if uploads == {}:
        assert r.status_code == 403, "an empty declaration takes no uploads at all"
    else:
        assert r.status_code == 200 and "voice_note" not in r.json()


def _fake_ffmpeg(tmp_path, body: str) -> str:
    p = tmp_path / "ffmpeg"
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


@pytest.mark.parametrize("why, body", [
    ("no ffmpeg", None),
    ("ffmpeg fails half-way", 'for a; do last="$a"; done; echo partial > "${last#file:}"; exit 1'),
    ("ffmpeg hangs after writing", 'for a; do last="$a"; done; echo partial > "${last#file:}"; sleep 5'),
])
def test_without_a_conversion_the_original_leaves_as_audio_and_nothing_is_left_behind(door, tmp_path, monkeypatch,
                                                                                   why, body):
    c, store, _ = door
    from widgets import voice_note
    monkeypatch.setattr(voice_note, "TIMEOUT_S", 0.5)
    monkeypatch.setattr(voice_note.shutil, "which", lambda n: _fake_ffmpeg(tmp_path, body) if body else None)
    r = c.post("/widgets/mensajeria/upload", data={"voice_note": "telegram"},
               files={"file": ("nota-de-voz.weba", b"\x1aE\xdf\xa3opus", "audio/webm")})
    got = r.json()
    assert r.status_code == 200 and got["voice_note"] is False, (why, got)
    assert got["name"].endswith("_nota-de-voz.weba") and _files(store) == [got["name"]], (why, _files(store))


def test_nothing_from_the_upload_reaches_the_ffmpeg_command(door, tmp_path, monkeypatch):
    c, store, _ = door
    from widgets import voice_note
    seen = []

    async def spy(*args, **kw):
        seen.append(args)
        raise OSError("not started in this test")
    monkeypatch.setattr(voice_note.shutil, "which", lambda n: "/usr/bin/ffmpeg")
    monkeypatch.setattr(voice_note.asyncio, "create_subprocess_exec", spy)
    c.post("/widgets/mensajeria/upload", data={"voice_note": "whatsapp"},
           files={"file": ("-i http:evil;rm -rf ~.weba", b"\x1aE\xdf\xa3", "audio/webm;x=-f")})
    (args,) = seen
    assert "-nostdin" in args and args[args.index("-protocol_whitelist") + 1] == "file"
    joined = " ".join(args)
    assert "evil" not in joined and "rm -rf" not in joined and "x=-f" not in joined, joined
    src, dst = args[args.index("-i") + 1], args[-1]
    assert src.startswith("file:" + store.data_dir("mensajeria")) and dst.endswith("_nota-de-voz.ogg.part")


def test_a_platform_that_declares_no_voice_note_format_is_not_converted(door, monkeypatch):
    c, store, _ = door
    from widgets import voice_note
    monkeypatch.setattr(voice_note.shutil, "which", lambda n: pytest.fail("ffmpeg asked for a platform with no format"))
    r = c.post("/widgets/mensajeria/upload", data={"voice_note": "email"},
               files={"file": ("n.weba", b"\x1aE\xdf\xa3", "audio/webm")})
    assert r.json()["voice_note"] is False


def test_the_voice_note_format_is_what_each_platform_declares():
    from widgets.voice_note import FORMATS, target
    assert target("whatsapp") == target("telegram") == "ogg/opus" and "ogg/opus" in FORMATS


def test_every_cards_upload_stops_at_the_cap_with_nothing_left_and_below_it_behaves_as_before(door, monkeypatch):
    c, store, server_api = door
    from widgets import uploads
    monkeypatch.setattr(uploads, "UPLOAD_MAX_BYTES", 3 * 1024 * 1024)
    monkeypatch.setattr(server_api.runtime, "get", lambda wid: {"uploads": True})     # any card that takes uploads
    r = c.post("/widgets/fotos/upload", files={"file": ("big.mov", b"x" * (3 * 1024 * 1024 + 1), "video/quicktime")})
    assert r.status_code == 413 and not os.listdir(store.data_dir("fotos"))
    r = c.post("/widgets/fotos/upload", files={"file": ("ok.jpg", b"\xff\xd8" * 1000, "image/jpeg")})
    got = r.json()
    assert r.status_code == 200 and got["type"] == "image" and got["size"] == 2000
    assert os.listdir(store.data_dir("fotos")) == [got["name"]]
