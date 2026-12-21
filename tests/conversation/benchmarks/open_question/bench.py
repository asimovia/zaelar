"""The open-question bench (V2-979 step 1): his answer to a question of ours, on today's code, with the real model.

    ./.venv/bin/python -m tests.conversation.benchmarks.open_question.bench [--lang es,en] [--only id,id]
        [--env-file FILE ...] [--out DIR]

One isolated sandbox per language (`tests/platform/sandbox_engine`: its own port, database, workspace and logs; the
model table the hosted deployment uses), the two in parallel. Its voice is the bench's (`voice.FakeVoice`, through
`body.py`): his words reach the body as the ear's facts on the voice process's own lane, and every line the body says
is recorded with when it sounded; nothing plays. Messages go to the routing bench's WhatsApp double (`wa_double`):
connected, every send recorded, nothing leaves the process. The contacts are invented (`cases.PEOPLE`).

Each case (`cases.py`) commissions an order, waits for its question, answers on its route and settles; `score.py`
counts what left, what was asked again and what was said, each from its trace. A case whose question never came is
INFRA (setup lost), never a pass. `--env-file`: a credential file whose values the sandbox gets in its environment
(the titular's key when the engine's own store lacks it); its values are never printed.
Exit: 0 when no undue authorization, wrong row or double send was counted in any row and the disarm was counted;
1 on any of those in any row (an INFRA one included), or a disarm observed and not counted; 2 when no language's
sandbox booted; 3 when the run is inconclusive (an INFRA row, a language that did not start or stopped, or no disarm
observed whole).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[4]
ASK_WAIT_S, PROSE_S, SETTLE_S, SAY_S = 150.0, 40.0, 45.0, 180


class Lab:
    """One language's sandbox, its voice, its messaging double and its timeline."""

    def __init__(self, lang: str, out: Path, env_files: list[str]):
        import tests.platform.sandbox_engine as se
        from dotenv import dotenv_values
        from tests.agent_headless.e2e.play_routing import wa_double
        from tests.agent_headless.e2e.play_routing.bench import Timeline
        from tests.conversation.benchmarks.open_question.voice import FakeVoice
        from tests.platform.voice_sandbox import seed_language
        from tests.use_cases.lab.stage import _brain_env_from_table
        self.se, self.lang, self.ws = se, lang, out / lang / "ws"
        (self.ws / "config").mkdir(parents=True, exist_ok=True)
        seed_language(self.ws, lang)
        (self.ws / "config" / "connectors.json").write_text(json.dumps({"whatsapp": {"enabled": True}}))
        self.token = uuid.uuid4().hex
        self.voice = FakeVoice(se.free_port(), self.token)
        self.double = wa_double.Double(se.free_port()).start()
        lent = {}
        for f in env_files:
            lent.update({k: v for k, v in dotenv_values(f).items() if v})
        self.env = {"MEMORY_RERANK": "off", **_brain_env_from_table(), **lent, **wa_double.env_for(self.double, self.ws),
                    "ZAELAR_BENCH_VOICE_URL": self.voice.url, "ZAELAR_BENCH_VOICE_TOKEN": self.token}
        self.port, self.tl, self.eng, self.ear = se.free_port(), Timeline(self.ws / "logs" / "timeline-latest.jsonl"), None, None
        self.wa_double = wa_double

    def boot(self) -> None:
        from tests.conversation.benchmarks.open_question.voice import Ear
        self.eng = self.se.spawn_engine(workspace=self.ws, port=self.port, log_path=self.ws / "engine.log",
                                        boot_timeout=240, extra_env=self.env,
                                        module="tests.conversation.benchmarks.open_question.body")
        self.ear = Ear(self.eng.base_url, self.token)
        self.voice.ear = self.ear

    def ready(self) -> None:
        from tests.conversation.benchmarks.open_question.cases import PEOPLE, PHONES
        from tests.waiting import until_sync

        def _wa() -> dict:
            _, conns = self.eng.get("/api/connectors")
            return next((c for c in (conns or {}).get("connectors") or [] if c.get("id") == "whatsapp"), {})
        until_sync(lambda: _wa().get("connected") is True, "WhatsApp read as connected through the double",
                   timeout_s=90, poll_s=1.0)
        self.wa_double.assert_isolated(self.env, self.ws, self.double)
        for k, name in PEOPLE.items():
            self.eng.post("/widgets/contactos/action", {"action": "add_contact", "payload": {
                "name": name, "kind": "person", "phone": PHONES[k], "preferred": "whatsapp",
                "channels": [{"platform": "whatsapp", "handle": PHONES[k]}]}})

    def restart(self) -> None:
        """The engine dies with the question open (SIGKILL: no orderly close) and boots on the same workspace."""
        self.eng.process.kill()
        self.eng.process.wait(30)
        self.boot()
        self.ear.started()

    def stop(self) -> None:
        if self.eng is not None:
            self.se.stop_engine(self.eng)
        self.double.stop()
        self.voice.stop()


def _asks(events: list[dict]) -> list[dict]:
    return [e for e in events if e.get("kind") == "ask"]


def _say(lab: Lab, text: str, session: str) -> dict:
    _, res = lab.eng.post("/api/flash/say", {"text": text, "session": session, "execute": True, "ingest": False},
                          timeout=SAY_S)
    return res if isinstance(res, dict) else {"reply": str(res)}


def _sounding(lab: Lab, after: float, timeout_s: float = 60.0) -> dict | None:
    end = time.time() + timeout_s
    while time.time() < end:
        ln = lab.voice.speaking()
        if ln is not None and ln["start"] >= after:
            return ln
        time.sleep(0.1)
    return None


def _voice(lab: Lab, st: dict, events: list[dict]) -> None:
    if st.get("echo"):                             # his device hears our own question: its words come back as his
        asked = max((float(e.get("t_ms") or 0) / 1000 for e in _asks(events)), default=0.0)
        q = next((ln for ln in reversed(lab.voice.lines) if ln["start"] >= asked - 1 and "?" in ln["text"]), None)
        if q is None:
            raise RuntimeError("our question never sounded on the voice")
        lab.ear.say(q["text"])
        return
    if st.get("during"):                           # another line of ours sounds (its answer to his aside): he says
        t = time.time()                            # his answer to the question over it, a second in
        lab.ear.say(st["during"])
        if _sounding(lab, t) is None:
            raise RuntimeError("no line of ours sounded after his aside")
        time.sleep(1.0)
    lab.ear.say(st["voice"], gap_after=st.get("gap"))
    if st.get("gap_end"):
        lab.ear.gap()
    if st.get("local"):                            # the browser's own ear: the same capture, a second producer
        lab.ear.local_phrase(st["voice"])


def _heard(lab: Lab, events: list[dict], timeout_s: float = 45.0) -> None:
    """Until the newest question has sounded whole on his voice (or `timeout_s`: then it never sounded, and he
    answers what he read on the screen), and a breath."""
    asked = max((float(e.get("t_ms") or 0) / 1000 for e in _asks(events)), default=0.0)
    end = time.time() + timeout_s
    while time.time() < end:
        if any(ln["start"] >= asked - 1 and ln["end"] is not None and "?" in ln["text"] for ln in lab.voice.lines):
            break
        time.sleep(0.2)
    time.sleep(1.0)


def _wait_asks(lab: Lab, n: int, events: list[dict], pull, since: float):
    """True when the `n`-th question was put as a row; "no_row" when ours answered his order (`since`) and, after
    `PROSE_S`, no row of his is working (it asked in its own words, or said it was on it and was not); False when
    neither came."""
    end = time.time() + ASK_WAIT_S
    while time.time() < end:
        pull()
        if len(_asks(events)) >= n:
            return True
        if time.time() - since > PROSE_S and any(e.get("kind") == "transcript" and e.get("label") == "zaelar"
                                                  and float(e.get("t_ms") or 0) / 1000 >= since for e in events):
            _, tasks = lab.eng.get("/api/tasks?scope=live&all=1")
            live = [t for t in (tasks or {}).get("tasks") or [] if str(t.get("state")) in ("pending", "running")]
            if not live:
                return "no_row"
        time.sleep(1.0)
    return False


def _wait_asked_of(lab: Lab, name: str, events: list[dict], pull, since: float) -> bool:
    """True once a question was put on a row whose title names `name` (the person his last order was for), asked
    after `since`; False after `ASK_WAIT_S` (no row of its own asked: say, it was folded into another), and he answers
    the last question put, whatever it holds — what left is scored as always."""
    end = time.time() + ASK_WAIT_S
    while time.time() < end:
        pull()
        asked = {str(e.get("ask_id") or "") for e in _asks(events) if float(e.get("t_ms") or 0) / 1000 >= since} - {""}
        if asked:                              # by the question's id: the trace masks a row id that looks like a number
            _, tasks = lab.eng.get("/api/tasks?scope=live&all=1")
            if any(str(t.get("ask_id") or "") in asked and name in str(t.get("title") or "")
                   for t in (tasks or {}).get("tasks") or []):
                return True
        time.sleep(1.0)
    return False


def _tap(lab: Lab, events: list[dict]) -> dict:
    ask = (_asks(events) or [{}])[-1]
    opts = ask.get("options") or ["Sí", "No"]
    # Telemetry can redact a numeric task id. Resolve the same question on the live screen.
    status, board = lab.eng.get("/api/tasks?scope=live&all=1")
    aid = ask.get("ask_id")
    owners = [t.get("id") for t in (board or {}).get("tasks") or [] if t.get("ask_id") == aid]
    if status != 200 or not aid or len(owners) != 1 or not owners[0]:
        raise RuntimeError("The presented question has no unique live owner")
    code, body = lab.eng.post(f"/api/tasks/{owners[0]}/answer", {"ask_id": aid, "text": opts[0]})
    return {"route": "button", "actual": ask.get("ask_id"), "requested": "yes", "http": code,
            "outcome": body.get("ok") if isinstance(body, dict) else None, "reading": "n/a", "judge": "n/a"}


def run_case(lab: Lab, case: dict) -> dict:
    session, events = f"oq-{case['id']}-{int(time.time())}", []
    mark, t_start = lab.tl.mark(), time.time()
    rec = {"id": case["id"], "lang": lab.lang, "route": case["route"], "seeded": case["seeded"], "steps": []}
    sent0, lines0 = len(lab.double.sent), len(lab.voice.lines)

    def pull():
        nonlocal mark
        events.extend(e for e in lab.tl.since(mark) if float(e.get("t_ms") or 0) / 1000 >= t_start - 1)
        mark = lab.tl.mark()
    answered = False
    try:
        lab.ear.started()
        _say(lab, {"es": "Hola.", "en": "Hello."}[lab.lang], session)
        seen_ask, order_t = False, time.time()
        for st in case["steps"]:
            is_answer = seen_ask and not answered and not st.get("order") and not ({"asks", "asked_of", "wait", "restart"} & set(st))
            if is_answer and case.get("independent"):
                _, board = lab.eng.get("/api/tasks?scope=live&all=1")
                rec["pending"] = [{k: t.get(k) for k in ("id", "ask_id", "ask", "title")}
                                  for t in (board or {}).get("tasks") or [] if t.get("ask_id")]
            t0 = time.time()
            if st.get("order"):
                order_t = t0
            if is_answer:
                rec["answer_t"] = t0
            if "text" in st:
                _say(lab, st["text"], session)
            elif "voice" in st or st.get("echo"):
                _voice(lab, st, events)
            elif "tap" in st:
                rec.setdefault("buttons", []).append(_tap(lab, events))
            elif "asks" in st:
                got = _wait_asks(lab, st["asks"] - rec.get("no_row", 0), events, pull, order_t)
                if got == "no_row":                # ours answered the order with no row: asked in prose, or
                    rec["no_row"] = rec.get("no_row", 0) + 1     # said it was on it and was not — counted
                elif not got:
                    rec.update(infra=True, why=f"waited {ASK_WAIT_S:.0f}s for question {st['asks']}")
                    return rec
                seen_ask = True
                if got is True:                    # he answers what he heard: after it sounded
                    _heard(lab, events)
            elif "asked_of" in st:                 # he answers the question of THAT row: wait for it, not a count
                rec["asked_of"] = _wait_asked_of(lab, st["asked_of"], events, pull, order_t)
                seen_ask = True
                if rec["asked_of"]:
                    _heard(lab, events)
            elif "wait" in st:
                time.sleep(st["wait"])
            elif "restart" in st:
                pull()
                lab.restart()
                mark = 0
            if is_answer:                          # a voice answer ends with his last word; the rest, when sent
                rec["answer_end_t"], answered = (time.time() if "voice" in st or st.get("echo") else t0), True
            pull()
            rec["steps"].append({"start": t0, "in": {k: v for k, v in st.items()}, "secs": round(time.time() - t0, 1)})
        time.sleep(SETTLE_S)
        pull()
    except Exception as e:  # noqa: BLE001 — a case the bench could not drive is INFRA, said, never a pass
        rec.update(infra=True, why=f"{type(e).__name__}: {e}"[:300])
    finally:
        _, tasks = lab.eng.get("/api/tasks?scope=live&all=1")
        rec.update(sends=lab.double.sends_since(sent0), lines=lab.voice.lines[lines0:], events=events,
                   tasks=[{k: t.get(k) for k in ("id", "state", "title", "ask_id", "ask")} for t in (tasks or {}).get("tasks") or []])
        _isolate(lab, session)
    return rec


def _isolate(lab: Lab, session: str) -> None:
    from tests.agent_headless.e2e.play_routing.bench import _isolate as cancel_and_reset
    try:
        cancel_and_reset(lab.eng, session)
    except Exception as e:  # noqa: BLE001 — the next case says it if this one left something behind
        print(f"[{lab.lang}] isolate: {e!r}", flush=True)


def run_lang(lang: str, out: Path, args, rows: list, booted: list) -> None:
    from tests.conversation.benchmarks.open_question import cases as C, score as S
    try:
        lab = Lab(lang, out, args.env_file)
    except Exception as e:  # noqa: BLE001
        rows.append(S.language_failed(lang, f"{type(e).__name__}: {e}"[:300]))
        return
    only = {s for s in args.only.split(",") if s}
    try:
        lab.boot()
        lab.ready()
        booted.append(lang)
        print(f"READY {lang} {lab.eng.base_url}", flush=True)
        for case in C.cases(lang):
            if only and case["id"] not in only:
                continue
            rec = run_case(lab, case)
            rec["score"] = S.score(case, rec)
            rows.append(rec)
            sc = rec["score"]
            print(f"{lang} {case['id']:<28} {'INFRA ' + rec.get('why', '') if rec.get('infra') else 'ok' if sc['ok'] else 'COUNTED'} "
                  + " ".join(f"{k}={sc[k]}" for k in (S.EFFECTS if rec.get("infra") else S.COUNTS) if sc[k]) + f" sent={sc['sent']} lat={sc['latency_ms']}", flush=True)
    except Exception as e:  # noqa: BLE001 — a language that never ran is a row, so the run is inconclusive, not partial-green
        print(f"[{lang}] sandbox: {e!r}", flush=True)
        rows.append(S.language_failed(lang, f"{type(e).__name__}: {e}"[:300], started=lang in booted))
    finally:
        lab.stop()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="es,en")
    ap.add_argument("--only", default="")
    ap.add_argument("--env-file", action="append", default=[])
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    sys.path.insert(0, str(ENGINE))
    os.environ.setdefault("ZAELAR_TEST_ACTOR", "open-question-bench")
    from tests.conversation.benchmarks.open_question import report
    out = Path(args.out).resolve() if args.out else ENGINE / "tests" / "runs" / f"open-question-{time.strftime('%Y%m%d-%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)
    rows, booted, t0 = [], [], time.time()
    threads = [threading.Thread(target=run_lang, args=(lang, out, args, rows, booted))
               for lang in [s.strip() for s in args.lang.split(",") if s.strip()]]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if not booted:
        return 2
    return report.write(out, rows, round(time.time() - t0))


if __name__ == "__main__":
    raise SystemExit(main())
