"""nucleo/request/stop_row.py — a stop told by the ROW, never by the model's account of it (V2-852 T03/T04/T05).

Two facts of one stop, beside the verdict that decides it (`stop.py`): what the turn may say about it (only what its
door did: `in_play`, `say_the_row`), and why the row ended (his words of the stopping turn on the record:
`stopped_by_his_turn`).
"""
from __future__ import annotations

import re as _re

from loguru import logger


# ── V2-852 T05 · an ending carries its cause, so «why did it end» is read, never recalled ──────────────────
def stopped_by_his_turn(tids, words: str | None = None) -> None:
    """The stop door records WHO ended these errands: his words of the turn running now (`words`, else `model.heard`),
    on each record's outcome — the row's `outcome` when it settles, the line `ledger.recent` gives the prompt.

    Measured in session c8a307fd: the search row read «CANCELADA · hace 8 min» and nothing else, so asked what
    happened the model invented the cause («I closed it when you said "No"»); it had been cancelled by «yes, close
    task 2», another utterance minutes earlier. An outcome already written (his pick, a failure's reason) is kept. A
    stop with no turn of his (a reset, a button, a cron) writes nothing here: its own door names its cause."""
    try:
        from nucleo import dispatch
        from nucleo.request import model as _model
        words = " ".join(str(_model.heard() if words is None else words).split())[:200]
        if not words:
            return
        from i18n import langs
        line = str(langs.current_language().errand_stopped_by or "").format(words=words)
        for t in tids or ():
            r = dispatch.get_record(t)
            if r is not None and line and not str(getattr(r, "result_summary", "") or "").strip():
                r.result_summary = line
    except Exception as e:  # noqa: BLE001 — a cause that cannot be written never blocks the stop
        logger.debug(f"stop_decision: the stop's cause not recorded: {e!r}")


# ── V2-852 T03 · a stop names ROWS: «task N» and a title resolve against the rows, never a worker's number ─────
_NUMBER = _re.compile(r"(?<![\w-])(\d{1,4})(?![\w-])")

