"""The listing fast pass and the ONE sheet it writes (V2-556 / V2-570; refactor2710-06 T-05).

`fast_pass` is blocking (network) and never raises; a continued hunt re-runs it in a thread (`request/append`).
"""
from __future__ import annotations

import time
from decimal import Decimal
from types import MappingProxyType

from loguru import logger

from i18n import langs, quantities
from search.asked import quote

#: The ladder's own deadline. Kept equal to `ListingQuery.min_needed`'s default horizon: ONE definition of «enough».
_BUDGET_S = 10.0


def _note(what: str) -> None:
    logger.debug(f"acts.search_sheet: {what}")


def _country() -> str:
    """The engine's country, from the ENGINE's language — never a per-turn guess."""
    try:
        code = (langs.current_code() or "es").lower()
    except Exception as e:  # noqa: BLE001 — a search must never die because the language is unreadable
        _note(f"no language ({e!r})")
        code = "es"
    return "ES" if code == "es" else "US"


def _price_fields(item: dict) -> dict:
    """Build the fact from the listing field, never from a provider's proposed fact or a display label."""
    price = item.get("price")
    if price is None:
        return {}
    # The filter's float cannot recover either the original scale or a conflicting unit.
    original = item.get("original_price")
    if original not in (None, ""):
        price, code = original, item.get("source_code")
    else:
        code = "canonical"
        if isinstance(price, float):
            price = int(price) if price.is_integer() else Decimal(str(price))
        if isinstance(price, Decimal) and price.is_finite():
            price = quantities.canonical(price)
    amount = quote(price, code, item.get("original_currency") or item.get("currency"))
    if not amount:
        return {}
    label = quantities.display(amount["value"], langs.current_code())
    return {"price": f"{label} {amount['unit']}".strip(), "fact": {"metric": "price", **amount}}


def _fmt_price(item: dict) -> str:
    return _price_fields(item).get("price", "")


def _to_row(item: dict) -> dict:
    """One listing item → one results-sheet row (the sheet's closed schema, `data._ITEM_FIELDS`)."""
    row: dict = {"title": str(item.get("title") or "").strip()}
    bits = [b for b in (item.get("location"), item.get("source")) if b]
    if bits:
        row["subtitle"] = " · ".join(str(b) for b in bits)
    row.update(_price_fields(item))
    for k in ("url", "image"):
        if str(item.get(k) or "").strip():
            row[k] = str(item[k]).strip()
    facts = [{"label": str(k), "value": str(v)} for k, v in list((item.get("attributes") or {}).items())[:6]
             if str(v).strip()]
    if facts:
        row["facts"] = facts
    return row


def _source_rows(sources: list[dict]) -> list[dict]:
    """The ladder's audit trail → the sheet's SOURCES tab; the blocked doors especially."""
    out = []
    for s in sources or []:
        row = {"name": f"{s.get('tier', '?')}: {s.get('target', '')}".strip(": "), "status": str(s.get("status") or "")}
        if s.get("n") is not None:
            row["found"] = int(s.get("kept", s.get("n")) or 0)
        if s.get("note"):
            row["note"] = str(s["note"])[:160]
        out.append(row)
    return out[:20]


def compose_context(rows: list[dict]) -> str:
    """What the composing pass READS: the rows the SHEET kept (V2-879 O3), compactly, never URLs."""
    lines = []
    for r in (rows or [])[:8]:
        bits = [str(r.get("title") or "")[:80], str(r.get("price") or "").strip(), str(r.get("subtitle") or "").strip()]
        lines.append(" — ".join(b for b in bits if b))
    return "\n".join(f"· {ln}" for ln in lines)


def _held(sid: str) -> dict:
    """What the sheet kept after its door ran: the pass reports THIS, never the ladder's own list (V2-879 O3)."""
    try:
        from widgets.results import data as sheet_mod
        return sheet_mod.holding(sid)
    except Exception as e:  # noqa: BLE001 — an unreadable sheet holds nothing the turn may announce
        logger.warning(f"acts.search_sheet: the sheet could not be read back ({e!r})")
        return {"state": "none", "kept": 0, "rejected": 0, "rows": []}


def _write_sheet(sid: str, title: str, items: list, res: dict, *, inherited: bool, delivered: bool,
                 asked: str) -> None:
    """The rows (and the doors tried) into the sheet. A refined re-run that found nothing keeps the earlier delivery:
    `present` with an empty list REPLACES the items, and wiping an answered box is what V2-259 closed."""
    try:
        from widgets.results import data as sheet_mod
        if inherited and not items:
            sheet_mod.rename_task(title, sheet=sid)
        else:
            (sheet_mod.rename_task if inherited else sheet_mod.begin_task)(title, sheet=sid)   # inherited: its criteria stay
            rows = [_to_row(i) for i in items]
            # Only the in-process handoff carries the trusted marker. JSON remains ordinary data.
            for row in rows:
                if "fact" in row:
                    row["fact"] = MappingProxyType(row["fact"])
            payload: dict = {"sheet": sid, "items": rows,
                             "sources": _source_rows(res.get("sources") or []),
                             "criteria": {"objective": asked}, "asked": asked}
            if not items:
                payload["note"] = sheet_mod.note_text(*(("note_none", "No results.") if delivered
                                                        else ("note_searching_deep", "Searching in depth…")))
            sheet_mod.apply_action("present", payload)
        sheet_mod.prune_sheets()
        from nucleo.acts import canvas, surface_owner as _own
        _own.on_write(sid, asked)
        # V2-844 F0 — signed by WHO owns the box: an errand's sheet is the errand's; one no errand owns yet is the turn's
        src = f"sheet:{sid}" if _own.owner_of_sheet(sid) else f"turn:{__import__('voice.trace', fromlist=['x']).current()}"
        canvas.apply("show", sheet_mod.instance_id(sid), src=src)   # the sheet this pass just filled
    except Exception as e:  # noqa: BLE001 — rows that cannot reach the sheet must not kill the turn
        logger.warning(f"acts.search_sheet: the sheet refused the delivery ({e!r})")


def _hand_on(delivered: bool, asked: str, sid: str, n: int, errand_id: int = 0, uid: str = "") -> int:
    """A delivery is a FACT later escalations of the same hunt read (V2-570), and the errand born for it ends at its
    first rung; no delivery → the same errand id, the same sheet, a Brain Worker (the `worker.spawn` door), whose row
    is the one the turn wrote. Returns the worker's task id, 0 when none (then the born row goes)."""
    from nucleo.acts.errand import escalate_to_slowbrain, row_write
    from nucleo.circuit import ledger as _ledger
    try:
        if delivered:
            from nucleo.workers import ended as _ended
            _ended.note_listing_delivery(asked, sid, n=n)
            uid and row_write(_ledger.first_rung_delivered, uid, n)
            return 0
        tid = escalate_to_slowbrain(asked, context={"sheet": sid, "surface": "lista", **({"born_uid": uid} if uid else {})},
                                    task_id=errand_id)   # its errand, routed already by the door that started the pass
        tid or (uid and row_write(_ledger.unborn, uid))
        return tid
    except Exception as e:  # noqa: BLE001
        logger.warning(f"acts.search_sheet: no hand-on ({e!r})")
        return 0


def _handed_to_the_chain(errand_id: int, sid: str) -> bool:
    """A turn discarded unanswered acts on nothing (V2-844 F2): its pass writes no row, shows no box and hands nothing
    on; the turn that superseded it carries the joined request through its own route. Its born errand goes."""
    from nucleo import turn_marks
    from voice import trace as _trace
    if not turn_marks.was_discarded(_trace.current()):
        return False
    if errand_id and sid:
        from nucleo.acts.errand import row_write
        from nucleo.circuit import ledger as _ledger
        row_write(_ledger.unborn, sid)
    _note(f"the pass of a discarded turn handed {sid or 'its hunt'} to its chain")
    return True


def fast_pass(query: str, *, price_max=None, price_min=None, condition: str = "",
              operator_text: str = "", budget_s: float = _BUDGET_S, sheet: str = "", new_sheet: str = "",
              errand_id: int = 0) -> dict:
    """The fast pass, start to verdict: `{delivered, n, sheet, escalated, reason, ms, ctx}`. Delivered → the sheet
    holds ≥ min_needed real rows; not → it holds what was found, and `escalated` is the worker's id. `sheet` is an
    INHERITED box (V2-570): a refined re-run lands in the sheet he is already looking at. The escalation's request
    is HIS words, never the model's reformulation (V2-135)."""
    t0 = time.time()
    query, operator_text = str(query or "").strip(), str(operator_text or "").strip()
    inherited = bool(str(sheet or "").strip())
    out = {"delivered": False, "n": 0, "sheet": "", "escalated": 0, "reason": "", "ms": 0, "ctx": ""}
    if not query:
        out["reason"] = "empty query"
        return out
    try:
        from search import listing as LS
        res = LS.search(LS.ListingQuery(text=query, countries=(_country(),), price_max=price_max,
                                        price_min=price_min, condition=str(condition or "").strip(),
                                        deadline_s=float(budget_s)))
    except Exception as e:  # noqa: BLE001 — the ladder promises not to raise; if it does, the turn survives
        logger.warning(f"acts.search_sheet: the ladder failed ({e!r})")
        res = {"items": [], "sources": [], "needs_browser": True, "reason": f"search failed: {e}"}
    items = res.get("items") or []
    delivered = not res.get("needs_browser", True)
    if _handed_to_the_chain(errand_id, str(sheet or "").strip() or new_sheet):
        out.update(reason="its turn was discarded: the chain carries the request", ms=round((time.time() - t0) * 1000))
        return out
    from nucleo.acts.errand import born, whole_request
    asked = whole_request(operator_text or query)     # V2-844 F1a: the errand's request is the WHOLE one, never a tail
    if not (str(sheet or "").strip() or new_sheet):
        errand_id, new_sheet = born(asked, {"surface": "lista", "kind": "web"})   # a new flow is an errand, born now
    sid = str(sheet or "").strip() or new_sheet
    uid = new_sheet if errand_id and new_sheet else ""          # a born errand's uid IS its sheet
    out.update(reason=str(res.get("reason") or ""), sheet=sid)
    _write_sheet(sid, " ".join(asked.split())[:80], items, res, inherited=inherited, delivered=delivered, asked=asked)
    # V2-879 O3 — the sheet's door may file every row in Rejected: what the turn tells is what the sheet KEPT.
    held = _held(sid)
    out.update(n=held["kept"], rejected=held["rejected"], held=held["state"], ctx=compose_context(held["rows"]))
    out["delivered"] = delivered = delivered and held["kept"] > 0
    out["escalated"] = _hand_on(delivered, asked, sid, held["kept"], errand_id, uid)
    if not delivered and not out["escalated"]:
        __import__("nucleo.acts.surface_owner", fromlist=["x"]).orphan(sid, "waiting")   # V2-844 F0: nobody behind it
    out["ms"] = round((time.time() - t0) * 1000)
    _observe(query, out, items, res)
    return out


def _observe(query: str, out: dict, items: list, res: dict) -> None:
    """The `search` family, like a web search: what came back and what was tried, so an audit tells «found nothing»
    from «never looked»."""
    extra = {"tier": "listing", "n": len(items), "kept": out["n"], "rejected": out.get("rejected", 0),
             "delivered": out["delivered"], "escalated": out["escalated"],
             "sheet": out["sheet"], "ms": out["ms"], **({"reason": out["reason"]} if out["reason"] else {}),
             "evidence": {"results": [{"title": str(i.get("title") or "")[:120], "url": str(i.get("url") or "")[:200],
                                       "price": _fmt_price(i)} for i in items[:8]],
                          "sources": [{"name": f"{s.get('tier')}:{s.get('target')}", "status": s.get("status")}
                                      for s in (res.get("sources") or [])[:12]]}}
    try:
        from voice.observer import emit as _emit
        _emit("search", "🛒 búsqueda de anuncios", text=query, role="system", extra=extra)
    except Exception as e:  # noqa: BLE001
        _note(f"the row did not leave ({e!r})")

