"""A connected WhatsApp bridge that sends nothing: the routing bench's test double for the messaging channel.

The engine talks to WhatsApp only through the bridge's loopback HTTP API (`connectors/whatsapp/client.py`), and a
bridge already answering `/health` on `WA_BRIDGE_PORT` is reused, never spawned (`bridge_proc._already_up`). So a
sandbox pointed at this server on a free port reads WhatsApp as connected everywhere it reads it, while every
`POST /send` is recorded here and goes nowhere. About a second after an accepted send, the double queues the
outgoing echo the phone would produce (`direction: out` on `GET /messages`), the way the real bridge does in
observe mode. Its push stream (`GET /events`, which the connector listens to since #764) says `open` and then
`messages` whenever something is queued.

Guards: refuses the real bridge's default port, and `assert_isolated` checks the sandbox env before the first order.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

REAL_BRIDGE_PORT = 3111
ECHO_DELAY_S = 1.0
_BRIDGE_JS = Path(__file__).resolve().parents[4] / "connectors" / "whatsapp" / "bridge" / "bridge.js"


def _script_hash() -> str:
    """The hash the real bridge reports, so the engine does not take the double for a stale bridge to retire."""
    try:
        return hashlib.sha256(_BRIDGE_JS.read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


class Double:
    def __init__(self, port: int, contacts: list[dict] | None = None, groups: list[dict] | None = None):
        if int(port) == REAL_BRIDGE_PORT:
            raise RuntimeError("the double never listens on the real bridge's port")
        from connectors.messaging import ingest
        self.me = uuid.uuid4().hex + "@sandbox.invalid"
        self.account = ingest.account_ref("whatsapp", self.me)
        self.port = int(port)
        self.calls: list[dict] = []        # every request, in order
        self.sent: list[dict] = []         # accepted sends
        self._queue: list[dict] = []
        self._lock = threading.Lock()
        self._contacts = contacts or []
        self._groups = list(groups or [])        # [{id: …@g.us, subject}] — groups he is in
        self.left: list[str] = []                # the groups he left through `/group/leave`
        self.deleted: list[str] = []             # the messages of ours deleted for everyone through `/delete`
        self._server = ThreadingHTTPServer(("127.0.0.1", self.port), self._handler())
        self._server.daemon_threads = True       # an open `/events` stream never holds `stop`
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def start(self) -> "Double":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stopped.set()
        self._server.shutdown()
        self._server.server_close()

    def sends_since(self, n: int) -> list[dict]:
        with self._lock:
            return list(self.sent[n:])

    def _echo_later(self, chat_id: str, text: str, mid: str) -> None:
        def push():
            time.sleep(ECHO_DELAY_S)
            ev = {"accountId": self.account, "messageId": mid, "chatId": chat_id, "senderId": "", "senderName": "", "chatName": chat_id.split("@")[0],
                  "isGroup": chat_id.endswith("@g.us"), "body": text, "hasMedia": False, "mediaType": "",
                  "mediaUrls": [], "mentionedIds": [], "timestamp": int(time.time()), "direction": "out",
                  "history": False}
            with self._lock:
                self._queue.append(ev)
        threading.Thread(target=push, daemon=True).start()

    def _handler(self):
        double = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # quiet
                pass

            def _json(self, obj, code=200):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _body(self) -> dict:
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    return json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    return {}

            def do_GET(self):
                path = urlparse(self.path).path
                if path == "/events":                  # the bridge's push stream (#764): `open`, then what queued
                    return self._events()
                with double._lock:
                    double.calls.append({"m": "GET", "path": path, "t": time.time()})
                    if path == "/health":
                        return self._json({"status": "connected", "me": double.me, "queueLength": len(double._queue), "uptime": 1,
                                           "scriptHash": _script_hash(), "qr": None})
                    if path == "/messages":
                        out, double._queue = double._queue, []
                        return self._json(out)
                if path == "/contacts":
                    return self._json({"contacts": double._contacts, "groups": double._groups, "partial": True})
                if path == "/chats":
                    rows = [{"id": g["id"], "isGroup": True, "name": g["subject"], "ts": int(time.time()) - 60 * i}
                            for i, g in enumerate(double._groups)]
                    return self._json({"chats": rows, "complete": True, "known": len(rows)})
                if path in ("/sync", "/reads"):
                    return self._json([])
                if path.startswith("/chat/"):
                    cid = path[len("/chat/"):]
                    return self._json({"name": cid.split("@")[0], "isGroup": cid.endswith("@g.us"), "participants": []})
                return self._json({"error": "not found"}, 404)

            def _events(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                try:
                    self.wfile.write(b"data: open\n\n")
                    while not double._stopped.wait(1.0):
                        with double._lock:
                            line = b"data: messages\n\n" if double._queue else b": quiet\n\n"
                        self.wfile.write(line)
                        self.wfile.flush()
                except OSError:                         # the connector closed its end
                    return

            def do_POST(self):
                path = urlparse(self.path).path
                body = self._body()
                with double._lock:
                    double.calls.append({"m": "POST", "path": path, "body": body, "t": time.time()})
                if path in ("/send", "/send-media"):
                    if body.get("accountId") and body["accountId"] != double.account:
                        return self._json({"error": "account_changed"}, 409)
                    chat_id = str(body.get("chatId") or "")
                    text = str(body.get("message") or body.get("caption") or "")
                    if not chat_id or (path == "/send" and not text):
                        return self._json({"error": "chatId and message are required"}, 400)
                    mid = "3EB0" + uuid.uuid4().hex[:16].upper()
                    with double._lock:
                        double.sent.append({"path": path, "chatId": chat_id, "text": text, "messageId": mid,
                                            "t": time.time()})
                    double._echo_later(chat_id, text, mid)
                    return self._json({"success": True, "accountId": double.account, "messageId": mid, "messageIds": [mid]})
                if path == "/mark-read":
                    return self._json({"success": True, "marked": len(body.get("keys") or [])})
                if path == "/delete":                    # one of OUR messages, deleted for everyone
                    mid = str(body.get("messageId") or "")
                    if not any(s["messageId"] == mid for s in double.sent):
                        return self._json({"error": "no such message of ours"}, 500)
                    with double._lock:
                        double.deleted.append(mid)
                    return self._json({"success": True, "deleted": mid})
                if path in ("/mark-unread", "/typing", "/edit"):
                    return self._json({"success": True})
                if path == "/history":
                    return self._json({"available": False, "requested": 0})
                if path == "/group":
                    return self._json({"id": uuid.uuid4().hex[:18] + "@g.us", "subject": body.get("subject") or ""})
                if path == "/group/leave":
                    gid = str(body.get("chatId") or "")
                    if not gid.endswith("@g.us"):
                        return self._json({"error": "chatId must be a group id (…@g.us)"}, 400)
                    with double._lock:
                        double.left.append(gid)
                        double._groups = [g for g in double._groups if g["id"] != gid]
                    return self._json({"left": True, "deleted": True})
                return self._json({"error": "not found"}, 404)

        return H


def env_for(double: Double, workspace: Path) -> dict:
    """The sandbox env that turns WhatsApp on against the double (the sandbox already isolates the session dir)."""
    return {"WA_ENABLED": "1", "WA_BRIDGE_PORT": str(double.port),
            "WA_SESSION_DIR": str(workspace / "connectors" / "whatsapp-session")}


def assert_isolated(env: dict, workspace: Path, double: Double) -> None:
    """Before the first order: the engine's bridge is the double, never the real one, and its session is the sandbox's."""
    port = int(env.get("WA_BRIDGE_PORT") or 0)
    assert port == double.port and port != REAL_BRIDGE_PORT, f"bridge port {port} is not the double's"
    sess = Path(env.get("WA_SESSION_DIR") or "").resolve()
    assert str(sess).startswith(str(workspace.resolve()) + "/"), f"session dir {sess} is outside the sandbox"
    assert any(c["path"] == "/health" for c in double.calls), "the engine never asked the double for /health"
