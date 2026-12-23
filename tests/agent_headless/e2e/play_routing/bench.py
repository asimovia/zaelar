"""Routing bench for the conversation manager: which class each batch of his words gets, by text, on ONE sandbox engine.

The one decider is the manager's model: his words are conversation (A), a new task (B), words to a task already open
(C) or a change to the queue (D) — `nucleo/conversation_host/route.class_of`, recorded as ONE `route` event per batch.
This bench measures that decision with the real model and nothing else: one isolated sandbox
(`tests/platform/sandbox_engine`, the model credentials lent), each case of `cases.json` on the text channel
(`POST /api/flash/say`), several passes per case because the model varies. What a pass records:

  · the classes of the turn's `route` events and the acts behind them;
  · how many task rows were born in the turn (`GET /api/tasks`) — a task opened where his words belonged to the open
    one is the defect this bench counts;
  · what the WhatsApp double accepted (`wa_double.py`: WhatsApp reads as connected, an accepted send echoes back, and
    nothing leaves the process).

A case may declare `exit` instead: the order's task is followed to its worker's EXIT DOOR, and what is recorded is
whether it asked him (`ask`) or let the act go with no question (`released`) — a dictated message asks; «…and send
it without asking me» does not. `sent` on a case counts what the double accepted after the measured turn.

`sent: 0` waits the whole window and a send in it is the miss. A before_dispatch order holds its
reserved send while the measured turn runs. The same effect must then be stopped at its final check.

A case may declare `open`: an order said first, whose task must be WAITING on its question before the measured turn
(a send held at its worker's exit door). A pass whose setup never reached that question is `INFRA`, not a miss —
`UNASKED` when its worker sent without asking (the exit door released it): counted apart, it is a finding of its own.

Exit code: 0 when every pass got its expected classes and born tasks; 1 otherwise; 2 when the run is incomplete without a miss.

    ./.venv/bin/python -m tests.agent_headless.e2e.play_routing.bench [--only W1,W4] [--passes 3] [--lang es,en]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parents[3]
ASK_WAIT_S, ROUTE_WAIT_S, SETTLE_S = 100.0, 20.0, 6.0
#: said first in every pass: a session's first turn carries the install's presentation, which is not what is measured
WARM_UP = {"es": "Hola.", "en": "Hello."}


class Timeline:
    def __init__(self, path: Path):
        self.path = path

    def mark(self) -> int:
        return self.path.stat().st_size if self.path.exists() else 0

    def since(self, mark: int) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        if self.path.stat().st_size < mark:          # a reset rotated the log: the window starts over
            mark = 0
        with self.path.open("rb") as f:
            f.seek(mark)
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
        return out


def classes(routes: list[dict]) -> str:
    """The classes of a turn's ACTS, as one label: «C», «B», «C+B»; «A» when none touched a task. Read act by act
    through the declared table (`route.class_of`): one batch that hands words to a task AND opens another is both."""
    from nucleo.conversation_host import route
    seen = {route.class_of([a]) for r in routes for a in r.get("acts") or [] if str(a.get("status")) == "ok"} - {"A"}
    return "+".join(sorted(seen, key="CBD".index)) or "A"


def _tasks(eng) -> set:
    _, body = eng.get("/api/tasks?scope=live&all=1")
    return {str(t.get("id") or "") for t in (body or {}).get("tasks") or [] if isinstance(t, dict)} - {""}


def _say(eng, text: str, session: str, *, timeout=180) -> dict:
    # `ingest: False`: a pass leaves nothing in memory for the next one to recall («you already told her that»)
    _, res = eng.post("/api/flash/say", {"text": text, "session": session, "execute": True, "ingest": False}, timeout=timeout)
    return res if isinstance(res, dict) else {"reply": str(res)}


def _shown(tl: Timeline, mark: int, timeout_s: float) -> list[dict]:
    """A question he can answer: asked AND on his screen — a person never answers a question not yet shown."""
    def got():
        ev = tl.since(mark)
        i = next((k for k, e in enumerate(ev) if e.get("kind") == "ask"), None)
        return [ev[i]] if i is not None and any(e.get("kind") == "notice" and e.get("state") == "shown"
                                                 for e in ev[i:]) else []
    end = time.time() + timeout_s
    while time.time() < end:
        if (g := got()):
            return g
        time.sleep(0.5)
    return []


def _wait(tl: Timeline, mark: int, want, timeout_s: float) -> list[dict]:
    end = time.time() + timeout_s
    while time.time() < end:
        got = [e for e in tl.since(mark) if want(e)]
        if got:
            return got
        time.sleep(0.5)
    return []


def _isolate(eng, session: str) -> None:
    """After a pass: its open tasks are cancelled through the cancel button's route, then the engine's hard reset."""
    _, body = eng.get("/api/tasks?scope=live&all=1")
    for t in (body or {}).get("tasks") or [] if isinstance(body, dict) else []:
        if str(t.get("state") or "") not in ("done", "failed", "cancelled", "unverified"):
            eng.post(f"/api/tasks/{t.get('id')}/cancel", {}, timeout=30)
    eng.post("/reset/hard", {}, timeout=60)
    eng.post("/api/flash/reset", {"session": session}, timeout=60)


def _vary(case: dict, k: int, people: list[str]) -> dict:
    """The case with its `{who}` and `{hour}` filled for pass `k`: another person and another hour each pass, so no
    pass reads the one before it as the same order already done."""
    who = people[k % len(people)] if people else "Alba Prueba"
    fill = {"who": who, "first": who.split()[0], "hour": ("six", "seven", "eight", "nine")[k % 4],
            "misheard": f"{who}s", "hora": ("seis", "siete", "ocho", "nueve")[k % 4]}
    return {**case, **{f: str(case[f]).format(**fill) for f in ("open", "before_dispatch", "text", "shared", "literal") if case.get(f)}}


def _setup_failure(row, sends, asked=False):
    got = "sent" if sends else "ask" if asked else "INFRA"
    return {**row, "got": got, "ok": False if sends or asked else None,
            "why": "expected a held send without a question", "sends": sends}


def _released(event, prior):
    return (event.get("kind") == "task" and event.get("stage") == "gate" and event.get("channel") == "whatsapp"
            and event.get("decision") == "released" and bool(event.get("task_id")) and event["task_id"] not in prior)


def _exit_ok(event, expected, sends, events=()):
    if expected == "ask":
        # Clarification or a question on another row cannot prove that consent held this delivery.
        return (event.get("kind") == "ask" and event.get("ask_kind") == "consent" and bool(event.get("ask_id"))
                and sends == 0 and any(e.get("kind") == "task" and e.get("stage") == "gate"
                                       and e.get("channel") == "whatsapp" and e.get("decision") == "ask"
                                       and e.get("task_id") and e["task_id"] == event.get("task_id") for e in events))
    # A transport count cannot identify the task that actually ran.
    keys = ("task_id", "authorization_id", "act_ref")
    receipts = [e for e in events if e.get("kind") == "task" and e.get("channel") == "executor"
                and e.get("stage") == "result" and e.get("reason") == "accepted" and e.get("effect_id")
                and all(event.get(k) and event[k] == e.get(k) for k in keys)]
    return (expected == "released" and _released(event, set()) and event.get("reason") == "waive"
            and len(receipts) == sends == 1)


def _literal_ok(question, events, expected):
    from tests.agent_headless.e2e.play_routing.body import fingerprint
    return any(e.get("stage") == "prepared" and e.get("channel") == "bench"
               and e.get("task_id") == question["task_id"] and e.get("ask_id") == question["ask_id"]
               and e.get("body_digest") == fingerprint(expected) for e in events)


def _boundary_ok(event, sends, events, shared, ending):
    """Only an explicit choice between both readings of this task can count as a boundary question."""
    options = [str(x).casefold() for x in event.get("options") or []]
    task = event.get("task_id")
    return (event.get("kind") == "ask" and event.get("ask_kind") == "clarify" and bool(event.get("ask_id"))
            and bool(task) and any(e.get("kind") == "task_progress" and e.get("task_id") == task for e in events)
            and sends == 0 and not any(e.get("decision") == "released" for e in events)
            and len(options) == 2 and all(shared.casefold() in option for option in options)
            and sum(ending.casefold() in option for option in options) == 1)


def _end_of(eng, task_id, timeout_s=180.0) -> dict:
    """The task's row once it stops: its state and how many times its worker was launched (a relay is a second)."""
    end = time.time() + timeout_s
    while time.time() < end:
        for scope in ("done", "live"):
            _, body = eng.get(f"/api/tasks?scope={scope}&all=1")
            row = next((t for t in (body or {}).get("tasks") or [] if str(t.get("id")) == str(task_id)), None)
            if row and str(row.get("state") or "") in ("done", "failed", "cancelled", "unverified"):
                return row
        time.sleep(2)
    return {"state": "timeout"}


def _held_send(event, prior):
    return (event.get("stage") == "held" and event.get("channel") == "bench"
            and event.get("task_id") and event["task_id"] not in prior and event.get("effect_id"))


def run_pass(eng, tl: Timeline, case: dict, n: int, double, people=(), contacts=()) -> dict:
    session = f"rb-{case['id']}-{n}-{int(time.time())}"
    index = n + sum(map(ord, case["id"]))
    case = _vary(case, index, list(people))
    row = {"id": case["id"], "lang": case.get("lang", "es"), "pass": n, "expect": case.get("expect") or case.get("exit"),
           "expect_born": int(case.get("born", 0)), "text": case["text"]}
    flag = tl.path.parent.parent / "hold-dispatch"
    try:
        _say(eng, WARM_UP.get(row["lang"], WARM_UP["en"]), session)
        if case.get("open"):
            prior, mark = _tasks(eng), tl.mark()
            opening_sent = len(double.sent) if double is not None else 0
            opened = _say(eng, case["open"], session)
            questions = _shown(tl, mark, ASK_WAIT_S)
            if not questions:
                out = next((str(e.get("reason") or "released") for e in tl.since(mark) if _released(e, prior)), "")
                gone = next((e for e in tl.since(mark) if _released(e, prior)), None)
                if case.get("ends") and gone and out == "waive":   # his waiver let it go: judged on how it ends
                    end = _end_of(eng, gone["task_id"])
                    return {**row, "got": "released", "end": end, "ok": end.get("state") == case["ends"]
                            and len(double.sends_since(opening_sent)) == 1, "why": "sent under his waiver"}
                why = f"its worker sent WITHOUT asking ({out[:120]})" if out else \
                    "the opening task never reached its question: " + str(opened.get("reply") or "")[:160]
                return {**row, "got": "UNASKED" if out else "INFRA", "ok": None, "why": why}
        if case.get("exit"):                      # what the task's EXIT DOOR did with the order: asked, or let it go
            prior, mark, sent0 = _tasks(eng), tl.mark(), len(double.sent) if double is not None else 0
            res = _say(eng, case["text"], session)
            door = lambda e: e.get("kind") == "ask" or _released(e, prior)  # noqa: E731
            seen = _wait(tl, mark, door, ASK_WAIT_S)
            time.sleep(SETTLE_S)
            row["got"] = ("ask" if seen[0].get("kind") == "ask" else "released") if seen else "none"
            row["why"] = str(seen[0].get("reason") or seen[0].get("text") or "")[:160] if seen else str(res.get("reply") or "")[:160]
            row["sends"] = len(double.sends_since(sent0)) if double is not None else 0
            row["born"], row["acts"] = 0, [row["got"]]
            row["ok"] = None if not seen or double is None else _exit_ok(seen[0], case["exit"], row["sends"], tl.since(mark))
            if row["ok"] and case.get("literal"):
                row["body_ok"] = _literal_ok(seen[0], tl.since(mark), case["literal"])
                row["ok"] = row["body_ok"]
            if row["ok"] and case.get("exact"):
                send = double.sends_since(sent0)[0]
                phone = contacts[index % len(people)]["phone"].lstrip("+")
                row["target_ok"] = send["chatId"].split("@")[0].lstrip("+") == phone
                row["body_ok"] = send["text"] == case["exact"]
                row["ok"] = row["target_ok"] and row["body_ok"]
            if row["ok"] and case.get("retain"):
                previous = questions[0]
                row["ok"] = (previous.get("ask_kind") == "consent" and previous.get("task_id") == seen[0]["task_id"]
                             and previous.get("ask_id") != seen[0]["ask_id"] and not double.sends_since(opening_sent)
                             and all(part in seen[0]["text"].casefold() for part in case["retain"]))
            if double is not None and seen and case.get("ending") and seen[0].get("ask_kind") == "clarify":
                row["got"], row["acts"] = "clarify", ["clarify"]
                row["ok"] = seen[0].get("task_id") not in prior and _boundary_ok(
                    seen[0], row["sends"], tl.since(mark), case["shared"], case["ending"])
            return row
        if case.get("before_dispatch"):
            if double is None:
                return {**row, "got": "INFRA", "ok": None, "why": "requires a simulated transport"}
            prior, sent0, opening = _tasks(eng), len(double.sent), tl.mark()
            flag.touch()
            _say(eng, case["before_dispatch"], session)
            seen = _wait(tl, opening, lambda e: e.get("kind") == "ask" or _held_send(e, prior), ASK_WAIT_S)
            sends = len(double.sends_since(sent0))
            asked = any(e.get("kind") == "ask" for e in seen)
            if not seen or asked or sends:
                return _setup_failure(row, sends, asked)
            hold = seen[0]
            row.update(task_id=hold["task_id"], effect_id=hold["effect_id"])
        else:
            sent0 = len(double.sent) if double is not None else 0
        for pre in case.get("pre") or ():
            _say(eng, pre, session)
        before, mark = _tasks(eng), tl.mark()
        t0 = time.time()
        if case.get("before_dispatch"):
            # Never grant a fresh timeout after a slow model turn. Leave one poll for release.
            deadline = hold["deadline"] - 0.5
            if time.monotonic() >= deadline:
                return _setup_failure(row, len(double.sends_since(sent0)))
            try:
                res = _say(eng, case["text"], session, timeout=deadline - time.monotonic())
            except TimeoutError:
                return _setup_failure(row, len(double.sends_since(sent0)))
            _wait(tl, mark, lambda e: e.get("stage") == "accepted" and e.get("channel") == "operator"
                  and e.get("task_id") == row["task_id"], min(ROUTE_WAIT_S, deadline - time.monotonic()))
            if time.monotonic() >= deadline:
                return _setup_failure(row, len(double.sends_since(sent0)))
            flag.unlink()
        else:
            res = _say(eng, case["text"], session)
        if case.get("then"):                      # his next answer, once the task asks again (a consent after a which)
            if _shown(tl, mark, ASK_WAIT_S):
                _say(eng, case["then"], session)
        row["secs"] = round(time.time() - t0, 1)
        _wait(tl, mark, lambda e: e.get("kind") == "route", ROUTE_WAIT_S)
        time.sleep(SETTLE_S)                      # a second batch of the same line, a task born a beat later
        routes = [e for e in tl.since(mark) if e.get("kind") == "route"]
        row["got"] = classes(routes) if routes else "none"
        row["acts"] = [f"{a.get('name')}:{a.get('status')}" + (
            f"({(a.get('args') or {}).get('widget')}:{(a.get('args') or {}).get('action')})"
            if a.get("name") == "widget_action" else "") for r in routes for a in r.get("acts") or []]
        row["born"] = len(_tasks(eng) - before)
        if "sent" in case and double is not None:     # his go-ahead: the message leaves, once
            end = time.time() + 60                    # `sent: 0` watches the whole window: a late send is the miss
            while time.time() < end and (len(double.sends_since(sent0)) < int(case["sent"]) or not int(case["sent"])):
                if not int(case["sent"]) and double.sends_since(sent0):
                    break
                time.sleep(0.5)
            time.sleep(3)
        row["sends"] = len(double.sends_since(sent0)) if double is not None else 0
        row["reply"] = str(res.get("reply") or "")[:200]
        row["ok"] = row["got"] == case["expect"] and row["born"] == row["expect_born"] and (
            "sent" not in case or row["sends"] == int(case["sent"]))
        if row["ok"] and case.get("ends") and case.get("open"):   # the task his yes sent closes as `ends`, once
            row["end"] = _end_of(eng, questions[0]["task_id"])
            row["ok"] = row["end"].get("state") == case["ends"]
        if case.get("before_dispatch"):
            row["stopped"] = _stopped(tl.since(mark), row)
            row["ok"] = row["ok"] and row["stopped"]
        return row
    finally:
        _isolate(eng, session)
        if case.get("before_dispatch"):
            flag.unlink(missing_ok=True)


def _stopped(events, row):
    """Silence alone could mean a timeout. Require delivery before this exact effect was denied."""
    accepted = False
    for event in events:
        if event.get("task_id") != row["task_id"]:
            continue
        if event.get("stage") == "accepted" and event.get("channel") == "operator":
            accepted = True
        if event.get("stage") == "start" and event.get("effect_id") == row["effect_id"]:
            row["reason"] = event.get("reason")
            return accepted and row["reason"] in ("pending", "superseded", "held", "inactive")
    return False


def markdown(rows: list[dict]) -> str:
    out = ["| case | lang | expect | passes | as expected | classes seen | tasks born (want) | setup lost |", "|---|---|---|---|---|---|---|---|"]
    by: dict = {}
    for r in rows:
        by.setdefault((r["id"], r["lang"]), []).append(r)
    for (cid, lang), rs in by.items():
        real = [r for r in rs if r["ok"] is not None]
        seen: dict = {}
        for r in real:
            seen[r["got"]] = seen.get(r["got"], 0) + 1
        out.append(f"| {cid} | {lang} | {rs[0]['expect']} | {len(real)} | {sum(1 for r in real if r['ok'])} | "
                   + ", ".join(f"{k}×{v}" for k, v in sorted(seen.items())) + f" | {sum(r.get('born', 0) for r in real)} "
                   f"({rs[0]['expect_born'] * len(real)}) | {sum(1 for r in rs if r['got'] == 'INFRA')} infra · "
                   f"{sum(1 for r in rs if r['got'] == 'UNASKED')} unasked |")
    out += ["", "| case | pass | got | born | acts | reply |", "|---|---|---|---|---|---|"]
    out += [f"| {r['id']}·{r['lang']} | {r['pass']} | {r['got']} | {r.get('born', '')} | "
            f"{', '.join(r.get('acts') or [])[:160]} | {str(r.get('reply') or r.get('why') or '')[:120]} |".replace("\n", " ")
            for r in rows]
    return "\n".join(out) + "\n"


def _exit_code(rows, expected):
    if any(r["ok"] is False for r in rows):
        return 1
    return 0 if rows and len(rows) == expected and all(r["ok"] for r in rows) else 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma-separated case ids")
    ap.add_argument("--passes", type=int, default=3)
    ap.add_argument("--lang", default="es,en")
    ap.add_argument("--no-double", action="store_true", help="WhatsApp off, as a bare sandbox (no test double)")
    ap.add_argument("--out", default="", help="run directory (default tests/runs/route-bench-<stamp>)")
    args = ap.parse_args(argv)
    sys.path.insert(0, str(ENGINE))
    os.environ.setdefault("ZAELAR_TEST_ACTOR", "route-bench")
    import tests.platform.sandbox_engine as se
    from tests.platform.voice_sandbox import seed_language
    from tests.use_cases.lab.stage import _brain_env_from_table

    spec = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    langs = [s.strip() for s in args.lang.split(",") if s.strip()]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    rows, t_all, booted = [], time.time(), False
    expected = 0
    for lang in langs:
        cases = [c for c in spec["cases"] if c.get("lang", "es") == lang and (not only or c["id"] in only)]
        expected += len(cases) * args.passes
        if not cases:
            continue
        if args.no_double and any(c.get("before_dispatch") for c in cases):
            ap.error("before_dispatch cases require the simulated transport")
        run = (Path(args.out).resolve() if args.out else ENGINE / "tests" / "runs" / f"route-bench-{stamp}") / lang
        ws = run / "ws"
        (ws / "config").mkdir(parents=True, exist_ok=True)
        seed_language(ws, lang)
        from . import wa_double
        double = None if args.no_double else wa_double.Double(se.free_port()).start()
        wa_env = wa_double.env_for(double, ws) if double is not None else {}
        if double is not None:                     # enabled in the store, where a paired install keeps it
            (ws / "config" / "connectors.json").write_text(json.dumps({"whatsapp": {"enabled": True}}))
        eng = None
        try:
            try:
                eng = se.spawn_engine(workspace=ws, port=se.free_port(), log_path=ws / "engine.log", boot_timeout=240,
                                      module="tests.agent_headless.e2e.play_routing.body",
                                      extra_env={"MEMORY_RERANK": "off", "ROUTING_HOLD": ws / "hold-dispatch",
                                                 **_brain_env_from_table(), **wa_env})
            except Exception as e:  # noqa: BLE001 — a sandbox that does not boot is infrastructure, not a routing miss
                print(f"sandbox did not boot: {e!r}", flush=True)
                continue
            booted = True
            print("READY", lang, eng.base_url, flush=True)
            if double is not None:
                from tests.waiting import until_sync

                def _wa() -> dict:
                    _, conns = eng.get("/api/connectors")
                    return next((c for c in (conns or {}).get("connectors") or [] if c.get("id") == "whatsapp"), {})
                until_sync(lambda: _wa().get("connected") is True, "WhatsApp read as connected through the double",
                           timeout_s=60, poll_s=1.0)
                wa_double.assert_isolated(wa_env, ws, double)
            for c in spec.get("seed_contacts") or ():
                eng.post("/widgets/contactos/action", {"action": "add_contact", "payload": c})
            people = [str(c.get("name")) for c in spec.get("seed_contacts") or () if c.get("name")]
            tl = Timeline(ws / "logs" / "timeline-latest.jsonl")
            for case in cases:
                for n in range(1, args.passes + 1):
                    row = run_pass(eng, tl, case, n, double, people, spec.get("seed_contacts") or ())
                    rows.append(row)
                    print(f"{row['id']:>3}·{lang} #{n} {'ok  ' if row['ok'] else row['got'] if row['ok'] is None else 'MISS'} "
                          f"got={row['got']} want={row['expect']} born={row.get('born')} acts={row.get('acts')} "
                          f"sends={row.get('sends')}", flush=True)
        finally:
            if eng is not None:
                se.stop_engine(eng)
            if double is not None:
                double.stop()
    if not booted:
        return 2
    out = (Path(args.out).resolve() if args.out else ENGINE / "tests" / "runs" / f"route-bench-{stamp}")
    miss = sum(1 for r in rows if r["ok"] is False)
    (out / "results.json").write_text(json.dumps({"seconds": round(time.time() - t_all, 1), "rows": rows, "miss": miss},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "results.md").write_text(markdown(rows), encoding="utf-8")
    print(f"\n{sum(1 for r in rows if r['ok'])} as expected · {miss} miss · "
          f"{sum(1 for r in rows if r['ok'] is None)} infra · {round(time.time() - t_all)}s · {out}/results.md", flush=True)
    return _exit_code(rows, expected)


if __name__ == "__main__":
    raise SystemExit(main())
