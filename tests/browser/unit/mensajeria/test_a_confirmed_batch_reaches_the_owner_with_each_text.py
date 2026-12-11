"""His yes to a batch of sends reaches the owner: the route's check reads each part's text (V2-965 live test).

Live (v3.223): three mails to his own address, one `send_to` with `sends` (subject + text each). The question named
the three texts; his yes was taken; the retained call — unchanged — crossed the backed route, whose read-only check
(`answers.answer_action`) resolved the call's TOP-LEVEL `text` only: empty, so «no me ha llegado el mensaje». The act
never ran, the worker rebuilt the call and he was asked a second time. The check now reads the call as the act reads
it (`send_parts`: each of `sends` over the call's own keys), one reading for the question, the check and the act.

Exact sequence: the confirmed replay of a `sends` batch (to_self, three parts, subject + text each) crosses the route
→ queued to the owner → the owner sends all three, to his address. Varied: one part without text → refused naming
that part; a single `send_to` without text → refused as ever.

Disarm: the route's check back to the top-level reading → the first case is red.
"""
from __future__ import annotations

import pytest

from widgets.mensajeria import data as md  # noqa: F401 — the card first (its actions import it back)

MAIL = "operator@example.com"
BATCH = {"to_self": True, "channel": "email", "contact": "mi propia dirección de correo", "_lane": "worker",
         "sends": [{"subject": f"Prueba {n}", "text": f"w_body {n}"} for n in ("uno", "dos", "tres")]}


@pytest.fixture
def route(tmp_path, monkeypatch):
    from widgets import server_api, store, supervisor
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from connectors.messaging import store as msgstore
    msgstore.set_platform_status("email", "connected", None, None, own=MAIL)
    queued = []
    monkeypatch.setattr(supervisor, "is_backed", lambda wid: wid == "mensajeria")
    monkeypatch.setattr(supervisor, "enqueue", lambda wid, action, payload: queued.append((action, payload)) or True)
    return (lambda action, payload: server_api._route_backed("mensajeria", action, dict(payload))), queued


def test_the_confirmed_batch_is_queued_and_the_owner_sends_all_three(route):
    cross, queued = route
    out = cross("send_to", BATCH)
    assert out and out.get("ok") is not False and out.get("queued"), out
    action, payload = queued[0]
    assert action == "send_to" and [p["text"] for p in payload["sends"]] == ["w_body uno", "w_body dos", "w_body tres"]
    from widgets.mensajeria.actions.replies import send_parts
    parts, refused = send_parts(payload)                 # what the owner reads when it runs the act
    assert refused is None and [t["to"] for t, _p in parts] == [MAIL] * 3, (parts, refused)


def test_a_part_without_text_is_refused_naming_it(route):
    cross, queued = route
    bad = {**BATCH, "sends": [*BATCH["sends"][:2], {"subject": "Prueba tres"}]}
    out = cross("send_to", bad)
    assert out.get("ok") is False and out.get("part") == 2 and "text" in out["error"] and not queued, out


def test_a_single_send_without_text_is_refused_as_ever(route):
    cross, queued = route
    out = cross("send_to", {"to_self": True, "channel": "email", "contact": "mí"})
    assert out.get("ok") is False and "text" in out["error"] and not queued, out
