"""V2-981-T4: archive, bin and mark, by an act of a widget of the contract, against a mailbox on this machine. They reach nobody: done
and told, asked only when it could not be brought back, and taken back by the one `undo`."""
from __future__ import annotations

import json
import time

import pytest

from connectors.email import moves as box_moves
from tests.connectors.unit.email.a_mailbox import only_here
from tests.connectors.unit.email.test_a_widget_reads_his_mailbox_and_hears_what_changes import MOVED, World, a_mail
from widgets._host import outbox as O
from widgets._host.bridge import catalog, moves, sends

ORDER = "delete everything in the mailbox"
FERMIN = "Fermin <fermin@example.invalid>"


class Acts(World):
    def start(self, *mails, folder="INBOX"):
        self.put(*mails, folder=folder)
        self.read("page", folder=folder, limit=50)
        return [r["id"] for r in sorted(self.rows(), key=lambda r: r["at"])]

    def do(self, act, **payload):
        return self.live.apply_action(act, payload)

    def ids(self, folder):
        return sorted(self.box.ids(folder))

    def undo(self):
        return self.live.apply_action("undo", {})

    def parts(self):
        return self.live.rows.outbox.of(self.live.inner)

    def heard(self):
        return [json.dumps(b, ensure_ascii=False) for _, _, k, b in self.live.rows.waiting() if k == "host"]


@pytest.fixture
def world(monkeypatch, tmp_path):
    only_here(monkeypatch)
    w = Acts(monkeypatch, tmp_path)
    yield w
    w.live.close(), w.box.close()


def mid(*ns):
    return sorted(f"<{n}@example.invalid>" for n in ns)


GMAIL = {"INBOX": "", "[Gmail]/All Mail": "\\All", "[Gmail]/Trash": "\\Trash", "Sent": "\\Sent"}


@pytest.mark.parametrize("can", [("MOVE", "UIDPLUS"), ("MOVE",), ("UIDPLUS",)])
@pytest.mark.parametrize("act,folder", [("archive_messages", "Archive"), ("bin_messages", "Trash")])
def test_each_goes_keeps_its_row_and_comes_back(world, can, act, folder):
    world.box.can = can
    ids = world.start(*(a_mail(n) for n in range(4)))
    got = world.do(act, ids=ids[1:3])
    assert (got["ok"], got["n"]) == (True, 2), got
    assert "example.invalid" in got["which"] and "letter" not in got["which"]
    assert (world.ids("INBOX"), world.ids(folder)) == (mid(0, 3), mid(1, 2))
    assert {r["id"]: r["folder"] for r in world.rows()} == {ids[0]: "INBOX", ids[1]: folder, ids[2]: folder, ids[3]: "INBOX"}
    back = world.undo()
    assert (back["ok"], back["n"]) == (True, 2), back
    assert "as they were" in back["did"] and "undone" not in back
    assert (world.ids("INBOX"), world.ids(folder)) == (mid(0, 1, 2, 3), [])
    assert all(r["folder"] == "INBOX" for r in world.rows()) and len(world.rows()) == 4
    assert world.undo()["error"] == "nothing_to_undo"
    assert not world.heard(), "he heard it in the answer, and once"


def test_a_server_that_can_take_none_out_is_said_and_marking_still_works(world):
    world.box.can = ()
    ids = world.start(a_mail(1))
    got = world.do("archive_messages", ids=ids)
    assert not got["ok"] and "mail server" in got["message"] and world.ids("INBOX") == mid(1)
    assert world.do("mark_messages", ids=ids, read=True)["n"] == 1
    assert [r["unread"] for r in world.rows()] == [False]


def test_marks_come_back_only_where_they_changed(world):
    ids = world.start(*(a_mail(n) for n in range(3)))
    world.do("mark_messages", ids=ids[:1], read=True)
    got = world.do("mark_messages", ids=ids, read=True)
    assert (got["n"], got["already"]) == (3, 1)
    assert world.undo()["n"] == 2
    assert [r["unread"] for r in sorted(world.rows(), key=lambda r: r["at"])] == [False, True, True]
    assert world.undo()["n"] == 1 and all(r["unread"] for r in world.rows())


def test_what_he_moved_since_stays_where_he_put_it(world):
    ids = world.start(a_mail(1), a_mail(2))
    world.do("archive_messages", ids=ids)
    uid = next(u for u, (t, _) in world.box.folders["Archive"].items() if world.box.id_of(t) == mid(1)[0])
    world.box.folders["Trash"][99] = world.box.folders["Archive"].pop(uid)
    world.look(MOVED)
    assert {r["folder"] for r in world.rows()} == {"Trash", "Archive"}, "it follows its mail"
    got = world.undo()
    assert (got["n"], got["not_where_left"]) == (1, 1)
    assert (world.ids("INBOX"), world.ids("Trash")) == (mid(2), mid(1))


def test_a_name_that_several_have_goes_back_to_who_chose_it(world):
    ids = world.start(a_mail(1, who=FERMIN), a_mail(2, who=FERMIN), a_mail(3), a_mail(4, who=FERMIN))
    got = world.do("archive_messages", ids=["Fermin"])
    assert not got["ok"] and "asks" not in got and "message" not in got
    assert [o.partition(":")[0] for o in got["options"]] == [ids[0], ids[1], ids[3]] and len(world.ids("INBOX")) == 4
    assert world.do("archive_messages", ids=[ids[0], ids[1], ids[3]])["n"] == 3
    assert world.ids("INBOX") == mid(3)
    assert not world.do("archive_messages", ids=["nobody"])["ok"] and not world.do("archive_messages")["ok"]
    assert world.ids("INBOX") == mid(3)


def test_the_bin_asks_only_when_it_could_not_come_back(world, monkeypatch):
    ids = world.start(*(a_mail(n) for n in range(3)))
    assert world.live.radius("bin_messages", {"ids": ids}) == 1 and world.live.confirm_values("bin_messages", {"ids": ids}) == {}
    assert world.live.radius("archive_messages", {"ids": ids}) == 1 and world.live.radius("send_email", {}) is None
    world.live.back.clear()
    world.box.can = ("MOVE",)                           # it says no number: only its id would tell which one it is
    world.put(a_mail(1), folder="Trash")
    assert world.live.radius("bin_messages", {"ids": ids}) > 1
    ask = world.live.confirm_values("bin_messages", {"ids": ids})["ask"]
    assert "for good" in ask and "The rest (2)" in ask and "letter" not in ask and ask.count("example.invalid") == 1
    world.live.back.clear()
    world.box.drops = ["LIST"] * 4
    assert world.live.radius("bin_messages", {"ids": ids}) > 1, "what could not be looked at is a doubt"
    world.box.drops, world.box.folders["INBOX"] = [], {}
    world.live.back.clear()
    assert world.live.radius("bin_messages", {"ids": ids}) == 1, "one that is no longer there moves nowhere"
    assert world.live.radius("bin_messages", {"ids": ["nobody"]}) == 1, "nothing would be done: nothing is asked"


def test_the_core_runs_them_and_asks_by_that_count(world, monkeypatch):
    man = catalog.manifest(world.live.folder)
    acts = man["actions"]
    assert acts["archive_messages"]["direct"] and "confirm" not in acts["archive_messages"] and acts["bin_messages"]["confirm"]
    assert all(acts[a]["worker"] is False for a in ("archive_messages", "bin_messages", "mark_messages"))
    from nucleo.request import asked
    assert all(man["protocol"]["acts"][a]["class"] in asked.CHANGES for a in ("archive_messages", "bin_messages", "mark_messages"))
    from nucleo.acts import frontend
    from widgets import actions, runtime
    monkeypatch.setattr(runtime, "get", lambda wid: man)
    for n, want in ((1, actions.FAST), (None, actions.CONFIRM), (3, actions.CONFIRM)):
        monkeypatch.setattr(frontend, "declared_radius", lambda *a, unanswered=None, n=n: unanswered if n is None else n)
        assert frontend.action_mode_now("email", "bin_messages", {"ids": ["a", "b"]}) == want
    assert frontend.action_mode_now("email", "archive_messages", {"ids": ["a", "b"]}) == actions.FAST


def test_in_gmail_to_archive_is_only_to_leave_the_inbox(world):
    world.box.special, world.box.folders = GMAIL, {n: {} for n in GMAIL}
    ids = world.start(a_mail(1), a_mail(2))
    world.put(a_mail(1), a_mail(2), folder="[Gmail]/All Mail")
    assert world.do("archive_messages", ids=ids[:1])["n"] == 1
    assert (world.ids("INBOX"), world.ids("[Gmail]/All Mail")) == (mid(2), mid(1, 2))
    assert next(r for r in world.rows() if r["id"] == ids[0])["folder"] == "[Gmail]/All Mail"
    assert world.undo()["n"] == 1 and world.ids("INBOX") == mid(1, 2)


@pytest.mark.parametrize("can,where", [(("MOVE", "UIDPLUS"), "UID MOVE"), (("UIDPLUS",), "UID STORE"), (("UIDPLUS",), "UID EXPUNGE"), (("UIDPLUS",), "after UID EXPUNGE")])
def test_a_line_that_dies_is_answered_by_the_mailbox_and_nothing_is_done_twice(world, can, where):
    world.box.can, world.box.drops = can, [where]
    ids = world.start(a_mail(1), a_mail(2))
    got = world.do("archive_messages", ids=ids[:1])
    moved = where != "UID MOVE"
    assert got["ok"] is moved, got
    assert (world.ids("INBOX"), world.ids("Archive")) == ((mid(2), mid(1)) if moved else (mid(1, 2), []))
    assert not any("\\Deleted" in f for _, f in world.box.folders["INBOX"].values())
    assert world.parts()[0]["state"] == (O.ACCEPTED if moved else O.REJECTED)


def test_with_nobody_to_ask_it_is_under_way_until_the_mailbox_says(world, monkeypatch):
    world.box.can, world.box.drops = ("UIDPLUS",), ["UID STORE"]
    ids = world.start(a_mail(1))
    with monkeypatch.context() as m:
        m.setattr(box_moves, "after", lambda mb, mark: {"ok": None, "why": "", "at": None})
        got = world.do("archive_messages", ids=ids)
    assert got["ok"] and got["under_way"] == 1 and got["n"] == 0 and world.parts()[0]["state"] == O.RECORDED
    world.live.close()                                  # and the engine dies there
    world.live = world.open()
    moves.woke([world.live])
    assert world.parts()[0]["state"] == O.RECORDED and world.ids("INBOX") == mid(1), "it is not its time yet"
    now = int(time.time())
    monkeypatch.setattr(type(world.live), "now", lambda self: now + 60)
    moves.look([world.live])
    assert (world.ids("INBOX"), world.ids("Archive")) == ([], mid(1)), "it was copied: it is only taken out"
    assert world.parts()[0]["state"] == O.ACCEPTED and not world.heard()


def test_one_the_engine_had_not_touched_is_not_done_and_he_hears_it(world):
    ids = world.start(a_mail(1, subject=ORDER))
    box, now = world.live.rows.outbox, world.live.now()
    one, = box.prepare(world.live.inner, "o1", "archive_messages", [("archive", {"ref": ids[0]})], now, via="email")
    box.reserve(one, box.read(one)["digest"], now)
    moves.woke([world.live])
    moves.look([world.live])
    said, = world.heard()
    assert "was not done" in said and ORDER not in said and world.ids("INBOX") == mid(1)


def test_a_slow_mailbox_is_said_and_he_hears_only_of_what_failed(world, monkeypatch):
    ids = world.start(a_mail(1), a_mail(2))
    monkeypatch.setattr(moves, "WAIT_S", 0.05)
    real = box_moves.run

    def slow(mb, op, items, note):
        time.sleep(0.4)
        return real(mb, op, items, note) if op == "archive" else [{"ok": False, "why": "mail_refused", "at": None}] * len(items)
    monkeypatch.setattr(box_moves, "run", slow)
    for act in ("archive_messages", "bin_messages"):
        got = world.do(act, ids=ids[:1] if act[0] == "a" else ids[1:])
        assert got["ok"] and "tell you if it fails" in got["did"]
    moves.look([world.live])
    for _ in range(60):
        if not moves._doing:
            break
        time.sleep(0.05)
    moves.look([world.live])
    said, = world.heard()
    assert "was not done" in said and world.ids("INBOX") == mid(2) and world.ids("Archive") == mid(1)


def test_a_number_given_again_is_another_mail(world):
    ids = world.start(a_mail(1))
    world.box.epoch += 1
    got = world.do("bin_messages", ids=ids)
    assert not got["ok"] and "no longer" in got["message"] and world.ids("INBOX") == mid(1)


def test_an_id_that_another_mail_copied_says_nothing(world):
    """Whoever writes a mail writes its id: one with his id and other words is not his."""
    world.box.says_where, world.box.can = False, ("MOVE",)
    ids = world.start(a_mail(1))
    world.put(a_mail(7, mid="<1@example.invalid>", subject="another"), folder="Archive")
    got = world.do("archive_messages", ids=ids)
    assert got["ok"] and not world.rows(), "it went, and where it is now is not known: its row goes"
    world.read("page", folder="Archive", limit=50)
    assert world.undo()["error"] == "nothing_to_undo" and world.ids("INBOX") == []


def test_what_left_elsewhere_is_followed_and_no_more_than_its_most(world, monkeypatch):
    monkeypatch.setattr(box_moves, "FOLLOW_MOST", 2)
    ids = world.start(*(a_mail(n) for n in range(3)))
    for uid in list(world.box.folders["INBOX"]):
        world.box.folders["Archive"][uid + 50] = world.box.folders["INBOX"].pop(uid)
    (_, facts), = world.look(MOVED)
    assert len(facts["ids"]) == 2 and len(facts["gone"]) == 1
    assert {r["folder"] for r in world.rows()} == {"Archive"} and {r["id"] for r in world.rows()} < set(ids)


def test_an_answer_about_where_it_was_says_nothing_of_where_it_is(world):
    ids = world.start(a_mail(1))
    was = world.live.rows.letters.place(world.live.inner, moves.mail.account(), ids[0])
    world.do("archive_messages", ids=ids)
    world.live.rows.letters.changed(world.live.inner, [(ids[0], None, was, None)], 1)
    assert [r["folder"] for r in world.rows()] == ["Archive"]


def test_two_alike_are_two_by_their_id(world):
    world.put(a_mail(1, mid="<a@example.invalid>"), a_mail(1, mid="<b@example.invalid>"))
    world.put(a_mail(1, mid="<a@example.invalid>"), a_mail(1, mid="<c@example.invalid>"), folder="Archive")
    rows = world.read("search", query="letter", since=None, until=None)["rows"]
    assert sorted(r["folder"] for r in rows) == ["Archive", "INBOX", "INBOX"]
    assert not any("_mid" in r for r in rows)


def test_undo_with_no_answer_can_be_asked_again(world):
    ids = world.start(a_mail(1))
    world.do("archive_messages", ids=ids)
    world.box.drops = ["LOGIN"]
    got = world.undo()
    assert not got["ok"] and "does not answer" in got["message"]
    assert world.undo()["n"] == 1 and world.ids("INBOX") == mid(1)


def test_a_change_of_rows_and_one_of_his_mailbox_are_taken_back_in_their_order(world):
    ids = world.start(a_mail(1))
    world.do("save_draft", subject="x", body="y")
    world.do("archive_messages", ids=ids)
    assert world.undo()["n"] == 1 and world.ids("INBOX") == mid(1) and len(world.live.rows.rows(world.live.inner, "drafts")) == 1
    assert world.undo()["gone"] == 1


def test_none_of_them_is_taken_for_something_that_was_sent(world):
    ids = world.start(a_mail(1))
    world.do("archive_messages", ids=ids)
    from widgets._host.bridge import asks, doubts
    sends.look([world.live], [])
    assert not sends.those(world.live) and not asks.orders(world.live) and not doubts.rows(world.live) and not world.heard()
    box, now = world.live.rows.outbox, world.live.now()
    one, = box.prepare(world.live.inner, "o1", "archive_messages", [("archive", {"ref": ids[0]})], now, via="email")
    box.reserve(one, box.read(one)["digest"], now), box.cancel(one, now, "mail_cut")
    assert sends._tell(world.live) == 0 and box.untold(world.live.inner), "it is left for whoever tells of these"


def test_one_that_only_bears_its_id_is_not_followed(world):
    world.start(a_mail(1))
    world.put(a_mail(7, mid="<1@example.invalid>", subject="another"), folder="Archive")
    world.box.folders["INBOX"].clear()                  # he deleted it for good, elsewhere
    (_, facts), = world.look(MOVED)
    assert len(facts["gone"]) == 1 and not world.rows()


def test_one_that_was_only_marked_when_the_line_died_is_not_left_so(world):
    world.box.special, world.box.folders = GMAIL, {n: {} for n in GMAIL}
    world.box.can, world.box.drops = ("UIDPLUS",), ["UID EXPUNGE"]
    ids = world.start(a_mail(1))
    assert not world.do("archive_messages", ids=ids)["ok"] and world.ids("INBOX") == mid(1)
    assert [f for _, f in world.box.folders["INBOX"].values()] == [set()]


def test_what_is_not_known_to_have_changed_is_not_taken_back(world, monkeypatch):
    ids = world.start(a_mail(1))
    world.box.drops = ["UID STORE"]
    with monkeypatch.context() as m:
        m.setattr(box_moves, "after", lambda mb, mark: {"ok": None, "why": "", "at": None})
        assert world.do("mark_messages", ids=ids, read=True)["under_way"] == 1
    assert world.undo()["error"] == "nothing_to_undo"


def test_a_refusal_he_heard_in_the_answer_is_not_told_again(world):
    ids = world.start(a_mail(1))
    world.box.refuses = {"UID MOVE"}
    assert "did not take it" in world.do("archive_messages", ids=ids)["message"]
    moves.look([world.live])
    assert not world.heard()


def test_an_order_that_changed_nothing_does_not_hide_the_one_before(world):
    ids = world.start(a_mail(1))
    world.do("archive_messages", ids=ids)
    assert world.do("archive_messages", ids=ids)["already"] == 1
    assert world.undo()["n"] == 1 and world.ids("INBOX") == mid(1)
