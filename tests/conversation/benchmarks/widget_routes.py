"""Explore the web/map boundary using the conversation sandbox. A probe, never a voice acceptance test.

Exit 0 means the probe took a measurement, never that the product succeeded.

    ./.venv/bin/python -m tests.conversation.benchmarks.widget_routes --lang es --case search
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
from conversation.telemetry import KINDS
from nucleo.circuit import verdict
from nucleo.llm.provider_chain import table_chain
from nucleo.workers.providers import _known_from_table

from tests.conversation.e2e import sandbox
from tests.conversation.e2e.pick_suite import Sandbox, _payload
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


def summary(events):
    """Report only public route labels. Search tuples are (recipient, verdict, row count).
    An answer can have zero rows. A show, a receipt or a finished task proves no search.
    """
    def safe(value, allowed):
        return value if value in allowed else "other"

    widgets = ("map", "navegador", "search", "results", "youtube")
    actions = ("search", "open", "show", "navigate", "directions", "resolve_place", "load", "play",
               "play_result", "queue_search", "present", "progress")
    rows = [_payload(e) for e in events]
    calls = [e for e in rows if e.get("kind") == "conv_effect" and e.get("label") == "claimed"]
    host = [e for e in rows if e.get("kind") == "widget"]
    verdicts = tuple(v.name for v in (verdict.MET, verdict.STARTED, verdict.UNMET, verdict.UNVERIFIABLE))
    effects, handoffs, reads = {}, [], 0
    for row in rows:
        kind, label = row.get("kind"), row.get("label")
        if kind == "conv_effect" and (ref := (row.get("refs") or {}).get("effect")):
            if label == "claimed" and row.get("tool") == "widget_action":
                args = row.get("args") or {}
                effects.setdefault(ref, dict(widget=safe(args.get("widget"), widgets),
                                             action=safe(args.get("action"), actions), status="no_receipt"))
            elif label in ("receipt", "unknown") and ref in effects:
                effects[ref]["status"] = safe(row.get("status", label), ("ok", "failed", "unknown", "rejected", "receipt"))
                if row.get("done") in verdicts:
                    effects[ref]["done"] = row["done"]
        if (kind, label) == ("conv_effect", "read") and row.get("tool") == "web_search":
            if "candidate_id" not in (row.get("args") or {}):
                reads += 1
        if (kind, label) != ("search", "evidence exchange") or row.get("candidate_id"):
            continue  # Detail can return a previous set without running a new search.
        source, target, result = row.get("origin"), row.get("destination"), row.get("result")
        if (source, target) == ("worker", "search") and result in ("invalid", "budget"):
            handoffs.append(("worker", result, 0))
        elif source == "search" and target in ("conversation", "worker"):
            count = row.get("n")
            if result in ("ok", "partial", "empty", "error", "invalid") and type(count) is int and count >= 0:
                handoffs.append((target, result, count))
    return {
        "requested": [safe((e.get("args") or {}).get("widget"), widgets) for e in calls if e.get("tool") == "show_widget"],
        "host_show": [safe(e.get("id"), widgets) for e in host if e.get("label") == "show"],
        "tools": [safe(e.get("tool"), ("show_widget", "widget_action", "start_task", "reopen_task")) for e in calls],
        "actions": list(effects.values()),
        "host": [(safe(e.get("id"), widgets), safe(e.get("action"), actions)) for e in host if e.get("label") == "action"],
        "reads": reads, "search": handoffs,
        "unavailable": any(str(e.get("reason", "")).startswith("provider:") for e in rows),
    }


def explore(lang: str, case: str | None = None) -> int:
    unavailable = 0
    for label, es, en in CASES:
        if case is not None and label != case:
            continue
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
                report = summary(list(turn_events(client, since)))
                close = (response.get("conv") or {}).get("close")
                report["close"] = close if isinstance(close, str) and close in KINDS["conv_close"] else None
                unavailable += report["unavailable"]
                print(json.dumps(dict(lang=lang, case=label, pending=len(client.live()), **report)), flush=True)
            finally:
                sandbox_engine.stop_engine(server)
    return 2 if unavailable else 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", choices=["es", "en"], required=True)
    parser.add_argument("--case", choices=[label for label, _, _ in CASES])
    args = parser.parse_args(argv)
    return explore(args.lang, args.case)


if __name__ == "__main__":
    raise SystemExit(main())
