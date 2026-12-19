"""Real cars were thrown away twice at the sheet's door (node 12.836).

search-buy-used-car ES (V2-835, 2026-11-02):
  · the browser extracted AutoScout24's list — «Mercedes-Benz GLC 220», «€ 24.890», each on its own ad page — and the
    door kept the first and filed the rest as «the same product», because a row's identity was (title, price) and the
    link was never read: `landed 0`, four extractions in a row. A used car is one unit; another ad is another car.
  · a web search snippet numbers the portal's listings, «44. € 32.990 · 02/2019»; «44.» took the «€» of the price
    after it, the row was priced «44. €» and rejected as «below what a whole vehicle costs». The thousands were never
    lost: a list ordinal was read as an amount.
"""
from __future__ import annotations

from search import candidacy, row_dedupe, row_fit
from search import rows_from_web

AS24 = "https://www.autoscout24.es/anuncios/mercedes-benz-glc-220-d-4matic-amg-line-diesel-gris-cat_ma47mo21086-"
CARS = [{"title": "Mercedes-Benz GLC 220", "price": "€ 24.890",
         "url": AS24 + ad + f"?sort=price&desc=0&position={i}&source=listpage_search-results"}
        for i, ad in enumerate(("62592f1b-96c4", "22497b81-a311", "5b68d80e-f580"), start=3)]


def test_two_ads_with_one_title_and_price_are_two_items():
    on, off = row_dedupe.split(list(CARS), [])
    assert len(on) == 3 and off == []


def test_the_same_ad_walked_again_is_still_one_row():
    again = {**CARS[0], "url": CARS[0]["url"].replace("position=3", "position=11")}
    on, off = row_dedupe.split([CARS[0], again], [])
    assert len(on) == 1 and "the same product" in off[0]["why"]
    on, off = row_dedupe.split([again], [], prior=[CARS[0]])
    assert on == [] and off


def test_a_mass_product_by_its_model_code_is_still_one_row():
    rows = [{"title": "LG 55QNED70B6C 55\" 4K", "price": "499 €", "url": "https://shop-a.example/lg"},
            {"title": "LG 55QNED70B6C QNED", "price": "529 €", "url": "https://shop-b.example/tv/lg"}]
    assert len(row_dedupe.split(rows, [])[0]) == 1


def test_the_whole_door_lands_the_measured_batch():
    on, off = row_fit.split(list(CARS), "Quiero compar un coche. HE visto este: " + CARS[0]["url"], [])
    assert len(on) == 3, [o["why"] for o in off]


def test_a_list_ordinal_is_no_amount():
    assert candidacy.lone_amount("847 ofertas para Mercedes-Benz GLC 220 4matic ; 44. € 32.990 · 02") == "€ 32.990"
    assert candidacy.lone_amount("1,203 cars ; 7. $14,500 · 2017 Toyota Prius") == "$14,500"
    for written in ("€ 7.999", "199,99 €", "$1,299.99", "USD 249", "249 USD", "£99", "€249", "17.690 €"):
        assert candidacy.lone_amount(written) == written


def test_the_measured_snippet_prices_the_row_with_its_real_amount():
    res = {"results": [{"title": "Mercedes-Benz GLC 220 4matic de segunda mano en venta",
                        "snippet": "847 ofertas para Mercedes-Benz GLC 220 4matic ; 44. € 32.990 · 02/2019",
                        "url": "https://www.autoscout24.es/lst/mercedes-benz/glc-220"}]}
    assert rows_from_web(res)[0]["price"] == "€ 32.990"


def test_only_the_price_field_can_supply_a_number_without_currency():
    from search.result import _price

    for amount in ("1.299,99", "1,299.99"):
        assert not candidacy.lone_amount(amount)
        assert _price("", 0, subtitle=amount) is None
        assert _price(amount, 0) == dict(metric="price", value="1299.99", unit="", period="1970-01-01")
    assert _price("1299 / 1499", 0) is None


def test_grouped_amounts_are_whole_in_price_fields_and_free_text():
    from search import asked
    from search.result import _price

    for sep in (" ", "\u00a0", "\u2009", "\u202f"):
        for decimal in (",", "."):
            amount = f"1{sep}299{decimal}99"
            for raw, unit in ((amount, ""), (amount + " €", "EUR"), ("USD " + amount, "USD")):
                assert asked.amount(raw) == 1299.99
                assert _price(raw, 0) == dict(metric="price", value="1299.99", unit=unit, period="1970-01-01")
                assert _price("", 0, "Item · " + raw) == (_price(raw, 0) if unit else None)
    for raw in ("1.234.567,89", "1,234,567.89", "1 234 567,89"):
        assert _price(raw, 0)["value"] == "1234567.89"


def test_a_malformed_or_ambiguous_price_never_donates_a_substring():
    from search import asked
    from search.result import _price

    for amount in ("400..510", "2,,019", "1.23.456", "11,23,456.78", "1 29,99", "1234 567", "1 299.000,00",
                   "1,299,99", "1.299.99", "1.,499", "1 234 56", "1'299", "1.299,999", "99.9999", "1e3", "1_299", ".99", "0.123",
                   "-400", "+510", "− 200", "100–200", "100 - 200", "100/200", "12+34", "400, 510"):
        for raw in (amount, amount + " €", "$" + amount):
            assert asked.amount(raw) is None, raw
            assert _price(raw, 0) is None, raw
            assert _price("", 0, "Item · " + raw) is None, raw
    for raw in ("-€400", "+ USD 400", "£400+", "400 USD - 510", "400–€510", "€400 / 510",
                "€400 €", "€400..€510", "400 €..510", "€$400", "€400k", "€1,299k", "€1.299,99x", "400 … 510 €", "400 EUR 510", "USD 400 GBP", "was 400 EUR now 510 EUR", "9999999999999999999999 €"):
        assert not candidacy.lone_amount(raw), raw
        assert _price("", 0, raw) is None, raw


def test_declared_convention_applies_to_the_complete_price_field():
    from search.result import _price

    for source, raw in (("en", "-12.345"), ("es", "−12,345")):
        fact = _price(raw, 0, source_code=source)
        assert fact["value"] == "-12.345" and fact["unit"] == ""
        assert _price("", 0, f"v{raw}", source_code=source) is None
        assert _price("", 0, "USD 1.00 / EUR 2.00", source_code=source) is None
    assert _price("1.234 EUR", 0, source_code="en")["value"] == "1.234"
    assert _price("1.234 EUR", 0, source_code="es")["value"] == "1234"
    assert _price("1.234 EUR", 0, source_code="unknown") is None


def test_listing_evidence_reads_the_original_field_before_filter_rounding(monkeypatch):
    import search
    from search import listing

    items = [{"title": "Product", "price": 0.1, "original_price": "0,1000",
              "original_currency": "EUR", "source_code": "es"}]
    monkeypatch.setattr(listing, "search", lambda q: {"items": items})
    result = search.find("product", route="listing")
    row, = result.shown({}, 5000)["candidates"]
    assert row["fact"]["value"] == "0.1000" and row["fact"]["unit"] == "EUR"


def test_a_declared_currency_cannot_relabel_a_different_currency():
    from search.asked import quote

    for raw, code in (("12.50 EUR", "CAD"), ("EUR 12.50", "CAD"), ("12.50 CAD", "EUR"),
                      ("AUD 12.50", "CAD"), ("€12.50", "CAD"), ("$12.50", "EUR")):
        assert quote(raw, currency=code) is None
        assert quote(raw, source_code="en", currency=code) is None
    for raw in ("CAD 12.50", "12.50 CAD", "CAD $12.50", "$12.50 CAD"):
        assert quote(raw) == {"value": "12.50", "unit": "CAD"}
    assert quote("$12.50") == {"value": "12.50", "unit": "$"}


def test_web_evidence_keeps_the_complete_currency_or_rejects_the_price(monkeypatch):
    from nucleo.conversation_host.tools_read import _search
    from search.result import SearchResult, candidate_from_row, _price

    monkeypatch.setattr("observability.evidence.exchange", lambda *a, **kw: None)
    for raw in ("$12.50 CAD", "CAD $12.50", "$ CAD 12.50", "12.50 CAD $", "12.50 $ CAD", "CAD 12.50", "12.50 CAD"):
        for declared in ("", "CAD", "USD"):
            rows = rows_from_web({"currency": declared, "results": [{"title": "Product", "snippet": raw}]})
            result = SearchResult("product", candidates=[candidate_from_row(rows[0], origin="web")], web_rows=rows)
            read = _search({"query": "product"}, lambda *args, **kw: result)
            fact = read.data["candidates"][0].get("fact")
            fallback = _price("", 0, raw, currency=declared)
            if declared == "USD" or (not declared and "$" not in raw):
                assert "price" not in rows[0] and not fact and not fallback, raw
                assert all(e.metric != "price" for e in read.evidence)
            else:
                assert rows[0]["price"] == raw and fact["unit"] == fallback["unit"] == "CAD"
                evidence, = read.evidence
                assert (evidence.value, evidence.unit) == ("12.50", "CAD")
    for raw in ("try 100", "pen 100", "100 all inclusive", "100 cop", "mad 100"):
        assert not candidacy.lone_amount(raw)
    assert candidacy.lone_amount("€100 all inclusive") == "€100"
    assert candidacy.lone_amount("100 eur") == "100 eur"
    assert candidacy.lone_amount("₹12.50 INR") == "₹12.50 INR"
    assert not candidacy.lone_amount("₹12.50 CAD")
    assert _price("", 0, "-$12.50 CAD", source_code="en")["value"] == "-12.50"


def test_an_uppercase_identifier_is_not_a_web_price():
    from search.result import SearchResult, candidate_from_row, _price

    for title in ("AMD 7900", "AMD 7900 · Graphics card", "AMD 7900 XTX", "Camera PEN 250", "TRY 200 samples",
                  "7900 AMD", "AMD 7900.00"):
        rows = rows_from_web({"results": [{"title": title}]})
        result = SearchResult("product", candidates=[candidate_from_row(rows[0], origin="web")], web_rows=rows)
        assert "price" not in rows[0] and "fact" not in result.shown({}, 5000)["candidates"][0]
        assert not candidacy.has_amount(title)
        assert not _price("", 0, title)
        rows = rows_from_web({"results": [{"title": title, "snippet": "$12.50 CAD"}]})
        assert rows[0]["price"] == "$12.50 CAD"
    assert _price("12.50 CAD", 0)["unit"] == "CAD"
    for raw in ("€100 CAD", "€100 CAD including tax", "€100 CAD INCLUDING TAX"):
        assert not candidacy.lone_amount(raw)
        assert not _price("", 0, raw, currency="EUR")
        assert not _price(raw, 0, currency="EUR")
    assert not candidacy.lone_amount("EUR 100 CAD")
    assert _price("7900 AMD", 0)["unit"] == "AMD"
    assert _price("", 0, "Offer CAD 100 today", currency="CAD")["unit"] == "CAD"
    assert not _price("", 0, "Offer CAD 100 today", currency="USD")
    assert candidacy.lone_amount("Offer CAD $100 today") == "CAD $100"
    assert not candidacy.lone_amount("Offer CAD €100 today")
