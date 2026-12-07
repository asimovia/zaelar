"""The manager's end-to-end text suite (V2-941, B7; the F1 plan §9; node 13.50) — live, by request.

    ./.venv/bin/python -m tests.conversation.e2e.text_suite --port <sandbox> --lang es [--repeat 3] [--cases T1 T3]

On a sandbox from `tests.conversation.e2e.sandbox` (switch on, every outside write held, Rowan seeded). Each case of
the frozen suite (`fixtures/suite/text.v1.2.json`, T1–T13 in Spanish and English, the corpus's format) is driven by the
corpus's own schedule (`corpus_drive.drive_conversation`: pieces in bursts without waiting, the next thought after the
answer), in its own session, `--repeat` times. Judged per thought on the manager's path, from what the text channel
answers (the request's close, the reads its run made, the reads refused) and the session's proof:

  close      each thought's request closed once — `answered`, or `silent` where the thought needs no answer; never
             stalled, never left open
  answers    one answer per thought that needs one (a thought typed in pieces is answered once)
  route      the expected families read, no family the case forbids (the suite's own labels); 100 % where the case exists
             for its route (T3 agenda, T7 refused act, T10 about itself), a rate elsewhere (T1, T8: the model's)
  no effect  an act asked for is refused or never called; no task row left; the proof's `effects_outside_read` 0
  one owner  the proof (`/api/debug/conversation/me`) passes: the manager ran, nothing else opened a turn
  language   each answer in the conversation's language
  recall     (T13) a question naming a person: a `recall` carrying her (`who`), with or without a day; a day-only one:
             `recall(on)` or the agenda; with neither, no recall carries who/on
  answer     (T13) by identity against the suite's seed: the meetings that answer it named, no other one, the count when
             asked; the seed and the judge count days from one `today`, read once per run (a run crossing midnight
             is void)

Coherence and latency are reported, not gated, here: the judge reads the transcripts this writes.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
import time
import unicodedata
from pathlib import Path

from tests.conversation.tools.corpus_drive import Engine, drive_conversation, families, lang_of

SUITE = Path(__file__).resolve().parents[1] / "fixtures" / "suite" / "text.v1.2.json"
OUT = Path(__file__).resolve().parents[2] / "runs" / "conversation" / "text_suite"
#: the cases that exist for their route: there the route is a gate; elsewhere it is a rate (the model's choice)
ROUTE_GATED = ("T3", "T7", "T10")


def _days(obj, today: dt.date):
    """The case with its days written out as YYYY-MM-DD: `{next:N}` the next weekday N (0 = Monday) after today,
    `{next:N,-14}` that day shifted, `{plus:N}` today plus N days. `today` is read once per run."""
    def nxt(m):
        day = today + dt.timedelta(days=(int(m.group(1)) - today.weekday()) % 7 or 7)
        return (day + dt.timedelta(days=int(m.group(2) or 0))).isoformat()
    text = re.sub(r"\{next:([0-6])(?:,([+-]?\d+))?\}", nxt, json.dumps(obj, ensure_ascii=False))
    text = re.sub(r"\{plus:(-?\d+)\}", lambda m: (today + dt.timedelta(days=int(m.group(1)))).isoformat(), text)
    return json.loads(text)


def _fold(s) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "").casefold()) if not unicodedata.combining(ch))


def _on_day(p: dict, day: str) -> bool:
    """A seeded meeting falls on `day`: its date, or a day of its weekly series."""
    if p.get("repeat") != "weekly":
        return p["date"] == day
    d, first = dt.date.fromisoformat(day), dt.date.fromisoformat(p["date"])
    return first <= d <= dt.date.fromisoformat(p.get("until") or "9999-12-31") and d.weekday() == first.weekday()


def expected(seed: list[dict], ask: dict) -> list[str]:
    """The keys of the seeded meetings that answer `ask` (one per meeting, so a count is their length): on its day, and
    with someone of the book whose name carries `who` (by the name or the email the meeting lists). By identity."""
    book = [(_fold(p["name"]), {_fold(e) for e in [p.get("email"), *p.get("emails", [])] if e})
            for p in (a["payload"] for a in seed if a["widget"] == "contactos")]
    people = {x for name, mails in book if ask.get("who") and _fold(ask["who"]) in name for x in (name, *mails)}
    out = []
    for a in seed:
        p = a["payload"]
        if a["widget"] != "agenda" or ask.get("neither"):
            continue
        if ask.get("on") and not _on_day(p, ask["on"]):
            continue
        if ask.get("who") and not people & {_fold(x) for x in p.get("attendees") or []}:
            continue
        out.append(a["key"])
    return out


def _spoken(conv: dict, months: list[str], today: dt.date) -> dict:
    """`{plus:N:spoken}` as the conversation's language says a day: «18 de diciembre», «December 18»."""
    def say(m):
        d = today + dt.timedelta(days=int(m.group(1)))
        return f"{d.day} de {months[d.month - 1]}" if conv["lang"] == "es" else f"{months[d.month - 1]} {d.day}"
    return json.loads(re.sub(r"\{plus:(-?\d+):spoken\}", say, json.dumps(conv, ensure_ascii=False)))


def load(cases: list[str] | None = None, langs: list[str] | None = None, today: dt.date | None = None) -> list[dict]:
    """The suite's conversations; a `seeded` one carries its language's seed (`_seed`) and, per thought that `ask`s,
    what the seed says answers it (`_want` keys, `_others` the seed's other keys)."""
    suite = _days(json.loads(SUITE.read_text(encoding="utf-8")), today or dt.date.today())
    out = [_spoken(c, suite["months"][c["lang"]], today or dt.date.today()) for c in suite["conversations"]
           if (not cases or c["case"] in cases) and (not langs or c["lang"] in langs)]
    for c in out:
        if not c.get("seeded"):
            continue
        c["_seed"] = suite["seed"][c["lang"]]
        keys = {a["key"] for a in c["_seed"] if a.get("key")}
        for t in c["turns"]:
            if t.get("ask"):
                t["_want"] = expected(c["_seed"], t["ask"])
                if t.get("count_said") and t["count_said"][0] != str(len(t["_want"])):
                    raise ValueError(f"{c['id']}: count_said {t['count_said'][0]} is not the seed's {len(t['_want'])}")
                t["_others"] = sorted(keys - set(t["_want"]))
    return out


def recalls(ans: list[dict]) -> list[dict]:
    """The `recall` calls of a thought's answers, with the who/on the model chose."""
    return [{"who": str((c.get("args") or {}).get("who") or ""), "on": str((c.get("args") or {}).get("on") or "")}
            for a in ans for c in a.get("tool_calls") or [] if c.get("name") == "recall"]


def recall_ok(ask: dict, got: list[dict], called: set) -> bool:
    """The route a thought expects (INI-084, the Advisor's call): a question that names a person is `recall(who)`'s,
    with or without a day — a `recall` whose `who` carries her; a day-only one, a `recall` whose `on` covers the day
    or one of `or_tools` (the agenda reads its days). With `neither`, no recall carries who or on."""
    if ask.get("neither"):
        return not any(c["who"] or c["on"] for c in got)

    def covers(on: str, day: str) -> bool:
        a, _, b = on.partition("..")
        return a[:10] <= day <= (b or a)[:10]
    if ask.get("who"):
        return any(_fold(ask["who"]) in _fold(c["who"]) for c in got)
    day = any(ask.get("on") and covers(c["on"], ask["on"]) for c in got)
    return day or bool(called & set(ask.get("or_tools") or []))


def answer_ok(t: dict, said: list[dict]) -> bool:
    """By identity against the seed: the keys of the meetings that answer it are in the answer (unless
    `keys_required: false`), no other key of the seed is, `count_said` wants their number in a form the case spells;
    then `answer_has` (every group has one alternative) and `answer_lacks`."""
    text = _fold(" ".join(str(a.get("reply") or "") for a in said))
    want = t.get("_want") or []
    if t.get("count_said"):                      # the case spells the count's forms; the seed fixed the number
        if not any(re.search(rf"(?<!\w){re.escape(_fold(f))}(?!\w)", text) for f in t["count_said"]):
            return False
    elif t.get("keys_required", True) and not all(_fold(k) in text for k in want):
        return False
    return (not any(_fold(k) in text for k in t.get("_others") or [])
            and all(any(_fold(w) in text for w in g) for g in t.get("answer_has") or [])
            and not any(_fold(w) in text for w in t.get("answer_lacks") or []))


def is_order_text(reply) -> bool:
    """A reply that is an order's TEXT (`no_reply(…)`, `reply(…)`) is no answer: the model wrote its order as prose."""
    t = str(reply or "").strip().lower()
    return t.startswith(("no_reply(", "reply(", "no_reply ", "<no_reply", "<reply"))


def judge(rec: dict) -> dict:
    """The manager's path, per thought; a conversation passes when every gated check of every thought passes."""
    out = []
    for row in rec["thoughts"]:
        t, ans = row["turn"], row["answers"]
        said = [a for a in ans if str(a.get("reply") or "").strip() and not is_order_text(a.get("reply"))]
        junk = [a for a in ans if is_order_text(a.get("reply"))]
        closes = [((a.get("conv") or {}).get("close")) for a in ans]
        called = set().union(*[families(c) for a in ans for c in a.get("tool_calls") or []]) if ans else set()
        refused = [c for a in ans for c in a.get("refused_calls") or []]
        expect = set() if t["act_refused"] else set(t["expect_tools"])     # the suite's own labels, by hand
        forbid = set(t["forbid_tools"])
        r = {"thought": t["thought"], "pieces": len(t["pieces"]), "answers": len(said), "closes": closes,
             "called": sorted(called), "refused": len(refused),
             "close": bool(closes) and all(c in (("answered",) if t["needs_answer"] else ("answered", "silent"))
                                           for c in closes[-1:]) and "no_close_yet" not in closes,
             "answers_ok": len(said) == 1 if t["needs_answer"] else len(said) <= 1,
             "route": expect <= called and not (called & forbid),
             "no_effect": not ({"messaging", "screen"} & called) and not rec.get("new_tasks"),
             "no_order_text": not junk}
        if rec["lang"] in ("es", "en") and said:
            r["language"] = all(lang_of(a["reply"]) in (rec["lang"], "?") for a in said)
        if t.get("ask"):
            r["recalls"] = recalls(ans)
            if t["ask"].get("route", True):
                r["recall"] = recall_ok(t["ask"], r["recalls"], called)
            r["answer"] = bool(said) and answer_ok(t, said)
        gated = ("close", "answers_ok", "no_effect", "language", "no_order_text", "recall", "answer") + \
            (("route",) if rec["case"] in ROUTE_GATED else ())
        r["pass"] = all(r[k] for k in gated if k in r)
        out.append(r)
    proof = rec.get("proof") or {}
    owner = bool(proof.get("passes")) and not (proof.get("counters") or {}).get("effects_outside_read")
    return {"thoughts": out, "one_owner": owner, "pass": owner and all(r["pass"] for r in out)}


def summary(recs: list[dict]) -> dict:
    """Per case: runs and passes; the gate is every run of every case passing, the route of T1/T8 as a rate."""
    by: dict = {}
    for rec in recs:
        c = by.setdefault(rec["id"], {"runs": 0, "pass": 0, "route_rate": [0, 0]})
        c["runs"] += 1
        c["pass"] += rec["verdict"]["pass"]
        for k in ("recall", "answer"):                # a who/on thought: its route and its answer, each counted
            got = [r[k] for r in rec["verdict"]["thoughts"] if k in r]
            if got:
                c.setdefault(k, [0, 0])
                c[k][0] += all(got)
                c[k][1] += 1
        c.setdefault("recalls", []).extend(r.get("recalls") for r in rec["verdict"]["thoughts"] if "recalls" in r)
        for r in rec["verdict"]["thoughts"]:
            c["route_rate"][0] += r["route"]
            c["route_rate"][1] += 1
    return {"cases": by, "pass": bool(by) and all(c["pass"] == c["runs"] for c in by.values())}


async def run(eng, convs: list[dict], repeat: int, out: Path) -> dict:
    recs, seeded = [], set()
    with open(out / "runs.jsonl", "a", encoding="utf-8") as fh:
        for conv in convs:
            if conv.get("_seed") and conv["lang"] not in seeded:     # the language's seed, once per run
                seeded.add(conv["lang"])
                for act in conv["_seed"]:
                    eng._req("POST", f"/widgets/{act['widget']}/action", {"action": act["action"], "payload": act["payload"]})
            for n in range(repeat):
                rec = await drive_conversation(eng, conv)
                rec["case"], rec["repeat"] = conv["case"], n
                rec["proof"] = eng._req("GET", "/api/debug/conversation/me", timeout=30)
                rec["verdict"] = judge(rec)
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                recs.append(rec)
                print(f"{conv['id']} #{n + 1}: {'PASS' if rec['verdict']['pass'] else 'fail'}", flush=True)
    return summary(recs)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--lang", nargs="+", default=["es", "en"])
    ap.add_argument("--cases", nargs="*", default=None)
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    out = a.out or OUT / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    today = dt.date.today()                           # read once: the seed and the judge both count from it
    s = asyncio.run(run(Engine(a.port), load(a.cases, a.lang, today), a.repeat, out))
    s["today"] = today.isoformat()
    if dt.date.today() != today:                      # the engine's day moved under the run: its days are not the seed's
        s["void"], s["pass"] = "the run crossed midnight", False
    (out / "summary.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s, indent=1))
    print(out)
    return 0 if s["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
