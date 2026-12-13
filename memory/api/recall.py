"""The ONE door a recall reads through (prompt composer F4): his memory, his literal dialogue, the tasks he had and the
messages he received — lanes never fused, every line with its date and where it came from.

`recall(query, where=…, since_ms=…, until_ms=…)`:
  · `where` — `memory` (his facts), `tasks` (what he asked and what was done: the errand kinds and `task`),
    `conversation` (what was said, word for word, each side with who said it), `own` (those three: what is HIS — the
    manager's default; what others wrote never reaches its model unless it asks), `messages` (what others wrote, each
    line saying whose), or `all` (his, then the messages: a message never outranks his own row).
  · WHEN filters for real. A row with a slot is never filtered by its date: it is read as it was at `until`
    (`as_of`) — «where did he live last year» finds the value of last year, not nothing — and dropped when there was
    none then. Every other row, and the dialogue, is kept only when it was written in the window. With no window,
    only what holds today: a superseded value never comes back as current.
  · With a query, every lane is searched by the retriever (vector ∥ lexical), the dialogue in its own lane, and a
    lane's filter runs before its cut; with no query, the conversation and the tasks are read by their window, inside
    it and in order. One way of searching each.
  · A pill distilled from a turn keeps that turn's ref (`meta.turn`): a turn already shown as a pill's source is not
    shown again in the conversation lane.
  · Bounded: each line is cut around what matched (`line_chars`) and each lane to `lane_chars`.

A fact a piece OWNS (V2-967-T5) is never answered here: a row whose `meta.owner` names a `<widget>.<collection>` (its
entries are out of these lanes already) comes back as ONE pointer per owner — «owned by agenda.meetings, read it» —
never its value; and every result names, in one line (`owned`), the kinds it does not answer, so an empty recall is
never read as «none» about them. The owner is a declaration (the registry, the act's origin), never a word.

Returns `{lines, text, his, ours, owned}`: `lines` the rows, `text` what the reader reads, `his` the text a figure may rest
on (his memory, his tasks, HIS words — never ours), `ours` what we said (read, never evidence for itself).
"""
from __future__ import annotations

from .. import history as _history
from .. import record_kinds as _rk
from .._prompt.compose import _ERRAND_KINDS

OWN, ALL, MEMORY, TASKS, CONVERSATION, MESSAGES = "own", "all", "memory", "tasks", "conversation", "messages"
#: a lane's rows are fetched this many times over before its filter, so the filter never runs after the cut
OVERFETCH = 3
#: a conversation window read whole holds at most this many turns per `k`; past it, its episodes are read instead
WINDOW_TURNS = 4
#: the kinds of a task he had: what he asked, what was delivered, the task's own pill
TASK_KINDS = frozenset(_ERRAND_KINDS) | {"task"}


def _cut(text: str, query: str, chars: int) -> str:
    """The text around the first word of the query it holds, at most `chars` long."""
    text = " ".join(str(text or "").split())
    if len(text) <= chars:
        return text
    words = [w for w in "".join(c if c.isalnum() else " " for c in (query or "").lower()).split() if len(w) > 2]
    at = min((i for i in (text.lower().find(w) for w in words) if i >= 0), default=0)
    start = max(0, min(at - chars // 3, len(text) - chars))
    return ("…" if start else "") + text[start:start + chars].strip() + ("…" if start + chars < len(text) else "")


def _in_window(ts, since_ms: int, until_ms: int) -> bool:
    t = float(ts or 0) * 1000
    return (not since_ms or t >= since_ms) and (not until_ms or t <= until_ms)


def _relevance(m: dict) -> float:
    """What a row has to do with the query, never how recent or important it is: its similarity or its lexical share,
    the higher (`retriever`); the floor of a read sits on this, not on the blended `score`."""
    return max(float(m.get("similarity") or 0.0), float(m.get("lexical") or 0.0))


def _pills(query: str, lane: str, k: int, since_ms: int, until_ms: int, embed_budget_ms, how: dict) -> list:
    from . import as_of, provenance, query as _query
    got = [m for m in (_query(query, limit=k * OVERFETCH, lane=lane, reinforce_used=False,
                              embed_budget_ms=embed_budget_ms, **how).get("memories") or []) if m.get("text")]
    prov = provenance([m["id"] for m in got])
    out = []
    for m in got:
        p = prov.get(int(m["id"])) or {}
        row = {"id": int(m["id"]), "text": m["text"], "kind": p.get("kind") or m.get("kind") or "",
               "slot": p.get("slot") or "", "ts": p.get("created_ts"), "source": p.get("source"),
               "entity": p.get("entity"), "lane": p.get("lane") or "memory", "turn": p.get("turn") or "", "who": "",
               "relevance": _relevance(m), "owner": p.get("owner") or ""}
        if row["slot"] and until_ms:                  # a fact that changed: as it was then, or nothing
            then = as_of(row["slot"], int(until_ms // 1000))
            if not then:
                continue
            row.update(id=int(then["id"]), text=then["text"], ts=then["created"])
        elif (since_ms or until_ms) and not _in_window(row["ts"], since_ms, until_ms):
            continue
        out.append(row)
    return out


def _dialogue(query: str, k: int, since_ms: int, until_ms: int, embed_budget_ms, how: dict) -> list[dict]:
    """The dialogue: by meaning with a query; by its window, in order, with none — and a window with dialogue in it
    never comes back empty: a query that matched nothing there returns the window itself (what we talked about is no
    query of content). A window too big to read whole returns its EPISODES, one line each (`day_ledger`'s cut)."""
    from ..clock import now as clock_now
    from . import query as _query
    sides: list[dict] = []
    if (query or "").strip():
        got = {m["id"]: _relevance(m) for m in _query(query, limit=k, lane="dialogue", reinforce_used=False,
                                                       embed_budget_ms=embed_budget_ms, **how).get("memories") or []}
        sides = [dict(s, relevance=got.get(s["id"], 0.0)) for s in _history.turn_sides(list(got))
                 if _in_window(s["ts"], since_ms, until_ms)]
    if not sides and (since_ms or not (query or "").strip()):        # the window itself, in order
        since_s = since_ms / 1000 if since_ms else clock_now() - 24 * 3600
        until_s = until_ms / 1000 if until_ms else None
        if _history.turn_count(since_s, until_s) > WINDOW_TURNS * k:
            return _episodes(since_s, until_s, k)
        sides = [dict(s, turn="") for s in _history.conversation(hours=max((clock_now() - since_s) / 3600, 0.1),
                                                                    limit=WINDOW_TURNS * k, until=until_s)]
    return [{**s, "lane": "conversation", "kind": "conv", "slot": "", "source": "conv", "entity": None}
            for s in sides if _in_window(s["ts"], since_ms, until_ms)]


def _episodes(since_s: float, until_s: float | None, k: int) -> list[dict]:
    """A window too big for its turns: one line per episode — when, with what he opened, what was answered, how it
    ended (`day_ledger`, no model). Of each, only what HE said is evidence."""
    from .._prompt import day_ledger
    out = []
    for e in day_ledger(since=since_s, until=until_s, skip_newest=0, max_episodes=2 * k):
        span = _history.iso(e["start"])[11:16] + (f"–{_history.iso(e['end'])[11:16]}" if e["end"] - e["start"] >= 60 else "")
        quoted = [x for x in (e.get("a"), e.get("last_a") if e.get("last_a") != e.get("a") else "") if x]
        text = f"{e['turns']} turns · he: «{e['u'][:110]}»" + "".join(f" · we: «{q[:100]}»" for q in quoted)
        out.append({"id": 0, "ts": e["start"], "who": "episode", "text": f"{span} · {text}", "his": e["u"],
                    "ours": "\n".join(quoted), "turn": "", "lane": "conversation", "kind": "conv", "slot": "",
                    "source": "conv", "entity": None})
    return out


def _tasks_by_window(k: int, since_ms: int, until_ms: int) -> list[dict]:
    """With no query: the task pills of the window, in order («what did we do on Tuesday»)."""
    from .. import db as _db
    marks = ",".join("?" * len(TASK_KINDS))
    rows = _db.get_db().query(
        f"SELECT id, text, kind, created, json_extract(meta,'$.owner') AS owner FROM memories WHERE valid=1 AND kind IN ({marks}) AND created >= ? "
        f"AND created <= ? ORDER BY created DESC, id DESC LIMIT ?",
        (*sorted(TASK_KINDS), int(since_ms // 1000), int(until_ms // 1000) if until_ms else 2 ** 62, 4 * k))
    return [{"id": int(r["id"]), "text": r["text"], "kind": r["kind"], "slot": "", "ts": r["created"], "source": None,
             "entity": None, "lane": "memory", "turn": "", "who": "", "owner": r["owner"] or ""} for r in reversed(rows)]


def _pointers(rows: list[dict]) -> list[dict]:
    """Each row a piece owns becomes ONE pointer per owner, in its place: the owner, never the row's value."""
    out, seen = [], set()
    for r in rows:
        owner = str(r.get("owner") or "")
        if owner and owner not in seen:
            seen.add(owner)
            out.append({"id": 0, "text": f"owned by {owner}: read it there now — memory does not answer it", "kind": "",
                        "slot": "", "ts": None, "source": None, "entity": None, "lane": "owner", "turn": "",
                        "who": "owner", "owner": owner})
        elif not owner:
            out.append(r)
    return out


def _owned() -> str:
    """The one line naming the kinds memory does not answer, each with its owner ('' while none is registered)."""
    owners = _rk.owners()
    return ("not answered by memory — read its owner: " + ", ".join(f"{k} → {o}" for k, o in sorted(owners.items()))
            if owners else "")


def recall(query: str = "", *, k: int = 8, where: str = "all", since_ms: int = 0, until_ms: int = 0,
           embed_budget_ms: float | None = None, line_chars: int = 280, lane_chars: int = 2400,
           lexical_only: bool = False, score_with: str = "", who: str = "", on: str = "") -> dict:
    if str(who or "").strip() or str(on or "").strip():   # his entries by the people in them and the days they fall on
        from . import relations
        return relations.read(who=str(who or ""), on=str(on or ""), k=max(k, 20))
    where = where if where in (OWN, MEMORY, TASKS, CONVERSATION, MESSAGES) else ALL
    how = {"lexical_only": lexical_only, "score_with": score_with}      # a narrow text scores what a wide query found
    mine = where in (OWN, ALL)
    rows: list[dict] = []
    if (query or "").strip() and (mine or where in (MEMORY, TASKS)):
        pills = _pills(query, "own", k, since_ms, until_ms, embed_budget_ms, how)
        rows += [p for p in pills if where != TASKS and p["kind"] not in TASK_KINDS][:k]
        rows += [p for p in pills if where != MEMORY and p["kind"] in TASK_KINDS][:k]
    elif since_ms and where == TASKS:
        rows += _tasks_by_window(k, since_ms, until_ms)
    if mine or where == CONVERSATION:
        shown = {r["turn"] for r in rows if r["turn"]}
        rows += [r for r in _dialogue(query, k, since_ms, until_ms, embed_budget_ms, how) if not r["turn"] or
                 r["turn"] not in shown]
    if (query or "").strip() and where in (ALL, MESSAGES):
        rows += _pills(query, "messages", k, since_ms, until_ms, embed_budget_ms, how)
    used: dict[str, int] = {}
    lines = []
    for r in _pointers(rows):
        text = _cut(r["text"], query, line_chars)
        if used.get(r["lane"], 0) + len(text) > lane_chars:
            continue
        used[r["lane"]] = used.get(r["lane"], 0) + len(text)
        lines.append({**r, "text": text, "created": _history.iso(r["ts"])})
        lines[-1]["line"] = _line(lines[-1])
    his = [x.get("his", x["text"]) for x in lines
           if x["lane"] not in ("conversation", "owner") or x["who"] in ("operator", "episode")]
    ours = [x.get("ours", x["text"]) for x in lines if x["lane"] == "conversation" and x["who"] in ("assistant", "episode")]
    owned = _owned()
    return {"lines": lines, "text": "\n".join([x["line"] for x in lines] + ([owned] if owned else [])),
            "his": "\n".join(his), "ours": "\n".join(ours), "owned": owned}


def _line(x: dict) -> str:
    """One line a reader can cite: [when · where · who / whose / id] text."""
    where = f"memory/{x['kind'] or '?'}" if x["lane"] == "memory" else x["lane"]
    who = {"operator": "he said", "assistant": "we said", "episode": "episode", "owner": "pointer"}.get(
        x.get("who") or "", f"id {x['id']}")
    who = f"from {x.get('entity') or x.get('source') or '?'} · id {x['id']}" if x["lane"] == "message" else who
    return f"- [{x['created'] or '?'} · {where} · {who}] {x['text']}"
