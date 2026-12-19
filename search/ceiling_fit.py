"""Compare like currencies and periods against the last stated price ceiling, with tolerance.
Structured prices carry exact decimal values. Only legacy labels need the lowest plausible amount.
A nightly cap cannot judge an unmarked stay total. Unknown prices remain on the sheet.
"""
from __future__ import annotations

from decimal import Decimal
import logging
import re

from i18n.quantities import CURRENCY_CODE, CURRENCY_MARK, CURRENCY_SYMBOL, bound_marks, currency_unit
from search import asked as _asked

TOLERANCE = 0.03
CEILING_SHARE = Decimal("0.05")
_NUM = rf"(?P<n>{_asked.NUMBER_SPAN}(?:\s*(?:mil|k)\b)?)"
_CUR = rf"(?:{CURRENCY_MARK}|(?:euros?|dolares|dollars|bucks|libras|pounds)\b)"
_BOUND = (r"(?<![a-z])(?:por menos de|menos de|no mas de|no pase de|no supere|que no pase de|por debajo de|como mucho|"
          r"como maximo|maximo(?: de)?|max\.?|tope de|presupuesto de|hasta|under|below|less than|up to|no more than|"
          r"at most|maximum(?: of)?|budget of|budget is|cap of|<|<=|≤)")
_STATED = re.compile(rf"{_BOUND}\s*(?:de\s+)?(?:(?P<c1>{_CUR})\s?)?{_NUM}(?:\s?(?P<c2>{_CUR}))?", re.I)
_BETWEEN = re.compile(rf"\b(?:entre|between)\s+(?:{_CUR}\s?)?{_asked.NUMBER_SPAN}\s?(?:{_CUR})?\s+(?:y|and|-)\s+"
                      rf"(?:(?P<c1>{_CUR})\s?)?{_NUM}(?:\s?(?P<c2>{_CUR}))?", re.I)
_ABOVE = re.compile(rf"(?<![a-z])(?:por encima de|se pasan? de|pasan? de|superan?|above|over|more than|mas de|exceeds?)\s+"
                    rf"(?:(?P<c1>{_CUR})\s?)?{_NUM}(?:\s?(?P<c2>{_CUR}))?", re.I)
_REFUSED = re.compile(r"\bno (?:me )?(?:sirven?|valen?|interesan?)\b|demasiado caros?|\btoo (?:expensive|much)\b|"
                      r"out of (?:my )?budget|fuera de(?:l| mi)? presupuesto|don'?t work|\bno good\b|\bdescarta\w*|\bdiscard\w*")
#: A bare number followed by a noun counts that noun («50.000 km», «27 pulgadas», «100 reviews»): not a price. Only
#: the connectors a price is followed by («hasta 1.200 al mes», «under 1,900 a month», «1.800, no me sirven») pass.
_QTY_AFTER = re.compile(r"^\s*(?:[\"%”'x]|(?!(?:y|e|o|u|and|or|no|ni|al|a|en|el|la|por|per|each|cada|the|que|pero|"
                        r"but|con|with|for|para|de|del|mensuales?|monthly|tops)\b)[a-z])")
_PER = re.compile(r"(?:\b(?:al|a|por|per|each|cada|every)\s+|/\s*)(?P<u>mes|month|mo|noche|night|nt|semana|week|wk|"
                  r"dia|day|persona|person|pax|ano|year|yr)\b|\b(?P<t>total|en total|in total)\b")
_UNITS = {"mes": "month", "month": "month", "mo": "month", "noche": "night", "night": "night", "nt": "night",
          "semana": "week", "week": "week", "wk": "week", "dia": "day", "day": "day", "persona": "person",
          "person": "person", "pax": "person", "ano": "year", "year": "year", "yr": "year"}


def _currency(text: str, *, prose=False) -> str | None:
    # Many ISO codes are ordinary words. Only price fields and the marks adjoining a bound admit all codes.
    codes = _asked.PRICE_UNIT.lower() + r"(?![a-z])" if prose else CURRENCY_CODE
    tokens = re.findall(rf"{CURRENCY_SYMBOL}|(?<![a-z]){codes}|\b(?:euros?|libras|pounds|dolares|dollars|bucks)\b", text, re.I)
    return currency_unit(*(t if len(t) <= 3 else "EUR" if t.startswith("euro") else "GBP"
                           if t.startswith(("libra", "pound")) else "$" for t in map(str.lower, tokens)))


def _unit(text: str) -> str:
    """The unit a price is stated in («a month», «/noche», «total»), "" when none."""
    m = _PER.search(text[:24])
    if not m:
        return ""
    return "total" if m.group("t") else _UNITS.get(m.group("u"), "")


def _read(m: re.Match, text: str) -> dict | None:
    """The ceiling one match states, or None when the number is not a price."""
    tail = text[m.end():].lower().lstrip()
    cur = bound_marks(m["c1"], m["c2"], continues=tail[:1].isalpha() and not _PER.match(tail))
    if not cur and _QTY_AFTER.match(tail):
        return None
    value = _asked.amount(m.group("n"))
    if not value or (not cur and value < 100):
        return None
    currency = _currency(cur)
    return {"value": value, "currency": currency, "unit": _unit(tail)} if currency is not None else None


def _stated(text: str) -> dict | None:
    """The LAST ceiling `text` states, or None."""
    t = _asked.norm(text, keep_case=True)
    found: list[tuple[int, dict]] = []
    for rx in (_STATED, _BETWEEN):
        found += [(m.start(), c) for m in rx.finditer(t) if (c := _read(m, t))]
    if _REFUSED.search(t.lower()):
        found += [(m.start(), c) for m in _ABOVE.finditer(t) if (c := _read(m, t))]
    if not found:
        return None
    ceiling = max(found, key=lambda x: x[0])[1]
    if not ceiling["currency"]:
        ceiling["currency"] = _currency(t, prose=True)
    return ceiling if ceiling["currency"] is not None else None


def asked_ceiling(asked: str = "", context=()) -> dict | None:
    """{"value", "currency", "unit"} of the price ceiling he stated (his words first), or None."""
    own = _stated(asked)
    if own:
        return own
    for text in context or ():
        got = _stated(str(text or ""))
        if got:
            return got
    return None


def _row_amounts(price: str, ceiling: float) -> list[float]:
    """Every amount a price field states, minus the small ones (instalments, percentages)."""
    out = []
    for m in re.finditer(_NUM, price):
        if price[m.end():m.end() + 1] == "%":
            continue
        v = _asked.amount(m.group(0))
        if v and v >= ceiling * float(CEILING_SHARE):
            out.append(v)
    return out


def comparable_amount(row: dict, ceiling: dict | None, *, floor=False) -> Decimal | None:
    """Use one currency and billing period check for both edges of a budget."""
    original = _asked.norm(row.get("price"), keep_case=True)  # Extended ISO codes require their case.
    price = original.lower()
    unit = _unit(price)  # A fact's period is its observation date, not its billing interval.
    fact = row.get("fact")
    if floor and not isinstance(fact, dict):
        # A low instalment or an incidental count cannot stand in for the whole offer.
        fact = _asked.quote(_PER.split(price, 1)[0] if unit else price)
    if isinstance(fact, dict) and "value" in fact:
        from i18n.quantities import canonical
        try:
            amount = Decimal(canonical(fact["value"]))
        except ValueError:
            logging.getLogger(__name__).debug("Ignoring malformed structured price in budget comparison")
            return None
        cur = fact.get("unit")
    elif floor or not ceiling:
        return None
    else:
        cur = _currency(original)
        amounts = _row_amounts(price, ceiling["value"])
        if not amounts:
            return None
        amount = Decimal(str(min(amounts)))
    if cur is None or (ceiling and ceiling["currency"] and cur != ceiling["currency"]):
        return None
    want = ceiling["unit"] if ceiling else ""
    if want and (unit != want if unit else want == "night"):
        return None
    return amount if amount > 0 else None


def why_off(row: dict, ceiling: dict | None) -> str:
    """Why this row's price breaks the ceiling, or "" when it does not (or cannot be compared)."""
    amount = comparable_amount(row, ceiling) if ceiling else None
    if not amount or amount <= Decimal(str(ceiling["value"])) * (1 + Decimal(str(TOLERANCE))):
        return ""
    return f"priced {str(row.get('price') or '').strip()[:40]}, above the {ceiling['value']:,.0f} ceiling he set"


def split(on: list[dict], off: list[dict], asked: str = "", context=()):
    """The (on, off) of the gates before, with the rows priced above his ceiling moved to `off` (with `why`)."""
    ceiling = asked_ceiling(asked, context)
    if not ceiling:
        return on, off
    keep, out = [], list(off)
    for it in on:
        why = why_off(it, ceiling)
        if why:
            out.append({"title": it.get("title", ""), "url": it.get("url", ""), "why": why[:200]})
        else:
            keep.append(it)
    return keep, out
