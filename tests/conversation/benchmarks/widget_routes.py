"""Explore the web/map boundary using the conversation sandbox. A probe, never a voice acceptance test.

    ./.venv/bin/python -m tests.conversation.benchmarks.widget_routes --lang es
"""
from __future__ import annotations

import argparse
import tempfile
import time
from pathlib import Path

from tests.conversation.e2e import sandbox
from tests.conversation.e2e.pick_suite import Sandbox, _payload, widget_acts
from tests.platform import sandbox_engine

CASES = (
    ("site", "Abre https://example.org", "Open https://example.org"),
    ("search", "Busca telescopios en la web", "Search the web for telescopes"),
    ("video", "Pon un vídeo de eclipses en YouTube", "Play a YouTube video about eclipses"),
    ("place", "Llévame a la Torre Eiffel", "Drive me to the Eiffel Tower"),
    ("link", "Guíame hasta aquí", "Give me directions here"),
)
PIN = "https://www.google.com/maps/search/?api=1&query=48.8584,2.2945"


def explore(lang: str) -> int:
    unavailable = 0
    for label, es, en in CASES:
        # Fresh state per request. A previous widget on screen would affect the next choice.
        with tempfile.TemporaryDirectory() as tmp:
            server, _ = sandbox.boot(lang, workspace=Path(tmp))
            try:
                client = Sandbox(sandbox.port_of(server))
                text = es if lang == "es" else en
                since = int(time.time() * 1000)
                response = client.say(text + (" " + PIN if label == "link" else ""), f"probe-{lang}-{label}")
                client.settle(45)
                time.sleep(2)
                events = client.flow(str(response.get("trace") or ""), since)
                close = (response.get("conv") or {}).get("close")
                failed = any(str(_payload(e).get("reason", "")).startswith("provider:") for e in events)
                if failed:
                    unavailable += 1
                    print(lang, label, "provider unavailable", flush=True)
                    continue
                acts = [(a["widget"], a["action"], a["status"]) for a in widget_acts(events)]
                print(lang, label, close, acts, "live", len(client.live()), "events", len(events), flush=True)
            finally:
                sandbox_engine.stop_engine(server)
    return 2 if unavailable else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", choices=["es", "en"], required=True)
    raise SystemExit(explore(parser.parse_args().lang))
