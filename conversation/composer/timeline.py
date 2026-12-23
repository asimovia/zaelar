"""TODAY as one layer of the prompt (TIMELINE) — pure functions, no store, no clock.

The layer, in order: what is FOLDED (one system message: an episode line per run of turns, and the lines of what ended
before the fold point, each with its clock time), then since the fold point the turns, literal, and between them the
lines of what ended (a task of his, an act of ours that changed his data), each in its place by time. It only grows
at its end; a stable layer the provider's cache serves.

`plan` decides, from the kept fold and what the store holds now, whether to fold again and why:
  · `session`   after a silence longer than `session_gap_ms` before the batch, the earlier session folds whole;
  · `fold`      past `timeline_high` tokens, or `timeline_max_turns` literal turns, the oldest literal turns fold until
                the layer is under `timeline_low` and half that many turns — nothing reaches the edge of a bounded read
                without having folded;
  · `reopened`  a line of the fold whose TASK is open again leaves it (an act accepted is final: never by this way).
A fold never takes a turn that is not final, never one of the batch being answered (they are not in the store's turns
yet), never runs when what ended could not be read (its lines before the new point would be lost), and never turns a
task's line into an episode: a line of what ended stays its own line. In a rebuild, what is older than
`timeline_hours` leaves, and the fold keeps at most `folded_share_pct` of `timeline_low`: the oldest EPISODE lines go
first; a line of what ended goes only when no episode is left.

An episode line is the cut `memory.day_ledger` makes, over the manager's own turns: a run of turns with no silence
longer than `episode_gap_ms` and at most `episode_max_turns` of his, by when it started and ended, what he opened with,
what was answered first and how it ended. No model: a deterministic cut, so a line once written never changes.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from conversation.ports import Turn

CHARS_PER_TOKEN = 4
FOLDED_TITLE = "TIMELINE · earlier today"


def _clock(ms: int, tz_offset_min: int, fmt: str = "%H:%M") -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone(timedelta(minutes=tz_offset_min))).strftime(fmt)


def _tokens(texts) -> int:
    return sum(len(t) for t in texts) // CHARS_PER_TOKEN


def _said(t: dict) -> str:
    """What a turn says: ours cut to what was heard ("" when its sound is unknown — never pronounced)."""
    if t["role"] != "agent":
        return " ".join(str(t["text"]).split())
    heard = t.get("heard_chars")
    return "" if heard is None else " ".join(str(t["text"])[:heard].split())


def _asks(t: dict) -> str:
    """Our line that put a task's question to him carries its id, as OPEN shows it ASKED: his next words answer THAT
    question (INI-103-T2) — the model reads the binding, never guesses it."""
    return f" [question {t['asks']}]" if t.get("asks") else ""


def episodes(turns: list[dict], gap_ms: int, max_turns: int, tz_offset_min: int) -> list[dict]:
    """The turns folded into episode lines: [{at, end, text, key, his, ours}], oldest first — `his` and `ours` are what
    the line quotes of each side, kept apart as it is built; an episode with no words of his is none."""
    groups: list[list[dict]] = []
    for t in turns:
        g = groups[-1] if groups else None
        if (g is None or t["at"] - g[-1]["at"] > gap_ms
                or (t["role"] == "user" and sum(x["role"] == "user" for x in g) >= max_turns)):
            groups.append([t])
        else:
            g.append(t)
    out = []
    for g in groups:
        his = [_said(t) for t in g if t["role"] == "user" and _said(t)]
        ours = [_said(t) for t in g if t["role"] == "agent" and _said(t)]
        if not his:
            continue
        start, end = g[0]["at"], g[-1]["at"]
        span = _clock(start, tz_offset_min, "%a %H:%M") + (
            f"–{_clock(end, tz_offset_min)}" if end - start >= 60_000 else "")
        quoted = [ours[0][:120]] if ours else []
        line = f"{span} · {len(his)} turns · he: «{his[0][:110]}»" + (f" → answered: «{quoted[0]}»" if ours else "")
        if len(his) > 1 and ours and ours[-1] != ours[0]:
            quoted.append(ours[-1][:80])
            line += f" · ended: «{quoted[-1]}»"
        out.append({"at": start, "end": end, "text": line, "key": "", "his": his[0][:110], "ours": quoted})
    return out


def plan(entries: list[dict], until_ms: int, turns: list[dict], ended: list[dict] | None, *, now_ms: int,
         batch_ms: int, cfg, tz_offset_min: int) -> tuple[list[dict], int, str | None]:
    """The fold as it is sent this run: (entries, until_ms, why it changed — None when kept)."""
    since = now_ms - cfg.timeline_hours * 3_600_000
    entries, reason = list(entries), None
    if ended is not None:                       # a line of the fold whose task is open again leaves it
        live = {e["key"] for e in ended}
        kept = [e for e in entries if not e["key"].startswith("task:") or e["key"] in live or e["at"] < since]
        if len(kept) != len(entries):
            entries, reason = kept, "reopened"
    lit = [t for t in turns if t["at"] > until_ms and t["at"] >= since]
    later = [e for e in (ended or ()) if e["at"] > until_ms]
    take, why = 0, None
    size = _tokens([e["text"] for e in entries + later] + [_said(t) for t in lit])
    if ended is None:                           # what ended is unknown this run: nothing folds
        pass
    elif lit and batch_ms - lit[-1]["at"] > cfg.session_gap_ms:
        take, why = len(lit), "session"
    elif size > cfg.timeline_high or len(lit) > cfg.timeline_max_turns:
        while take < len(lit) and (size > cfg.timeline_low or len(lit) - take > cfg.timeline_max_turns // 2):
            size -= len(_said(lit[take])) // CHARS_PER_TOKEN
            take += 1
        why = "fold"
    final = 0                                   # only what is final folds: a line still being heard stays literal
    while final < take and lit[final].get("final", True):
        final += 1
    if final:
        until_ms, reason = lit[final - 1]["at"], why
        entries += sorted(episodes(lit[:final], cfg.episode_gap_ms, cfg.episode_max_turns, tz_offset_min)
                          + [e for e in later if e["at"] <= until_ms], key=lambda e: e["at"])
    if reason:                                  # a rebuild: what is older than the day leaves, and the fold's share
        entries = [e for e in entries if e["at"] >= since]
        while entries and _tokens(e["text"] for e in entries) > cfg.timeline_low * cfg.folded_share_pct // 100:
            entries.pop(next((i for i, e in enumerate(entries) if not e["key"]), 0))   # an episode first
    return entries, until_ms, reason


def layer(entries: list[dict], until_ms: int, turns: list[dict], ended: list[dict], now_ms: int, cfg,
          tz_offset_min: int) -> tuple[Turn, ...]:
    """The TIMELINE layer: the fold as one system message, then the turns and the lines of what ended, by time."""
    since = now_ms - cfg.timeline_hours * 3_600_000
    out = [Turn("system", "", "\n".join([FOLDED_TITLE] + [_line(e, tz_offset_min) for e in entries]))] if entries else []
    items = [(t["at"], 0, t) for t in turns if t["at"] > until_ms and t["at"] >= since]
    items += [(e["at"], 1, e) for e in ended if e["at"] > until_ms]
    for _at, kind, x in sorted(items, key=lambda i: (i[0], i[1])):
        if kind:
            out.append(Turn("system", "", _line(x, tz_offset_min)))
        elif text := _said(x):
            text = f"[{_clock(x['at'], tz_offset_min)}] {text}" if x["role"] == "user" else text + _asks(x)
            out.append(Turn(x["role"], x.get("channel", ""), text, x.get("ref", "")))
    return tuple(out)


def evidence(entries: list[dict], until_ms: int, turns: list[dict], ended: list[dict], now_ms: int, cfg,
             tz_offset_min: int) -> dict:
    """TIMELINE's figures by who put them there: {text, clocks, his, ours}. `text` and `clocks` are the engine's own —
    every line of what ended (title and result) and the clock time, as (hour, minute), of every line, episode and turn
    of his; `his` is what he said there (his turns, what an episode quotes of him); `ours` is what we said (our turns,
    what an episode quotes of our replies) — said already, never evidence for itself."""
    since = now_ms - cfg.timeline_hours * 3_600_000
    tz = timezone(timedelta(minutes=tz_offset_min))
    lines = [e for e in entries if e["key"]] + [e for e in ended if e["at"] > until_ms]
    live = [t for t in turns if t["at"] > until_ms and t["at"] >= since]
    ats = [e["at"] for e in entries] + [e["at"] for e in lines if e not in entries]
    ats += [e["end"] for e in entries if e.get("end")] + [t["at"] for t in live if t["role"] == "user"]
    clocks = sorted({(d.hour, d.minute) for d in (datetime.fromtimestamp(a / 1000, tz=tz) for a in ats)})
    his = [e.get("his", "") for e in entries] + [_said(t) for t in live if t["role"] == "user"]
    ours = [q for e in entries for q in e.get("ours", ())] + [_said(t) for t in live if t["role"] == "agent"]
    return {"text": "\n".join(e["text"] for e in lines), "clocks": clocks, "his": "\n".join(his),
            "ours": "\n".join(ours)}


def _line(e: dict, tz_offset_min: int) -> str:
    """A line of what ended, with its clock time; an episode line carries its own span."""
    return e["text"] if not e["key"] else f"{_clock(e['at'], tz_offset_min)} · {e['text']}"
