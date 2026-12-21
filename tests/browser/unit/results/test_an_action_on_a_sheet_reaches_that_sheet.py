"""An instance is attached after validating the declared action payload."""
import asyncio

import widgets
from widgets import server_api


def test_the_instance_travels_as_q_to_the_base_widget(monkeypatch):
    seen = {}

    async def fake(wid, name, payload):
        seen.update(wid=wid, name=name, payload=payload)
        return {"ok": True}

    monkeypatch.setattr(server_api, "_dispatch", fake)
    res = asyncio.run(widgets.dispatch_tag("widget.data", {"id": "results::be35a9-1",
                                                           "data": {"action": "layout", "payload": {"layout": "compare"}}}))
    assert res.get("ok") and seen == {"wid": "results", "name": "layout",
                                      "payload": {"layout": "compare", "q": "be35a9-1"}}, seen


def test_an_explicit_sheet_is_kept_and_a_base_id_is_untouched(monkeypatch):
    seen = []

    async def fake(wid, name, payload):
        seen.append((wid, payload))
        return {"ok": True}

    monkeypatch.setattr(server_api, "_dispatch", fake)
    asyncio.run(widgets.dispatch_tag("widget.data", {"id": "results::a", "data": {"action": "progress", "payload": {"sheet": "b", "state": "searching"}}}))
    asyncio.run(widgets.dispatch_tag("widget.data", {"id": "agenda", "data": {"action": "show_day", "payload": {}}}))
    assert seen == [("results", {"sheet": "b", "state": "searching"}), ("agenda", {})]


def test_an_instance_does_not_make_an_undeclared_payload_key_legal():
    result = asyncio.run(widgets.dispatch_tag("widget.data", {"id": "results::x",
                             "data": {"action": "layout", "payload": {"layout": "compare", "q": "other"}}}))
    assert result["error"] == "field_unknown" and result["field"] == "q"
