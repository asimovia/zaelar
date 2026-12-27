"""V2-981-T4: what a part is, who it is for and how it is written, is known by the connector it leaves by. Whoever keeps the parts asks it, and
another road is one line of `sends.ROADS`: here, a noticeboard that has neither subject, nor addresses, nor copies.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from connectors import exit as door
from connectors.email import road as by_mail
from connectors.messaging import ingest
from tests.connectors.unit.email.a_mailbox import ME
from tests.connectors.unit.email.test_a_mail_of_a_widget_leaves_once_and_he_hears_how_it_went import ANA, BO, MAIL, PILOT, world  # noqa: F401
from widgets._host import catalog as tables, outbox as O
from widgets._host.bridge import asks, doubts, installed, sends

POST = {"where": "the kitchen", "words": "there is bread"}


class Board:
    """The questions of `connectors/email/road`, answered by a noticeboard."""
    found, wrote = None, []
    ready = staticmethod(lambda op, body, where: ({**body, "words": body["words"] + "."}, ""))
    no_place = staticmethod(lambda body: "")
    cannot = staticmethod(lambda body: "" if body["where"] else "no_address")
    takes_orders = staticmethod(lambda: True)
    to = who = staticmethod(lambda body: [body["where"]])
    copies = files = staticmethod(lambda body: [])
    same = staticmethod(str.casefold)
    what = text = staticmethod(lambda body: body["words"])
    order = staticmethod(lambda body, mail, mark: {"pinned": mail, "mid": mark})

    about = staticmethod(lambda body: {})
    carried = staticmethod(lambda body: 0)
    alike = staticmethod(lambda body: (body["where"], body["words"]))

    @classmethod
    def write(cls, body, paths, where):
        return body["words"].encode(), "mark"

    @classmethod
    def find(cls, body, mark):
        return cls.found


@pytest.fixture
def board(world, monkeypatch, tmp_path):
    """The pilot, with a noticeboard in the place of its mails. Its op is called as the one of email."""
    shape = {"where": "text:80", "words": "text:1000"}
    monkeypatch.setitem(tables.CONNECTORS, "board", {"gives": "his noticeboard", "reads": {}, "sets": {}, "events": {},
                                                     "sends": {"send": {"kind": "messaging.post@board", "part": shape}}})
    monkeypatch.setitem(sys.modules, "a_board", Board)
    monkeypatch.setitem(sends.ROADS, ("board", "send"), "a_board")
    folder = tmp_path / "email"
    shutil.copytree(PILOT, folder)
    man = json.loads((folder / "widget.json").read_text())
    man["acts"]["send_email"]["to"]["connector"], man["uses"]["connector:board"] = "board", {}
    (folder / "widget.json").write_text(json.dumps(man))
    logic = (folder / "logic.py").read_text()
    (folder / "logic.py").write_text(re.sub(r'\{"send": \[\{"to": to, .*\}\]\}', '{"send": [{"where": to[0], "words": body}]}', logic, count=1))
    (tmp_path / "w2").mkdir()
    live = installed.Live("email", str(folder), str(tmp_path / "w2"))
    order = {"to": [POST["where"]], "subject": "none", "body": POST["words"]}
    yield SimpleNamespace(live=live, order=order, heard=world.heard, world=world)
    live.close()


def test_another_road_asks_leaves_and_ends_with_no_mail_in_it(board, monkeypatch):
    left = []
    monkeypatch.setattr(door, "leave", lambda kind, order: left.append(order))
    live = board.live
    says = asks.values(live, "send_email", board.order)
    assert POST["where"] in says["ask"] and "there is bread." in says["ask"] and says["who"] == POST["where"]
    assert asks.kind(live, "send_email", board.order) == "messaging.post@board"
    held = asks.bound(live, "send_email", board.order)
    assert asks.go(live, "send_email", {**held, "_lane": door.stamp(door.WORKER)})["ok"]
    [[id, _]] = held[asks.SHOWN]
    assert left == [{"pinned": b"there is bread.", "mid": "mark", "platform": "board", "lane": door.WORKER, "ref": id}]
    sends.look([live], [(ingest.TOPIC_MSG_OUT, {"ref": id})])
    [row] = asks.orders(live)
    assert (row["state"], row["to"], row["subject"]) == ("sent", POST["where"], "there is bread.")


@pytest.mark.parametrize("found, state", [(True, O.ACCEPTED), (False, O.UNCERTAIN)])
def test_one_in_doubt_is_looked_for_where_it_was_left(board, monkeypatch, found, state):
    monkeypatch.setattr(door, "leave", lambda kind, order: None)
    monkeypatch.setattr(Board, "found", found)
    live = board.live
    held = asks.bound(live, "send_email", board.order) if asks.values(live, "send_email", board.order) else {}
    asks.go(live, "send_email", {**held, "_lane": door.stamp(door.WORKER)})
    [[id, _]] = held[asks.SHOWN]
    sends.woke([live])
    assert [r["what"] for r in doubts.rows(live)] == ["there is bread."] and "the kitchen" in board.heard[-1]
    board.world.clock += sends.LOOKS[0]
    sends.look([live])
    assert live.rows.outbox.read(id)["state"] == state


def test_one_of_another_road_whose_act_is_gone_is_looked_for_by_its_own(board, monkeypatch):
    """Two connectors whose op has one name: which of them it left by is written in the part, not looked for in the table."""
    monkeypatch.setattr(door, "leave", lambda kind, order: None)
    monkeypatch.setattr(Board, "found", True)
    live = board.live
    asks.values(live, "send_email", board.order)
    held = asks.bound(live, "send_email", board.order)
    asks.go(live, "send_email", {**held, "_lane": door.stamp(door.WORKER)})
    [[id, _]] = held[asks.SHOWN]
    del live.man["acts"]["send_email"]
    sends.woke([live])
    board.world.clock += sends.LOOKS[0]
    sends.look([live])
    assert live.rows.outbox.read(id)["state"] == O.ACCEPTED


def test_what_leaves_by_the_bridge_names_no_connector_but_in_its_table():
    """Whoever keeps the parts knew the mailbox, his signature and how an address is written: a second road was a second copy of each."""
    for name in ("sends", "asks", "doubts"):
        code = Path(sys.modules[f"widgets._host.bridge.{name}"].__file__).read_text(encoding="utf-8")
        assert not re.search(r"connectors\.email(?!\.road\")|parseaddr|\[\"(subject|cc|body|account)\"\]", code), name


def test_one_whose_act_is_gone_from_its_widget_is_still_looked_for(world):
    id = world.unknown()
    del world.live.man["acts"]["send_email"]
    assert sends.road(world.live.rows.outbox.read(id)) is by_mail
    world.clock += sends.LOOKS[0]
    world.beat()
    assert world.state(id) == O.ACCEPTED and ANA in world.heard[-1] and MAIL["subject"] in world.heard[-1]


def test_a_mail_reaches_its_copies_too_and_leaves_from_the_mailbox_it_was_written_for(world, monkeypatch):
    body = {**MAIL, "cc": [f"Bo B <{BO}>"], "account": None}
    assert by_mail.who(body) == [ANA, f"Bo B <{BO}>"] and by_mail.no_place(body) == ""
    assert by_mail.no_place({**body, "account": BO}) == by_mail.cannot({**body, "account": BO}) == "other_account"
    assert by_mail.cannot({**body, "cc": ["Bo"]}) == "no_address"
    mail, mark = by_mail.write(body, [], None)
    order = by_mail.order(body, mail, mark)
    monkeypatch.setattr("connectors.email.config.mailbox", lambda: None)
    assert by_mail.find(body, mark) is None and by_mail.write(body, [], None) == (None, "no_account"), "he took it away meanwhile"
    assert order["accountId"] == ingest.account_ref("email", ME) and order["mid"] == mark


def test_whoever_was_refused_is_not_said_to_have_it_however_the_address_is_written(world):
    world.box.unknown = (BO,)
    id = world.ask(cc=[f"Bo B <{BO.upper()}>"])
    world.live.rows.outbox.reserve(id, world.live.rows.outbox.read(id)["digest"], world.clock)
    sends.leave(world.live, id, door.HAND)
    sends.look([world.live], [(ingest.TOPIC_MSG_OUT, {"ref": id, "refused": [BO]})])
    assert len(world.heard) == 1 and world.heard[0].casefold().count(BO) == 1, "once, as the one who does not have it"
