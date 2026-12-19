"""V2-320 — a worker that resolves via SEARCH always left the sheet empty, by construction.

Measured in `kid-friendly-activity-nearby` (2026-08-25 12:37): worker alive for 709 s, 8 web searches, 7 returns,
0 navigations — and the sheet empty from end to end. The search return had only ONE path: the note to the
brain (`hand_web_finding`), which the turn reads once and consumes. The sheet did not reject them (`_to_item`
accepts title+url without a price, checked before touching anything): they had no entry point. Searching is a
legitimate way to resolve “nearby activities,” so its findings are findings.
"""
from __future__ import annotations

import types

import pytest

from nucleo.workers import findings
from widgets import store
from widgets.results import data as sheet


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    store._last_hash.clear()
    yield
    store._last_hash.clear()


class _Rec:
    task_id = "t1"
    goal = "actividades para niños cerca"
    sheet = "hoja-k"


RES = {"query": "actividades niños Madrid", "source": "tavily", "results": [
    {"title": "Parque de atracciones de Madrid", "snippet": "Atracciones para todas las edades…",
     "url": "https://x/parque"},
    {"title": "Faunia", "snippet": "Naturaleza y animales", "url": "https://x/faunia"},
    {"title": "", "snippet": "", "url": "https://x/cita-sin-titulo"},          # bare citation from Perplexity
]}


def test_el_return_de_busqueda_llega_a_la_hoja_del_encargo():
    n = findings.hand_search_rows(_Rec(), RES)
    assert n == 2, "las filas con nombre tenían que entrar; la cita sin título, no"
    items = sheet.view_data("hoja-k")["items"]
    assert [i["title"] for i in items] == ["Parque de atracciones de Madrid", "Faunia"]
    assert items[0]["url"] == "https://x/parque"
    assert "Atracciones" in items[0].get("subtitle", ""), "el snippet es lo que hace legible la fila"


def test_ocho_busquedas_solapadas_CONVERGEN_en_vez_de_apilar():
    """The real case made 8 searches. Without the sheet's deduplication (title+url), the same Faunia would appear eight
    times and the sheet would look full of findings that are actually one."""
    for _ in range(8):
        findings.hand_search_rows(_Rec(), RES)
    assert len(sheet.view_data("hoja-k")["items"]) == 2


def test_la_fuente_queda_en_la_pestana_de_fuentes():
    findings.hand_search_rows(_Rec(), RES)
    fuentes = sheet.view_data("hoja-k").get("sources") or []
    from search import result
    assert any(result.origin_fact("web")["value"] in str(f.get("name") or "") for f in fuentes), \
        "de dónde salió esto también es parte del informe"


def test_un_return_vacio_o_roto_no_toca_la_hoja_ni_revienta():
    assert findings.hand_search_rows(_Rec(), {"results": []}) == 0
    assert findings.hand_search_rows(_Rec(), {}) == 0
    assert findings.hand_search_rows(_Rec(), {"results": "no-es-una-lista"}) == 0
    assert sheet.view_data("hoja-k")["items"] == []


def test_el_worker_api_lo_llama_donde_entrega_la_nota():
    """WIRING guard by AST: the function can be perfect and still be useless if the seam that
    receives the return does not call it — which is literally the defect this fixes."""
    import ast
    api = ast.parse(open("nucleo/cli/worker_api_exec.py", encoding="utf8").read())
    allow = next(n for n in ast.walk(api)
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "_exec_allow")
    assert any(isinstance(c, ast.Attribute) and c.attr == "run" and getattr(c.value, "id", "") == "web_search_bridge"
               for c in ast.walk(allow)), "the worker's web_search no longer reaches its bridge (V2-783 extraction)"
    src = ast.parse(open("nucleo/workers/web_search_bridge.py", encoding="utf8").read())
    fn = next(n for n in ast.walk(src)
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "run")
    llamadas = [getattr(c.func, "attr", getattr(c.func, "id", "")) for c in ast.walk(fn) if isinstance(c, ast.Call)]
    assert "hand_web_finding" in llamadas, "¿la nota desapareció? eso es OTRA regresión (V2-236)"
    assert "hand_search_rows" in llamadas, \
        "el return de búsqueda volvió a tener un solo camino: la nota que se gasta en un turno — la hoja queda vacía"


# ── V2-471: the price the snippet already names travels as the row's DATO ───────────────────────────────────
# Measured in `cheapest-monitor__us` round 12 (2026-08-29 13:39): 46 rows in the sheet, every one with
# `price: None`, while several TITLES carried the figure («Dell offers the 27 Plus 4K Monitor S2725QS for
# $279.99»). The model's five-turn «let me confirm the price» loop was HONEST — its sheet held no price as a
# datum — and the delivery backstop cannot append what the rows do not carry. One unambiguous amount in the
# title (or, failing that, exactly one in the snippet) is the source's own claim; ambiguity stays absent —
# absence is stated by `fila()` (“no price”), a guess is invented data.


def test_a_single_amount_in_the_title_becomes_the_price():
    from nucleo.workers import findings as F
    rec = types.SimpleNamespace(sheet="s1")
    pushed = {}

    def _fake_push(rows, **kw):
        pushed["rows"] = rows
        return len(rows)

    import widgets.results.intake as intake
    orig = intake.push
    intake.push = _fake_push
    try:
        F.hand_search_rows(rec, {"source": "ddg", "results": [
            {"title": "Dell offers the 27 Plus 4K Monitor S2725QS for $279.99",
             "snippet": "The deal is live now", "url": "https://x.example/a"},
            {"title": "Sceptre U279W 27\" 4K UHD Monitor",
             "snippet": "Now 199,99 € en oferta", "url": "https://x.example/b"},
            {"title": "Best 27-inch monitors 2026",
             "snippet": "Prices range from $199.99 to $499.99 across brands", "url": "https://x.example/c"},
        ]})
    finally:
        intake.push = orig
    rows = pushed["rows"]
    assert rows[0].get("fact") == {"value": "279.99", "unit": "$"}, rows[0]
    assert rows[1].get("fact") == {"value": "199.99", "unit": "EUR"}, rows[1]
    assert "price" not in rows[2], "two amounts is ambiguity, and ambiguity stays absent"


def test_worker_rows_never_extract_a_fraction_of_the_quote():
    rows = [{"title": "Grouped", "url": "https://x/grouped", "snippet": "1\u202f299,99 €"},
            {"title": "Ambiguous", "url": "https://x/range", "snippet": "400..510 €"}]
    findings.hand_search_rows(_Rec(), {"results": rows})
    prices = {i["title"]: i.get("price") for i in sheet.view_data("hoja-k")["items"]}
    assert prices["Grouped"] in ("1299,99 EUR", "1299.99 EUR")
    assert not prices["Ambiguous"]


@pytest.mark.parametrize("snippet, expected", [
    ("x" * 157 + " €1 299,99", "1299.99"),
    ("€400 " + "x" * 160 + " €510", None),
    ("x" * 165 + " 510 €", "510"),
])
def test_the_worker_and_sheet_share_the_full_source_price(monkeypatch, snippet, expected):
    import asyncio
    from search import web, candidacy
    from nucleo.workers import web_search_bridge as bridge

    raw = {"title": "Monitor", "snippet": snippet, "url": "https://shop.example/item"}
    monkeypatch.setattr(web, "search", lambda *a, **k: {"results": [raw]})
    monkeypatch.setattr(bridge, "exchange", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "spend", lambda *a: None)
    monkeypatch.setattr(findings, "hand_web_finding", lambda *a: None)
    calls, extract = [], candidacy.lone_amount
    monkeypatch.setattr(candidacy, "lone_amount", lambda text, **kw: calls.append(text) or extract(text, **kw))
    rec = _Rec()
    result = asyncio.run(bridge.run({"args": {"query": "monitor"}}, rec))
    assert result["ok"], result
    candidate, = result["result"]["candidates"]
    frozen, = rec._presented.values()
    item, = sheet.view_data(rec.sheet)["items"]
    assert candidate.get("fact", {}).get("value") == expected
    assert frozen["candidates"][0].get("fact", {}).get("value") == expected
    assert item.get("fact") == candidate.get("fact")
    assert (item.get("price") or "").replace(",", ".") == (expected + " EUR" if expected else "")
    assert len(item["subtitle"]) <= 160
    assert len(calls) == 1 and snippet in calls[0]


@pytest.mark.parametrize("source,target,raw,label", [
    ("es", "en", "−1 234,500 €", "-1234.500 EUR"),
    ("en", "es", "-1,234.500 EUR", "-1234,500 EUR"),
])
def test_the_price_has_a_source_and_a_separate_display_language(monkeypatch, source, target, raw, label):
    from i18n import langs
    from search import rows_from_web, result
    monkeypatch.setattr(langs, "current_code", lambda: target)
    data = {"results": [{"title": "No offer", "url": "https://x/privacy"},
                        {"title": "Product v1.2", "snippet": raw, "source_code": source, "url": "https://x/a"}]}
    rows = rows_from_web(data)
    offer = result.SearchResult("q", candidates=[result.candidate_from_row(rows[1])], web_rows=rows)
    rec = _Rec()
    rec._presented = {}
    shown = offer.shown(rec._presented, 5000)
    row, = shown["candidates"]
    assert row["source_index"] == 1 and row["position"] == 1
    assert row["fact"]["value"] == "-1234.500" and row["fact"]["unit"] == "EUR"
    original = dict(row["fact"])
    row["fact"]["value"] = "999.00"
    findings.hand_search_rows(rec, {**data, **shown}, rows)
    item, = sheet.view_data("hoja-k")["items"]
    assert item["price"] == label and item["title"] == "Product v1.2"
    assert item["fact"] == original
    monkeypatch.setattr(langs, "current_code", lambda: source)
    again, = sheet.view_data("hoja-k")["items"]
    assert again["fact"] == original and again["price"] != label


@pytest.mark.parametrize("door", ["append", "present", "intake", "search"])
def test_a_third_party_cannot_supply_a_frozen_price(door):
    from widgets.results import intake

    rec = _Rec()
    fact = {"metric": "price", "unit": "EUR", "value": "999.00", "entity": "Product",
            "candidate_id": "c", "set_id": "s", "evidence_id": "ev_offer_c", "period": "2025-01-01"}
    row = {"title": "Product", "url": "https://shop.example/item", "price": "12 EUR", "fact": fact}
    if door == "search":
        findings.hand_search_rows(rec, {"results": [{**row, "snippet": "12 EUR"}],
                                       "candidates": [{**row, "source_index": 0}], "set_id": "s"})
    elif door == "intake":
        intake.push([row], sheet=rec.sheet, errand=rec.task_id)
    else:
        sheet.apply_action(door, {"sheet": rec.sheet, "items": [row]})
    item, = sheet.view_data(rec.sheet)["items"]
    assert item["price"] == "12 EUR"
    assert "evidence_id" not in item.get("fact", {})


def test_web_currency_is_independent_of_a_shared_symbol():
    from search import result, rows_from_web
    data = {"results": [{"title": "Sample product", "snippet": "$12.50", "currency": "CAD",
                         "url": "https://shop.example/item"}]}
    rows = rows_from_web(data)
    offer = result.SearchResult("q", candidates=[result.candidate_from_row(rows[0])], web_rows=rows)
    row, = offer.shown({}, 5000)["candidates"]
    assert row["fact"]["unit"] == "CAD"
    findings.hand_search_rows(_Rec(), data)
    item, = sheet.view_data("hoja-k")["items"]
    assert item["fact"] == {"unit": "CAD", "value": "12.50"}
