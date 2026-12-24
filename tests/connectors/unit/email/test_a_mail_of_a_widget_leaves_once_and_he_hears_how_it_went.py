"""V2-981-T4: a part of a contract widget, from his yes to what reached the mailbox, and what he hears of it.

The widget is the email pilot; the mailbox, its IMAP and SMTP, is on this machine (`a_mailbox`); the connector drains its own
queue. Time is given by hand.
"""
from __future__ import annotations

import asyncio
from email import message_from_bytes
from pathlib import Path

import pytest

from connectors import exit as door
from connectors.email import config
from connectors.email.service import orders
from connectors.messaging import ingest
from tests.connectors.unit.email.a_mailbox import ABox, only_here
from widgets import store
from widgets._host import outbox as O
from widgets._host.bridge import sends, told
from widgets._host.bridge.installed import Live

PILOT = Path(__file__).resolve().parents[3] / "browser/unit/widgets/contract_pilots/email"
ANA, BO = "ana@example.invalid", "bo@example.invalid"
MAIL = {"to": [ANA], "cc": None, "subject": "hello", "body": "hi", "files": None}


class World:
    def __init__(self, monkeypatch, tmp_path):
        self.box, self.clock, self.heard, self.events, self.voice = ABox(), 1_800_000_000, [], [], []
        monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setattr(config, "mailbox", self.box.mailbox)
        monkeypatch.setattr(config, "signature_lines", lambda: ["a signature he was not shown"])
        monkeypatch.setattr(orders, "_tell_the_voice", self.voice.append)
        monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
        monkeypatch.setattr(told, "tell", lambda title, inner, number, body, now, done: (self.heard.append(body["text"]), done()))
        monkeypatch.setattr("widgets._host.bridge.installed.time.time", lambda: self.clock)
        monkeypatch.setattr("i18n.runtime.active_code", lambda: "en")
        monkeypatch.setattr(orders._svc, "_send_inbox", ingest.SendInbox("email"))
        monkeypatch.setattr(sends, "_heard", {})
        monkeypatch.setattr(sends, "_looked", {})
        self.place = tmp_path / "w"
        self.place.mkdir()
        self.live = self.open()
        deliver = self.live.widget.deliver
        monkeypatch.setattr(self.live.widget, "deliver", lambda e, *a, **k: (self.events.append((e["id"], e["state"])), deliver(e, *a, **k))[1])
        sends.listen()

    def open(self):
        return Live("email", str(PILOT), str(self.place))

    def ask(self, order="o1", **fields):
        ids, got = sends.prepare(self.live, "send_email", {**MAIL, **fields}, order)
        return ids[0] if ids else got

    def yes(self, id):
        assert self.live.rows.outbox.reserve(id, self.live.rows.outbox.read(id)["digest"], self.clock)
        return sends.leave(self.live, id, door.HAND)

    def beat(self, after=0, connector=True):
        """The connector takes its queue, and the bridge looks `after` so many seconds."""
        if connector:
            asyncio.run(orders._drain_sends(self.box.mailbox()))
        self.clock += after
        return sends.look([self.live], sends.answers())

    def state(self, id):
        return self.live.rows.outbox.read(id)["state"]

    def unknown(self, cut="after the text", **fields):
        """A mail that ended unknown, and the server well again."""
        self.box.cut = cut
        id = self.ask(**fields)
        assert self.yes(id) == "" and self.beat() and self.state(id) == O.UNCERTAIN
        self.box.cut = ""
        return id

    def again(self, id, order="o2"):
        return self.live.rows.outbox.again(id, order, self.clock)


@pytest.fixture
def world(monkeypatch, tmp_path):
    only_here(monkeypatch)
    w = World(monkeypatch, tmp_path)
    yield w
    w.live.close()
    w.box.close()


def _body(world, n=0):
    return message_from_bytes(world.box.left[n][1]).get_payload(0).get_payload(decode=True).decode()


def test_nothing_leaves_without_his_yes_and_with_it_once(world):
    id = world.ask()
    assert world.ask() == id and sends.leave(world.live, id, door.HAND) == "not_waiting"
    world.beat()
    assert world.box.left == []
    assert world.yes(id) == "" and sends.leave(world.live, id, door.HAND) == "not_waiting"
    assert world.beat() == 1 and world.state(id) == O.ACCEPTED and world.beat() == 0
    assert [to for to, _ in world.box.left] == [[ANA]] and _body(world) == "hi", "as he was shown it: no signature he did not see"
    assert world.heard == [] and world.events == [(id, O.ACCEPTED)]


def test_he_hears_who_was_refused_and_only_then(world):
    world.box.unknown = (BO,)
    id = world.ask(cc=[BO])
    world.yes(id), world.beat()
    assert world.state(id) == O.ACCEPTED
    [said] = world.heard
    assert said == f"The mail “hello” went to {ANA}. The server refused {BO}."
    world.box.unknown = ()
    world.yes(world.ask("o2", cc=[BO])), world.beat()
    assert len(world.heard) == 1 and len(world.box.left) == 2


def test_one_refused_whole_is_said_by_the_connector_and_not_twice(world):
    world.box.cut = "refuses the text"
    id = world.ask()
    world.yes(id), world.beat()
    assert world.state(id) == O.REJECTED and world.heard == [] and len(world.voice) == 1


def test_one_that_may_have_left_is_said_and_looked_for_and_not_sent_again(world):
    id = world.unknown()
    assert len(world.heard) == 1 and "don't know" in world.heard[0] and world.voice == []
    assert world.beat() == 0, "not yet"
    assert world.beat(sends.LOOKS[0]) == 1 and world.state(id) == O.ACCEPTED
    assert world.heard[1:] == [f"The mail “hello” to {ANA} did leave: it is in Sent."] and len(world.box.left) == 1


def test_one_that_is_not_in_sent_stays_unknown_and_is_looked_for_so_many_times(world, monkeypatch):
    looks = []
    id = world.unknown("loses the text")
    monkeypatch.setattr("connectors.email.mailbox.Mailbox.was_sent", lambda self, mid: looks.append(mid))
    for _ in range(12):
        world.beat(sends.LOOKS[-1])
    assert len(looks) == len(sends.LOOKS) and world.state(id) == O.UNCERTAIN and len(world.heard) == 1


def test_his_second_try_is_the_same_mail_byte_by_byte(world, monkeypatch):
    id = world.unknown("loses the text")
    kept = world.live.rows.db.execute("SELECT mail FROM part WHERE id=?", (id,)).fetchone()[0]
    monkeypatch.setattr("connectors.email.mailbox.smtp.formatdate", lambda **_: "another day")
    new = world.again(id)
    assert world.yes(new) == "" and world.beat() and world.state(new) == O.ACCEPTED
    assert [text for _, text in world.box.left] == [kept]


@pytest.mark.parametrize("yes", [False, True])
def test_a_second_try_that_was_not_needed_does_not_leave_and_he_hears_it(world, yes):
    id = world.unknown()
    new = world.again(id)
    if yes:
        world.live.rows.outbox.reserve(new, world.live.rows.outbox.read(new)["digest"], world.clock)
    assert world.beat(sends.LOOKS[0]) == 1 and (world.state(id), world.state(new)) == (O.ACCEPTED, O.CANCELLED)
    assert world.heard[1:] == [f"The mail “hello” to {ANA} had already left: it is in Sent, so I did not send it again."]
    assert sends.leave(world.live, new, door.HAND) == "not_waiting" and len(world.box.left) == 1
    assert (new, O.CANCELLED) in world.events


@pytest.mark.parametrize("counted, word", [(True, "counted"), (False, "dropped")])
def test_his_word_ends_one_nobody_knows_about(world, counted, word):
    id = world.unknown("loses the text")
    new = world.again(id)
    assert sends.end(world.live, id, counted)
    box = world.live.rows.outbox
    assert (world.state(id), box.read(id)["error"], world.state(new)) == (O.ENDED, word, O.CANCELLED)
    assert box.leaving(new)[1] is None and world.again(id, "o3") == "", "nothing is kept to send it with"
    said = len(world.heard)
    assert world.beat(sends.LOOKS[-1]) == 0 and len(world.heard) == said and world.box.left == [], "nor looked for, nor said again"
    assert not sends.end(world.live, id, counted) and {(id, O.ENDED), (new, O.CANCELLED)} <= set(world.events)
    assert sends.came(world.live, id, O.ACCEPTED) and world.state(id) == O.ACCEPTED, "a late receipt is taken"


def test_only_one_nobody_knows_about_is_ended_by_his_word(world):
    waits = world.ask()
    assert not sends.end(world.live, waits, False) and world.state(waits) == O.PREPARED
    world.yes(waits)
    assert not sends.end(world.live, waits, False) and world.beat() and not sends.end(world.live, waits, True)
    assert world.state(waits) == O.ACCEPTED


def test_one_is_not_ended_while_its_second_try_is_on_its_way(world):
    id = world.unknown("loses the text")
    new = world.again(id)
    assert world.yes(new) == "" and not sends.end(world.live, id, False) and world.beat()
    assert world.state(new) == O.ACCEPTED and len(world.box.left) == 1


def test_a_draft_goes_free_when_he_ends_what_it_sent(world):
    box = world.live.rows.outbox
    make = lambda order: box.prepare("email", order, "send_email", [("send", {**MAIL, "account": None})], world.clock, of="draft-1")
    [id] = make("o1")
    world.box.cut = "loses the text"
    assert world.yes(id) == "" and world.beat() and make("o2") == [], "it may have left"
    assert sends.end(world.live, id, False) and len(make("o3")) == 1


def test_with_no_answer_it_is_unknown_and_a_late_one_is_taken(world):
    id = world.ask()
    world.yes(id)
    assert world.beat(sends.LATE_S, connector=False) == 0 and world.beat(1, connector=False) == 1 and world.state(id) == O.UNCERTAIN
    assert world.beat() == 1 and world.state(id) == O.ACCEPTED and len(world.box.left) == 1


def test_what_was_on_its_way_when_the_engine_ended_is_unknown_when_it_starts(world):
    id = world.ask()
    world.yes(id)
    waits = world.ask("o2")
    sends.woke([world.live])
    assert (world.state(id), world.state(waits)) == (O.UNCERTAIN, O.PREPARED) and len(world.heard) == 1


def test_an_answer_that_comes_twice_is_told_once(world):
    world.box.unknown = (BO,)
    id = world.ask(cc=[BO])
    world.yes(id), world.beat()
    ingest.publish_msg_out("email", {"ref": id, "refused": [BO]})
    assert world.beat() == 0 and len(world.heard) == 1 and world.events == [(id, O.ACCEPTED)]


def test_the_answers_to_orders_of_others_are_not_taken_for_its_own(world):
    ingest.publish_send({"platform": "email", "to": ANA, "text": "hi", "ref": "somebody-else"})
    assert world.beat() == 0 and len(world.box.left) == 1 and world.events == []


@pytest.mark.parametrize("lane", ["", "made-up"])
def test_a_road_nobody_declared_sends_nothing(world, lane):
    id = world.ask()
    world.live.rows.outbox.reserve(id, world.live.rows.outbox.read(id)["digest"], world.clock)
    sends.leave(world.live, id, lane)
    assert world.beat() == 1 and world.state(id) == O.REJECTED and world.box.left == []


def test_the_file_he_added_leaves_with_its_name_and_never_a_path(world):
    blob = world.live.rows.blobs.enter("email", b"%PDF", "pick", world.clock, type="application/pdf", name="../../a/bill.pdf")["blob"]
    world.yes(world.ask(files=[blob])), world.beat()
    [text, file] = message_from_bytes(world.box.left[0][1]).get_payload()
    assert file.get_filename() == "bill.pdf" and file.get_payload(decode=True) == b"%PDF"


def test_what_cannot_be_written_is_cancelled_and_says_why(world, monkeypatch):
    id = world.ask(files=["not-its-own"])
    assert world.yes(id) == "no_file" and world.state(id) == O.CANCELLED
    monkeypatch.setattr(config, "mailbox", lambda: None)
    id = world.ask("o2")
    assert world.yes(id) == "no_account" and world.state(id) == O.CANCELLED and world.box.left == []


def test_the_widget_reads_what_became_of_its_parts(world):
    from widgets._host.doors import PAINT, Doors
    id = world.ask()
    world.yes(id), world.beat()
    [row] = Doors(world.live.widget, PAINT, world.clock)(["rows", "_outbox", "list"], [], {})
    assert (row["id"], row["act"], row["state"], row["part"]["to"]) == (id, "send_email", O.ACCEPTED, [ANA]) and "mail" not in row


def test_the_acts_that_have_no_road_yet_say_so(world):
    assert sends.prepare(world.live, "archive_messages", {"ids": ["x"]}, "o1") == ([], {"ok": False, "error": "no_road"})


def test_one_that_may_have_left_is_not_offered_by_another_channel(monkeypatch):
    from widgets.mensajeria import owner
    offered = []
    monkeypatch.setattr(owner, "_offer_after_failure", offered.append)
    monkeypatch.setattr(owner, "_settle", lambda *a, **k: None)
    for code in (ingest.UNCERTAIN, ""):
        o = owner._Owner()
        monkeypatch.setattr(o, "_drain", lambda sub: [{"platform": "email", "ref": "r1", "reason": "x", "code": code}])
        o._apply_send_failures()
    assert [e["code"] for e in offered] == [""]
