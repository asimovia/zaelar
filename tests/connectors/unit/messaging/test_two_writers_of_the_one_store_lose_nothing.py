"""Two writers of the ONE messaging store, interleaved, lose neither change (V2-955 M2a-2).

Both message cards' owners and every connector write `widgets/_data/mensajeria` from outside a card's action. `load`
and `save` are each atomic, and that is not enough: a writer that loads, waits, and saves erases what another writer
saved in between. Every read-modify-write of the store runs under its one `mutating` door — an action holds it (the
server's widget door), a connector's write takes it (`connectors/messaging/store._locked`), and the owner's own
load … save blocks take it (`msgstore.mutating()`).
"""
from __future__ import annotations

import threading
import time

import pytest


@pytest.fixture(autouse=True)
def _fresh_store():
    from connectors.messaging import store as msgstore
    msgstore.save(msgstore._empty())


def _slow_writer(started: threading.Event, order: dict) -> None:
    """A card's action: load, change, a pause, save — all under the store's door, as the server runs it."""
    from connectors.messaging import store as msgstore
    with msgstore.mutating():
        db = msgstore.load()
        db.setdefault("pending_send", []).append(order)
        started.set()
        time.sleep(0.25)
        msgstore.save(db)


def _interleave(connector_write) -> dict:
    from connectors.messaging import store as msgstore
    started = threading.Event()
    order = {"ref": "s1-rowan", "platform": "telegram", "chatId": "42", "text": "see you at 4"}
    t = threading.Thread(target=_slow_writer, args=(started, order))
    t.start()
    assert started.wait(5)
    connector_write()               # a connector reports while the action is between its load and its save
    t.join(5)
    return msgstore.load()


def test_a_connector_report_during_an_action_keeps_both():
    from connectors.messaging import store as msgstore
    db = _interleave(lambda: msgstore.set_platform_status("telegram", "connected"))
    assert [o.get("ref") for o in db.get("pending_send") or []] == ["s1-rowan"], "the action's order was lost"
    assert db["platforms"]["telegram"]["status"] == "connected", "the connector's report was lost"


def test_a_drain_during_an_action_waits_for_it():
    from connectors.messaging import store as msgstore
    taken: list = []
    db = _interleave(lambda: taken.extend(msgstore.take_pending_send()))
    assert [o.get("ref") for o in taken] == ["s1-rowan"], "the drain ran inside the action and missed its order"
    assert not db.get("pending_send"), "the drained order came back"


def _writers_off_the_door(folder) -> list[str]:
    """Every function of the store package that calls `save(` and is neither decorated `@locked` nor holds a
    `with …mutating()` — the writer a later change adds and forgets to put behind the door."""
    import ast
    off = []
    for py in sorted(folder.glob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            if fn.name in ("save", "run"):            # the door's own write, and the decorator's wrapper
                continue
            saves = any(isinstance(c, ast.Call) and (getattr(c.func, "attr", "") == "save" or getattr(c.func, "id", "") == "save")
                        for c in ast.walk(fn))
            if not saves:
                continue
            decorated = any(getattr(d, "id", "") == "locked" for d in fn.decorator_list)
            held = any(isinstance(w, ast.With) and "mutating" in ast.unparse(w.items[0].context_expr) for w in ast.walk(fn))
            if not (decorated or held):
                off.append(f"{py.name}::{fn.name}")
    return off


def test_every_writer_of_the_store_is_behind_the_door_where_it_is_defined():
    from pathlib import Path
    folder = Path(__file__).resolve().parents[4] / "connectors" / "messaging" / "store"
    assert not _writers_off_the_door(folder)
