"""nucleo/danger.py — the sentence the operator hears when an errand is parked before it starts (V2-007 · T88).

Which errand asks first is the model's: its `start_task(class)` verdict (`errand.class_of`) read through the one
act-or-ask rule (`errand.asks_first`). This module only words that question, by the CLASS it is handed — a
money-moving class promises the amount before any charge, any other critical class says it may be irreversible.
His words never choose the sentence (V2-857 phase 4).
"""
from __future__ import annotations


def confirm_question(text: str, cls: str = "") -> str:
    """The sentence the operator HEARS before an irreversible or money-moving action.

    V2-682 — it used to be two Spanish literals right here, and he heard the money one verbatim in the
    middle of an English session (2026-09-12 20:45), fired by the STT rendering «pause» as «pay». A gate
    that stops the product doing something has to explain itself in HIS language or it reads as a fault."""
    t = (text or "").strip()
    short = (t[:120] + "…") if len(t) > 120 else t
    from i18n import langs as _lg
    sp = _lg.current_language()
    tpl = sp.spend_confirm if cls == "moves_money" else sp.irreversible_confirm
    return tpl.format(what=short)
