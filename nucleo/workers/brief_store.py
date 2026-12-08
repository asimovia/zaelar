"""The research brief's LIFE after composition: criteria for the sheet, the worker's prompt block, the stored brief
and the rounds by objective. Part of `nucleo.workers.brief`; the names that stay there are read through `_b`."""
from __future__ import annotations

import logging
import time

from nucleo.workers import brief as _b

logger = logging.getLogger("zaelar.research")


def to_criteria(brief: dict) -> dict:
    """The brief translated into the payload for the CRITERIA tab of the results sheet.

    Why it exists: until now, the criteria being used for the search were something that could only be ASKED
    («¿qué has entendido?») y por tanto no se podía comprobar de un vistazo. Se siembran desde AQUÍ, en el
    pre-vuelo, y no desde el worker: si dependieran de que el ejecutor se acuerde de escribirlos, faltarían justo
    en las búsquedas que peor van. `goal` hace además de firma del encargo — un objetivo distinto vacía la hoja de
    the previous search, and round 2 (which preserves the objective) deletes nothing."""
    if not isinstance(brief, dict) or not brief.get("goal"):
        return {}
    b = brief.get("breadth") or {}
    d = brief.get("deliverable") or {}
    out = {"goal": brief["goal"]}            # the round is the brief's own; the sheet's act does not take it
    if brief.get("domain"):
        out["domain"] = brief["domain"]
    if isinstance(brief.get("subjects"), list):      # the sheet's door reads these, never a sentence's capitals
        out["subjects"] = list(brief["subjects"])
    for k in ("hard", "soft", "assumed", "enrichments", "quality_bar"):
        if brief.get(k):
            out[k] = list(brief[k])
    # V2-782 T4.3 — the FIELDS the operator's words ask for (price · rating · availability) travel as hard criteria,
    # so the sheet's candidacy can say «no row shows the rating» when the worker presents bare names.
    try:
        from search import criteria as _crit
        for line in _crit.hard_criteria(str(brief.get("request") or "")):
            if line not in out.setdefault("hard", []):
                out["hard"].append(line)
    except Exception as e:  # noqa: BLE001 — a grammar never costs the criteria tab
        logger.debug("research: asked fields not read (%r)", e)
    if brief.get("feedback"):
        out["changes"] = list(brief["feedback"])     # what the operator corrected when rejecting the previous round
    if b.get("min_candidates"):
        out["min_candidates"] = b["min_candidates"]
    if d.get("n_final"):
        out["n_final"] = d["n_final"]
    return out


async def seed_criteria(brief: dict, rec=None) -> None:
    """Pour the freshly composed brief into the CRITERIA tab of the results sheet.

    Done in the PRE-FLIGHT, never inside the worker: if it depended on the executor remembering to write it,
    it would be missing in exactly the searches that go worst. Side effect — and wanted: `goal` is the errand's
    signature, so starting a DIFFERENT research empties the previous sheet (the operator once sat looking at
    the previous search's results believing they were his), while a round 2 preserves the objective so
    «sigue buscando» deletes nothing.

    Hard best-effort: this is the SCREEN, not the work. If the widget fails, the research continues.
    (Lived in `nucleo/dispatch.py` until V2-644; moved here to pay the architecture ratchet — same module
    that composes the brief and already owns `to_criteria`.)"""
    try:
        payload = to_criteria(brief)
        # The errand's OWN sheet (2026-10-11, photo round): with no `sheet` the criteria went to the BASE `results`
        # box, and a desktop showing that errand's sheet got an empty base card mounted over it. No sheet, no seed.
        sheet = str(getattr(rec, "sheet", "") or "") if rec is not None else ""
        if not payload or (rec is not None and not sheet):
            return
        from widgets.server_api import brain_action
        await brain_action("results", "criteria", {**payload, **({"sheet": sheet} if sheet else {})})
    except Exception as exc:                                # noqa: BLE001 — never brake a task for the view
        logger.debug(f"research: could not seed the criteria into the results sheet ({exc})")


def not_research() -> dict:
    """What the pre-flight hands the prompt when the composer ANSWERED «this is not a research» (V2-868 D3): no goal,
    so nothing is saved, seeded or judged — and no deliverable, so the worker is owed no results sheet. Distinct from
    None, which means «no brief yet» (still composing, or the composer down) and keeps the sheet's contract."""
    return {"research": False, "deliverable": {"widget": ""}}


def _key(errand) -> str:
    """The KV key of an errand's brief — through THE door (`runtime_ids.errand_key`), never a bare task id (V2-868)."""
    from nucleo.runtime_ids import errand_key
    k = errand_key(errand)
    return f"{_b._KV}:{k}" if k else ""


def save(errand, brief: dict) -> None:
    """Keep `brief` as the brief of `errand` (a record or an id) and STAMP it with its owner (`brief["errand"]`), so a
    reader can tell a brief that is this errand's from one that only sits under the same key (V2-868 D2)."""
    if not brief:
        return
    from nucleo.runtime_ids import errand_key
    owner = errand_key(errand)
    if not owner:
        return
    try:
        from memory import api as memory
        brief["errand"] = owner
        memory.kv_set(_key(owner), brief)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"research: brief of {owner} not persisted ({e})")


def read(errand) -> tuple[dict | None, bool]:
    """(brief, foreign): the brief stored for `errand`, and whether what sits under its key belongs to ANOTHER errand
    (no owner stamp, or another owner's) — then the brief is None. Never raises."""
    try:
        from nucleo.runtime_ids import errand_key
        owner = errand_key(errand)
        if not owner:
            return None, False
        from memory import api as memory
        out = memory.kv_get(_key(owner))
        if not (isinstance(out, dict) and out.get("goal")):
            return None, False
        if str(out.get("errand") or "") != owner:
            return None, True
        return out, False
    except Exception:  # noqa: BLE001
        return None, False


def load(errand) -> dict | None:
    """The brief of `errand` (a record or an id), or None — never another errand's (see `read`)."""
    return read(errand)[0]
