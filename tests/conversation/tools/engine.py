"""A disposable engine, reached over HTTP: what the live suites drive (the sandbox, the scheduled and pick suites) —
say a line on its text channel, reset its conversation, list and cancel its tasks, read a trace's flow, and seed
the fixtures the cases assume (the contacts Rowan and Inworld, three appointments). Never the operator's engine.
"""
from __future__ import annotations

import datetime as dt
import json
import urllib.parse
import urllib.request


class Engine:
    def __init__(self, port: int) -> None:
        self.base = f"http://127.0.0.1:{port}"

    def _req(self, method: str, path: str, body: dict | None = None, timeout: float = 240) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data, {"content-type": "application/json"}, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as fh:
            return json.load(fh)

    def say(self, text: str, session: str) -> dict:
        return self._req("POST", "/api/flash/say", {"text": text, "session": session, "execute": True,
                                                    "ingest": False})

    def reset(self) -> None:
        """A fresh conversation for the next isolated case (a sandbox of the manager; refused elsewhere, and harmless:
        on the old path each conversation already has its own session)."""
        try:
            self._req("POST", "/api/debug/conversation/reset", {}, timeout=30)
        except Exception:  # noqa: BLE001 — not a sandbox of the manager: nothing to reset
            pass

    def tasks(self) -> list[dict]:
        return self._req("GET", "/api/tasks?scope=all", timeout=30).get("tasks") or []

    def cancel(self, task_id: str) -> None:
        try:
            self._req("POST", f"/api/tasks/{urllib.parse.quote(task_id, safe='')}/cancel", {}, timeout=30)
        except Exception:  # noqa: BLE001 — a task that already ended cannot be cancelled; it is recorded anyway
            pass

    def flow(self, trace: str, since_ms: int = 0) -> list[dict]:
        """The engine's flow of `trace`, from `since_ms` on: a case reads its own rows, never an earlier case's under
        the same id."""
        try:
            return self._req("GET", "/api/observability/flow/" + urllib.parse.quote(trace, safe="")
                             + f"?since={int(since_ms)}", timeout=30)["events"]
        except Exception:  # noqa: BLE001
            return []

    def seed(self, lang: str) -> list:
        today = dt.date.today()
        nxt = lambda wd: (today + dt.timedelta(days=(wd - today.weekday()) % 7 or 7)).isoformat()   # noqa: E731
        es = lang == "es"
        out = []
        for name, kind, email in (("Rowan", "person", "rowan@example.com"), ("Inworld", "company", "hello@example.com")):
            out.append(self._req("POST", "/widgets/contactos/action", {"action": "add_contact", "payload": {
                "name": name, "kind": kind, "email": email}}))
        for title, wd, start, end in ((("Dentista", "Dentist")[not es], 3, "16:00", "16:45"),
                                      (("Reunión de equipo", "Team meeting")[not es], 1, "10:00", "11:00"),
                                      (("Cena con Rowan", "Dinner with Rowan")[not es], 4, "21:00", "23:00")):
            out.append(self._req("POST", "/widgets/agenda/action", {"action": "add_meeting", "payload": {
                "title": title, "date": nxt(wd), "startTime": start, "endTime": end}}))
        return out
