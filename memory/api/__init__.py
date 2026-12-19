"""memory/api — Public facade for central memory (V2-002 · T52).

The sole entry point for the rest of zaelar (FlashBrain, memory agent + headless workers, widgets, server).
It fits the system's HYBRID transport:

  - **async (queue)** — NON-urgent mutations: `write` · `reinforce` · `pin`/`unpin` · `link`. They enter through
    `memory/queue.py` (single writer → zero collisions); they do not block the hot path.
  - **direct (hot path · ms/µs)** — `query` (retriever) · `state` (fixed table) · `load_episode` (lazy).

Each mutation emits **`memory.updated`** through `bus/` so the UI or other subscribers can refresh. `query()`
composes the minimum context = state (ALWAYS) + relevant memories cut to the token budget, and queues **use
reinforcement** for what was used. `start()`/`stop()` run the queue consumer in the server loop; without
`start()` writes are applied inline (standalone/tests) — never lost.

⚠️ The writes and `query` live HERE, not in a submodule: tests patch `memory.api.write` / `memory.api.reinforce`
and expect `ingest_message` / `query` to call the patched one, which only holds while caller and callee share
this module's globals. The submodules hold what nothing patches from inside:
  anchors.py     clock, canonical slots, `as_of`, `[widget:]`/`[task:]` anchors, correction targets
  reads.py       by source / concept / slot prefix, `map`, the background-slot rule
  forgetting.py  forget / unforget and the reset's soft wipes
  episodes.py    episodic files, consolidation, the secret detector
  events.py      the `memory.updated` signal
"""
from .. import db as _db  # noqa: F401  (imports the package; get_db is lazy)
from ..lock_watch import status as lock_status  # noqa: F401 — who held the database lock when somebody waited
from .. import state as _state
from .. import viewer  # noqa: F401 — V2-808: the bounded reads behind the memory viewer
from .. import writer as _writer
from ..queue import get_queue
from .. import notices_store as notices  # noqa: E402,F401 — V2-796: the notice ledger, through the front door
from .. import conversation_store as conv  # noqa: E402,F401 — V2-941: the conversation manager's rows (`conversation` is the history's reader)
from ..kv_store import (  # noqa: E402,F401 — V2-778 F1: moved, imported back under their names
    kv_del, kv_edit, kv_get, kv_keys, kv_set)
from .anchors import as_of, canon_slot, correction_targets, now, task_trace_ids, widget_trace_ids  # noqa: F401
from .episodes import (  # noqa: F401
    adopt_episode, consolidate, episode_inbox, list_episodes, load_episode, migrate_inbox, redact_secrets,
    register_episode, write_episode)
from .events import _emit
from ..provenance import fill as fill_by  # noqa: F401
from ..writer.policy import _is_critical_health as is_critical_health  # noqa: F401
from .forgetting import clear_conversation, clear_slot, clear_slot_prefix, forget, forget_after, high_water, unforget, unstamp_not_his  # noqa: F401,E501
from .forgetting import forget_ids, pill, unforget_ids  # noqa: F401 — by id (E7d-4)
from .. import state_cache  # noqa: E402,F401 — the state block cached outside the turn (moved out of the old turn)
from .reads import (  # noqa: F401
    MAP_CAP, background_slot_off_topic, by_concepts, by_slot_prefix, lexical_ids, map, recent_by_source)
from .sleep import concept_names, fold_concepts, register_sleep_phase, same_person_records  # noqa: F401 — V2-854 F3, V2-858 T549
from .._prompt.compose import _ERRAND_KINDS as ERRAND_KINDS  # noqa: E402,F401 — the kinds of a pill about an errand
from .._prompt import (  # noqa: E402,F401 — the PRESENTATION (what is painted for a model) lives in `_prompt.py`
    compose_state, critical_facts, day_block, day_ledger, recent_short, recent_window, salient_long, seconds_since_last_conv,
    tastes)
from ..slots import operator_fields  # noqa: E402,F401 — the facts about him the state reflects, with their labels
from ..record_kinds import on_read as on_record_read, owners as record_owners, register as register_record_kind  # noqa: E402,F401 — INI-084; V2-967-T5 owners
from .relations import declare as declare_entries, on_occurs, on_who, place as place_entry  # noqa: E402,F401
from ..intervals import CLOCKS as TIME_CLOCKS, wall_interval  # noqa: E402,F401 — a piece's time, read one way
from .owned import ownerless, stamp_owners, stamp_written, unstamp_owners  # noqa: E402,F401 — V2-967-T5: the owner backfill
from .recall import recall  # noqa: E402,F401 — F4: the ONE door a recall reads through (memory · tasks · dialogue · messages)
from ..history import LIVE_GAP_MIN, UNOWNED_KINDS, conversation, provenance  # noqa: E402,F401 — V2-802 T-06 / V2-803 T-01; V2-878 §3: the silence that cuts the window
# ── playbook routes (V2-594, renamed V2-859): `nucleo/routes/` reaches the table only through the facade ──
from ..routes_store import route_forget, route_hit, route_upsert, routes_for, routes_learned  # noqa: E402,F401

# tokens ≈ characters / 4 (cheap approximation for truncating to the budget).
_CHARS_PER_TOKEN = 4
DEFAULT_BUDGET_TOKENS = 1200

# EXPLICIT facade contract (modularity audit 2026-07-17): this is the public surface; the rest of the repo must not
# import internals (memory.db/writer/queue/slots/…) outside tests.
__all__ = [
    "start", "stop", "drain", "database", "redact_secrets",
    "write", "write_now", "ingest_message", "correction_targets", "widget_trace_ids", "task_trace_ids", "reinforce", "reinforce_ids_for", "pin", "unpin", "link",
    "forget", "unforget", "forget_ids", "unforget_ids", "pill", "clear_conversation", "clear_slot", "clear_slot_prefix", "unstamp_not_his", "fill_by", "is_critical_health", "forget_after", "high_water",
    # V2-854 F3: the address book in memory — its lexical read, and the deep-sleep doors a brain registers through.
    "lexical_ids", "register_sleep_phase", "register_record_kind", "record_owners", "UNOWNED_KINDS", "ownerless", "stamp_owners", "stamp_written", "unstamp_owners", "on_record_read", "declare_entries", "on_occurs", "on_who", "place_entry", "TIME_CLOCKS", "wall_interval", "same_person_records", "fold_concepts", "concept_names",
    # INI-078: the pills a task left when it left the queue, read by words — what reopens a task that ended.
    "state", "set_state", "compose_state", "state_cache",
    "kv_get", "kv_set", "kv_edit",
    "query", "recent_short", "recent_window", "day_ledger", "day_block", "recent_by_source", "by_concepts",
    "seconds_since_last_conv",
    # V2-802 T-06 / V2-803 T-01: where a recalled row came from, and the conversation record as a source.
    "provenance", "conversation",
    "critical_facts", "salient_long", "tastes", "operator_fields", "ERRAND_KINDS", "recall", "map", "viewer",
    "load_episode", "register_episode", "write_episode", "list_episodes", "migrate_inbox",
    "episode_inbox", "adopt_episode",
    "consolidate", "DEFAULT_BUDGET_TOKENS",
]


# ── queue lifecycle ─────────────────────────────────────────────────────────────────────────────
async def start():
    """Start the queue's sole consumer in the current loop (server lifespan)."""
    await get_queue().start()


async def stop(drain: bool = True):
    await get_queue().stop(drain=drain)


async def drain(timeout_s: float) -> bool:
    """Wait, bounded, until every queued write has landed: True when the queue drained in time."""
    import asyncio
    joined = asyncio.ensure_future(get_queue().join())
    done, _ = await asyncio.wait({joined}, timeout=timeout_s)
    if not done:
        joined.cancel()
    return bool(done)


def database():
    """The engine's one SQLite database: a store with tables of its own keeps them here, beside memory's."""
    from ..db import get_db
    return get_db()


# ── writes (async · queue) ────────────────────────────────────────────────────────────────────────────
def write(text: str, *, level: str = "short", kind: str = "event", importance: float | None = None,
          weight: float = 0.5, ttl_days: float | None = None, pinned: bool = False,
          slot: str | None = None, meta: dict | str | None = None,
          concepts: list[str] | None = None, supersedes: list[int] | None = None, by: str | None = None) -> None:
    """Queue a memory (fire-and-forget). The embedding is computed by the writer. Emits memory.updated.

    PILL (V2-013): `slot` = canonical key for the singular fact (`operator.name`…) → EXACT supersede/dedup in the
    writer; `meta` = free-form JSON wrapper (entity/source/said_at…) for the viewer and graph; `concepts` = 1–3
    lightweight labels (health/finance…) → the writer creates/links concept nodes in the graph (T126)."""
    get_queue().submit(
        "write", text, level=level, kind=kind, importance=importance,
        weight=weight, ttl_days=ttl_days, pinned=pinned, slot=slot, meta=meta, concepts=concepts,
        supersedes=supersedes, by=by,
    )
    _emit("memory.updated", {"op": "write", "kind": kind})


def write_now(text: str, **kwargs) -> int:
    """Direct SYNCHRONOUS write (for callers that need the id immediately: episodic storage, tests). Emits memory.updated."""
    mid = _writer.insert_memory(text, **kwargs)
    _emit("memory.updated", {"op": "write", "id": mid}, piece="m_writer")
    return mid


def ingest_message(source: str, entity: str | None, text: str, *, group: str | None = None,
                   directed: bool = False, trust: str = "external", durable: bool = False,
                   importance: float | None = None, ttl_days: float | None = None,
                   concepts: list[str] | None = None, slot: str | None = None) -> None:
    """TYPED INGESTION of an inbound datum from an external SOURCE — the ONLY path through which every connector
    feeds memory (V2-013). All enter with their `source` (whatsapp/telegram/cluster/agent/email…) and `entity`
    (who), INDEXED in `meta` (→ `recent_by_source`) **and** in the TEXT (`[source] entity: body`) so FTS/recall find
    them. `trust`: 'operator' · 'external' (the owner's own connector) · 'untrusted' (a cluster peer). `directed` =
    addressed to zaelar (raises importance). `durable=True` → level `mid` with concepts; default `short`. `slot` →
    EXACT supersede: each ingest with the SAME slot OVERWRITES the last (an evolving synthesis per source/entity,
    e.g. `cluster:<cluster>:<peer>`). Best-effort."""
    body = (text or "").strip()
    if not body:
        return
    where = f" ({group})" if group else ""
    label = f"[{source}] {entity}{where}: {body}" if entity else f"[{source}]{where}: {body}"
    imp = importance if importance is not None else (0.6 if directed else 0.4)
    if concepts is None and durable:
        from memory.concepts import derive_concepts
        concepts = derive_concepts(body) or None
    write(label, level=("mid" if durable else "short"), kind="msg", importance=imp, ttl_days=ttl_days,
          slot=slot, by="outside",
          meta={"source": source, "entity": entity, "trust": trust, "group": group, "directed": bool(directed)},
          concepts=concepts)


def reinforce(ids: list[int]) -> None:
    if not ids:
        return
    get_queue().submit("reinforce", list(ids))
    _emit("memory.updated", {"op": "reinforce", "ids": list(ids)})


def pin(mid: int) -> None:
    get_queue().submit("pin", int(mid))
    _emit("memory.updated", {"op": "pin", "id": int(mid)})


def unpin(mid: int) -> None:
    get_queue().submit("unpin", int(mid))
    _emit("memory.updated", {"op": "unpin", "id": int(mid)})


def link(from_id: int, to_id: int, type: str = "about", weight: float = 1.0) -> None:
    get_queue().submit("link", int(from_id), int(to_id), type, weight)
    _emit("memory.updated", {"op": "link"})


# ── state (direct · hot path) ─────────────────────────────────────────────────────────────────────────
def state() -> dict:
    """State (fixed table). Direct, µs, no search. ALWAYS in the prompt."""
    return _state.read()


def set_state(fields: dict) -> dict:
    """Updates the state (shallow merge). Emits memory.updated."""
    s = _state.patch(fields)
    _emit("memory.updated", {"op": "state"}, piece="m_state")
    return s


def note_widgets_used(ids) -> list:
    """Stamp widget(s) in the `recent_widgets` MRU (V2-078): the second narrowing layer for "which widget does this
    refer to?" (open > recently used > catalog). The canvas choke point calls it when a widget becomes OPEN. Emits
    memory.updated so the cached prompt can be rebuilt outside the turn (V2-011)."""
    merged = _state.push_recent_widgets(ids)
    _emit("memory.updated", {"op": "state"}, piece="m_state")
    return merged


# ── recall ────────────────────────────────────────────────────────────────────────────────────────────
def _pack(memories: list[dict], budget_tokens: int) -> list[dict]:
    """Truncate the list to the token budget (approximately chars/4)."""
    out, used = [], 0
    for m in memories:
        cost = max(1, len(m.get("text", "")) // _CHARS_PER_TOKEN)
        if used + cost > budget_tokens and out:
            break
        out.append(m)
        used += cost
    return out


def reinforce_ids_for(mems: list[dict]) -> list[int]:
    """Which pills of a package count as USED. One home for the policy.

    SELECTIVE reinforcement: the package carries concepts, graph neighbours and side results for context, and
    reinforcing all of them turns a housing question into «use» of the allergy. Without explicit feedback on what
    the LLM read, the honest signal is the first CONTENT memory (concept nodes are indexes, not lived memories).

    The TRIGGER moved out of `query()` (V2-311: reinforce on DELIVERY, not on composing) but the POLICY stays here:
    a caller reinforcing the whole `ids` (40 pills instead of 1) would erase selectivity with nothing failing."""
    return [m["id"] for m in mems if m.get("kind") != "concept"][:1]


def query(prompt: str, budget_tokens: int = DEFAULT_BUDGET_TOKENS, limit: int = 12,
          expand: bool = True, reinforce_used: bool = True, lexical_only: bool = False,
          lane: str = "own", embed_budget_ms: float | None = None, score_with: str = "") -> dict:
    """Hot path: composes the minimum context = state (ALWAYS) + relevant memories within the budget.

    Returns {'state': dict, 'memories': list[dict], 'ids': list[int], 'reinforce_ids': list[int]}; queues the
    reinforcement of what was used.

    `lane` (V2-802 T-03, `retriever.LANE_*`) defaults to `own`: this is the OPERATOR-FACT recall (turn recall,
    worker dossier), and inbound messages are another question — they drowned it by volume. A caller that IS
    asking about messages passes `messages`, or `all` for own rows first and messages after them."""
    from .. import retriever as _retriever  # lazy import (avoids import-time cycles)

    st = _state.read()
    mems = _retriever.search(prompt, limit=limit, expand=expand, reinforce=False, lexical_only=lexical_only,
                             lane=lane, embed_budget_ms=embed_budget_ms, score_with=score_with)
    # THE CHOKEPOINT for the background-slot rule: every surface that shows pills to a model gets them from here,
    # so a FUTURE surface inherits it. A list of surfaces was tried and missed one each time it was extended.
    mems = [m for m in mems if not background_slot_off_topic(m.get("slot"), prompt)]
    if lane == "all":
        # Each lane packs in its own budget: one shared budget would let a long own lane push the messages out.
        mems = (_pack([m for m in mems if m.get("kind") != "msg"], budget_tokens)
                + _pack([m for m in mems if m.get("kind") == "msg"], budget_tokens))
    else:
        mems = _pack(mems, budget_tokens)
    ids = [m["id"] for m in mems]
    a_reforzar = reinforce_ids_for(mems)
    if reinforce_used and a_reforzar:
        reinforce(a_reforzar)  # async write (access resets the decay)
    return {"state": st, "memories": mems, "ids": ids, "reinforce_ids": a_reforzar}
