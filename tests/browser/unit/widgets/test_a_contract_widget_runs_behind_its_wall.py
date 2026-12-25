"""The host of contract widgets (V2-981-T3): each call is one transaction, and the logic runs shut in by the system.

The pilots are the widgets under test. The hostile ones skip the gate on purpose and go straight to the runner: the wall has
to hold a widget that got past every reader.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import uuid
from pathlib import Path

import pytest

from widgets._host.ctx import Failed, Refused
from widgets._host.doors import Doors, Nowhere
from widgets._host.host import NotAWidget, Widget
from widgets._host.runner import Broken, Runner
from widgets._host.store import Store

PILOTS = Path(__file__).parent / "contract_pilots"
TIMER = Path(__file__).resolve().parents[4] / "widgets/timer"
NOW = 1_800_000_000
walled = pytest.mark.skipif(sys.platform != "darwin" and not (sys.platform == "linux" and os.geteuid() == 0),
                            reason="no wall on this system without root")


def _ours(root, store, inst, **how):
    how.setdefault("granted", set(json.loads((Path(root) / "widget.json").read_text()).get("uses", {})))
    return Widget(root, store, inst, author="zaelar", **how)


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "w.db"), lambda: uuid.uuid4().hex)


@pytest.fixture
def timer(store):
    w = _ours(TIMER, store, "timer", lang="es")
    yield w
    w.close()


def _only(widget):
    return widget.view(NOW)["timers"][0]


def test_a_timer_is_set_held_resumed_and_rings(timer, store):
    assert timer.act("set_timer", {"seconds": 90, "label": "pasta"}, NOW)["ok"]
    id = _only(timer)["id"]
    assert store.rows("timer", "_alarms")[id]["at"] == NOW + 90
    assert timer.state(NOW) == {"active": True, "running": 1, "held": 0}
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
    assert timer.act("stop", {"id": "nobody"}, NOW) == {"ok": False, "error": "no_timer"}
    assert timer.act("set_timer", {"seconds": "ten"}, NOW)["error"] == "bad_fields"
    assert timer.act("explode", {}, NOW)["error"] == "no_act"
    assert len(timer.view(NOW)["timers"]) == len(store.rows("timer", "_alarms")) == 1


def _changed(tmp_path, old, new):
    root = tmp_path / "w"
    shutil.copytree(TIMER, root)
    text = (root / "logic.py").read_text()
    assert old in text
    (root / "logic.py").write_text(text.replace(old, new, 1))
    return root


def test_a_done_that_did_not_happen_is_refused(tmp_path, store):
    w = _ours(_changed(tmp_path, "    ctx.rows(\"timers\").delete(id)\n    return", "    return"), store, "timer")
    w.act("set_timer", {"seconds": 60}, NOW)
    got = w.act("stop", {"id": _only(w)["id"]}, NOW)
    w.close()
    assert got == {"ok": False, "error": "not_done"} and len(store.rows("timer", "_alarms")) == 1


def test_a_call_that_breaks_halfway_leaves_nothing(tmp_path, store):
    w = _ours(_changed(tmp_path, "    arm(ctx, id, ends_at, label)\n    return", "    arm(ctx, id, ends_at, label)\n    ctx.now / 0\n    return"),
               store, "timer")
    got = w.act("set_timer", {"seconds": 60}, NOW)
    w.close()
    assert got["error"] == "broken" and "ZeroDivisionError" in got["facts"]["why"] and "logic.py:" in got["facts"]["why"]
    assert not store.rows("timer", "timers") and not store.rows("timer", "_alarms") and not store.waiting()


def test_a_widget_that_hangs_is_ended_alone_and_the_next_call_answers(tmp_path, store):
    w = _ours(_changed(tmp_path, "def time_left(ctx, id):\n", "def time_left(ctx, id):\n    while id is None:\n        pass\n"), store, "timer")
    w.act("set_timer", {"seconds": 60}, NOW)
    w.runner.call, real = (lambda m, a, b: real(m, a, 0.5)), w.runner.call
    assert "Overtime" in w.act("time_left", {}, NOW)["facts"]["why"]
    assert len(w.view(NOW)["timers"]) == 1
    w.close()


def test_a_folder_the_gate_refuses_is_not_a_widget(tmp_path, store):
    with pytest.raises(NotAWidget, match="W302"):
        _ours(_changed(tmp_path, "def pause(ctx, id):", "def hold(ctx, id):"), store, "timer")


def test_who_made_it_is_what_the_installation_says_and_not_the_folder(tmp_path, store):
    with pytest.raises(NotAWidget, match="installed as `ana`"):
        Widget(TIMER, store, "timer", author="ana")
    root = tmp_path / "hers"
    shutil.copytree(TIMER, root)
    (root / "widget.json").write_text((root / "widget.json").read_text().replace('"zaelar.timer"', '"ana.timer"'))
    with pytest.raises(NotAWidget):
        Widget(root, store, "timer", author="zaelar")
    hers, ours = Widget(root, store, "timer", author="ana"), _ours(TIMER, store, "timer")
    assert hers.runner.must_seal and not ours.runner.must_seal


def test_two_installations_share_no_row(store):
    one, two = (_ours(TIMER, store, inst) for inst in ("timer", "timer2"))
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
    w = _ours(PILOTS / "email", store, "email", world=Mailbox())
    assert [m["id"] for m in w.view(NOW)["messages"]] == ["m1"] and w.state(NOW) == {"unread": 1}
    got = w.act("reply_message", {"id": "m1", "body": "yes"}, NOW)
    w.close()
    assert got["send"] == [{"ref": "r1", "all": None, "body": "yes"}]


@pytest.mark.parametrize("line", ["ctx.rows('drafts').put({'body': body})", "r = ctx.rows('drafts'); r.put({'body': body})",
                                  "ctx.emit('arrived', {'message': id})", "tell = ctx.emit; tell('arrived', {'message': id})"])
def test_a_send_that_got_past_the_gate_keeps_nothing(store, line):
    w = _ours(PILOTS / "email", store, "email", world=Mailbox())
    text = w.runner.sources["logic"]
    w.runner.sources["logic"] = text.replace("def reply_message(ctx, id, all, body):\n", "def reply_message(ctx, id, all, body):\n    " + line + "\n")
    got = w.act("reply_message", {"id": "m1", "body": "yes"}, NOW)
    assert got["error"] == "broken" and any(w in got["facts"]["why"] for w in ("read only", "changes something")) and not store.rows("email", "drafts")
    assert w.act("save_draft", {"to": ["ana@example.com"], "subject": "s", "body": "yes"}, NOW)["ok"] and len(store.rows("email", "drafts")) == 1
    w.close()


def test_an_entry_he_did_not_grant_is_closed(store):
    w = _ours(PILOTS / "email", store, "email", world=Mailbox(), granted={"connector:email"})
    with pytest.raises(Broken, match="zaelar.contacts/rows/people"):
        w.view(NOW)
    w.close()


# ── time, long work and undo ─────────────────────────────────────────────────────────────────────────────────────


def test_an_alarm_that_is_due_rings_once_and_is_gone(timer, store):
    timer.act("set_timer", {"seconds": 90, "label": "pasta"}, NOW)
    timer.beat(NOW + 89)
    assert not store.waiting()
    timer.beat(NOW + 95)
    timer.beat(NOW + 96)
    assert [kind for _, _, kind, _ in store.waiting()] == ["say"]
    assert not store.rows("timer", "_alarms") and timer.state(NOW + 96) == {"active": False, "running": 0, "held": 0}


_BREAKS = ('    if event["type"] == "time.due":\n', '    if event["type"] == "time.due":\n        ctx.now / 0\n')


def test_an_alarm_of_a_widget_that_breaks_is_told_by_its_label_and_once(tmp_path, store):
    w = _ours(_changed(tmp_path, *_BREAKS), store, "timer", lang="es")
    w.act("set_timer", {"seconds": 5, "label": "pasta"}, NOW), w.act("set_timer", {"seconds": 5}, NOW)
    w.beat(NOW + 9), w.beat(NOW + 14)
    assert [(b["text"], b["urgency"]) for _, _, _, b in store.waiting()] == [("pasta", "now"), ("Temporizador", "now")]
    assert not store.rows("timer", "_alarms") and not w.suspended
    w.close()


def test_the_third_failure_in_ten_minutes_stops_it_alone_and_he_is_told(tmp_path, store):
    w = _ours(_changed(tmp_path, *_BREAKS), store, "timer")
    other = _ours(TIMER, store, "other")
    for n, at in enumerate((0, 700, 800, 900, 1000)):
        w.act("set_timer", {"seconds": 5, "label": f"n{n}"}, NOW + at)
        w.beat(NOW + at + 5)
        assert w.suspended == (n >= 3), "the first was more than ten minutes before"
    assert w.act("set_timer", {"seconds": 5}, NOW + 1001)["error"] == "suspended"
    assert [b.get("text", kind) for _, _, kind, b in store.waiting()] == ["n0", "n1", "n2", "suspended", "n3"], "and what was still to ring is told"
    assert other.act("set_timer", {"seconds": 5}, NOW)["ok"]
    w.close(), other.close()


def test_what_waited_when_it_was_stopped_still_rings_by_its_label(tmp_path, store):
    w = _ours(_changed(tmp_path, *_BREAKS), store, "timer")
    for n in range(4):
        w.act("set_timer", {"seconds": 5 + n, "label": f"n{n}"}, NOW)
    for n in range(4):
        w.beat(NOW + 5 + n)
    w.close()
    assert [b.get("text", kind) for _, _, kind, b in store.waiting()] == ["n0", "n1", "suspended", "n2", "n3"]


def test_the_world_saying_no_is_not_a_failure_of_the_widget(store):
    w = _ours(TIMER, store, "timer", granted=set())
    for n in range(4):
        w.act("set_timer", {"seconds": 5, "label": f"n{n}"}, NOW + n * 10)
        w.beat(NOW + n * 10 + 5)
    w.close()
    assert not w.suspended and [b["text"] for _, _, _, b in store.waiting()] == ["n0", "n1", "n2", "n3"], "it may not speak: its label does"


def test_undo_puts_back_the_timer_and_its_alarm_together(timer, store):
    timer.act("set_timer", {"seconds": 90, "label": "pasta"}, NOW, "set")
    timer.act("set_timer", {"seconds": 30, "label": "te"}, NOW, "other")
    before, alarms = timer.view(NOW)["timers"], store.rows("timer", "_alarms")
    id = next(t["id"] for t in before if t["label"] == "pasta")
    timer.act("stop", {"id": id}, NOW + 1, "stop")
    assert id not in store.rows("timer", "_alarms")
    assert timer.undo("stop", NOW + 2) and not timer.undo("stop", NOW + 2)
    assert store.rows("timer", "_alarms")[id]["at"] == alarms[id]["at"]
    assert [{**t, "rev": 0} for t in store.rows("timer", "timers").values()] == [{**t, "rev": 0} for t in sorted(before, key=lambda t: t["label"])]
    assert store.rows("timer", "timers")[id]["rev"] > before[0]["rev"]


def test_an_event_that_was_undone_is_taken_off_the_queue_or_told_again_as_undone(tmp_path, store):
    root = _changed(tmp_path, "    arm(ctx, id, ends_at, label)\n    return", '    arm(ctx, id, ends_at, label)\n    ctx.emit("rang", {"n": 1})\n    return')
    man = json.loads((root / "widget.json").read_text())
    (root / "widget.json").write_text(json.dumps({**man, "offers": {"events": {"rang": {"n": "int:0..9"}}}}))
    w = _ours(root, store, "shop")
    assert w.act("set_timer", {"seconds": 60}, NOW, "a")["ok"]
    assert w.undo("a", NOW) and store.waiting() == [], "nobody had heard it"
    w.act("set_timer", {"seconds": 60}, NOW, "b")
    [(number, *_)] = store.waiting()
    store.delivered(number)
    assert w.undo("b", NOW)
    assert [(kind, body) for _, _, kind, body in store.waiting()] == [("emit", {"event": "rang", "facts": {"n": 1}, "undone": True})]
    w.close()


class Web(Nowhere):
    def fetch(self, url, head, hosts):
        return {"status": 200, "headers": {}, "text": url, "blob": None}


@pytest.mark.parametrize("url, reaches", [("https://good.example/x", True), ("https://bad.example/x", False), ("https://good.example@bad.example/", False),
                                          ("https://bad.example\\@good.example/", False), ("file:///etc/passwd", False), ("https://GOOD.example/", True)])
def test_a_host_he_did_not_grant_is_refused_at_the_door(tmp_path, store, url, reaches):
    w = _ours(TIMER, store, "timer", granted={"net:good.example"}, world=Web())
    ask = Doors(w, "asks", NOW)
    if reaches:
        assert ask(["fetch"], [url], {})["text"] == url
    else:
        with pytest.raises((Refused, ValueError)):
            ask(["fetch"], [url], {})
    w.close()


def test_with_nothing_granted_no_door_opens(store):
    w = Widget(TIMER, store, "timer", author="zaelar", world=Web())
    ask = Doors(w, "changes", NOW)
    for door, args in (("say", ["done"]), ("fetch", ["https://good.example"]), ("connector", ["email", "accounts"])):
        with pytest.raises(Refused, match="not granted"):
            ask([door], args, {})
    w.close()


def test_it_says_no_more_than_it_declared_and_with_a_known_urgency(timer, store):
    ask = Doors(timer, "changes", NOW)
    with pytest.raises(ValueError, match="urgency"):
        ask(["say"], ["done"], {"urgency": "shout"})
    for _ in range(30):
        ask(["say"], ["done"], {})
    with pytest.raises(Refused, match="30 sentences"):
        ask(["say"], ["done"], {})
    store.commit("timer", "x", {}, ask.outgoing, {"ok": True})
    with pytest.raises(Refused, match="30 sentences"):
        Doors(timer, "changes", NOW + 3599)(["say"], ["done"], {})
    Doors(timer, "changes", NOW + 3601)(["say"], ["done"], {})


def test_a_blob_is_of_the_widget_it_came_in_for_whatever_a_row_says(timer, store):
    mine = store.blobs.enter("timer", b"\x89PNG", "fetch", NOW, type="image/png", name="../../egg.png", size=(4, 3))
    theirs = store.blobs.enter("email", b"%PDF", "connector", NOW, type="application/pdf", name="bill.pdf")
    media = lambda blob: Doors(timer, "asks", NOW)(["media"], [blob], {})  # noqa: E731
    assert media(mine["blob"]) == {"blob": mine["blob"], "type": "image/png", "name": "../../egg.png", "bytes": 4, "width": 4, "height": 3}
    store.commit("timer", "copied", {("timers", "t"): {"rev": 1, "label": theirs["blob"]}}, [], {"ok": True})
    for blob in (theirs["blob"], "nobodys", None, ["x"]):
        with pytest.raises(Refused, match="not one of its own"):
            media(blob)
    assert sorted(p.name for p in store.blobs.folder.iterdir()) == sorted([mine["blob"], theirs["blob"]]), "a file is named by its id"


def test_a_blob_leaves_as_it_came_or_does_not_leave(store):
    id = store.blobs.enter("email", b"the bill", "pick", NOW, type="text/plain")["blob"]
    assert store.blobs.read("email", id) == b"the bill"
    with pytest.raises(Refused, match="not one of its own"):
        store.blobs.read("timer", id)
    (store.blobs.folder / id).write_bytes(b"another")
    with pytest.raises(Refused, match="not what it was"):
        store.blobs.read("email", id)
    (store.blobs.folder / id).unlink()
    with pytest.raises(Refused, match="not what it was"):
        store.blobs.read("email", id)
    for data, came in ((b"x", "a row"), (b"x" * 25_000_001, "fetch")):
        with pytest.raises(ValueError):
            store.blobs.enter("email", data, came, NOW, type="text/plain")


def test_a_blob_goes_when_nothing_has_named_it_for_as_long_as_he_keeps_them(store):
    held, sent, loose, theirs = (store.blobs.enter(w, b"x", "fetch", NOW, type="text/plain")["blob"] for w in ("email", "email", "email", "timer"))
    row = {("drafts", "d"): {"rev": 1, "files": [held]}}
    store.commit("email", "a", row, [("part", {"files": [sent]})], {"ok": True})
    store.commit("timer", "b", {("timers", "t"): {"rev": 1, "label": loose}}, [], {"ok": True})     # another widget naming it does not hold it
    assert store.blobs.tidy("email", NOW + 99, 100) == 0 and store.blobs.tidy("email", NOW + 100, 100) == 1
    left = lambda: {p.name for p in store.blobs.folder.iterdir()}  # noqa: E731
    assert left() == {held, sent, theirs}
    store.commit("email", "c", {("drafts", "d"): None}, [], {"ok": True}, "discard_draft")
    assert store.blobs.tidy("email", NOW + 150, 100) == 0, "he may still take that back"
    assert store.undo("email", "c") and store.blobs.read("email", held) == b"x"
    [(number, *_)] = store.waiting()
    store.delivered(number)
    assert store.blobs.tidy("email", NOW + 300, 100) == 1 and left() == {held, theirs}


def test_two_threads_never_fall_in_the_same_transaction(store):
    """A sentence delivered from the loop, and the rows asked by the clock, while a call commits."""
    from concurrent.futures import ThreadPoolExecutor

    def write(n):
        for i in range(60):
            store.commit("w", f"{n}/{i}", {("c", f"{n}/{i}"): {"rev": 1}}, [("job", {})], {"ok": True})
            store.set("w", f"s{n}", i)
            store.waiting(), store.rows("w", "c")
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(write, range(6)))
    assert len(store.rows("w", "c")) == 360 and len(store.waiting()) == 360


def test_undo_does_not_step_on_what_came_after(timer, store):
    timer.act("set_timer", {"seconds": 90}, NOW, "set")
    id = _only(timer)["id"]
    timer.act("add_time", {"id": id, "seconds": 60}, NOW, "more")
    assert not timer.undo("set", NOW) and _only(timer)["ends_at"] == NOW + 150
    assert timer.undo("more", NOW) and _only(timer)["ends_at"] == NOW + 90
    timer.beat(NOW + 95)
    assert not timer.undo("more", NOW + 96) and not timer.view(NOW)["timers"]


class Pages(Mailbox):
    """A mailbox of three pages, that goes away once."""

    def __init__(self):
        self.asked, self.down = [], True

    def connector(self, family, op, args):
        if len(self.asked) == 1 and self.down:
            self.down = False
            raise Failed("no mailbox")
        self.asked.append(args["before"])
        left = 3 - len(self.asked)
        return {"rows": [{}], "before": f"c{left}" if left else None, "total": 3, "left": left, "restart": False}


def test_long_work_goes_on_from_its_cursor_and_waits_for_what_it_named(store):
    pages = Pages()
    w = _ours(PILOTS / "email", store, "email", world=pages)
    assert w.act("import_mailbox", {}, NOW)["ok"]

    def job():
        return next(iter(store.rows("email", "_jobs").values()))
    w.beat(NOW)
    assert job()["cursor"] == {"before": "c2"} and job()["state"] == "running"
    w.beat(NOW)
    assert (job()["state"], job()["waits"], job()["cursor"]) == ("waiting", "connector", {"before": "c2"})
    w.beat(NOW)
    assert len(pages.asked) == 1
    w.close()
    w = _ours(PILOTS / "email", store, "email", world=pages)              # the host was started again
    w.deliver({"type": "connector", "family": "email", "event": "account", "facts": {}}, NOW, "c1")
    for _ in range(4):
        w.beat(NOW)
    w.close()
    assert pages.asked == [None, "c2", "c1"] and job()["state"] == "done"
    assert [(kind, body["ok"]) for _, _, kind, body in store.waiting()] == [("job", True)]


def test_a_step_that_always_breaks_ends_as_failed(store):
    class Nonsense(Mailbox):
        def connector(self, family, op, args):
            return {}
    w = _ours(PILOTS / "email", store, "email", world=Nonsense())
    w.act("import_mailbox", {}, NOW)
    for _ in range(5):
        w.beat(NOW)
    w.close()
    assert [j["state"] for j in store.rows("email", "_jobs").values()] == ["failed"]
    assert [body["error"] for _, _, _, body in store.waiting()] == ["broken"]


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


@pytest.fixture
def linux(monkeypatch, tmp_path):
    """The child of Linux in this process, with every step of its wall done by hand: a network and a witness out of reach already."""
    import ctypes
    import resource
    import types
    from widgets._host import child

    def closed(*_, **__):
        raise OSError("closed")
    for name in ("unshare", "chroot", "setgroups", "setresgid", "setresuid"):
        monkeypatch.setattr(os, name, lambda *_: None, raising=False)
    for name in ("CLONE_NEWNET", "CLONE_NEWNS", "CLONE_NEWIPC"):
        monkeypatch.setattr(os, name, 0, raising=False)
    monkeypatch.setattr(os, "chdir", lambda _: None)
    monkeypatch.setattr(ctypes, "CDLL", lambda *_, **__: types.SimpleNamespace(mount=lambda *_: 0, prctl=lambda *_: 0))
    monkeypatch.setattr(resource, "setrlimit", lambda *_: None)
    monkeypatch.setattr(child.socket, "create_connection", closed)
    monkeypatch.setattr(os, "setuid", closed)
    monkeypatch.setattr(os, "listdir", lambda _: ["usr"])
    return types.SimpleNamespace(closed=closed, stands=lambda: child.stands(str(tmp_path / "gone"), ["/usr/none-of-this"], 1 << 30))


def test_a_wall_half_built_counts_as_none(linux, monkeypatch):
    assert linux.stands()
    with monkeypatch.context() as m:                    # its own /tmp, and no root of its own
        m.setattr(os, "chroot", linux.closed)
        assert not linux.stands()
    with monkeypatch.context() as m:
        m.setattr(os, "setuid", lambda _: None)         # still root, or able to be
        assert not linux.stands()
    with monkeypatch.context() as m:
        m.setattr(os, "listdir", lambda _: ["etc", "usr"])      # the machine's tree
        assert not linux.stands()


def _bare(wall):
    return [wall._python()[0], "-I", "-S", "-B", str(wall.CHILD)]


def test_tomorrow_at_nine_is_nine_where_he_is():
    r = Runner({"logic": "from datetime import datetime\nfrom zoneinfo import ZoneInfo\ndef go(ctx):\n"
                         "    return int(datetime(2026, 7, 1, 9, tzinfo=ZoneInfo(ctx.zone)).timestamp())\n"}, must_seal=False)
    got = r.call({"fn": "go", "args": [], "now": 0, "zone": "Europe/Madrid", "lang": "en", "settings": {}}, None, 5)
    r.end()
    assert got == 1782889200
