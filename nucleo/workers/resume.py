"""nucleo/workers/resume.py — what an unfinished web session hands to the next session of ITS row (V2-049).

A web session that ends unfinished goes on: the dispatcher relaunches it on the same row through the one relauncher
(`workers/relay.relaunch`, `dispatch/control._schedule_auto_resume`), and what that relaunch resumes is built here
(`_resume_entry`): this session's own CLI id, its browser tab, the brief already agreed, the count that caps the
chain. Nothing is matched by words: a resume belongs to the row that left it, never to a request that reads alike.
`_goal_key` stays as the signature other stores key a goal by (the research rounds, the brief).
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def _content_words(text: str) -> set:
    from nucleo import matching
    return matching.content_words(text)


#: How many sessions in a row an unfinished web errand resumes before it stops.
_RESUME_CAP = 3


def _goal_key(req: str) -> str:
    """Stable signature of a task for matching resumptions (sorted content words)."""
    return " ".join(sorted(_content_words(req)))


def _errand_key(rec) -> str:
    from nucleo.runtime_ids import errand_key       # V2-868: a brief is kept under its errand's row
    return errand_key(rec)


def _resume_entry(rec, *, nav_tid: str, resume: dict | None, req: str, key: str,
                  brief: bool, prev_count: int) -> dict:
    """What the next session of an INCOMPLETE web task's row resumes. Outside `_run_session` so it can be tested.

    V2-239 — A `native_sid` THAT KILLED A WORKER MUST NOT BE REASSEMBLED. There used to be a
    `rec.native_sid or (resume or {}).get("native_sid")` here that RECYCLED the inherited id when the worker never
    obtained its own. And failing to obtain one means exactly one thing: the CLI never announced its session
    (`rec.native_sid` is set by the `spawned` event, which originates from Claude Code's `system/init` — and that
    init arrives both on a clean start and on `--resume`, so a resumption that STARTS does leave its id). In other
    words, the id returned to the entry, the next worker took it, and died again during startup.

    Measured by the harness ON TOP OF the V2-237 fix (05dd79f, clean worktree, `n_dirty=0`): `take=True`
    consumed correctly and yet session `0364d544-505` took down workers 3 and 4, dead 2/2 at
    380 and 420 ms. **Consuming the entry is not enough if the death path reassembles it with the same id.**

    `nav_task` DOES retain its fallback: the browser tab is another resource, survives the worker that opened it,
    and is not what was killing anything.
    """
    return {"nav_task": nav_tid or str((resume or {}).get("nav_task") or ""),
            "native_sid": rec.native_sid, "count": int(prev_count) + 1,
            # The criteria already agreed upon travel with the resumption: rebuilding them halfway through a search
            # would turn it into a different search without warning.
            "brief_task": _errand_key(rec) if brief else str((resume or {}).get("brief_task") or "")}
