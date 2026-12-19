"""A row priced above the ceiling he stated is not a candidate (node 2.669).

search-buy-laptop ES (2026-10-14): with «por menos de 1.800 euros», the turn twice offered three rows all above it
(2.229 €, 1.999 €, 2.949 €; then 1.899 €, 3.099 €, 2.539 €). Judged at `ceiling_fit` with a 3 % tolerance, on the
lowest amount the price states, in the same currency and unit; a row with no price stays.
"""
from __future__ import annotations

from search import ceiling_fit, row_fit

LAPTOP = "Búscame un MacBook Pro M5 por menos de 1.800 euros, nuevo o reacondicionado."
ABOVE = ["2.229 €", "1.999 €", "2.949 €", "1.899 €", "3.099 €", "2.539 €"]
WITHIN = ["1.663 €", "1.700 €", "1.599 €", "1.850 €", "1.663 € + 37 € envío", "Antes 2.199 € ahora 1.749 €", ""]


def _rows(prices):
    return [{"title": f"Apple MacBook Pro 14 M5 #{i}", "price": p} for i, p in enumerate(prices)]


def test_the_six_measured_rows_above_the_ceiling_are_off_and_the_rest_stay():
    on, off = row_fit.split(_rows(ABOVE + WITHIN), LAPTOP, ["MacBook Pro M5"])
    assert sorted(o["title"] for o in off) == sorted(r["title"] for r in _rows(ABOVE))
    assert [r["price"] for r in on] == WITHIN
    assert all("1,800 ceiling" in o["why"] for o in off)


def test_another_currency_or_unit_is_not_compared():
    ceil = ceiling_fit.asked_ceiling("under $1,900 a month")
    assert ceiling_fit.why_off({"price": "$2,080/mo"}, ceil)
    assert ceiling_fit.why_off({"price": "$2,080"}, ceil)                 # an unmarked rent is the month's
    assert not ceiling_fit.why_off({"price": "2.080 €"}, ceil)
    assert not ceiling_fit.why_off({"price": "$24,000/yr"}, ceil)
    night = ceiling_fit.asked_ceiling("a hotel under $300 a night")
    assert ceiling_fit.why_off({"price": "$350/night"}, night)
    assert not ceiling_fit.why_off({"price": "$1,138 total"}, night)      # the stay, not the night
    assert not ceiling_fit.why_off({"price": "$350"}, night)              # on a booking site, likely the stay


def test_a_range_is_judged_by_its_lowest_amount_and_no_ceiling_judges_nothing():
    ceil = ceiling_fit.asked_ceiling("under $1,900 a month")
    assert not ceiling_fit.why_off({"price": "$1,107 - $2,080"}, ceil)
    assert row_fit.split(_rows(ABOVE), "Búscame un MacBook Pro M5", [])[1] == []


def test_grouped_numbers_are_never_compared_by_their_last_group():
    from search import asked
    for sep in (" ", "\u00a0", "\u2009", "\u202f"):
        bound = "under " + "1" + sep + "100 EUR"
        ceiling = ceiling_fit.asked_ceiling(bound)
        assert asked.ceiling(bound) == ceiling["value"] == 1100
        assert ceiling_fit.why_off({"price": "1" + sep + "299,99 €"}, ceiling)
        assert not ceiling_fit.why_off({"price": "2" + sep + "99,99 €"}, ceiling)


def test_budget_uses_the_stored_price_in_both_display_languages(monkeypatch):
    from i18n import langs
    from widgets.results import clean

    ceiling = ceiling_fit.asked_ceiling("under 10 EUR")
    for language, decimal in (("en", "."), ("es", ",")):
        monkeypatch.setattr(langs, "current_code", lambda: language)
        for value, off in (("1.234", False), ("10.300", False), ("10.300000000000000001", True), ("12.345", True)):
            row = clean._clean_item({"title": "Product", "fact": {"value": value, "unit": "EUR"}}, stored=True)
            assert row["price"] == value.replace(".", decimal) + " EUR"
            assert bool(ceiling_fit.why_off(row, ceiling)) == off
            assert not ceiling_fit.why_off(row, ceiling_fit.asked_ceiling("under 10 USD"))


def test_the_five_percent_floor_uses_the_last_budget_currency_and_period():
    from search import category

    def rejected(request, label, unit, value="45"):
        row = {"title": "Sample", "price": label, "fact": {"value": value, "unit": unit}}
        return bool(category.why_off(row, category.asked_from(request)))

    for amount in ("45", "90"):
        assert not rejected("under 10000 JPY", amount + " CAD", "CAD", amount)
        assert rejected("under 10000 JPY", amount + " JPY", "JPY", amount)
    assert not rejected("under 10000 JPY", "45", "")
    assert not rejected("under 10000 JPY, now under 500 CAD", "45 CAD", "CAD")
    assert not rejected("under 10000 JPY per month", "45 JPY/year", "JPY")
    assert rejected("under 10000 JPY per month", "45 JPY/month", "JPY")
    assert not rejected("under 10000 JPY per night", "45 JPY", "JPY")
    assert not rejected("under 10000 JPY", "500 JPY", "JPY", "500")


def test_the_price_floor_compares_only_a_whole_legacy_quote_in_the_budget_unit():
    from search import category

    ask = category.asked_from("45 CAD, now under 10000 JPY per month", ["under 50000 CAD"])
    for label in ("45 CAD/month", "90 CAD", "45 JPY/year", "45 JPY + 1200 JPY", "from 2 people"):
        assert not category.why_off({"title": "Sample", "price": label}, ask)
    assert category.why_off({"title": "Sample", "price": "45 JPY/month"}, ask)


def test_legacy_price_codes_survive_both_budget_edges_and_periods():
    from search import category

    for request in ("under 100 EUR", "under 100 USD", "menos de 100 euros"):
        cap = ceiling_fit.asked_ceiling(request)
        for label in ("150 CAD", "CHF 150", "150"):
            assert not ceiling_fit.why_off({"price": label}, cap)
    cap = ceiling_fit.asked_ceiling("under 100 CAD per month")
    assert ceiling_fit.why_off({"price": "150 CAD/MONTH"}, cap)
    assert not ceiling_fit.why_off({"price": "150 CAD/YEAR"}, cap)
    assert not ceiling_fit.why_off({"price": "100 CAD/month"}, cap)
    ask = category.asked_from("under 100 CAD per month")
    assert category.why_off({"price": "4 CAD/MONTH"}, ask)
    for label in ("4 USD/month", "4 CAD/year", "4", "5 CAD/month"):
        assert not category.why_off({"price": label}, ask)
