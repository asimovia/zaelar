"""The Shortcut's LEARNED feed (T-shortcut-learns): rows of the ONE table (`shortcut.py`) written from verdicts already
paid for — the model resolved his whole utterance into a declared call and a door met it. It holds no table and runs
nothing: `shortcut.index` reads the rows, the manager's gateway runs a hit like any other.

  · candidate (`listen`, the conversation's telemetry, read by identity — never his words for intent): a run that
    ANSWERED him and explicitly marked ONE declared act as the whole request, its receipt met, no read and no refusal before it, that STANDS ALONE — words
    that may answer us never learn: not after a reply of ours that offered (its `offers`), nor in a run OPEN showed
    our last line as a question (`route.was_asked`);
  · grounded: the phrase alone reproduces the call (`grounded`) — else it is never a candidate;
  · promotion: the same call `PROMOTE` times → an `active` row. While a phrase counts, ANY other answered resolution
    of it (another call, an ungrounded one, a read first, no act, several, unmet) → `disqualified`, kept, never
    relearned; an active row is left alone (one not `ready` goes to the model legitimately). A negated phrase or a bare
    stop (`shortcut.refused`) and a shipped phrase never learn;
  · unlearning: a learned hit that ends `shortcut_missed` or `shortcut_unmet`, or whose NEXT run of the same account
    acts otherwise on its target (read from that run's claimed acts), is `retired`, kept, never relearned.

Each learn, hit (`shortcut.call`), retire and disqualify leaves one `shortcut` event.
"""
from __future__ import annotations

from nucleo.conversation_host.shortcut import (ACTIVE, KIND, LEARNED, index, keep, learned, normalize, pack, problem,
                                               refused)

#: a learned phrase is `counting` until it is a row (`active`); `disqualified` (two calls) and `retired` (a miss, a
#: correction) are kept so it is never learned again
COUNTING, DISQUALIFIED, RETIRED = "counting", "disqualified", "retired"
#: the SECOND identical resolution makes the row: one repeat shows the model's verdict is not a one-off, and a wrong
#: row costs at most one turn — its miss, or his correction right after, retires it
PROMOTE = 2
_runs: dict[str, dict] = {}          # run → what it did, while it runs (a record, never a table)
_hit: dict = {}                      # account → its last learned hit, until that account's next run ends
_offered: dict = {}                  # account → whether our last reply offered something (`reply.offers`)


def grounded(phrase: str, tool: str, args: dict) -> str:
    """Why this call cannot be learned from this phrase, '' when it can: every argument is an identity the phrase
    grounds or needs none — a value its schema enumerates, an action name its door declares, or a widget whose
    DECLARED name or alias (`widgets.registry`) is in the phrase. A free value (text, time, number, payload) never."""
    from nucleo.conversation_host.acts import ACTS
    props = ((ACTS.get(tool) or {}).get("schema") or {}).get("properties") or {}
    padded = f" {phrase} "
    for k, v in args.items():
        if v in ((props.get(k) or {}).get("enum") or ()) or (tool, k) in (("widget_action", "action"), ("agent_controls", "act")):
            continue
        if k == "widget" and any(f" {normalize(n)} " in padded for n in _names(str(v))):
            continue
        return f"{tool}: {k}={v!r} is not named by the phrase"
    return problem(tool, args)


def _names(widget: str) -> list[str]:
    from widgets import registry
    return next(([w["name"], *w["aliases"]] for w in registry.registry() if w["id"] == widget), [])


def _keep(account: str, code: str, phrase: str, row: dict, what: str) -> None:
    from voice.observer import emit
    keep(account, code, phrase, row)
    if what:
        emit(KIND, f"⚡ shortcut {what}: {row['tool']}", text=phrase[:160], role="user",
             extra={"learned": what, "source": LEARNED, "tool": row["tool"], "args": row["args"], "lang": code,
                    "state": row["state"], "seen": row["seen"]})


def learn(account: str, code: str, phrase: str, call: dict | None) -> str:
    """One answered resolution of this phrase by the model: `call` when it was ONE met declared act standing alone,
    None otherwise. Returns what it did to the phrase's row."""
    row = learned(account, code).get(phrase)
    if row is None or (row["state"] in (ACTIVE, COUNTING) and row.get("sole") is not True):
        if call is None or not phrase or phrase in index(code) or refused(phrase, pack(code)) \
                or grounded(phrase, call["tool"], call["args"]):
            return ""
        row = {**call, "state": COUNTING, "seen": 0, "sole": True}
    if row["state"] != COUNTING:
        return ""                                    # active: left alone; disqualified or retired: for good
    if call is None or (row["tool"], row["args"]) != (call["tool"], call["args"]):
        _keep(account, code, phrase, {**row, "state": DISQUALIFIED}, "disqualify")
        return DISQUALIFIED
    seen = row["seen"] + 1
    state = ACTIVE if seen >= PROMOTE else COUNTING
    _keep(account, code, phrase, {**row, "seen": seen, "state": state}, "learn" if state == ACTIVE else "")
    return state


def retire(account: str, code: str, phrase: str, why: str) -> None:
    row = learned(account, code).get(phrase)
    if row and row.get("state") == ACTIVE:
        _keep(account, code, phrase, {**row, "state": RETIRED, "why": why}, "retire")


def listen(kind: str, label: str, p: dict) -> None:
    """The conversation's telemetry, read by identity, never by his words: the run's input, its acts and their
    receipts, its end. A learned hit is watched until the next run ends."""
    run = str(((p or {}).get("refs") or {}).get("run") or "")
    if kind == "conv_run" and label == "input" and run:
        _runs[run] = {"said": " ".join(str(t).strip() for t in (p.get("text") or ()) if t), "acts": {},
                      "spoiled": False, "command": "", "offers": None, "run": run}
        return
    got = _runs.get(run)
    if got is None:
        return
    if kind == "conv_effect" and label in ("read", "refused"):
        got["spoiled"] = True
    elif kind == "conv_effect" and label == "claimed":
        got["acts"].setdefault(str(p["refs"].get("effect")), {"tool": str(p.get("tool") or ""), "args": _own(p.get("args"))})
    elif kind == "conv_effect" and label in ("receipt", "unknown") and (a := got["acts"].get(str(p["refs"].get("effect")))):
        a["met"] = p.get("state") == "provider_accepted" and p.get("done") == "met"
    elif kind == "conv_run" and label == "command" and str(p.get("command") or "").startswith(KIND):
        got["command"] = p["command"]
    elif kind == "conv_run" and label == "command" and p.get("command") == "reply":
        got["offers"] = p.get("offers") is True
        got["spoiled"] |= p.get("sole") is not True or p.get("work") != "action" or bool(p.get("later") or got["offers"])
    elif kind == "conv_run" and label == "ended":
        _runs.pop(run, None)
        _ended(str(p.get("account") or ""), got, p.get("outcome") == "answered")


def _own(args) -> dict:
    """The act's arguments as its event carries them: each as TEXT (`outbox._shown`, bounded), an empty payload none.
    Safe only because a value that was not a string never grounds (its text is no enum value, action or widget id)."""
    return {k: v for k, v in (args or {}).items() if v not in ("", "{}")}


def _ended(account: str, got: dict, answered: bool) -> None:
    from i18n import langs
    from nucleo.conversation_host import route
    from voice import attention
    code = langs.current_code()
    phrase = normalize(attention.strip_leading_wakeword(got["said"]) or got["said"])
    acts = list(got["acts"].values())
    last = _hit.pop(account, None)
    if last and acts and _corrects(last["call"], acts[0]):
        retire(account, last["code"], last["phrase"], "corrected")      # his next turn acted otherwise on its target
    alone = not _offered.get(account) and not route.was_asked(got["run"])
    if got["offers"] is not None:
        _offered[account] = got["offers"]                               # our reply now: what his next words follow
    row = learned(account, code).get(phrase) or {}
    if got["command"]:
        if row.get("state") != ACTIVE or phrase in index(code):
            return                                                      # a shipped hit: not this feed's
        if got["command"] == KIND:
            _hit[account] = {"call": {"tool": row["tool"], "args": row["args"]}, "phrase": phrase, "code": code}
        else:
            retire(account, code, phrase, got["command"])               # shortcut_missed · shortcut_unmet
        return
    if answered and (alone or row):
        one = got["offers"] is False and not got["spoiled"] and len(acts) == 1 and acts[0].get("met")
        learn(account, code, phrase, {"tool": acts[0]["tool"], "args": acts[0]["args"]} if one and alone else None)


def _corrects(call: dict, act: dict) -> bool:
    """Another act on the same target: the same widget, or the same tool where no widget is named."""
    w = call["args"].get("widget")
    same = act["args"].get("widget") == w if w else act["tool"] == call["tool"]
    return same and (act["tool"], act["args"]) != (call["tool"], call["args"])
