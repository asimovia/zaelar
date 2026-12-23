"""The pulse delivers network data. Only the worker answers it, on the same row."""
from __future__ import annotations

import asyncio
import io
import json
import time
import urllib.request
from types import SimpleNamespace

import pytest

from memory import db as memdb
from nucleo import mesh_call, mesh_dialog, mesh_jobs

EP = "https://dining.example.test"
Q_JOB = {"status": "NEEDS_INPUT", "final": False, "result": {"questions": [
    {"id": "q1", "ask": "No hay mesa a las 21:00. Ofrecen las 21:30. ¿La aceptas?",
     "choices": [{"id": "accept", "label": "Sí, a las 21:30", "value": "21:30"}, {"id": "decline", "label": "No"}]}]}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    import rules
    rules._reset_for_tests()
    from voice import observer
    monkeypatch.setattr(observer, "emit", lambda *a, **k: None)
    from nucleo.circuit import ledger
    parent = ledger.task_uid("41")
    ledger.store().task_put({"id": parent, "title": "reserva", "goal": "reserva en Casa", "kind": "web", "mode": "now",
                             "state": "running", "visible": True, "origin": "voz", "created_at": 1, "started_at": 1})
    ledger.store().task_patch(parent, session_id="sess-1", cwd="/tmp/w")
    polls, posts, charged, resumed = [], [], [], []
    monkeypatch.setattr(mesh_jobs, "_get", lambda t: polls.pop(0) if polls else {"status": "PENDING", "final": False})
    from nucleo import mesh_agents
    monkeypatch.setattr(mesh_agents, "_post", lambda url, body, timeout=0, bearer=None, headers=None:
                        posts.append((url, body, bearer)) or (202, {"status": "CALLING_BACK"}))
    from nucleo.energy import meter
    monkeypatch.setattr(meter, "report_agent_usage", lambda **k: charged.append(k) or 1.0)
    from nucleo.cli import worker_api_resume
    monkeypatch.setattr(worker_api_resume, "resume_soon",
                        lambda uid, entry, src="": resumed.append((uid, entry, src)) or 5)
    t = {"agent": "dining-agent", "endpoint": EP, "skill": "book-by-phone", "path": "/v1/book-by-phone",
         "via": mesh_call.DIRECT, "errand": "reserva en Casa", "task_id": "41", "body": {}, "order": "41"}
    mesh_dialog.save(t)
    mesh_jobs.opened(t, {"jobId": "j1", "poll": "/v1/jobs/j1", "jobToken": "jt"})
    from nucleo.cli import worker_api
    rec = SimpleNamespace(task_id="41", uid=parent)
    assert asyncio.run(worker_api._one_act(rec, "mesh_thread", {"thread": t["id"]}))["ok"]
    yield {"thread": t["id"], "polls": polls, "posts": posts, "charged": charged, "resumed": resumed,
           "ledger": ledger, "parent": parent}
    rules._reset_for_tests()


def _row(w):
    return w["ledger"].store().task_get(mesh_dialog.thread(w["thread"])["row"])


def _later():
    return time.time() + 60


def test_mesh_thread_is_durable_on_the_calling_workers_row(world):
    assert world["ledger"].store().artifact_get(world["parent"], "mesh_thread") == {"id": world["thread"]}
    assert _row(world)["id"] == world["parent"]


def test_the_job_waits_on_the_workers_row(world):
    mesh_jobs.sweep(now=0)
    row = _row(world)
    assert row["id"] == world["parent"] and row["waiting_for"] == "remote_job" and row["session_id"] == "sess-1"


def test_questions_wake_the_same_row_once_and_require_a_complete_batch(world):
    from nucleo.circuit import asker
    from nucleo.cli.worker_api_resume import rebrief
    data = {"questions": Q_JOB["result"]["questions"] + [{"id": "name", "text": "Which name?"}]}
    world["polls"].extend([data, data])
    mesh_jobs.sweep(now=_later())
    mesh_jobs.sweep(now=_later() + 600)
    assert len(world["resumed"]) == 1 and not asker.artefact(world["parent"])
    t = mesh_dialog.thread(world["thread"])
    assert "hbmesh answer " + t["id"] in rebrief(_row(world), {})
    assert not mesh_jobs.reply(t, {"q1": 0})["ok"]
    assert not mesh_jobs.reply(t, {"q1": 4, "name": "Wren"})["ok"]
    assert not world["posts"]
    assert mesh_jobs.reply(t, {"q1": 0, "name": "Wren"})["ok"]
    assert world["posts"][-1][1] == {"answers": [{"id": "q1", "choice": "accept"}, {"id": "name", "value": "Wren"}]}
    assert not mesh_jobs.reply(t, {"q1": 0, "name": "Wren"})["ok"]
    assert len(world["posts"]) == 1


def test_the_end_is_read_first_kept_whole_and_told_by_the_worker_that_started_it(world):
    world["polls"].append({"status": "FAILED", "final": True, "transcript": "x" * 3000,
                           "result": {"bookingMayExist": True, "questions": Q_JOB["result"]["questions"]}})
    mesh_jobs.sweep(now=_later())
    mesh_jobs.sweep(now=_later() + 600)
    assert len(world["resumed"]) == 1 and not world["posts"]                 # no question asked from a final job
    uid, entry, src = world["resumed"][0]
    assert src == "remote_job" and '"bookingMayExist": true' in entry["remote_result"] and "jt" not in entry["remote_result"]
    from nucleo.cli import worker_api_resume
    assert "never as done or as not done" in worker_api_resume.rebrief(world["ledger"].store().task_get(uid), entry)


def test_a_job_that_does_not_say_it_ended_has_not_ended(world):
    world["polls"].append({"status": "CALLING_BACK", "result": {"answerBy": "x"}})
    mesh_jobs.sweep(now=_later())
    assert not world["resumed"] and not mesh_dialog.thread(world["thread"])["job"].get("done")


def test_without_a_session_the_row_still_resumes_and_a_given_up_job_is_unknown(world, monkeypatch):
    t = mesh_dialog.thread(world["thread"])
    mesh_jobs.sweep(now=0)
    world["ledger"].store().task_patch(_row(world)["id"], session_id="")
    mesh_jobs._end(mesh_dialog.thread(world["thread"]), {"status": "CONFIRMED", "final": True})
    assert world["resumed"][0][0] == world["parent"]
    from nucleo.cli import worker_api_resume
    brief = worker_api_resume.rebrief({}, {"remote_result": "{}", "remote_agent": t["agent"], "gave_up": True})
    assert "UNKNOWN" in brief and "MAY exist" in brief


def test_a_row_he_ended_releases_its_question_and_the_job_is_still_followed_to_its_end(world):
    world["polls"].append(Q_JOB)
    mesh_jobs.sweep(now=_later())
    from nucleo import circuit
    circuit.settle(row=_row(world)["id"], state="cancelled", outcome="he stopped it")
    world["polls"].append({"status": "PENDING", "final": False})
    mesh_jobs.sweep(now=_later() + 60)
    t = mesh_dialog.thread(world["thread"])
    assert world["posts"][-1][1] == {"cancel": True} and t["job"]["orphan"] and not t["job"].get("done")
    world["polls"].append({"status": "NO_AVAILABILITY", "final": True})
    mesh_jobs.sweep(now=_later() + 600)
    t = mesh_dialog.thread(world["thread"])
    assert t["job"]["done"] and t["job"]["result"]["status"] == "NO_AVAILABILITY" and len(world["resumed"]) == 1


def test_an_open_question_does_not_stop_the_watch_and_a_final_retires_it(world):
    world["polls"].append(Q_JOB)
    mesh_jobs.sweep(now=_later())
    assert mesh_dialog.thread(world["thread"])["asking"]
    world["polls"].append({"status": "FAILED", "final": True, "result": {"bookingMayExist": True}})
    mesh_jobs.sweep(now=_later() + 600)
    t = mesh_dialog.thread(world["thread"])
    assert t["job"]["done"] and t["asking"] is None and len(world["resumed"]) == 1


def test_an_answer_that_never_reached_the_agent_is_sent_again(world, monkeypatch):
    world["polls"].append(Q_JOB)
    mesh_jobs.sweep(now=_later())
    from nucleo import mesh_agents
    monkeypatch.setattr(mesh_agents, "_post", lambda url, body, timeout=0, bearer=None, headers=None:
                        world["posts"].append((url, body, bearer)) or (0, None))
    assert not mesh_jobs.reply(mesh_dialog.thread(world["thread"]), {"q1": 0})["ok"]
    assert mesh_dialog.thread(world["thread"])["job"]["unsent"]
    monkeypatch.setattr(mesh_agents, "_post", lambda url, body, timeout=0, bearer=None, headers=None:
                        world["posts"].append((url, body, bearer)) or (202, {}))
    before = len(world["posts"])
    mesh_jobs.sweep(now=_later() + 600)
    assert world["posts"][before:][0][1] == {"answers": [{"id": "q1", "choice": "accept"}]}
    assert not mesh_dialog.thread(world["thread"])["job"]["unsent"]


def test_a_relayed_job_debits_the_lease_once_and_is_reached_with_the_accounts_credential(world, monkeypatch):
    t = {**mesh_dialog.thread(world["thread"]), "via": mesh_call.RELAY, "id": None, "job": None}
    mesh_jobs.opened(t, {"jobId": "j2", "poll": "/v1/jobs/j2", "jobToken": "jt2"})
    assert world["charged"] == [{"provider": "dining-agent.book-by-phone", "ref": "j2"}]
    assert mesh_jobs.opened({**t, "id": None}, {"jobId": "j2"})["thread"] == t["id"]   # a retry reuses its thread
    monkeypatch.setenv("ZAELAR_GATEWAY_URL", "https://egress.example.test/v1")
    monkeypatch.setenv("CONTROL_PLANE_SERVICE_TOKEN", "account-credential")
    seen = []

    class _Resp(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: seen.append(req) or _Resp(b'{"final": false}'))
    from nucleo import mesh_agents                                          # the real `_get`, only the socket faked
    url, bearer = mesh_jobs._url(mesh_dialog.thread(t["id"]))
    assert mesh_agents._get(url, bearer=bearer) == {"final": False}
    req = seen[-1]
    assert req.full_url == "https://egress.example.test/p/mesh/dining.example.test/v1/jobs/j2"
    assert req.get_header("Authorization") == "Bearer account-credential"     # the relay checks the job is this account's
    assert mesh_jobs._url({**mesh_dialog.thread(t["id"]), "via": mesh_call.DIRECT})[1] == "jt2"   # direct: its own token


def test_a_question_asked_at_once_goes_on_the_workers_row_and_his_option_resends_and_resumes(world, monkeypatch):
    asks = {"status": "NEEDS_MANDATE", "questions": [
        {"id": "seating.any", "text": "¿Alguna mesa imprescindible?", "choices": [
            {"label": "Cualquier mesa", "set": {"seating.any": True}}, {"label": "Terraza", "set": {"seating.must": ["terrace"]}}]}]}
    t = {"agent": "dining-agent", "endpoint": EP, "skill": "book", "path": "/v1/book", "via": mesh_call.DIRECT,
         "errand": "x", "task_id": "41", "body": {"date": "2026-11-27"}, "order": "41",
         "pending": mesh_dialog.questions_in(asks)}
    mesh_dialog.save(t)
    from nucleo.cli import worker_api
    rec = SimpleNamespace(task_id="41", uid=world["parent"], native_sid="sess-1")
    assert not mesh_jobs.bind(SimpleNamespace(task_id="99", uid="x"), t["id"])["ok"]
    assert mesh_jobs.bind(rec, t["id"])["questions"][0]["options"] == ["Cualquier mesa", "Terraza"]
    sent = []
    monkeypatch.setattr(mesh_call, "_send", lambda th: sent.append(dict(th["body"])) or (200, {"status": "CONFIRMED"}))
    from nucleo import routes
    monkeypatch.setattr(routes, "plan", lambda errand, locale=None: routes.store.Plan())
    assert mesh_jobs.reply(mesh_dialog.thread(t["id"]), {"seating.any": 1})["ok"]
    assert sent == [{"date": "2026-11-27", "seating": {"must": ["terrace"]}}]
    assert not world["resumed"] and not mesh_dialog.thread(t["id"])["pending"]

def test_the_credential_stays_with_the_poll_and_the_owner_survives_a_new_session(world):
    t = {"agent": "venue", "skill": "book", "task_id": world["parent"], "body": {}, "endpoint": EP}
    mesh_dialog.save(t)
    out = mesh_call._outcome(t, 202, {"jobId": "other", "jobToken": "opaque"}, [])
    assert "opaque" not in json.dumps(out)
    assert mesh_jobs._url(mesh_dialog.thread(t["id"]))[1] == "opaque"
    assert mesh_jobs.bind(SimpleNamespace(task_id="52", uid=world["parent"]), t["id"])["ok"]
    assert not mesh_jobs.bind(SimpleNamespace(task_id="41", uid="another"), t["id"])["ok"]


def test_a_stale_batch_cannot_repeat_a_post(world):
    world["polls"].append(Q_JOB)
    mesh_jobs.sweep(_later())
    stale = mesh_dialog.thread(world["thread"])
    assert mesh_jobs.reply(mesh_dialog.thread(world["thread"]), {"q1": 0})["ok"]
    assert not mesh_jobs.reply(stale, {"q1": 0})["ok"]
    assert len(world["posts"]) == 1


def test_remote_receipt_uncertain_answer_is_polled_and_never_resent(world, monkeypatch):
    from nucleo import mesh_agents
    world["polls"].extend([Q_JOB, Q_JOB, {"final": True, "jobId": "foreign"}, {"final": True, "jobId": "j1"}])
    mesh_jobs.sweep(now=_later())
    monkeypatch.setattr(mesh_agents, "_post", lambda *a, **k: world["posts"].append(1) or (0, {"transport": "timeout"}))
    assert not mesh_jobs.reply(mesh_dialog.thread(world["thread"]), {"q1": 0})["ok"]
    for i in range(1, 4):
        mesh_jobs.sweep(now=_later() + i * 600)
        t = mesh_dialog.thread(world["thread"])
        assert len(world["posts"]) == 1 and not t["pending"]
        assert bool(t["job"].get("done")) == (i == 3)


def test_remote_receipt_expired_answer_never_leaves(world):
    world["polls"].append(Q_JOB)
    mesh_jobs.sweep(now=_later())
    t = mesh_dialog.thread(world["thread"])
    t["deadline"] = time.time() - 1
    mesh_dialog.save(t)
    assert not mesh_jobs.reply(t, {"q1": 0})["ok"] and not world["posts"]


def test_remote_receipt_cut_at_worker_start_recovers_once(world, monkeypatch):
    from nucleo.cli import worker_api_resume
    world["polls"].append({"final": True, "id": "foreign"})
    mesh_jobs.sweep(_later())
    assert not world["resumed"]
    world["polls"].append({"final": True, "id": "j1", "result": {"value": 2}})
    with monkeypatch.context() as mp:
        mp.setattr(worker_api_resume, "resume_soon", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
        mesh_jobs.sweep(_later() + 600)
    assert mesh_dialog.thread(world["thread"])["notify"]
    mesh_jobs.sweep(_later() + 1200)
    mesh_jobs.sweep(_later() + 1800)
    assert len(world["resumed"]) == 1 and not mesh_dialog.thread(world["thread"])["notify"]


@pytest.mark.parametrize("ended", [True, False])
def test_remote_receipt_pending_question_is_rechecked_before_wake(world, monkeypatch, ended):
    world["polls"].append(Q_JOB)
    with monkeypatch.context() as mp:
        mp.setattr(mesh_dialog, "_tell", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
        mesh_jobs.sweep(_later())
    if ended:
        world["ledger"].store().task_patch(world["parent"], state="cancelled")
    mesh_jobs.sweep(_later() + mesh_jobs.GIVE_UP_S)
    assert all("q1" not in v["remote_result"] for _, v, _ in world["resumed"])
    assert not ended or not world["resumed"]
    assert not mesh_dialog.thread(world["thread"])["pending"]


def test_remote_receipt_an_ack_does_not_reopen_the_answered_question(world):
    world["polls"].extend([Q_JOB, Q_JOB])
    mesh_jobs.sweep(_later())
    assert mesh_jobs.reply(mesh_dialog.thread(world["thread"]), {"q1": 0})["pending"]
    mesh_jobs.sweep(_later() + 600)
    assert not mesh_dialog.thread(world["thread"])["pending"]
    assert len(world["posts"]) == len(world["resumed"]) == 1


def test_outbox_before_bind_survives_lost_ack_restart_and_duplicate_delivery(world, monkeypatch):
    from nucleo import runtime_ids
    from nucleo.cli import worker_api
    from voice import observer
    events = []
    monkeypatch.setattr(observer, "emit", lambda *a, **k: events.append(k.get("extra", {})))
    uid, tid = world["parent"], world["thread"]
    rec = SimpleNamespace(uid=uid, task_id="41")
    assert world["ledger"].resumed(uid)
    t = mesh_dialog.thread(tid)
    mesh_jobs._end(t, {"final": True, "value": "private-data"})
    assert mesh_dialog.thread(tid)["notify"] and not world["resumed"]
    assert not any(e.get("verdict") == "stored" for e in events)
    assert mesh_jobs.bind(rec, tid)["ok"]
    with monkeypatch.context() as mp:
        save = mesh_dialog.save
        def cut(t):
            if not t.get("notify"):
                raise OSError("ack lost")
            return save(t)
        mp.setattr(mesh_dialog, "save", cut)
        mesh_jobs.sweep(_later())
    assert mesh_dialog.thread(tid)["notify"]
    assert len(world["resumed"]) == 1
    mesh_jobs.sweep(_later())
    assert len(world["resumed"]) == 1 and not mesh_dialog.thread(tid)["notify"]
    memdb.reset_db()
    monkeypatch.setattr(runtime_ids, "process_token", lambda: "next")
    mesh_jobs.sweep(_later())
    assert len(world["resumed"]) == 2
    link = world["ledger"].store().artifact_read(uid, "mesh_thread")
    assert "private-data" not in str(link)
    from nucleo.cli import worker_api_resume
    from nucleo.workers import state_now
    monkeypatch.setattr(state_now, "snapshot", lambda uid: {})
    def read():
        return asyncio.run(worker_api._one_act(rec, "state", {}))["result"].get("remote")
    first = read()
    assert "private-data" in str(first) and read() == first
    lines = []
    worker_api_resume.remote_brief(uid, lines)
    assert first["remote_id"] in str(lines)
    def review(key):
        return asyncio.run(worker_api._one_act(rec, "reviewed", {"remote_id": key, "decision": "evaluated"}))
    assert not review("foreign")["ok"] and read() == first
    assert review(first["remote_id"])["ok"] and not read() and review(first["remote_id"])["ok"]
    assert "private-data" not in str(events)
    trace = [e for e in events if e.get("remote_id") == first["remote_id"]]
    assert {"save", "receive", "wake", "evaluate"} <= {e["stage"] for e in trace}
    assert all(e["ms"] >= 0 and e["attempt"] >= 1 for e in trace)


def test_outbox_superseded_return_releases_the_row(world):
    from nucleo.workers import task_record
    t = mesh_dialog.thread(world["thread"])
    t["owner_version"] = [0, 0]
    world["ledger"].store().artifact_put(t["row"], task_record.SAID_SLOT, [{"id": "i", "seq": 1, "plan": 1, "decision": "change"}])
    mesh_jobs._end(t, {"final": True})
    assert not mesh_dialog.thread(t["id"])["notify"] and not world["resumed"]
    other = dict(t, id="", owner_version=[1, 1], closed=False)
    mesh_dialog.save(other)
    assert mesh_dialog.current(other, claim=True)


@pytest.mark.parametrize("status", [408, 502, 0])
def test_outbox_uncertain_answer_allows_a_different_question_only(world, monkeypatch, status):
    from nucleo import mesh_agents
    world["polls"].extend([Q_JOB, Q_JOB, {"questions": [dict(Q_JOB["result"]["questions"][0], id="q2")]}])
    mesh_jobs.sweep(_later())
    monkeypatch.setattr(mesh_agents, "_post", lambda *a, **k: world["posts"].append(1) or (status, {}))
    assert mesh_jobs.reply(mesh_dialog.thread(world["thread"]), {"q1": 0})["uncertain"]
    mesh_jobs.sweep(_later() + 600)
    assert not mesh_dialog.thread(world["thread"])["pending"]
    mesh_jobs.sweep(_later() + 1200)
    assert mesh_dialog.thread(world["thread"])["pending"][0]["id"] == "q2" and len(world["posts"]) == 1



def test_outbox_legacy_job_uses_original_clock_and_never_resends_uncertain_data(world):
    from memory import api
    t = mesh_dialog.thread(world["thread"])
    t.pop("deadline")
    t["job"].update(unsent=True, answers=[{"id": "q1", "choice": "accept"}])
    with api.kv_edit(mesh_dialog._key(t["id"])) as values:
        values[mesh_dialog._key(t["id"])] = t
    assert mesh_dialog.current(t)
    world["polls"].extend([Q_JOB, {"final": True}])
    mesh_jobs.sweep(_later())
    assert not world["posts"] and not mesh_dialog.thread(t["id"]).get("pending")
    mesh_jobs.sweep(_later() + 600)
    assert not world["posts"] and len(world["resumed"]) == 1
    t["created"] = t["job"]["since"] = time.time() - mesh_jobs.GIVE_UP_S - 1
    assert not mesh_dialog.current(t)


def test_outbox_question_bind_shows_then_parks_for_the_next_return(world):
    rec = SimpleNamespace(uid=world["parent"], task_id="41")
    tid = world["thread"]
    world["polls"].extend([Q_JOB, {"final": True}])
    mesh_jobs.sweep(_later())
    assert mesh_jobs.bind(rec, tid)["questions"][0]["id"] == "q1"
    assert mesh_jobs.reply(mesh_dialog.thread(tid), {"q1": 0})["ok"]
    assert mesh_jobs.bind(rec, tid)["ok"] and _row(world)["waiting_for"] == mesh_jobs.WAIT
    mesh_jobs.sweep(_later() + 600)
    assert len(world["resumed"]) == 2 and len(world["posts"]) == 1



def test_outbox_repeated_state_and_idle_pulses_do_not_write(world):
    from collections import Counter
    from nucleo.cli import worker_api_resume
    uid = world["parent"]
    t = mesh_dialog.thread(world["thread"])
    db, counts = memdb.get_db().conn, Counter()

    def count(sql):
        counts[sql.split()[0].upper()] += 1

    def traffic():
        result = counts["SELECT"], sum(counts[op] for op in ("INSERT", "UPDATE", "DELETE", "REPLACE"))
        counts.clear()
        return result

    db.set_trace_callback(count)
    try:
        mesh_jobs._end(t, {"final": True})
        assert traffic() == (9, 4)
        mesh_jobs.sweep(_later())
        assert traffic() == (2, 0)
        ref = worker_api_resume.remote_state(uid)["remote_id"]
        assert traffic() == (5, 0)
        payload = {"remote_id": ref, "decision": "evaluated"}
        assert worker_api_resume.review_remote(uid, payload)["ok"]
        assert traffic() == (4, 1)
        assert worker_api_resume.review_remote(uid, payload)["ok"]
        assert traffic() == (4, 0)
    finally:
        db.set_trace_callback(None)


@pytest.mark.parametrize("final", [True, False])
def test_return_between_answer_and_rebind_waits_for_its_own_receipt(world, final):
    from nucleo.cli.worker_api_resume import remote_state
    rec = SimpleNamespace(uid=world["parent"], task_id="41")
    tid = world["thread"]
    next_question = dict(Q_JOB["result"]["questions"][0], id="q2")
    world["polls"].extend([Q_JOB, {"final": True} if final else {"questions": [next_question]}])
    mesh_jobs.sweep(_later())
    previous = remote_state(rec.uid)["remote_id"]
    assert mesh_jobs.reply(mesh_dialog.thread(tid), {"q1": 0})["ok"]
    mesh_jobs.sweep(_later() + 600)
    arrived = mesh_dialog.thread(tid)
    assert arrived["notify"] and arrived["remote_id"] != previous
    assert len(world["resumed"]) == 1
    assert mesh_jobs.bind(rec, tid)["ok"] and _row(world)["waiting_for"] == mesh_jobs.WAIT
    mesh_jobs.sweep(_later() + 601)
    mesh_jobs.sweep(_later() + 602)
    assert not mesh_dialog.thread(tid)["notify"]
    assert remote_state(rec.uid)["remote_id"] == arrived["remote_id"]
    assert len(world["resumed"]) == 2 and len(world["posts"]) == 1
    assert world["resumed"][-1][1]["remote_id"] == arrived["remote_id"]


@pytest.mark.parametrize("after_answer", [False, True])
@pytest.mark.parametrize("owner", ["lost", "live", "cancelled", "superseded"])
def test_missing_bind_recovers_on_the_existing_pulse(world, monkeypatch, after_answer, owner):
    from nucleo import runtime_ids
    from nucleo.cli.worker_api_resume import remote_state
    from nucleo.dispatch import registry
    from nucleo.workers import task_record
    store, uid, tid = world["ledger"].store(), world["parent"], world["thread"]
    t = mesh_dialog.thread(tid)
    t["owner_version"] = [0, 0]
    mesh_dialog.save(t)
    if after_answer:
        world["polls"].append(Q_JOB)
        mesh_jobs.sweep(_later())
        assert mesh_jobs.reply(mesh_dialog.thread(tid), {"q1": 0})["ok"]
    else:
        assert world["ledger"].resumed(uid)
    world["polls"].append({"final": True, "result": {"confirmed": True}})
    mesh_jobs.sweep(_later() + 600)
    pending = mesh_dialog.thread(tid)
    assert pending["notify"]
    memdb.reset_db()
    monkeypatch.setattr(runtime_ids, "process_token", lambda: "recovered")
    monkeypatch.setattr(registry, "unclosed_uids", lambda: {uid} if owner == "live" else set())
    if owner == "cancelled":
        store.task_patch(uid, state="cancelled")
    if owner == "superseded":
        store.artifact_put(uid, task_record.SAID_SLOT, [{"id": "next", "seq": 1, "plan": 1, "decision": "change"}])
    for n in range(2):
        mesh_jobs.sweep(_later() + 700 + n)
    assert len(world["posts"]) == int(after_answer)
    assert len(world["resumed"]) == int(after_answer) + int(owner == "lost")
    if owner == "lost":
        assert not mesh_dialog.thread(tid)["notify"]
        assert remote_state(uid)["remote_id"] == pending["remote_id"] == world["resumed"][-1][1]["remote_id"]
    elif owner == "live":
        assert mesh_dialog.thread(tid)["notify"]
    else:
        assert not remote_state(uid) and not mesh_dialog.thread(tid)["notify"]


def _running_job(ledger, lane="worker", session=True):
    from nucleo import queue
    rec = SimpleNamespace(task_id="42", goal="test", status="running", title="test", surface="", sheet="",
                          kind="web" if lane == "worker" else "dev")
    uid = ledger.opened(rec, {"origin": "voz"})
    store = ledger.store()
    if lane == "worker":
        assert store.task_get(uid)["owner"] == "worker" and queue.signal(uid, "start", by="pulse")
    else:
        assert not store.task_get(uid).get("owner")
    if session and not queue.wrote(uid, "progress", session_id="session"):
        store.task_patch(uid, session_id="session")
    t = dict(agent="agent", endpoint=EP, skill="serve", task_id=uid, row=uid, owner_version=[0, 0], body={})
    tid = mesh_dialog.save(t)
    assert mesh_dialog.current(t, claim=True)
    mesh_jobs.opened(t, {"jobId": "j2"})
    return rec, tid


@pytest.mark.parametrize("lane,session", [("worker", True), ("internal", True), ("internal", False)])
@pytest.mark.parametrize("after_answer,ready", [(False, False), (False, True), (True, False), (True, True)])
def test_remote_owner_recovery_precedes_orphan_settlement(world, monkeypatch, lane, session, after_answer, ready):
    from nucleo import queue, runtime_ids
    from nucleo.cli.worker_api_resume import remote_state
    from nucleo.pulse.loop import OrchestratorLoop
    from nucleo.queue import boot
    ledger = world["ledger"]
    rec, tid = _running_job(ledger, lane, session)
    uid, store = rec.uid, ledger.store()
    replies = []
    monkeypatch.setattr(mesh_jobs, "_get", lambda th: replies.pop(0) if th["id"] == tid and replies else {})
    if after_answer:
        assert mesh_jobs.bind(rec, tid)["ok"]
        replies.append(Q_JOB)
        mesh_jobs.sweep(_later())
        assert world["resumed"] and world["resumed"][-1][0] == uid
        if lane == "worker":
            assert queue.signal(uid, "start", by="pulse")
        assert mesh_jobs.reply(mesh_dialog.thread(tid), {"q1": 0})["ok"]
    if ready:
        replies.append({"final": True})
        mesh_jobs.sweep(_later() + 300)
        assert mesh_dialog.thread(tid)["notify"]
    assert store.task_get(uid)["state"] == "running"
    memdb.reset_db()
    monkeypatch.setattr(runtime_ids, "_BOOT", "ffffff" if not uid.startswith("ffffff") else "aaaaaa")
    monkeypatch.setattr(runtime_ids, "process_token", lambda: "after-cut")
    assert ledger.task_uid("42") != uid
    relaunches = []
    unrelated = queue.add("worker", "unrelated")
    monkeypatch.setattr(boot, "_resume_when_listening", relaunches.extend)
    plan = boot.at_boot()
    assert plan["relaunched"] == relaunches == [unrelated]

    async def quiet(*args, **kwargs):
        return None

    from nucleo import dispatch      # a resume after the cut launches a session that carries the row: the stand-in too
    before = len(world["resumed"])
    monkeypatch.setattr(dispatch, "unclosed_uids", lambda: {u for u, *_ in world["resumed"][before:]})
    loop = OrchestratorLoop(deliver=quiet)
    asyncio.run(loop._supervise_workers(_later() + 600))
    if not ready:
        assert store.task_get(uid)["waiting_for"] == mesh_jobs.WAIT
        assert len(world["resumed"]) == int(after_answer)
        replies.append({"final": True})
        asyncio.run(loop._supervise_workers(_later() + 900))
    assert len(world["resumed"]) == int(after_answer) + 1 and len(world["posts"]) == int(after_answer)
    assert world["resumed"][-1][2] == "remote_job"
    assert remote_state(uid)["remote_id"] == world["resumed"][-1][1]["remote_id"]
    assert store.task_get(uid)["state"] == ("pending" if lane == "worker" else "running")


def test_remote_owner_sweep_keeps_the_job_and_claims_only_its_wait(world, monkeypatch):
    from nucleo import queue
    from nucleo.queue import sweep
    ledger = world["ledger"]
    store = ledger.store()
    rec, tid = _running_job(ledger)
    uid = rec.uid
    real = queue.rule
    monkeypatch.setattr(queue, "rule", lambda k, d, now=None: True if k == sweep.ORPHANS_END else real(k, d, now))
    monkeypatch.setattr(sweep, "_said", set())
    assert not sweep.orphans(time.time() + 1000, set())
    row = store.task_get(uid)
    assert row["waiting_for"] == mesh_jobs.WAIT and not world["resumed"]
    assert ledger.waiting(uid, "user_answer", ask_id="new")
    assert not ledger.claim_wait(row, mesh_jobs.WAIT)
    assert store.task_get(uid)["ask_id"] == "new"
    mesh_jobs._end(mesh_dialog.thread(tid), {"final": True})
    assert not world["resumed"] and store.task_get(uid)["waiting_for"] == "user_answer"


def test_remote_owner_recovers_a_cut_after_the_queue_accepted_back(world, monkeypatch):
    from nucleo.cli import worker_api_resume
    ledger = world["ledger"]
    rec, tid = _running_job(ledger)
    uid = rec.uid
    assert mesh_jobs.bind(rec, tid)["ok"]
    with monkeypatch.context() as mp:
        mp.setattr(worker_api_resume, "resume_soon", lambda *a, **k: 0)
        with pytest.raises(RuntimeError, match="worker unavailable"):
            mesh_jobs._end(mesh_dialog.thread(tid), {"final": True})
    assert ledger.store().task_get(uid)["state"] == "pending" and mesh_dialog.thread(tid)["notify"]
    mesh_jobs.sweep(_later())
    mesh_jobs.sweep(_later() + 1)
    assert len(world["resumed"]) == 1 and world["resumed"][0][0] == uid and not mesh_dialog.thread(tid)["notify"]
