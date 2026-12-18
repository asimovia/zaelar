"""The bench's voice process: what the body hears from it and what the body says through it, both on the real lanes.

  · `FakeVoice` serves the doors a voice process serves the body (`voice/engine/pipeline/child.py`): `/voice/say`
    answers its speech id at once and `done` when the line has «sounded» (`MS_PER_CHAR` per character, a TTS's pace,
    cut short by a `cut`), with `spoken_chars` as what played. Every line is recorded with when it began and ended,
    and its start and end go to the body as `playback` facts, the way the device's own playback reaches the ear.
  · `Ear` posts the session's facts to the body's `/api/voice/child/events`, numbered (`boot`, `seq`) like the body
    link (`voice/engine/pipeline/body_link.py`). His words are a provider's turn as Deepgram Flux sends it, built
    into facts by the shipped translation (`ear_feed.from_turninfo`); a hole in the line is the link's `gap` fact; the
    browser's own ear (the wake word's backstop) is its `zaelar-wake` data packet.
Nothing is played and nothing is heard: no audio device is opened.
"""
from __future__ import annotations

import base64
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

STREAM = "holder"            # the voice holder's endpoint (`nucleo/conversation_host/voice_session.ENDPOINT`)
MS_PER_CHAR = 55             # ~ a TTS's pace: a 120-character question sounds for about 6.6 s
WORD_S = 0.32                # how long one of his words lasts in a turn


class FakeVoice:
    def __init__(self, port: int, token: str):
        self.port, self.token, self.ear = int(port), token, None
        self.lines: list[dict] = []          # every line the body said: text, alias, start, end, cut
        self._cut = threading.Event()
        self._lock = threading.Lock()
        self._server = ThreadingHTTPServer(("127.0.0.1", self.port), self._handler())
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def speaking(self) -> dict | None:
        with self._lock:
            return next((ln for ln in reversed(self.lines) if ln["end"] is None), None)

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _say(self, body: dict, write) -> None:
        text = str(body.get("text") or "").strip()
        if body.get("cut"):
            self._cut.set()
            if not text:
                return write({"id": "", "done": True, "stopped": True})
        if not text:
            return write({"id": "", "done": True, "error": "no_text"})
        self._cut.clear()
        line = {"text": text, "alias": str(body.get("alias") or ""), "start": time.time(), "end": None, "cut": False}
        with self._lock:
            self.lines.append(line)
        write({"id": "lk_" + uuid.uuid4().hex[:10]})
        if self.ear is not None:
            self.ear.playback(True)
        cut = self._cut.wait(len(text) * MS_PER_CHAR / 1000)
        line.update(end=time.time(), cut=cut)
        if self.ear is not None:
            self.ear.playback(False)
        played = len(text) if not cut else int(len(text) * (line["end"] - line["start"]) * 1000 / MS_PER_CHAR / len(text))
        write({"done": True, "interrupted": cut, "spoken_chars": min(len(text), played),
               "playout_ms": round((line["end"] - line["start"]) * 1000)})

    def _handler(self):
        voice = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *_a):
                return

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    body = {}
                if self.path.split("?")[0] != "/voice/say":
                    data = json.dumps({"ok": True}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()

                def write(obj):
                    self.wfile.write(json.dumps(obj).encode() + b"\n")
                    self.wfile.flush()
                try:
                    voice._say(body, write)
                except OSError:                 # the body closed the stream
                    return
        return H


class Ear:
    """The voice process's half of the body link, for one boot: every fact numbered, posted in order."""

    def __init__(self, body_url: str, token: str):
        from voice import child_process
        from voice.engine.pipeline import ear_feed
        self.url, self.headers = body_url.rstrip("/") + "/api/voice/child/events", {child_process.HEADER: token}
        self.feed, self.boot, self.seq, self.turn = ear_feed, "bench-" + uuid.uuid4().hex[:8], 0, 0
        self.clock, self.turns = ear_feed.StreamClock(), ear_feed.Turns()
        self._t0, self._lock = time.time(), threading.Lock()

    def post(self, events: list[dict]) -> dict:
        with self._lock:
            out = []
            for ev in events:
                if ev.get("k") == "ear":
                    self.seq += 1
                    ev = {**ev, "seq": self.seq, "boot": self.boot}
                out.append(ev)
            r = httpx.post(self.url, json={"events": out}, headers=self.headers, timeout=15)
        return r.json() if r.status_code < 300 else {"ok": False, "status": r.status_code}

    def started(self, room: str = "bench-room") -> dict:
        return self.post([{"k": "session", "what": "started", "room": room, "job": "bench", "conv": True,
                           "conv_by": "voice", "conv_why": ""}])

    def playback(self, speaking: bool) -> None:
        try:
            self.post([{"k": "ear", **self.feed.playback(STREAM, speaking, int(time.time() * 1000))}])
        except httpx.HTTPError:
            pass

    def gap(self) -> dict:
        return self.post([{"k": "ear", "t": "gap", "streams": [STREAM], "covers": [self.seq + 1, self.seq + 1],
                           "t_ms": int(time.time() * 1000)}])

    def say(self, text: str, *, gap_after: int | None = None, end: bool = True) -> list[dict]:
        """His words as one provider turn, word by word in real time: `Update`s, then `EndOfTurn` (unless `end` is
        False: the turn never closes). `gap_after`: after that many words the line drops (a `gap` fact) and the rest
        is never heard."""
        self.turn += 1
        words, said = text.split(), []
        start = time.time() - self._t0
        for i, w in enumerate(words):
            if gap_after is not None and i == gap_after:
                self.gap()
                return said
            at = time.time() - self._t0
            said.append({"word": w, "start": at, "end": at + WORD_S * 0.9, "confidence": 0.95})
            time.sleep(WORD_S)
            last = i == len(words) - 1
            event = "EndOfTurn" if last and end else ("StartOfTurn" if i == 0 else "Update")
            msg = {"event": event, "turn_index": self.turn, "audio_window_start": start,
                   "audio_window_end": time.time() - self._t0, "words": said, "end_of_turn_confidence": 0.9}
            facts = self.feed.from_turninfo(msg, stream=STREAM, clock=self.clock, turns=self.turns,
                                            terminal=last and text.rstrip()[-1:] in ".?!")
            self.post([{"k": "ear", **f} for f in facts])
        return said

    def local_phrase(self, text: str) -> dict:
        """The browser's own ear heard his phrase (the wake word's backstop, `zaelar-wake` `final`, the tap open)."""
        data = base64.b64encode(json.dumps({"phase": "final", "text": text, "parked": False}).encode()).decode()
        return self.post([{"k": "data", "topic": "zaelar-wake", "data": data}])
