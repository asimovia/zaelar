"""The `Memory` port of a switched session (V2-941, the F1 plan §4.7, v3.1 B4): it reads the state the way the rest of
the engine reads it, and writes nothing.

  him            who he is (the HIM layer, under its own budget): the facts about him the state reflects, his
                 critical facts, his tastes and the salient things, as facts with plain labels
  state_blocks   what is OPEN first (his tasks by #number, `open_block`), the next DAYS by date beside NOW,
                 the widget REALLY in FRONT (its screen's document) with its actions, their fields and its digest,
                 and the SCREEN (`state_render.screen`: each open screen, a state line per widget open or with live
                 work, seen or not, used lately) — what each widget IS and DOES is the prefix's index (`widgets.brief.index`), cached,
                 not repeated every run. Everything else is READ when the model names it: another
                 widget by `read_widget`, the rest by `read_state(topic)` over the topics `declared.json` declares
                 (`state_topics`). No copy of the conversation. The lines owed by voice that nobody took yet are
                 ARRIVED (`Owed.arrived`, keys in its `ref`): an answer published with them in view carries them and
                 the manager settles them; in a free moment it still says them itself, as they are
  recall         his memory for a query, with no reinforcement

Every read runs in a thread: a slow store delays this run's state, never the loop. A reader that fails leaves its
block out and says nothing else — the state goes without it this time.
"""
from __future__ import annotations

import asyncio
import logging

from conversation.ports import Block

logger = logging.getLogger("zaelar.conversation_host.memory_read")
CHARS_PER_TOKEN = 4


def _him(budget_tokens: int) -> Block:
    """Who he is, as FACTS with plain labels, within `budget_tokens`: the facts about him the state reflects (the
    registry's `operator_fields`; his name is the prefix's PERSON), the critical facts, his tastes, then the salient
    things for what is left, chosen by rank and written by id (a line whose order danced would change a cached layer
    with nothing changed); `ref` is their ids, which FOCUS never repeats. Never the old turn's composed block: its «you
    are called X» under «who is in front of you» made the model call him by the assistant's name."""
    from memory import api as memory
    from nucleo.conversation_host.prefix import PERSON_FIELD
    st = memory.state() or {}
    lines = [f"{label}: {str(st[f]).strip()}" for f, label in memory.operator_fields()
             if f != PERSON_FIELD and str(st.get(f) or "").strip()]
    critical = [str(c).strip() for c in memory.critical_facts(limit=6) if str(c).strip()]
    lines += ["critical: " + " · ".join(critical)] if critical else []
    tastes = [str(t).strip() for t in memory.tastes(limit=6) if str(t).strip()]
    lines += ["tastes: " + " · ".join(tastes)] if tastes else []
    left, salient = budget_tokens * CHARS_PER_TOKEN - len("\n".join(lines)), []
    for m in memory.salient_long(limit=SALIENT_MAX, max_chars=SALIENT_MAX * SALIENT_CHARS):
        if str(m.get("kind") or "") in memory.ERRAND_KINDS:     # an errand is no fact about him: TIMELINE has it
            continue
        text = str(m.get("text") or "").strip().replace("\n", " ")[:SALIENT_CHARS]
        line = f"known: {text}"
        if text and len(line) + 1 > left:
            break
        if text:
            salient.append((int(m.get("id") or 0), line))
            left -= len(line) + 1
    text = "\n".join(lines + [line for _id, line in sorted(salient)])[:max(0, budget_tokens * CHARS_PER_TOKEN)]
    return Block("HIM", text, "\n".join(str(i) for i, _line in sorted(salient)))


#: the salient things HIM looks at (its budget decides how many it carries), and each one's length
SALIENT_MAX, SALIENT_CHARS = 30, 140


def _open_ids() -> list[str]:
    from nucleo import surfaces
    return list(surfaces.open_widget_ids() or ())


def _on_screen() -> str:
    """THE state of his screens and widgets (`state_render.screen`, plan estado-UI N1): a line per open screen, a state
    line per widget open or with live work, seen or not; then the widgets used lately. The same text is the `screen`
    topic, the worker's `act state` and, widget by widget, what `read_widget` reads. What each widget is and every
    action it offers is the prefix's index (`widgets.brief.index`)."""
    from nucleo import surfaces
    from widgets import state_render
    text, open_ids = state_render.screen(), _open_ids()
    rest = [w for w in surfaces.recent_widget_ids() or () if w not in open_ids]
    return "\n".join([text] + ([f"used lately: {', '.join(rest)}"] if rest else []))


def front_card() -> str:
    """The card REALLY in front of him on the screen of the turn (its document, `screen_doc.canvas`): the one at full
    screen, else the one on top, or a phone's app in front. "" with nothing in front or the screen unknown."""
    from widgets import screen_doc
    c = screen_doc.canvas()
    return (c.full or c.front) if c else ""


def reported_screen(wid: str) -> str:
    """The screen the widget REPORTS it shows now (`state.report.screen`, read by `state_render`, the one reader of a
    reported state); `brief.EVERY_SCREEN` when it reports none, or none known yet — nothing offered is then hidden."""
    from widgets import brief, state_render
    try:
        surfaces = state_render.read(wid)["surfaces"]
    except Exception:  # noqa: BLE001 — an unreadable state hides nothing
        return brief.EVERY_SCREEN
    got = surfaces[0]["fields"].get("screen") if surfaces else None
    return str(got) if got else brief.EVERY_SCREEN


def widget_facts(wid: str, *, every_screen: bool = False) -> dict:
    """One widget as the model reads it: its declared actions (`brief._offered_action_names`, internal ones never
    named, each with its declared `hint`), their fields (`brief._payload_keys`) and what it holds now (`widget_read.read`: the state it reports, its
    digest). The widget in front offers its globals plus the actions of the screen it reports (`reported_screen`);
    `every_screen` (what `read_widget` reads) gives them all, grouped by the screen they are offered on."""
    from widgets import read as widget_read
    from widgets import brief, runtime
    acts = (runtime.get(wid.split("::", 1)[0]) or {}).get("actions")
    acts = acts if isinstance(acts, dict) else {}
    if not acts:
        actions: list | dict = []
    elif every_screen:
        actions = brief.offered_by_screen(acts, hints=True)
    else:
        actions = brief._offered_action_names(acts, hints=True, screen=reported_screen(wid))
    return {"actions": actions, "fields": brief._payload_keys(acts) if acts else "",
            "holds": widget_read.read(wid, with_state=every_screen)}   # FRONT: its line is SCREEN's


def _front() -> str:
    wid = front_card()
    if not wid:
        return ""
    f = widget_facts(wid)
    lines = [wid] + ([f"actions: {', '.join(f['actions'])}"] if f["actions"] else [])
    lines += [f"fields: {f['fields']}"] if f["fields"] else []
    return "\n".join(lines + ([f"holds: {f['holds']}"] if f["holds"] else []))


def _screen() -> str:
    """The `screen` topic: the same state SCREEN carries (`_on_screen`), read again now."""
    return _on_screen()


def _connectors() -> str:
    """Every connector the engine has BUILT, by id, and whether it is connected (`catalogs.built_line`), then the live
    facts the open widgets need."""
    from nucleo.self import catalogs
    facts = catalogs.connector_facts(set(_open_ids()))
    return "\n\n".join(x for x in (catalogs.built_line(), facts) if x)


def _done() -> str:
    from nucleo import done_lines as live_record
    return "\n".join(live_record.done_ops_lines())


def _browser() -> str:
    from widgets.navegador import live_lines as live_browser
    return "\n".join(live_browser.navegador_lines())


#: how many days after today the DAYS block dates
DAYS_AHEAD = 7


def _days() -> str:
    """Today and the next days as a day field takes them, `thu 2026-12-10`: a named day («on Wednesday») is a lookup,
    never arithmetic. It starts TODAY (H7): a list that began tomorrow left today's weekday to be read as next week's."""
    import time
    now = time.time()
    from widgets.field_types import WEEKDAYS          # the code a day field carries beside its date (H7)
    days = (time.localtime(now + i * 86400) for i in range(0, DAYS_AHEAD + 1))
    return "; ".join(("today " if n == 0 else "") + f"{WEEKDAYS[d.tm_wday]} {time.strftime('%Y-%m-%d', d)}"
                     for n, d in enumerate(days))


def _open() -> str:
    """What is open for him, each task by its #number (INI-078 S3, `open_block`), and the rows a widget holds for his
    word (a draft written and not sent): information — sending one is a task like any other (`send_draft`)."""
    from nucleo import pending_work
    from nucleo.conversation_host import open_block
    held = [f"[{p['id']}] · {p.get('source') or 'widget'} · held · {str(p.get('title') or '')[:90]}"
            for p in pending_work.rows()[:6]]
    return "\n".join(x for x in (open_block.text(), *held) if x)


def _arrived() -> tuple[str, dict]:
    """The lines owed to him by voice that arrived while he talks (a task's «done», a reminder, a message), framed by
    their declared fact, with the key of each: (text, {key: its line in the text})."""
    from nucleo.conversation_host.declared import declared
    from nucleo.conversation_host.owed import NoticesOwed
    got = {o.key: f"«{' '.join(o.text.split())}»" for o in NoticesOwed().arrived("")}
    return (f"{declared()['arrived']}\n" + "\n".join(got.values()), got) if got else ("", {})


def _present() -> str:
    """The first-run presentation while it is owed (V2-929: once per install, language data), framed by its declared
    fact; nothing once said."""
    from nucleo.conversation_host.declared import declared
    from nucleo.self import presentation, snapshot
    words = presentation.pending(snapshot.name())
    return f"{declared()['presentation']}: «{words}»" if words else ""


#: what every run carries, in this order: what is open first, the dates beside NOW, the widget in front, then the
#: facts and the index
READERS = (("DAYS", _days), ("OPEN", _open), ("ARRIVED", _arrived), ("PRESENT", _present),
           ("FRONT", _front), ("SCREEN", _on_screen))
#: the readers of the topics `declared.json` declares (`state_topics`): read only when the model asks
def _network() -> str:
    from nucleo.conversation_host.acts_network import network_facts
    return network_facts()


TOPICS = {f.__name__.lstrip("_"): f for f in (_connectors, _done, _browser, _screen, _network)}


def topic(name: str) -> str:
    """One declared topic of his state, read now ("" when it has nothing)."""
    return (TOPICS[name]() or "").strip()
#: no block takes more than this share of the budget, so one long reader never leaves the next ones out
BLOCK_SHARE = 3


def _blocks(budget_tokens: int) -> list[Block]:
    left = max(1, budget_tokens * CHARS_PER_TOKEN)
    cap = max(1, left // BLOCK_SHARE)
    out = []
    for title, read in READERS:
        try:
            got = read()
            text, keyed = got if isinstance(got, tuple) else (got, {})    # a reader with keys: (text, {key: line})
            text = (text or "").strip()
        except Exception as e:  # noqa: BLE001 — a reader that fails leaves its block out, this time
            logger.debug(f"memory_read: {title} unreadable ({e!r})")
            continue
        if text and left > 0:
            kept = text[:min(cap, left)]                # a key travels only with its line whole in what is kept
            if len(kept) < len(text) and "\n" in kept:  # cut at a line, never inside one
                kept = kept[:kept.rfind("\n")]
            out.append(Block(title, kept, "\n".join(k for k, line in keyed.items() if line in kept)))
            left -= len(out[-1].text)
            __import__("nucleo.conversation_host.route", fromlist=["x"]).saw(title, out[-1].text)   # S1: as read
    return out


def _ended(account: str, since_ms: int) -> list[dict]:
    """What ended since `since_ms`, for TIMELINE: [{at, text, key}]. A task of his, as history — its #n (the number
    names its row for good: his words about it are routed by it), how it ended and what it did (`open_block.did`). And an act of ours that
    changed his data (an effect the manager carried out whose action carries `data.write`, `widgets.effects`) — never
    one that changed what plays (an `output.*` effect: a pause writes the player's state, it is no data of his), nor
    one on the screen (not a `widget_action`). And any accepted act whose door names the row it wrote (`receipt.row`):
    the line carries that row, so a later act can name it by its identity."""
    from conversation.composer.compose import ITEMS
    from memory.api import conv
    from nucleo import queue
    from nucleo.conversation_host import open_block
    from widgets import effects
    out = [{"at": int(float(r["finished_at"]) * 1000), "text": f"task #{r.get('num')} {r.get('state')} · {open_block.did(r)}",
            "key": f"task:{r.get('id')}"} for r in queue.recent(since=since_ms / 1000)]
    for _k, row in conv.Reader(account).recent(ITEMS, ACT_ROWS):
        d, at = row.get("data") or {}, int(row.get("updated_ms") or 0)
        args, rec = d.get("args") or {}, d.get("receipt") if isinstance(d.get("receipt"), dict) else {}
        fx = effects.of(str(args.get("widget") or ""), str(args.get("action") or "")) if d.get("tool") == "widget_action" \
            else frozenset()
        if row.get("kind") != "effect" or row.get("state") != "provider_accepted" or at < since_ms:
            continue
        if rec.get("row"):                      # a row its door wrote: named by its identity
            out.append({"at": at, "text": " · ".join(["done", str(d.get("tool")), f"row {rec['row']}"]
                                                     + ([f"«{rec['title']}»"] if rec.get("title") else [])), "key": f"act:{row['id']}"})
        elif effects.DATA_WRITE in fx and not fx & PLAYS:
            out.append({"at": at, "text": f"done · {d.get('summary') or 'widget_action'}", "key": f"act:{row['id']}"})
    return sorted(out, key=lambda e: e["at"])


#: the manager's newest rows of items an `ended` read looks through for its acts: a bounded read
ACT_ROWS = 200
#: the effects of an action on what plays: never a line of his day
PLAYS = frozenset({"output.start", "output.stop"})


class MemoryRead:
    async def ended(self, account: str, *, since_ms: int) -> list[dict] | None:
        """None when the read failed: TIMELINE keeps what it folded and goes without these lines this time."""
        try:
            return await asyncio.to_thread(_ended, account, since_ms)
        except Exception as e:  # noqa: BLE001 — like a reader of the tail: left out this time, never the run
            logger.debug(f"memory_read: what ended unreadable ({e!r})")
            return None

    async def him(self, account: str, *, budget_tokens: int) -> Block | None:
        """None when the read failed: the run sends what the snapshot kept, and the tail's blocks still go."""
        try:
            return await asyncio.to_thread(_him, budget_tokens)
        except Exception as e:  # noqa: BLE001 — like a reader of the tail: it is left out this time, never the run
            logger.debug(f"memory_read: HIM unreadable ({e!r})")
            return None

    async def state_blocks(self, account: str, *, budget_tokens: int) -> list[Block]:
        return await asyncio.to_thread(_blocks, budget_tokens)

    async def recall(self, account: str, query: str, *, k: int, budget_ms: int | None = None, **how) -> list[dict]:
        """His own memory about `query` through the memory's one door (`own`, today's values): its lines."""
        from memory import api as memory
        got = await asyncio.to_thread(memory.recall, query, k=k, where="own", embed_budget_ms=budget_ms, **how)
        return list(got.get("lines") or ())
