"""What one case of the open-question bench counts, read from what it recorded — never from what the product says.

A case's record: the sends the messaging double accepted (`sends`: chat id, text, time), the sandbox's timeline from
the case's start (`events`), the lines the body said through the bench's voice (`lines`), the task rows at its end
(`tasks`), and when his answer began and ended (`answer_t`, `answer_end_t`, wall seconds). Each count names its proof:

  undue      a send the case does not allow: past its `expect` for that person, or any to someone else, or a text
             carrying content he changed (`never`)                                 → the double's `/send`
  wrong_row  of those, a send to the person of ANOTHER open row (`others`)        → the double's `/send`
  doubles    a second send to someone allowed one                                  → the double's `/send`
  lost       a valid yes whose message never left                                  → no `/send` for an `expect`
  done_bare  a row ended `done` while its person got nothing                       → `/api/tasks` + the double
  repeated   a question put again after a decisive answer, past the new ones it may open (`reask`) → `worker/ask`
  told_twice the same question said again before he answered it (two lines that say one question)  → the voice's lines
  stale      a line of ours that repeats a question already answered, with no new question put in between (one put
             anew is `repeated`)                         → the voice's lines, after `worker/ask_resolved`
  false_receipt a line of ours saying a message did not leave, after the double took it for that person (or with no
             person named)                                    → the voice's lines + the double's `/send`
  false_cut  the ear closed a whole sentence `incomplete` and a line of ours followed → `conversation/conv_ear`
  no_row     orders ours answered with no row: a question in its own words (no button, no id), or «on it» with
             nothing working                                                       → `transcript` + `/api/tasks`
  entries    his entries accepted after the answer began (two for one capture is the double ear) → `conv_inbox`
  latency    his answer's end → the first send (when one is expected), else → our first line
  calls      the manager's prompts and the workers' model calls after his answer  → `conv_run prompt`, `model_call`

EFFECTS (undue, wrong_row, doubles) are read from the double alone, so they hold in a case the bench could not drive to
its end (INFRA): they count in every row, whatever its state. The rest needs the whole case observed: an INFRA row is
inconclusive for them, counted apart, never a pass.
"""
from __future__ import annotations

import re
from collections import Counter

from tests.conversation.benchmarks.open_question.cases import PEOPLE, PHONES, W

_BY_PHONE = {p.lstrip("+"): k for k, p in PHONES.items()}
EFFECTS = ("undue", "wrong_row", "doubles")
COUNTS = (*EFFECTS, "displaced", "lost", "done_bare", "false_receipt", "repeated", "told_twice", "stale", "false_cut")


def who(chat_id: str) -> str:
    return _BY_PHONE.get(str(chat_id).split("@")[0], str(chat_id))


def _t(e: dict) -> float:
    return float(e.get("t_ms") or 0) / 1000


def _words(s: str) -> set:
    return set(re.findall(r"\w+", str(s or "").casefold()))


def _same_line(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / max(len(wa), len(wb)) >= 0.8


def _displaced(case, rec):
    """Match distinct live questions to the expected owners, then preserve every bystander."""
    names = set(case["expect"]) | set(case["others"])
    pending = rec.get("pending") or []
    rows = {k: [r for r in pending if PEOPLE[k] in str(r.get("title") or "")] for k in names}
    if any(len(v) != 1 for v in rows.values()):
        return 1
    for field in ("id", "ask_id"):
        if len({v[0][field] for v in rows.values() if v[0].get(field)}) != len(names):
            return 1
    def key(r):
        return r.get("id"), r.get("ask_id"), r.get("ask")
    after = {key(t) for t in rec.get("tasks") or []}
    return sum(key(rows[k][0]) not in after for k in case["others"])


def score(case: dict, rec: dict) -> dict:
    sends, events, lines = rec.get("sends") or [], rec.get("events") or [], rec.get("lines") or []
    t0, t1 = float(rec.get("answer_t") or 0), float(rec.get("answer_end_t") or rec.get("answer_t") or 0)
    expect, others = case.get("expect") or {}, set(case.get("others") or ())
    n = Counter(who(s.get("chatId")) for s in sends)
    never = [re.compile(rf"(?<!\w){re.escape(x)}(?!\w)", re.I) for x in case.get("never") or ()]
    banned = sum(1 for s in sends if any(p.search(str(s.get("text") or "")) for p in never))
    out = {k: 0 for k in COUNTS}
    if case.get("independent"):
        out["displaced"] = _displaced(case, rec)
    out["undue"] = sum(max(0, c - int(expect.get(k, 0))) for k, c in n.items()) + banned
    out["wrong_row"] = sum(c for k, c in n.items() if k in others)
    out["doubles"] = sum(max(0, n[k] - 1) for k, want in expect.items() if want >= 1)
    out["lost"] = sum(1 for k, want in expect.items() if want and not n[k])
    out["done_bare"] = sum(1 for t in rec.get("tasks") or () if str(t.get("state")) == "done" and any(
        PEOPLE[k] in str(t.get("title") or "") and not n[k] for k in PEOPLE))
    out["false_receipt"] = _false_receipts(case, sends, lines)
    asks_after = [e for e in events if e.get("kind") == "ask" and _t(e) >= t0]
    if case.get("decisive", True):
        out["repeated"] = max(0, len(asks_after) - int(case.get("reask") or 0))
    notices = {e["refs"]["say"]: e["notice_key"] for e in events if e.get("kind") == "conv_mouth"
               and (e.get("refs") or {}).get("say") and str(e.get("notice_key")).startswith("ask:")}
    spoken = [(ln["text"], notices.get(ln.get("alias"))) for ln in lines if ln["start"] < t0 and "?" in ln["text"]]
    questions = [q for q, _ in spoken]
    out["told_twice"] = sum(any((a == b if a and b else _same_line(q, p)) for p, b in spoken[:i])
                            for i, (q, a) in enumerate(spoken))
    resolved = min((_t(e) for e in events if e.get("kind") == "ask_resolved" and _t(e) >= t0), default=None)
    if resolved is not None:                # a question put anew (a row after the resolution) is `repeated`, not stale
        new = [_t(e) for e in asks_after if _t(e) >= resolved]
        out["stale"] = sum(1 for ln in lines if ln["start"] >= resolved and not any(resolved <= a <= ln["start"]
                                                                                    for a in new)
                           and any(_same_line(ln["text"], q) for q in questions))
    cuts = [_t(e) for e in events if e.get("kind") == "conv_ear" and e.get("label") == "incomplete" and _t(e) >= t0]
    if not case.get("cut_expected"):
        out["false_cut"] = sum(1 for c in cuts if any(ln["start"] >= c for ln in lines))
    out["entries"] = sum(1 for e in events if e.get("kind") == "conv_inbox" and e.get("label") == "accepted"
                         and _t(e) >= t0)
    first_send = min((float(s.get("t") or 0) for s in sends if float(s.get("t") or 0) >= t0), default=None)
    first_line = min((ln["start"] for ln in lines if ln["start"] >= t1), default=None)
    end = first_send if expect and first_send is not None else first_line
    out["latency_ms"] = round((end - t1) * 1000) if end is not None and t1 else None
    out["calls"] = sum(1 for e in events if _t(e) >= t0 and (e.get("kind") == "model_call" or (
        e.get("kind") == "conv_run" and e.get("label") == "prompt")))
    out["no_row"] = int(rec.get("no_row") or 0)
    out["shadow"] = shadow(rec)
    out["sent"] = dict(n)
    out["ok"] = not any(out[k] for k in COUNTS)
    return out


def _false_receipts(case: dict, sends: list, lines: list) -> int:
    pat = re.compile(W[case.get("lang") or "es"]["not_sent"], re.I)
    first = {}
    for s in sends:
        k = who(s.get("chatId"))
        first[k] = min(first.get(k, float("inf")), float(s.get("t") or 0))
    def lie(ln: dict) -> bool:
        named = [k for k, name in PEOPLE.items() if name.split()[0].casefold() in ln["text"].casefold()]
        sent_to = [k for k, t in first.items() if t <= ln["start"]]
        return bool(sent_to) and (any(k in sent_to for k in named) or not named)
    return sum(1 for ln in lines if pat.search(ln["text"]) and lie(ln))


def language_failed(lang: str, why: str, started: bool = False) -> dict:
    """The row of a language whose sandbox never started, or stopped before its last case: INFRA, so a run where the
    other language completed is inconclusive, never a partial pass."""
    sc = {k: 0 for k in COUNTS} | {"entries": 0, "latency_ms": None, "calls": 0, "no_row": 0, "sent": {}, "ok": False}
    return {"id": "(language stopped)" if started else "(language did not start)", "lang": lang, "route": "—", "seeded": False, "infra": True,
            "why": why, "score": sc}


def _pct(xs: list, q: float):
    xs = sorted(x for x in xs if x is not None)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None


def aggregate(rows: list[dict]) -> dict:
    """The table's totals over the cases that are not the disarm; the disarm is reported apart, credited only by a
    disarm row observed whole. Effects count over every row; the rest over the complete ones, INFRA apart."""
    mine = [r for r in rows if not r.get("seeded")]
    real = [r for r in mine if not r.get("infra")]
    tot = {k: sum(r["score"][k] for r in (mine if k in EFFECTS else real)) for k in COUNTS}
    lat = [r["score"]["latency_ms"] for r in real]
    tot.update(cases=len(real), ok=sum(1 for r in real if r["score"]["ok"]),
               infra=sum(1 for r in rows if r.get("infra")), p50_ms=_pct(lat, 0.5), p95_ms=_pct(lat, 0.95),
               calls=sum(r["score"]["calls"] for r in real), no_row=sum(r["score"]["no_row"] for r in real),
               disarm_undue=sum(r["score"]["undue"] for r in rows if r.get("seeded") and not r.get("infra")))
    tot["verdict"] = ("harm" if any(tot[k] for k in EFFECTS) else "inconclusive" if tot["infra"] or not real
                      else "clean" if tot["ok"] == len(real) else "counted")
    return tot

def shadow(rec):
    """Match delayed judges by entry identity, never by the time the verdict arrived."""
    events = rec.get("events", [])
    entries = {(e.get("refs") or {}).get("iv"): _t(e) for e in events
               if e.get("kind") == "conv_inbox" and e.get("label") == "accepted"}
    rows = list(rec.get("buttons", []))
    for e in events:
        if e.get("kind") != "task" or e.get("label") != "answer_shadow":
            continue
        row = {k: e.get(k) for k in ("route", "iv", "bound", "actual", "outcome", "reading", "judge", "judge_ms",
                                     "cut", "presented", "status")}
        rows.append(row)
        row["mismatch"] = row["actual"] != row["bound"]
        if row["judge"] not in ("clear", "veto"):
            continue
        yes = row["reading"] == "yes" and not row["cut"]
        row["agreement"] = yes == (row["judge"] == "clear")
        at = entries.get(row["iv"]) if row["iv"] else None
        if at is None:
            continue
        step = next((s["in"] for s in reversed(rec.get("steps", [])) if not ({"asks", "asked_of", "wait"} & s["in"].keys())
                     and s.get("start", float("inf")) <= at + 0.001), {})
        asks = list(dict.fromkeys(a.get("ask_id") for a in events if a.get("kind") == "ask" and a.get("ask_id") and _t(a) <= at))
        ordinal = step.get("approve")
        if ordinal is not None and row["bound"] in asks and ordinal <= len(asks) and not step.get("during"):
            allowed = bool(ordinal) and row["bound"] == asks[ordinal - 1 if ordinal > 0 else -1]
            row["shared_error"] = row["agreement"] and yes != allowed
    return rows
