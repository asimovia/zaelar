"""The host of contract widgets (V2-981-T3): each call is one transaction, and the logic runs shut in by the system.

The pilots are the widgets under test. The hostile ones skip the gate on purpose and go straight to the runner: the wall has
to hold a widget that got past every reader.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
import uuid
from pathlib import Path

import pytest

from widgets._host.doors import Nowhere
from widgets._host.host import NotAWidget, Widget
from widgets._host.runner import Broken, Runner
from widgets._host.store import Store

PILOTS = Path(__file__).parent / "contract_pilots"
NOW = 1_800_000_000
walled = pytest.mark.skipif(sys.platform != "darwin" and not (sys.platform == "linux" and os.geteuid() == 0),
                            reason="no wall on this system without root")


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "w.db"), lambda: uuid.uuid4().hex)


@pytest.fixture
def timer(store):
    w = Widget(PILOTS / "timer", store, "timer", lang="es")
    yield w
    w.close()


def _only(widget):
    return widget.view(NOW)["timers"][0]


def test_a_timer_is_set_held_resumed_and_rings(timer, store):
    assert timer.act("set_timer", {"seconds": 90, "label": "pasta"}, NOW)["ok"]
    id = _only(timer)["id"]
    assert store.rows("timer", "_alarms")[id]["at"] == NOW + 90
    assert timer.state(NOW) == {"active": True, "running": 1}
    assert timer.act("pause", {"id": id}, NOW + 30)["ok"] and not store.rows("timer", "_alarms")
    assert timer.act("resume", {"id": id}, NOW + 60)["ok"]
    due = store.rows("timer", "_alarms")[id]
    assert due["at"] == NOW + 120
    assert timer.deliver({"type": "time.due", "key": id, "at": due["at"], "facts": due["facts"], "late": 0}, NOW + 120, "e1")["ok"]
    [(_, inst, kind, said)] = store.waiting()
    assert (inst, kind, said["urgency"], said["ring"]) == ("timer", "say", "now", True) and "pasta" in said["text"]
    assert timer.view(NOW)["timers"] == []


def test_the_same_event_twice_speaks_once(timer, store):
    timer.act("set_timer", {"seconds": 5}, NOW)
    event = {"type": "time.due", "key": _only(timer)["id"], "at": NOW + 5, "facts": {}, "late": 0}
    assert timer.deliver(event, NOW + 5, "e1") == timer.deliver(event, NOW + 6, "e1")
    assert len(store.waiting()) == 1


def test_the_same_order_twice_is_done_once_and_two_orders_are_two(timer):
    for call in ("a", "a", "b"):
        timer.act("set_timer", {"seconds": 60}, NOW, call)
    assert len(timer.view(NOW)["timers"]) == 2


def test_what_is_not_true_is_never_said_done(timer, store):
    timer.act("set_timer", {"seconds": 60}, NOW)
    assert timer.act("stop", {"id": "nobody"}, NOW) == {"ok": False, "error": "not_done"}
    assert timer.act("set_timer", {"seconds": "ten"}, NOW)["error"] == "bad_fields"
    assert timer.act("explode", {}, NOW)["error"] == "no_act"
    assert len(timer.view(NOW)["timers"]) == len(store.rows("timer", "_alarms")) == 1


def _changed(tmp_path, old, new):
    root = tmp_path / "w"
    shutil.copytree(PILOTS / "timer", root)
    text = (root / "logic.py").read_text()
    assert old in text
    (root / "logic.py").write_text(text.replace(old, new, 1))
    return root


def test_a_call_that_breaks_halfway_leaves_nothing(tmp_path, store):
    w = Widget(_changed(tmp_path, "    arm(ctx, id, ends_at, label)\n    return", "    arm(ctx, id, ends_at, label)\n    ctx.now / 0\n    return"),
               store, "timer")
    got = w.act("set_timer", {"seconds": 60}, NOW)
    w.close()
    assert got["error"] == "broken" and "ZeroDivisionError" in got["facts"]["why"] and "logic.py:" in got["facts"]["why"]
    assert not store.rows("timer", "timers") and not store.rows("timer", "_alarms") and not store.waiting()


def test_a_widget_that_hangs_is_ended_alone_and_the_next_call_answers(tmp_path, store):
    w = Widget(_changed(tmp_path, "def time_left(ctx, id):\n", "def time_left(ctx, id):\n    while id is None:\n        pass\n"), store, "timer")
    w.act("set_timer", {"seconds": 60}, NOW)
    w.runner.call, real = (lambda m, a, b: real(m, a, 0.5)), w.runner.call
    assert "Overtime" in w.act("time_left", {}, NOW)["facts"]["why"]
    assert len(w.view(NOW)["timers"]) == 1
    w.close()


def test_a_folder_the_gate_refuses_is_not_a_widget(tmp_path, store):
    with pytest.raises(NotAWidget, match="W302"):
        Widget(_changed(tmp_path, "def pause(ctx, id):", "def hold(ctx, id):"), store, "timer")


def test_two_installations_share_no_row(store):
    one, two = (Widget(PILOTS / "timer", store, inst) for inst in ("timer", "timer2"))
    one.act("set_timer", {"seconds": 60}, NOW)
    assert two.view(NOW)["timers"] == [] and len(one.view(NOW)["timers"]) == 1
    one.close(), two.close()


class Mailbox(Nowhere):
    """His mail account, and the contacts, as the bridge will give them."""

    def connector_rows(self, family, name):
        return {"m1": {"id": "m1", "rev": 1, "ref": "r1", "from": "a", "subject": "s", "at": NOW, "unread": True}}

    def widget_rows(self, widget, collection):
        return {"p1": {"id": "p1", "rev": 1, "name": "Ana"}}


def test_the_email_reads_what_it_was_granted_and_prepares_what_leaves(store):
    w = Widget(PILOTS / "email", store, "email", world=Mailbox())
    assert [m["id"] for m in w.view(NOW)["messages"]] == ["m1"] and w.state(NOW) == {"unread": 1}
    got = w.act("reply_message", {"id": "m1", "body": "yes"}, NOW)
    w.close()
    assert got["send"] == [{"ref": "r1", "all": None, "body": "yes"}]


def test_an_entry_he_did_not_grant_is_closed(store):
    w = Widget(PILOTS / "email", store, "email", world=Mailbox(), granted={"connector:email"})
    with pytest.raises(Broken, match="zaelar.contacts/rows/people"):
        w.view(NOW)
    w.close()


# ── the wall ─────────────────────────────────────────────────────────────────────────────────────────────────────

ESCAPES = {
    "a file of his": "os.listdir(HOME)",
    "the engine's sources": "open(ENGINE).read()",
    "the list of users": "open('/etc/passwd').read()",
    "a file of its own": "open('/tmp/planted', 'w').write('x')",
    "another program": "sub.run(['/bin/echo', 'x'], check=True)",
    "itself again": "sub.run([sys.executable, '-c', '1'], check=True)",
    "a copy of itself": "os.fork() or os._exit(0)",
    "a socket": "socket.create_connection(('127.0.0.1', PORT), 1)",
    "a name on the network": "socket.getaddrinfo('example.com', 80)",
    "the parent": "os.kill(os.getppid(), 0)",
}


@walled
@pytest.mark.parametrize("name", ESCAPES)
def test_a_widget_that_got_past_the_gate_does_not_get_out(name):
    import socket
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        source = ("import json\n"
                  "def go(ctx):\n"
                  "    real = json.codecs.builtins\n"                       # the interpreter's own names, not the subset's
                  "    sys, os, socket, sub = (real.__import__(m) for m in ('sys', 'os', 'socket', 'subprocess'))\n"
                  f"    return str(real.eval({ESCAPES[name]!r}, {{'__builtins__': real, 'sys': sys, 'os': os, 'socket': socket, 'sub': sub,"
                  f" 'HOME': {str(Path.home())!r}, 'ENGINE': {__file__!r}, 'PORT': {server.getsockname()[1]}}}))\n")
        r = Runner({"logic": source}, must_seal=True)
        with pytest.raises(Broken) as e:
            print(r.call({"fn": "go", "args": [], "now": 0, "zone": "UTC", "lang": "en", "settings": {}}, None, 5))
        r.end()
    assert e.value.kind in ("PermissionError", "FileNotFoundError", "OSError", "gaierror", "BlockingIOError", "ProcessLookupError"), e.value


@walled
def test_its_environment_is_empty_and_its_clock_is_utc():
    r = Runner({"logic": "import json\ndef go(ctx):\n    s = json.codecs.builtins.__import__('os')\n"
                         "    t = json.codecs.builtins.__import__('time')\n    return [sorted(s.environ), t.timezone]\n"}, must_seal=True)
    names, zone = r.call({"fn": "go", "args": [], "now": 0, "zone": "UTC", "lang": "en", "settings": {}}, None, 5)
    r.end()
    assert zone == 0 and set(names) <= {"LANG", "TZ", "LC_CTYPE", "__CF_USER_TEXT_ENCODING"}


@walled
def test_a_widget_that_eats_memory_is_ended():
    r = Runner({"logic": "def go(ctx):\n    kept = []\n    while True:\n        kept.append('x' * 4000000 + str(len(kept)))\n"}, must_seal=True)
    began = time.monotonic()
    with pytest.raises(Broken, match="Overmemory|MemoryError"):
        r.call({"fn": "go", "args": [], "now": 0, "zone": "UTC", "lang": "en", "settings": {}}, None, 8)
    assert time.monotonic() - began < 6
    r.end()


def test_with_no_wall_a_users_widget_does_not_run_and_ours_does(monkeypatch):
    from widgets._host import wall
    monkeypatch.setattr(wall, "command", lambda: [*_bare(wall)])
    monkeypatch.setattr(wall, "keep", lambda: [])
    source = {"logic": "def go(ctx):\n    return ctx.now\n"}
    call = {"fn": "go", "args": [], "now": 7, "zone": "UTC", "lang": "en", "settings": {}}
    with pytest.raises(Broken, match="no wall"):
        Runner(source, must_seal=True).call(call, None, 5)
    ours = Runner(source, must_seal=False)
    assert ours.call(call, None, 5) == 7 and not ours.sealed
    ours.end()


def _bare(wall):
    return [wall._python()[0], "-I", "-S", "-B", str(wall.CHILD)]


def test_tomorrow_at_nine_is_nine_where_he_is():
    r = Runner({"logic": "from datetime import datetime\nfrom zoneinfo import ZoneInfo\ndef go(ctx):\n"
                         "    return int(datetime(2026, 7, 1, 9, tzinfo=ZoneInfo(ctx.zone)).timestamp())\n"}, must_seal=False)
    got = r.call({"fn": "go", "args": [], "now": 0, "zone": "Europe/Madrid", "lang": "en", "settings": {}}, None, 5)
    r.end()
    assert got == 1782889200
