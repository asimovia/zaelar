"""A worker's `read_widget` reads a widget as the manager's does, never its whole manifest (plan estado-UI S2).

Measured: `read_widget` handed the worker the manifest entire — mensajeria 34 KB, agenda 31 KB, youtube 26 KB — before
any data, while the manager's `read_widget` read the same widget as its state line and digest, every action grouped by
the screen it is offered on, and their fields (`memory_read.widget_facts`). Now the worker reads that same thing; the
manifest only when it asks for it (`full: true`), and the declaration alone is `card`. Disarmed (the manifest always
rides) → red.
"""
from __future__ import annotations

import asyncio
import json

from nucleo.conversation_host.memory_read import widget_facts


def _read(**payload):
    from nucleo.cli import worker_api
    from nucleo.workers.session import SessionRecord
    return asyncio.run(worker_api._one_act(SessionRecord(task_id="1", goal="x"), "read_widget",
                                           {"id": "mensajeria", **payload}))


def test_the_worker_reads_what_the_manager_reads_and_the_manifest_only_when_asked():
    got = _read()
    assert got["ok"], got
    res = got["result"]
    assert "manifest" not in res, "the whole manifest rode a read that did not ask for it"
    facts = widget_facts("mensajeria", every_screen=True)
    assert (res["actions"], res["fields"]) == (facts["actions"], facts["fields"]), "the worker read another widget"
    offered = json.dumps({k: res[k] for k in ("widget", "holds", "actions", "fields")}, ensure_ascii=False)
    assert len(offered) < 4000, f"what it offers is {len(offered)} bytes"
    assert _read(full=True)["result"]["manifest"]["id"] == "mensajeria", "a worker that asks gets no manifest"
