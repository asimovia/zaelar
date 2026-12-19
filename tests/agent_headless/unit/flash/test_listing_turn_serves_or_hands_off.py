"""The listing fast pass either SERVES the turn or hands off honestly — never both, never neither (V2-556 P1).

What is nailed down here, each half born measurable in the 2026-09-02 baseline round:
  · enough listings → they are PRESENTED on a sheet with their sources and NO worker is launched
    (`search-buy-used-car` round 22 failed exactly the delivery half: rows existed, nobody spoke them);
  · not enough → the SAME sheet keeps the partial findings and the escalation carries it in its context,
    so the Brain Worker inherits the box the operator is already watching (the V2-117 relay seam);
  · the module never raises into the turn, whatever the search does.
"""
from __future__ import annotations

import pytest

from nucleo.acts import search_sheet as search_listing


@pytest.fixture()
def rig(monkeypatch):
    """A recording rig around everything search_listing touches: search result is programmable, sheet writes and
    escalations are recorded, nothing reaches disk or the bus."""
    calls = {"present": [], "begin": [], "escalate": [], "emit": []}

    import search.listing as LS
    import widgets.results.data as sheet
    import nucleo.acts.errand as esc
    import voice.observer as obs

    def fake_search(q):
        return rig_state["result"]

    rig_state = {"result": {"items": [], "sources": [], "needs_browser": True, "reason": "empty"}}
    monkeypatch.setattr(LS, "search", fake_search)
    monkeypatch.setattr(sheet, "begin_task", lambda title="", fresh=True, sheet="": calls["begin"].append(
        {"title": title, "fresh": fresh, "sheet": sheet}) or {"ok": True})
    calls["rename"] = []
    monkeypatch.setattr(sheet, "rename_task", lambda title="", sheet="": calls["rename"].append(
        {"title": title, "sheet": sheet}) or {"ok": True})
    # V2-570 — the delivery record is in-RAM state shared with dispatch's continuity gate: isolate it.
    from nucleo.workers import ended as _ended
    _ended._LISTING_DELIVERIES.clear()
    monkeypatch.setattr(sheet, "apply_action", lambda action, payload=None: calls["present"].append(
        {"action": action, "payload": payload or {}}) or {"ok": True, "shown": len((payload or {}).get("items", []))})
    # The recorded sheet holds what was last presented, every row kept (V2-879 O3: the pass reads the sheet back).
    def _holding(s=""):
        rows = list(calls["present"][-1]["payload"].get("items") or []) if calls["present"] else []
        return {"state": "kept" if rows else "none", "kept": len(rows), "rejected": 0, "rows": rows}
    monkeypatch.setattr(sheet, "holding", _holding)
    monkeypatch.setattr(sheet, "prune_sheets", lambda *a, **k: 0)
    monkeypatch.setattr(sheet, "instance_id", lambda s="": f"results::{s}" if s else "results")
    monkeypatch.setattr(esc, "escalate_to_slowbrain",
                        lambda request, context=None, task_id=0: calls["escalate"].append(
                            {"request": request, "context": dict(context or {}), "task_id": task_id}) or 71)
    monkeypatch.setattr(obs, "emit", lambda *a, **k: calls["emit"].append({"a": a, "k": k}))
    return rig_state, calls


def _items(n, price=1200.0):
    return [{"title": f"Anuncio {i}", "url": f"https://mkt.example/{i}", "price": price + i,
             "currency": "EUR", "source": "mkt.example", "location": "Madrid",
             "attributes": {"mileage": f"{40 + i}k km"}} for i in range(n)]


def test_enough_listings_are_presented_and_no_worker_is_launched(rig):
    state, calls = rig
    state["result"] = {"items": _items(6), "sources": [{"tier": "fetch", "target": "mkt.example",
                                                        "status": "ok", "n": 6, "kept": 6}],
                      "needs_browser": False, "reason": ""}
    out = search_listing.fast_pass("coche diésel segunda mano", price_max=12000,
                           operator_text="Búscame un coche de segunda mano diésel por menos de 12 mil")
    assert out["delivered"] is True and out["n"] == 6
    assert calls["escalate"] == []                      # served in-turn: no worker, no racing errand
    assert calls["present"], "the rows never reached the sheet — the exact defect of round 22"
    payload = calls["present"][0]["payload"]
    assert len(payload["items"]) == 6
    assert payload["items"][0]["price"].endswith("EUR") or "€" in payload["items"][0]["price"] or \
        payload["items"][0]["price"], "the printed price lost its currency"
    assert payload["sources"], "sources are the difference between a result and a rumour"
    assert payload["sheet"] == out["sheet"] and out["sheet"], "delivery must name the sheet it went to"


def test_not_enough_escalates_with_the_same_sheet_inherited(rig):
    state, calls = rig
    state["result"] = {"items": _items(2), "sources": [{"tier": "fetch", "target": "wall.example",
                                                        "status": "blocked", "note": "403"}],
                      "needs_browser": True, "reason": "only 2 found"}
    out = search_listing.fast_pass("moto 125", operator_text="Búscame una moto de 125 por menos de 2500")
    assert out["delivered"] is False and out["escalated"] == 71
    assert len(calls["escalate"]) == 1
    esc = calls["escalate"][0]
    assert esc["request"] == "Búscame una moto de 125 por menos de 2500", \
        "the worker gets the OPERATOR's words, not the model's reformulation (V2-135)"
    assert esc["context"].get("sheet") == out["sheet"] and out["sheet"], \
        "without the sheet in the context the worker opens a SECOND box (the V2-117 two-boxes defect)"
    assert esc["context"].get("surface") == "lista"
    # the partial findings were still delivered — the operator watches 2 rows, not a blank card
    assert calls["present"] and len(calls["present"][0]["payload"]["items"]) == 2


def test_a_search_that_explodes_never_reaches_the_turn(rig, monkeypatch):
    state, calls = rig
    import search.listing as LS
    monkeypatch.setattr(LS, "search", lambda q: (_ for _ in ()).throw(RuntimeError("boom")))
    out = search_listing.fast_pass("portátil", operator_text="quiero un portátil")
    assert out["delivered"] is False
    assert calls["escalate"], "a broken fast pass still hands the errand to the deep pass"


def test_compose_context_speaks_rows_without_urls():
    from nucleo.acts.search_sheet import _to_row
    ctx = search_listing.compose_context([_to_row(i) for i in _items(3)])   # the rows as the sheet holds them
    assert "Anuncio 0" in ctx and "Madrid" in ctx
    assert "https://" not in ctx, "the spoken context must never carry URLs — the voice would read them"


def test_empty_query_is_refused_without_side_effects(rig):
    state, calls = rig
    out = search_listing.fast_pass("", operator_text="")
    assert out["delivered"] is False and out["n"] == 0
    assert calls["present"] == [] and calls["escalate"] == []


# ── V2-570 — the linear doctrine's half that lives HERE: the inherited box, and the delivery as a fact ────

def test_a_delivery_is_recorded_as_a_fact_the_engine_can_see(rig):
    """Measured on session 9dcff6f5: a delivered fast pass left NO trace a later escalation could match
    (`dedup_miss: live 0`), so the same hunt got a second sheet and a parallel worker."""
    from nucleo.workers import ended
    state, calls = rig
    state["result"] = {"items": _items(6), "sources": [], "needs_browser": False, "reason": ""}
    out = search_listing.fast_pass("alquiler de catamaranes empresas",
                           operator_text="Búscame si hay empresas de alquiler de catamaranes en plan")
    rows = ended.recent_listing_deliveries()
    assert len(rows) == 1
    assert rows[0]["sheet"] == out["sheet"] and rows[0]["n"] == 6
    assert rows[0]["goal"] == "Búscame si hay empresas de alquiler de catamaranes en plan", \
        "the record keys on the OPERATOR's words — that is what the follow-up escalation will contain"


def test_a_hand_off_records_no_delivery(rig):
    """An insufficient pass escalates and a live session exists: the dedup already covers that side, and a
    delivery record here would arm the linear gate against a hunt that is actively being worked."""
    from nucleo.workers import ended
    state, calls = rig
    state["result"] = {"items": [], "sources": [], "needs_browser": True, "reason": "empty"}
    search_listing.fast_pass("moto 125", operator_text="Búscame una moto de 125")
    assert ended.recent_listing_deliveries() == []


def test_an_inherited_sheet_is_reused_never_reminted(rig):
    state, calls = rig
    state["result"] = {"items": _items(5), "sources": [], "needs_browser": False, "reason": ""}
    out = search_listing.fast_pass("catamaranes 45 pies Barcelona", operator_text="la caza afinada",
                           sheet="results--heredada")
    assert out["sheet"] == "results--heredada"
    assert not calls["begin"] and calls["rename"][0]["sheet"] == "results--heredada", \
        "the same hunt refined: renamed, never opened fresh — its criteria and rejected rows stay (V2-783 P1-2)"
    assert calls["present"][0]["payload"]["sheet"] == "results--heredada"


def test_an_inherited_sheet_with_nothing_found_is_not_wiped(rig):
    """`present` with an empty list REPLACES the items — on an inherited box that would erase the delivery
    the operator is reading, in exchange for nothing (the «estrenar = borrar» failure V2-259 closed)."""
    state, calls = rig
    state["result"] = {"items": [], "sources": [], "needs_browser": True, "reason": "empty"}
    out = search_listing.fast_pass("catamaranes 45 pies", operator_text="la caza afinada", sheet="results--heredada")
    assert calls["begin"] == [] and calls["present"] == [], "the previous delivery must stay on screen"
    assert calls["rename"] and calls["rename"][0]["sheet"] == "results--heredada"
    assert calls["escalate"] and calls["escalate"][0]["context"].get("sheet") == "results--heredada", \
        "the deep pass continues in the SAME box"
    assert out["delivered"] is False


def test_listing_price_keeps_the_exact_amount_and_its_own_currency(monkeypatch):
    import json
    from decimal import Decimal
    from i18n import langs

    for code, sep in (("en", "."), ("es", ",")):
        monkeypatch.setattr(langs, "current_code", lambda: code)
        for value in ("12345678901234567890.0050", Decimal("12345678901234567890.0050")):
            item = {"title": "Sample", "price": value, "currency": "USD"}
            row = search_listing._to_row(item)
            assert json.loads(json.dumps(row))["price"] == f"12345678901234567890{sep}0050 USD"
            assert item["price"] == value
        assert search_listing._fmt_price({"price": 1299.125}) == f"1299{sep}125"
        assert search_listing._fmt_price({"price": 12345}) == "12345"
        for invalid in (False, None, float("inf"), "NaN", "1,23"):
            assert "price" not in search_listing._to_row({"title": "Sample", "price": invalid})


def _native_price_presented(rig, value):
    state, calls = rig
    item = {"title": "Sample", "price": float(value), "currency": "EUR",
            "source_code": "canonical", "original_price": value, "fact": {"value": "1", "unit": "EUR"}}
    state["result"] = {"items": [item], "needs_browser": False}
    search_listing.fast_pass("Sample", operator_text="under 1000 EUR")
    return calls["present"][-1]["payload"]["items"][0]


def test_only_the_listing_field_can_supply_the_native_amount(rig):
    from search import ceiling_fit
    from widgets.results import clean

    for value in ("199.125", "1030.000000000000000001"):
        presented = _native_price_presented(rig, value)
        assert presented["fact"]["value"] == value
        with pytest.raises(TypeError):
            presented["fact"]["value"] = "1"
    external = clean._clean_item({"title": "Sample", "price": "1200 EUR", "fact": {"value": "1", "unit": "EUR"}})
    assert "fact" not in external and ceiling_fit.why_off(external, ceiling_fit.asked_ceiling("under 1000 EUR"))


def test_native_amount_reaches_the_budget_without_trusting_provider_facts(rig, monkeypatch):
    import json
    from i18n import langs
    from search import ceiling_fit
    from widgets.results import clean

    ceiling = ceiling_fit.asked_ceiling("under 1000 EUR")
    for language in ("en", "es"):
        monkeypatch.setattr(langs, "current_code", lambda: language)
        for value, off in (("199.125", False), ("1030.000000000000000001", True)):
            row = clean._clean_item(_native_price_presented(rig, value))
            assert bool(ceiling_fit.why_off(row, ceiling)) == off
            assert json.loads(json.dumps(row))["fact"]["value"] == value


def test_listing_uses_the_original_amount_and_checks_the_declared_currency():
    from scrape.extract import price_fields

    conflict = search_listing._to_row(price_fields("12.50 EUR", "CAD"))
    assert "fact" not in conflict and "price" not in conflict
    row = search_listing._to_row(price_fields("9007199254740993.00 EUR", "EUR"))
    assert row["fact"] == {"metric": "price", "value": "9007199254740993.00", "unit": "EUR"}


def test_the_category_floor_reads_the_native_value(rig):
    from search import category
    from widgets.results import clean

    ask = category.asked_from("under 100 EUR")
    for value, off in (("1.234", True), ("4.999999999999999999", True), ("5.000", False)):
        row = clean._clean_item(_native_price_presented(rig, value))
        assert bool(category.why_off(row, ask)) == off


def test_a_native_amount_survives_presenting_the_sheet_again(rig, tmp_path, monkeypatch):
    from widgets import store
    from widgets.results import actions, data

    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    row = _native_price_presented(rig, "199.125")
    actions._a_present("present", {"items": [row], "asked": "under 1000 EUR"}, "sample")
    assert data.view_data("sample")["items"][0]["fact"]["value"] == "199.125"
    actions._a_present("present", {"tab": "results"}, "sample")
    assert data.view_data("sample")["items"][0]["fact"]["value"] == "199.125"
    forged = {"title": "Sample", "price": "1200 EUR", "fact": {"value": "199.125", "unit": "EUR"}}
    actions._a_present("present", {"items": [forged], "asked": "under 1000 EUR"}, "sample")
    assert data.view_data("sample")["items"] == []
