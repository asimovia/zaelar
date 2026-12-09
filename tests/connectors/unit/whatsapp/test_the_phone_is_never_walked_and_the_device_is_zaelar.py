"""WhatsApp's past arrives ONCE, at pairing — the phone is never walked — and the linked device is named Zaelar.

Reported by the operator (2026-10-23): his phone showed «Finalizó la sincronización · Google Chrome (…)» every few
seconds, under a device name that was not ours. Two defects in one line: every on-demand history request is a
notification on the phone, and the device's name. WhatsApp is now `at_link` (connectors/messaging/history.py): what
the phone sends when the device is paired is archived (bridge GET /sync), and nothing asks it for more on its own.
The device is named «Zaelar», and the bridge names no other project anywhere in its code. WhatsApp records the name
when the device is PAIRED, so a device linked under an older name keeps it until it is linked again.
"""
from __future__ import annotations

import asyncio
import importlib.util
import pathlib
import re

from connectors.messaging import archive, history, ingest

BRIDGE = pathlib.Path("connectors/whatsapp/bridge")


def test_whatsapp_is_never_walked():
    assert history.mode("whatsapp") == "at_link" and not history.walk_enabled("whatsapp")
    assert importlib.util.find_spec("connectors.whatsapp.backfill") is None, "no code left that pages the phone"


def test_the_linked_device_and_the_package_are_zaelar():
    from tests.connectors.bridge_js import module, raw
    assert "browser: [DEVICE_NAME, 'Chrome', '120.0']" in module("link.js")
    assert "DEVICE_NAME = process.env.ZAELAR_DEVICE_NAME || 'Zaelar';" in module("settings.js")
    assert '"name": "zaelar-whatsapp-bridge"' in (BRIDGE / "package.json").read_text(encoding="utf-8")
    ours = raw() + (BRIDGE / "package.json").read_text(encoding="utf-8")
    assert not re.search(r"vendored|upstream|ported from|derived from", ours, re.I), "the bridge cites no origin but itself"
    assert sorted(f.name for f in BRIDGE.iterdir() if f.is_file()) == sorted(
        [f.name for f in BRIDGE.glob("*.js")] + ["package.json", "package-lock.json"]), \
        "nothing in the bridge but its own code and its dependency manifest"


def test_the_pairing_history_goes_to_the_archive_and_nowhere_else(tmp_path, monkeypatch):
    from widgets import store as wstore
    from connectors.whatsapp import client, service
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    archive.reset()
    published = []
    monkeypatch.setattr(ingest, "publish_history", lambda *a, **k: published.append(a))
    monkeypatch.setattr(ingest, "publish_msg", lambda *a, **k: published.append(a))

    async def get_sync():
        import time
        return [{"messageId": "S1", "chatId": "1@s.whatsapp.net", "senderName": "Ana", "body": "hace un mes",
                 "timestamp": time.time() - 30 * 86400, "direction": "in"},
                {"messageId": "S0", "chatId": "1@s.whatsapp.net", "senderName": "Ana", "body": "years ago",
                 "timestamp": 1700000000, "direction": "in"},       # V2-936: past the first import's day bound
                {"messageId": "S2", "chatId": "1@s.whatsapp.net", "body": "sin hora"}]
    monkeypatch.setattr(client, "get_sync", get_sync)
    asyncio.run(service._drain_sync())
    assert archive.count("whatsapp", "1@s.whatsapp.net") == 1, "no time is not «now», and years ago is not the first import"
    assert published == []
    archive.reset()


def test_the_bridge_queues_the_pairing_sync_and_only_answers_on_demand_pages_as_scrollback():
    from tests.connectors.bridge_js import between, module
    handler = between(module("link.js"), "function onHistory(", "\n}\n")
    assert "feed.past.add(" in handler and "if (onDemand) {" in handler
    assert "app.get('/sync'" in module("reads.js")
