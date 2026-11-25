"""One throwaway engine for one circuit: boot, say, read. The isolation is `tests/platform/sandbox_engine`'s.

The engine boots with an EMPTY config, so every seat reads `config/models.default.json` — the shipped table, the
same one a hosted engine reads. Nothing here pins a model. WhatsApp is the loopback double (`wa_double`): the
engine reads it as connected and nothing leaves the process. A bench may start from a copy of an existing engine's
state (`state.py`) instead of an empty one.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2]

#: Final states of a task row.
ENDED = ("done", "failed", "cancelled", "unverified")


class Bench:
    def __init__(self, run_dir: Path, lang: str, contacts: list[dict], groups: list[dict] | None = None,
                 state: Path | None = None):
        self.dir, self.lang, self.contacts, self.groups = Path(run_dir), lang, contacts, groups or []
        self.ws = self.dir / "ws"
        self.state = state                      # a snapshot to start from (`tests/circuits/state.py`), or empty
        self.eng = self.double = None
        self.session = f"circuit-{uuid.uuid4().hex[:6]}"
        self.boot_s = 0.0

    # ------------------------------------------------------------------ life

    def boot(self) -> "Bench":
        import tests.platform.sandbox_engine as se
        from tests.agent_headless.e2e.play_routing import wa_double
        from tests.platform.voice_sandbox import seed_language

        (self.ws / "config").mkdir(parents=True, exist_ok=True)
        seed_language(self.ws, self.lang)
        if self.state and self.double is None:  # the first boot only: a restart keeps what the engine wrote
            from tests.circuits import state
            state.plant(self.state, self.ws)
        if self.double is None:
            self.double = wa_double.Double(se.free_port(), groups=self.groups).start()
        (self.ws / "config" / "connectors.json").write_text(json.dumps({"whatsapp": {"enabled": True}}))
        env = wa_double.env_for(self.double, self.ws)
        t0 = time.time()
        self.eng = se.spawn_engine(workspace=self.ws, port=se.free_port(), log_path=self.ws / "engine.log",
                                   boot_timeout=240, extra_env={"MEMORY_RERANK": "off", **env})
        self.boot_s = round(time.time() - t0, 1)
        wa_double.assert_isolated(env, self.ws, self.double)
        return self

    def seed(self) -> None:
        for c in self.contacts:
            self.eng.post("/widgets/contactos/action", {"action": "add_contact", "payload": c})

    def restart(self) -> None:
        """The same workspace under a new process: what a memory survives is what is on disk."""
        import tests.platform.sandbox_engine as se
        se.stop_engine(self.eng)
        self.session = f"circuit-{uuid.uuid4().hex[:6]}"
        self.boot()

    def stop(self) -> None:
        import tests.platform.sandbox_engine as se
        if self.eng is not None:
            se.stop_engine(self.eng)
        if self.double is not None:
            self.double.stop()
        if self.state:
            from tests.circuits import state
            state.clear(self.ws)

    # ------------------------------------------------------------------ acting

    def say(self, text: str, timeout: float = 180.0) -> dict:
        code, body = self.eng.post("/api/flash/say", {"text": text, "session": self.session}, timeout=timeout)
        body = body if isinstance(body, dict) else {"reply": str(body)}
        return {**body, "http": code}

    def inbound(self, msg: dict) -> None:
        """A WhatsApp message arriving from outside, as the bridge would hand it over."""
        phone = str(msg.get("phone") or "").lstrip("+")
        group = next((g for g in self.groups if g.get("subject") == msg.get("group")), None)
        ev = {"messageId": "3EB0" + uuid.uuid4().hex[:16].upper(),
              "chatId": group["id"] if group else f"{phone}@s.whatsapp.net",
              "senderId": f"{phone}@s.whatsapp.net", "senderName": msg.get("name") or "",
              "chatName": group["subject"] if group else (msg.get("name") or ""),
              "isGroup": bool(group), "body": msg.get("text") or "", "hasMedia": False, "mediaType": "", "mediaUrls": [],
              "mentionedIds": [], "timestamp": int(time.time()), "direction": "in", "history": False}
        with self.double._lock:
            self.double._queue.append(ev)

    # ------------------------------------------------------------------ reading

    @property
    def timeline(self) -> Path:
        return self.ws / "logs" / "timeline-latest.jsonl"

    def mark(self) -> int:
        return self.timeline.stat().st_size if self.timeline.exists() else 0

    def events(self, mark: int = 0) -> list[dict]:
        if not self.timeline.exists():
            return []
        out = []
        with self.timeline.open("rb") as f:
            f.seek(mark if self.timeline.stat().st_size >= mark else 0)
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
        return out

    def widget(self, wid: str):
        return self.eng.get(f"/widgets/{wid}/data")[1]

    def tasks(self) -> list[dict]:
        rows, seen = [], set()
        for scope in ("live", "done"):
            _, body = self.eng.get(f"/api/tasks?scope={scope}&all=1")
            for t in (body or {}).get("tasks") or [] if isinstance(body, dict) else []:
                if t.get("id") not in seen:
                    seen.add(t.get("id"))
                    rows.append(t)
        return rows

    def sent(self) -> list[dict]:
        with self.double._lock:
            return list(self.double.sent)
