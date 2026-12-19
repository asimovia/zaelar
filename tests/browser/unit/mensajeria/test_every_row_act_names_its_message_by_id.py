"""V2-965 P1 — every row act of the messaging card names its object by the collection's STABLE id, on every surface.

Class: a row act addressed by its place on a screen. A place moves the moment another row leaves, is read by four
numberings (list, thread, mail folder, brief), and a worker has no screen — so the act reached another message, or a
batch of replies was N acts with N questions, or the errand was «done» at its first send. The id (`messageId`,
`platform|chatId|messageId`; `chatId`, `platform|chatId`) is the one name every surface sends: the operator's buttons,
his voice (a place resolved by the card's own `ref_index`), a numbered brief's tag, a worker's call.

Varied: three people in one batch (one question, one row, N parts); a bare id two Telegram chats share; a mail that left
the list; a place past the screen's end; a stored call with a place beside its id, and alone; two acts in one errand.
Invented people only.

Disarm: give `reply` back a per-part order (`outbox_parts` skipped) → `test_a_batch_of_replies_is_one_act_one_row_n_parts`
goes red; hand the errand back on the first receipt again → `test_an_errand_goes_back_to_its_worker_only_with_its_last_act` goes red.
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest

from tests.waiting import until

from widgets import store as wstore
from widgets.mensajeria import data

ROOT = Path(__file__).resolve().parents[4]
CARD = ROOT / "widgets" / "mensajeria"

_PEOPLE = [("Ana Ruiz", "34611"), ("Luis Gil", "34622"), ("Marta Sol", "34633")]


@pytest.fixture
def box(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(wstore, "_last_hash", {})
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    consent._reset_for_tests()
    db = data.load_db()
    db["platforms"] = {"whatsapp": {"status": "connected"}, "telegram": {"status": "connected"},
                       "email": {"status": "connected"}}
    db["items"] = [{"platform": "whatsapp", "chatId": cid, "senderId": cid, "messageId": f"w{i}", "from": name,
                    "body": f"¿vienes {i}?", "ts": 100.0 + i, "dir": "in"} for i, (name, cid) in enumerate(_PEOPLE)]
    wstore.save("mensajeria", db)
    yield data
    consent._reset_for_tests()


def _batch():
    return {"replies": [{"messageId": f"whatsapp|{cid}|w{i}", "text": f"sí, {name.split()[0]}"}
                        for i, (name, cid) in enumerate(_PEOPLE)]}


# ── one declaration: the manifest and the card's JS ──────────────────────────────────────────────────────────────────

def _manifest() -> dict:
    return json.loads((CARD / "manifest.json").read_text(encoding="utf-8"))


def test_no_act_takes_a_place_and_every_row_act_takes_its_collections_id():
    m = _manifest()
    assert m["collections"]["items"]["id"] == "messageId" and m["collections"]["chats"]["id"] == "chatId"
    for name, spec in m["actions"].items():
        assert "n" not in (spec.get("payload") or {}), f"`{name}` still declares a place (`n`)"
        ref = spec.get("ref")
        key = ref.get("key") if isinstance(ref, dict) else ref
        if key and name not in ("add_to_group", "remove_from_group", "edit_group", "leave_group"):
            assert key in ("messageId", "chatId", "key", "ref", "contact", "name"), f"`{name}` names its row by `{key}`"


_CALL = re.compile(r"ctx\.action\(\s*\"(\w+)\"\s*,\s*\{([^{}]*)\}")
_KEY = re.compile(r"(?:^|,)\s*(\w+)\s*(?::|(?=,|$))")


def test_every_key_the_cards_js_sends_is_declared_in_its_manifest():
    """One declaration, two surfaces: a key the operator's button sends that its act does not declare is read by nobody
    (or by a reader the model's door refuses) — the buttons and the voice drift apart."""
    from widgets import contract
    acts = _manifest()["actions"]
    seen = 0
    for f in sorted((CARD / "js").glob("*.js")) + [CARD / "widget.js"]:
        for act, body in _CALL.findall(f.read_text(encoding="utf-8")):
            spec = acts.get(act)
            assert spec is not None, f"{f.name} sends `{act}`, which the manifest does not declare"
            declared = set(spec.get("payload") or {}) | set(spec.get("types") or {}) | set(spec.get("screen_only") or []) \
                | contract._ENGINE_KEYS
            for key in _KEY.findall(body.strip()):
                seen += 1
                if key.startswith("_"):            # the card's own private marks: the funnel never reads them
                    continue
                assert key in declared, f"{f.name}: `{act}` sends `{key}`, which its manifest entry does not declare"
    assert seen > 10, "the parser read nothing: the ratchet would pass blind"


# ── a batch of replies: one act, one question, one row ──────────────────────────────────────────────────────────────

def test_a_batch_of_replies_is_one_question_naming_each_person_with_her_text(box):
    from widgets import confirm_gate
    q = confirm_gate.own_question("mensajeria", "reply", _batch())
    assert q and q.count("?") == 1, q
    for name, _cid in _PEOPLE:
        assert name in q and f"sí, {name.split()[0]}" in q, (name, q)


def test_one_reply_keeps_the_one_send_line():
    """The single reply's question is the send line he already hears (CRIT-T2b): untouched by the batch."""
    from widgets import confirm_gate
    spec = _manifest()["actions"]["reply"]
    assert "confirm_q" not in spec, "reply declares its own sentence: the one send line is no longer the one he hears"
    assert confirm_gate._say().send_ready_confirm and confirm_gate._say().send_ready_confirm_many


def test_a_batch_of_replies_is_one_act_one_row_n_parts(box):
    from widgets.messages import sent
    out = box.apply_action("reply", _batch())
    assert out["ok"] and out["result"]["replies"] == 3
    db = box.load_db()
    assert len(db["pending_reply"]) == 3 and len({r["ref"] for r in db["pending_reply"]}) == 1
    rows = [r for r in db["outbox"] if r["ref"] == out["result"]["ref"]]
    assert len(rows) == 1 and rows[0]["parts"] == 3 and rows[0]["state"] == "queued"
    ref = rows[0]["ref"]
    sent.outbox_settle(db, ref, True, part=f"whatsapp|{_PEOPLE[0][1]}")
    assert rows[0]["state"] == "queued" and rows[0]["done"] == 1, "one of three is not the order sent"
    sent.outbox_settle(db, ref, True, part=f"whatsapp|{_PEOPLE[1][1]}")
    sent.outbox_settle(db, ref, True, part=f"whatsapp|{_PEOPLE[2][1]}")
    assert rows[0]["state"] == "sent" and rows[0]["done"] == 3


def test_a_part_that_fails_says_how_many_of_n_left(box, monkeypatch):
    from nucleo.request import send_receipt
    from widgets.messages import sent
    out = box.apply_action("reply", _batch())
    db = box.load_db()
    ref = out["result"]["ref"]
    sent.outbox_settle(db, ref, True, part=f"whatsapp|{_PEOPLE[0][1]}")
    sent.outbox_settle(db, ref, False, "link down")
    row = next(r for r in db["outbox"] if r["ref"] == ref)
    monkeypatch.setattr(send_receipt, "_own_row", lambda wid, r: row)
    assert send_receipt.receipt("mensajeria", ref, None) == ("failed", "1/3 · link down")


def test_one_id_that_names_nothing_refuses_the_whole_batch(box):
    bad = _batch()
    bad["replies"][1]["messageId"] = "whatsapp|34622|nope"
    out = box.apply_action("reply", bad)
    assert out["ok"] is False and not box.load_db().get("pending_reply")


def test_the_same_words_to_two_messages_of_one_chat_are_two_replies(box):
    db = box.load_db()
    db["items"].append({**db["items"][0], "messageId": "w9", "body": "¿y mañana?", "ts": 200.0})
    wstore.save("mensajeria", db)
    out = box.apply_action("reply", {"replies": [{"messageId": "whatsapp|34611|w0", "text": "sí"},
                                                 {"messageId": "whatsapp|34611|w9", "text": "sí"}]})
    assert out["ok"] and len(box.load_db()["pending_reply"]) == 2


def test_a_bare_id_two_chats_share_is_asked_never_guessed(box):
    db = box.load_db()
    db["items"] += [{"platform": "telegram", "chatId": c, "messageId": "7", "from": n, "body": "x", "ts": 1.0}
                    for c, n in (("1", "Ana Ruiz"), ("2", "Luis Gil"))]
    wstore.save("mensajeria", db)
    out = box.apply_action("reply", {"messageId": "7", "text": "ok"})
    assert out["ok"] is False and out["error"] == "ambiguous_id" and set(out["rows"]) == {"telegram|1|7", "telegram|2|7"}


# ── the consent pieces read the id ───────────────────────────────────────────────────────────────────────────────────

def test_the_consent_pieces_read_the_people_and_the_channel_off_the_ids(box):
    from widgets.mensajeria import consent_hooks
    assert consent_hooks.recipients_of("reply", _batch()) == [n for n, _c in _PEOPLE]
    assert consent_hooks.consent_scope("reply", _batch()) == {"class": "messaging.send_new@whatsapp"}
    slot = _manifest()["actions"]["reply"]["slots"]["recipient"]
    assert slot["key"] == "messageId"


# ── a place is the screen's alias: read once, by the card's index ────────────────────────────────────────────────────

def test_a_numbered_brief_tag_reaches_the_row_by_its_id(box, monkeypatch):
    import connectors.messaging as cm
    from widgets.mensajeria import screen_index
    monkeypatch.setattr(screen_index, "ref_index", lambda: [
        {"id": "whatsapp|34622", "field": "chatId", "label": "Luis Gil", "no": 1},
        {"id": "whatsapp|34622|w1", "field": "messageId", "label": "Luis Gil", "no": 1}])
    got = []
    monkeypatch.setattr(data, "apply_action", lambda a, p=None: got.append((a, p)))
    asyncio.run(cm.dispatch_tag.__wrapped__("msg.read", {"n": 1}))
    asyncio.run(cm.dispatch_tag.__wrapped__("msg.readchat", {"n": 1}))
    asyncio.run(cm.dispatch_tag.__wrapped__("msg.read", {"n": 4}))        # past the screen's end: nothing acts
    assert got == [("read", {"messageId": "whatsapp|34622|w1"}), ("readchat", {"chatId": "whatsapp|34622"})]


def test_a_stored_call_that_names_its_row_by_a_place_is_refused(box):
    """The P1 migration shim that dropped a place beside an id is gone (P2): no act declares a place, so a stored call
    carrying one is refused and asked again, never re-read off today's screen."""
    from widgets import contract
    assert contract.guard("mensajeria", "trash", {"messageId": "email|a@x.invalid|5", "n": 3}) is not None
    assert contract.guard("mensajeria", "trash", {"n": 3}) is not None, "a place read long after names another mail"
    assert contract.guard("mensajeria", "reply", {"n": 3, "text": "sí"}) is not None


def test_a_mail_that_left_the_list_is_still_archived_by_its_id(box, monkeypatch):
    from connectors.messaging import archive
    monkeypatch.setattr(archive, "by_id", lambda mid, platform=None, chat=None, limit=5, account=None: [
        {"platform": "email", "chat_id": "bank@x.invalid", "msg_id": mid, "sender": "Bank", "body": "Statement",
         "ts": 5.0, "direction": "in"}] if mid == "4471" else [])
    out = box.apply_action("archive", {"messageId": "email|bank@x.invalid|4471"})
    assert out["ok"], out
    q = box.load_db().get("pending_archive") or []
    assert [k.get("messageId") for k in q] == ["4471"] and q[0].get("ref") == out["result"]["ref"]


# ── the errand ends with its last act ────────────────────────────────────────────────────────────────────────────────

def test_an_errand_goes_back_to_its_worker_only_with_its_last_act(monkeypatch):
    """CRIT-T2f: no receipt ends a worker's errand. Receipts that land while its session is live are its to read, and
    its own close is the circuit's to judge; a session that closed with an act still out is resumed by that act's
    receipt, the last one."""
    from nucleo import circuit
    from nucleo.cli import worker_api_resume
    from nucleo.request import errand_end
    from nucleo.request import send_receipt as sr
    settled, said, resumed = [], [], []
    monkeypatch.setattr(circuit, "settle", lambda **kw: settled.append(kw))
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, **k: resumed.append((u, entry["receipt"])) or 7)

    async def _say(uid, stage, key, **fmt):
        said.append(stage)
    monkeypatch.setattr(sr, "_say", _say)
    monkeypatch.setattr(sr, "_mark_landed", lambda *a, **k: None)
    monkeypatch.setattr(sr, "family", lambda *a: "send")
    monkeypatch.setattr(sr, "receipt", lambda wid, ref, dw: ("sent", ""))
    monkeypatch.setattr(sr, "_version", lambda wid: 1)

    async def run():
        uid = "errand-1"
        assert await sr.follow(uid, "mensajeria", "reply", {}, {"ref": "r1"}, None, poll_s=0) == "sent"
        assert await sr.follow(uid, "mensajeria", "archive", {}, {"ref": "r2"}, None, poll_s=0) == "sent"
        assert errand_end.session_closed(uid) is False, "its receipts are in: its own close is judged as any session's"
        assert settled == [] and said == [] and resumed == []
        sr._taken["errand-2"] = 1.0                 # the other order: the session closes with an act still out
        errand_end.began("errand-2")
        assert errand_end.session_closed("errand-2") is True and settled == []
        assert await sr.follow("errand-2", "mensajeria", "reply", {}, {"ref": "r3"}, None, poll_s=0, counted=True) == "sent"
        assert resumed == [("errand-2", "sent")] and settled == [] and said == [], (resumed, settled, said)
    asyncio.run(run())


class _Rec:
    def __init__(self, uid):
        self.uid, self.task_id, self.title, self.goal, self.kind = uid, uid, "w_errand", "w_errand", "generic"
        self.surface, self.trace_id, self.mandate = "", "", {}


def test_an_archive_the_worker_runs_unasked_is_an_act_the_errand_waits_for(box, monkeypatch):
    """Through the worker's door: `archive` is `safe` and runs with no question, yet its answer names its own outbox
    row — so it is followed to its receipt like a send: a worker that closes before the mail is out is not judged, and the
    archive's receipt hands the errand back to that worker, never `met` from the engine (CRIT-T2f)."""
    from nucleo import circuit
    from nucleo.cli import worker_api, worker_policy
    from nucleo.request import errand_end
    from nucleo.request import send_receipt as sr
    from nucleo.workers import exit_gate
    from widgets.messages import sent
    db = box.load_db()
    db["items"].append({"platform": "email", "chatId": "bank@x.invalid", "senderId": "bank@x.invalid",
                        "messageId": "4471", "uid": "4471", "from": "Bank", "subject": "Statement", "ts": 9.0})
    wstore.save("mensajeria", db)
    settled, said = [], []
    monkeypatch.setattr(circuit, "settle", lambda **kw: settled.append(kw["verdict"]))
    monkeypatch.setattr(worker_api, "classify_act", lambda *a, **k: worker_policy.ALLOW)
    monkeypatch.setattr(exit_gate, "leave", lambda *a, **k: None)

    async def _say(uid, stage, key, **fmt):
        said.append(stage)
    monkeypatch.setattr(sr, "_say", _say)
    monkeypatch.setattr(sr, "_mark_landed", lambda *a, **k: None)
    monkeypatch.setattr(sr, "POLL_S", 0.01)
    monkeypatch.setattr(sr, "REREAD_S", 0.0)
    uid = "errand-door"
    errand_end._outcomes[uid] = ["sent"]                                     # its reply already landed
    sr._taken[uid] = 1.0
    from nucleo.cli import worker_api_resume
    resumed = []
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, **k: resumed.append(entry.get("receipt")) or 7)

    async def run():
        call = {"widget_id": "mensajeria", "action": "archive", "payload": {"messageId": "email|bank@x.invalid|4471"}}
        res = await worker_api._one_act(_Rec(uid), "widget_data", call)
        assert res.get("ok"), res
        assert errand_end.session_closed(uid) is True        # the worker closes: not judged while the archive is out
        await asyncio.sleep(0.05)
        assert settled == [] and said == [], "the errand was met before its archive left the inbox"
        d = box.load_db()
        ref = next(r["ref"] for r in d["outbox"] if r.get("kind") == "archive")
        sent.outbox_settle(d, ref, True, part="email|bank@x.invalid|4471")     # the connector: the mail is out
        wstore.save("mensajeria", d)
        await until(lambda: resumed, "the archive's receipt handed the errand back to its worker")
        assert resumed == ["sent; sent"] and settled == [] and said == [], (resumed, settled, said)
    asyncio.run(run())


def test_a_failed_act_goes_back_to_its_worker_with_what_landed_after(monkeypatch):
    """A failed act is never the engine's `unmet` on a worker's errand: its worker resumes with every receipt."""
    from nucleo import circuit
    from nucleo.cli import worker_api_resume
    from nucleo.request import errand_end
    from nucleo.request import send_receipt as sr
    settled, resumed = [], []
    monkeypatch.setattr(circuit, "settle", lambda **kw: settled.append(kw))
    monkeypatch.setattr(worker_api_resume, "resume_soon", lambda u, entry, **k: resumed.append(entry["receipt"]) or 7)

    async def _say(*a, **k):
        return None
    monkeypatch.setattr(sr, "_say", _say)
    monkeypatch.setattr(sr, "_mark_landed", lambda *a, **k: None)
    monkeypatch.setattr(sr, "family", lambda *a: "send")
    monkeypatch.setattr(sr, "_version", lambda wid: 1)
    verdicts = iter([("failed", "down"), ("sent", "")])
    monkeypatch.setattr(sr, "receipt", lambda wid, ref, dw: next(verdicts))

    async def run():
        errand_end.began("errand-3"), errand_end.began("errand-3")
        sr._taken["errand-3"] = 1.0
        assert errand_end.session_closed("errand-3") is True
        await sr.follow("errand-3", "mensajeria", "reply", {}, {"ref": "a"}, None, poll_s=0, counted=True)
        await sr.follow("errand-3", "mensajeria", "reply", {}, {"ref": "b"}, None, poll_s=0, counted=True)
    asyncio.run(run())
    assert resumed == ["failed: down; sent"] and settled == [], (resumed, settled)


def test_delete_for_everyone_deletes_the_message_he_pressed_not_the_last_one(box):
    """The conversation's «Eliminar para todos» sends that message's id: the act deletes THAT one (it read only
    `contact`/`text` before, and the id fell on the floor — the last message of ours would have gone)."""
    db = box.load_db()
    db["threads"] = {"whatsapp|34611": {"name": "Ana Ruiz", "msgs": [
        {"id": "o1", "dir": "out", "body": "primero", "ts": 1.0}, {"id": "o2", "dir": "out", "body": "segundo", "ts": 2.0}]}}
    wstore.save("mensajeria", db)
    from widgets.mensajeria.actions.fetch import unsent
    m, no = unsent(box.load_db(), {"messageId": "whatsapp|34611|o1"})
    assert no is None and m["messageId"] == "o1" and m["body"] == "primero"
    assert unsent(box.load_db(), {"messageId": "whatsapp|34611|nope"})[1]["error"] == "no_message"


@pytest.mark.parametrize("failure_first", [True, False])
def test_mail_receipts_count_distinct_messages_across_queues(box, monkeypatch, failure_first):
    from types import SimpleNamespace
    from connectors.email import service as svc
    from connectors.email.service import orders
    from connectors.messaging import ingest, group_leave, store
    from widgets.mensajeria import owner
    from widgets.messages import rowid

    account = ingest.account_ref("email", "local")
    db = box.load_db()
    db["items"] = [dict(platform="email", accountId=account, chatId="same", messageId=u, msgid=f"<{u}@x>",
                        body="mail", ts=1.0) for u in ("41", "42")]
    wstore.save("mensajeria", db)
    ref = box.apply_action("archive", {"messageIds": [rowid.key(m) for m in db["items"]]})["result"]["ref"]
    events = {}
    monkeypatch.setattr(ingest, "v2_enabled", lambda: True)
    monkeypatch.setattr(svc, "_archive_inbox", SimpleNamespace(drain=lambda: store.take_pending_disposal("archive")))
    monkeypatch.setattr(svc, "_trash_inbox", None)
    monkeypatch.setattr(orders, "_tell_the_voice", lambda *a: None)
    monkeypatch.setattr(owner, "_offer_after_failure", lambda *a: None)
    monkeypatch.setattr(group_leave.bus, "emit_sync", lambda topic, msg: events.update({topic: msg}))
    mb = SimpleNamespace(address="local", locate=lambda keys: [k["messageId"] for k in keys],
                         dispose_each=lambda keys, verb: [(k["messageId"] == "41", "blocked") for k in keys])
    asyncio.run(orders._drain_disposals(mb))
    o = owner._Owner()
    gone, failed = events[group_leave.TOPIC_CHATS_GONE], events[ingest.TOPIC_SEND_FAILED]
    o._gone_sub, o._failed_sub = SimpleNamespace(queue=asyncio.Queue()), SimpleNamespace(queue=asyncio.Queue())
    steps = [(o._gone_sub, gone, o._apply_chats_gone), (o._failed_sub, failed, o._apply_send_failures)]
    if failure_first:
        steps.reverse()

    def row():
        return next(r for r in box.load_db()["outbox"] if r["ref"] == ref)

    o._gone_sub.queue.put_nowait({**gone, "accountId": "other"})
    o._failed_sub.queue.put_nowait({**failed, "messageId": "unrelated"})
    o._apply_send_failures()
    o._apply_chats_gone()
    assert row()["done"] == 0 and len(row()["waiting"]) == 2
    for i, (sub, event, consume) in enumerate(steps * 2):
        sub.queue.put_nowait(event)
        sub.queue.put_nowait(event)
        consume()
        if not i:
            assert row()["state"] == "queued"
        else:
            assert (row()["state"], row()["done"], row()["reason"]) == ("failed", 1, "1/2 · blocked")


@pytest.mark.parametrize("kind", ["archive", "trash"])
def test_upgrade_only_rebinds_undispatched_mail(box, monkeypatch, kind):
    from types import SimpleNamespace
    import bus
    from connectors.messaging import store
    from widgets.mensajeria import owner
    from widgets.messages import sent, rowid

    db = box.load_db()
    field = "pending_" + kind
    db[field] = []
    for ref, ids in (("ready", ("41", "42")), ("drained", ()), ("duplicate", ("43", "43")),
                     ("legacy", ("44", "45"))):
        sent.outbox_open(db, ref, dict(platform="email", chatId="same"), "", kind=kind)
        sent.outbox_parts(db, ref, ["email|same", "email|same"])
        db[field].extend(dict(platform="email", chatId="same", accountId="local", messageId=u, msgid=f"<{u}@x>",
                              ref=ref) for u in ids)
    wstore.save("mensajeria", db)
    monkeypatch.setattr(bus, "subscribe", lambda *a: SimpleNamespace(queue=asyncio.Queue(), close=lambda: None))
    o = owner._Owner()
    monkeypatch.setattr(o, "_report_switched_off", lambda: None)

    async def restart():
        await o.start()
        await o.stop()

    asyncio.run(restart())
    asyncio.run(restart())
    o._gone_sub = SimpleNamespace(queue=asyncio.Queue())
    for _ in range(2):
        o._gone_sub.queue.put_nowait(dict(platform="email", disposed=kind, chatIds=["same"], ref="legacy"))
        o._apply_chats_gone()
    pending = store.take_pending_disposal(kind)
    assert [k["messageId"] for k in pending] == ["41", "42"]
    assert not store.take_pending_disposal(kind)
    db = box.load_db()
    rows = {r["ref"]: r for r in db["outbox"]}
    for ref in ("drained", "duplicate", "legacy"):
        assert rows[ref]["state"] == "unconfirmed"
        assert not sent.outbox_settle(db, ref, True, part="email|same")
    assert rows["ready"]["waiting"] == [rowid.key(k) for k in pending]
    for k in pending:
        assert sent.outbox_settle(db, "ready", True, part=rowid.key(k))
        assert not sent.outbox_settle(db, "ready", True, part=rowid.key(k))
    assert rows["ready"]["state"] == "sent"
