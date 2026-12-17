"""Explore the web/map boundary using the conversation sandbox. A probe, never a voice acceptance test.

    ./.venv/bin/python -m tests.conversation.benchmarks.widget_routes --lang es
"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from dotenv import dotenv_values

from config import models
from nucleo.llm.provider_chain import table_chain
from nucleo.workers.providers import _known_from_table

from tests.conversation.e2e import sandbox
from tests.conversation.e2e.pick_suite import Sandbox, _payload, widget_acts
from tests.platform import sandbox_engine

CASES = (
    ("site", "Abre https://example.org", "Open https://example.org"),
    ("search", "Busca telescopios en la web", "Search the web for telescopes"),
    ("video", "Pon un vídeo de eclipses en YouTube", "Play a YouTube video about eclipses"),
    ("place", "Llévame a la Torre Eiffel", "Drive me to the Eiffel Tower"),
    ("weather", "¿Qué tiempo hará mañana en Lisboa?", "Weather in Lisbon tomorrow"),
    ("link", "Guíame hasta aquí", "Give me directions here"),
)
PIN = "https://www.google.com/maps/search/?api=1&query=48.8584,2.2945"


def boot(lang, workspace):
    """Use the shipped ladders in their declared order and lend only model keys, in memory."""
    voice, worker = table_chain(), _known_from_table()
    fast = {k: voice[0][k] for k in ("provider", "base_url", "model")}
    agent = {"provider": "claude_code", "model": worker[0]["model"], "base_url": worker[0]["base_url"]}
    config = {"fast": {**fast, "providers": voice}, "code_agent": {**agent, "providers": worker}}
    store = sandbox_engine._main_checkout() / "credentials" / "zaelar.env"
    names = {row.get("key_env") for service in models.services()
             for row in [models.lead(service), *models.rungs(service)] if row}
    keys = {k: v for k, v in dotenv_values(store).items() if k in names and v}
    # The default sandbox copies a legacy credential file into the temporary workspace.
    with patch.dict(sandbox.V2, config), patch.object(sandbox_engine, "lend_credentials", return_value=None):
        return sandbox.boot(lang, workspace=workspace, extra_env=keys)


def turn_events(client, since):
    """Include child tasks and canvas events outside the intervention's own trace on this fresh engine."""
    cursor = 0
    while True:
        page = client._req("GET", f"/api/observability/events?since_id={cursor}")
        for event in page["events"]:
            if event["ts_ms"] >= since:
                yield event
        if not page["more"]:
            break
        cursor = page["last_id"]


def explore(lang: str) -> int:
    unavailable = 0
    for label, es, en in CASES:
        # Fresh state per request. A previous widget on screen would affect the next choice.
        with tempfile.TemporaryDirectory() as tmp:
            server, _ = boot(lang, Path(tmp))
            try:
                client = Sandbox(sandbox.port_of(server))
                text = es if lang == "es" else en
                since = int(time.time() * 1000)
                response = client.say(text + (" " + PIN if label == "link" else ""), f"probe-{lang}-{label}")
                client.settle(45)
                time.sleep(2)
                events = list(turn_events(client, since))
                close = (response.get("conv") or {}).get("close")
                rows = [_payload(e) for e in events]
                if any(str(e.get("reason", "")).startswith("provider:") for e in rows):
                    unavailable += 1
                calls = [e for e in rows if e.get("kind") == "conv_effect" and e.get("label") == "claimed"]
                shown = [c.get("args") or {} for c in calls if c.get("tool") == "show_widget"]
                widgets = [e for e in rows if e.get("kind") == "widget" and e.get("label") in ("action", "show")]
                acts = widget_acts(events)
                queries = [a.get("q") for a in shown if a.get("widget") == "search"]
                queries += [a["payload"].get("q") for a in acts if a["widget"] == "search"]
                queries += [e.get("q") for e in widgets if e.get("id") == "search" and e.get("label") == "show"]
                print(lang, label, close, "actions", [(a["widget"], a["action"], a["status"]) for a in acts],
                      "shown", [a.get("widget") for a in shown], "tools", [c.get("tool") for c in calls],
                      "host", [(e.get("id"), e.get("action", "show")) for e in widgets],
                      "q", json.dumps(queries, ensure_ascii=False), "live", len(client.live()), flush=True)
            finally:
                sandbox_engine.stop_engine(server)
    return 2 if unavailable else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", choices=["es", "en"], required=True)
    raise SystemExit(explore(parser.parse_args().lang))
