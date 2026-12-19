"""Read request bounds, hard criteria and exact prices. Only the request may use multipliers.
A missing criterion rejects nothing. The source of a price may declare its number convention.
"""
from __future__ import annotations

import re
import unicodedata

from babel.numbers import get_currency_symbol, list_currencies

from search.category_words import NOT_A_SUBJECT, NOT_A_SUBJECT_SIGLA
from search.soft_zone import is_zone


def norm(text) -> str:
    """Lowercase, accent-free, single-spaced — the form every matcher of this family reads."""
    s = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).split())


NUMBER_SPAN = r"(?>\d(?:[\d.,\s]*\d)?)"  # Never backtrack to a prefix if the full number fails.
CODES = list_currencies()
ISO = "(?:" + "|".join(sorted(CODES)) + ")"
PRICE_UNIT = r"(?:[$€£]|USD|EUR|GBP)"
# One grouping separator, always in triples. A decimal separator must differ from it.
_NUMBER = (r"(?P<whole>[1-9]\d{0,2}(?P<sep>[., \u00a0\u2009\u202f])\d{3}(?:(?P=sep)\d{3})*|\d+)"
           r"(?:(?!(?P=sep))[.,](?P<fraction>\d{1,2}))?")


def _amount_match(raw):
    return re.fullmatch(rf"(?:(?P<unit>{PRICE_UNIT})\s*)?{_NUMBER}\s*(?P<scale>mil|k|thousand)?(?(unit)|{PRICE_UNIT}?)",
                        raw, re.I)


def currency_unit(*marks):
    """Combine the declared and printed units only when they agree. A symbol alone can be ambiguous."""
    codes = {m.upper() for m in marks if m and m.upper() in CODES}
    symbols = {m for m in marks if len(m) == 1 and unicodedata.category(m) == "Sc"}
    if len(codes) > 1 or len(symbols) > 1:
        return None
    code, symbol = next(iter(codes), ""), next(iter(symbols), "")
    if code and symbol and symbol not in get_currency_symbol(code, locale="en"):
        return None
    return code or {"€": "EUR", "£": "GBP"}.get(symbol, symbol)


def quote(text, source_code="", currency=""):
    """Read the whole amount, keeping the source convention separate from the currency."""
    from i18n import quantities
    raw = str(text).strip()
    declared = str(currency or "").strip().upper()
    code = raw[:3].upper() if raw[:3].upper() in CODES else raw[-3:].upper()
    if code in CODES:
        raw = (raw[3:] if raw.upper().startswith(code) else raw[:-3]).strip()
    else:
        code = ""
    if (code or declared) and raw and unicodedata.category(raw[0]) == "Sc":
        symbol, raw = raw[0], raw[1:].strip()
    elif (code or declared) and raw and unicodedata.category(raw[-1]) == "Sc":
        symbol, raw = raw[-1], raw[:-1].strip()
    else:
        symbol = ""
    if source_code and isinstance(source_code, str):
        m = re.fullmatch(rf"(?P<sign>[+−-]?)(?:(?P<unit>{PRICE_UNIT})\s*)?(?P<n>[+−-]?{NUMBER_SPAN})\s*(?(unit)|{PRICE_UNIT}?)", raw, re.I)
        if not m:
            return None
        try:
            number = m["sign"] + m["n"]
            value = quantities.canonical(number if source_code == "canonical" else quantities.parse(number, source_code))
        except ValueError:
            return None
    else:
        m = _amount_match(raw)
        if not m or m["scale"] or any(c.isdigit() and not c.isascii() for c in raw):
            return None
        whole = m["whole"].replace(m["sep"] or " ", "").lstrip("0") or "0"
        value = quantities.canonical(whole + ("." + m["fraction"] if m["fraction"] else ""))
    unit = "".join(c for c in raw if c.isalpha() or c in "$€£").upper()
    resolved = currency_unit(declared, code, symbol, unit)
    return {"unit": resolved, "value": value} if resolved is not None else None


def amount(text, *, quote=False) -> float | None:
    """Parse the complete number. Multipliers belong to request bounds, never quoted prices."""
    m = _amount_match(str(text).strip())
    if not m or (quote and m["scale"]):
        return None
    number = m["whole"].replace(m["sep"] or " ", "") + "." + (m["fraction"] or "")
    return float(number) * (1000 if m["scale"] else 1) if len(number) <= 16 else None  # 15 published digits plus the point


_CUR = r"(?:€|\$|£|euros?|eur|usd|dolares|dollars|bucks|libras|pounds)"
_BOUND = r"(?:hasta|menos de|no pase de|no supere|por debajo de|maximo|max|under|below|less than|up to|no more than)"
_UNIT_AFTER = re.compile(r"^\s*(?:mil\b|k\b)?\s*(?:millas|miles|mi\b|km|kilometros|kms|pulgadas|inch|cc|cv|hp)", re.I)


def ceiling(text) -> float | None:
    """The price ceiling the request states («que no pase de 12 mil euros», «under $14,000»), or None. A number
    followed by a distance/size unit («60k miles») is never a price."""
    t = norm(text)
    n = rf"({NUMBER_SPAN}(?:\s*(?:mil|k)\b)?)"
    for m in re.finditer(rf"{_CUR}\s?{n}|{n}\s?{_CUR}|{_BOUND}\s+(?:de\s+)?{n}", t):
        num = next(g for g in m.groups() if g)
        if _UNIT_AFTER.match(t[m.end():]) and not re.search(_CUR, m.group(0)):
            continue
        v = amount(num)
        if v and v >= 5:
            return v
    return None


#: A capitalised run of words that is not the sentence's first word: «Rosalía», «Bad Bunny», «Ford Focus».
#: Titlecase only: an all-caps token («SUV», «TDI», «4K») is a spec or a category, never the subject. A word right
#: after an opening «¿»/«¡» starts a sentence: «¿Los tienes?» named the subject «los».
_CAPS = re.compile(r"(?<![.!?¿¡]\s)(?<![¿¡])\b([A-ZÁÉÍÓÚÑ][a-záéíóúñü][\wáéíóúñü&'-]*(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñü][\wáéíóúñü&'-]*)*)")
#: What precedes a PLACE, not a subject: «en Madrid», «in Miami», «cerca de Sevilla».
#: An article may stand between: «in the Mission», «por el Carmen» (search-rent-apartment, 2026-10-14) — never after
#: «to/from», where «tickets to the Weeknd» names an artist.
_PLACE_BEFORE = re.compile(r"(?:\b(?:en|in|at|near|cerca de|around|por)\s+(?:(?:el|la|los|las|the)\s+)?"
                           r"|\b(?:desde|from|to)\s+)$", re.I)


#: Both ends of a ROUTE are places: «de Madrid a Londres», «from Boston to Denver». His words now reach every errand's
#: sheet, and a flight row says «MAD → LHR», not «Madrid».
_ROUTE = re.compile(r"\b(?:de|desde|from)\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñü-]*(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñü-]*)*"
                    r"\s+(?:a|al|hasta|to)\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñü-]*(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñü-]*)*")


#: An all-caps token of two to four letters offered as an ALTERNATIVE to a name: «Samsung o LG», «Dell or HP».
_SIGLA_OFFERED = re.compile(r"(?:,|\b(?:o|or|y|and|u))\s+([A-Z]{2,4})\b(?![\w-])")


def subjects(text) -> list[str]:
    """The proper names the request asks ABOUT — the subject a candidate must name. Places are left out (a ticket
    row says «Movistar Arena», not «Madrid»; a route's two ends), and so are months, days and greetings. Empty when
    nothing is named."""
    raw = " ".join(str(text or "").split())
    routes = [r.span() for r in _ROUTE.finditer(raw)]
    out: list[str] = []
    for m in _CAPS.finditer(raw):
        if m.start() == 0 or _PLACE_BEFORE.search(raw[:m.start()]) or any(a <= m.start() < b for a, b in routes):
            continue
        if is_zone(raw, m.start(), m.end()):
            continue                       # «zona: Ruzafa», «si puedes, por Ruzafa o el centro»: a zone, at most a hint
        words = [w for w in norm(m.group(1)).split() if w not in NOT_A_SUBJECT and len(w) >= 3]
        if words and words[0] != "i":
            out.append(" ".join(words))
    if out:
        # A sigla he OFFERED beside a name is one of the alternatives, not a spec: «Samsung o LG», «Dell or HP»,
        # «Honda, Yamaha o KTM». Only beside a found name — alone, «un SUV» or «una TV» names a category.
        for m in _SIGLA_OFFERED.finditer(raw):
            tok = norm(m.group(1))
            if tok not in NOT_A_SUBJECT_SIGLA and tok not in out:
                out.append(tok)
    return out


def declared(names, own) -> list[str]:
    """The subjects a brief DECLARED (`criteria.subjects`, written by the research brief from his request), kept only
    when his own words name them too — accent- and case-free, so «rosalía» typed or transcribed lowercase still names
    «Rosalía». Audit V2-783 P0-1: the subject is a datum, never read from the capitals of a sentence (lowercase STT
    gave no subject; a relay's «Drop» or a hotel named in a DESCARTAR list became one)."""
    said = f" {norm(own)} "
    out: list[str] = []
    for n in names or ():
        s = norm(n)
        if s and len(s) >= 2 and f" {s} " in said and s not in out:
            out.append(s)
    return out


_INCH = r"(?:\"|''|”|pulgadas|inch(?:es)?|in\b|-inch)"


def size_inches(text) -> int | None:
    """A screen-style size the text states («27"», «27 pulgadas», «27-inch»), or None."""
    m = re.search(rf"\b(\d{{2}}(?:[.,]\d)?)\s?{_INCH}", str(text or ""), re.I)
    return int(float(m.group(1).replace(",", "."))) if m else None


_4K = re.compile(r"\b(4k|uhd|ultra hd|2160p|3840\s?x\s?2160)\b", re.I)
_NOT_4K = re.compile(r"\b(1080p|full hd|fhd|1920\s?x\s?1080|1440p|qhd|wqhd|2k|2560\s?x\s?1440|720p|hd ready|"
                     r"1366\s?x\s?768)\b", re.I)


def wants_4k(text) -> bool:
    return bool(_4K.search(str(text or "")))


def states_lower_than_4k(text) -> bool:
    """True when the row SAYS a resolution below 4K (and does not also say 4K)."""
    t = str(text or "")
    return bool(_NOT_4K.search(t)) and not _4K.search(t)


_NEG = re.compile(r"\b(?:no|sin|ni|nada de|not|no more|without|ignore|excluding|except|exclude|nothing)\s+"
                  r"([a-z][a-z/-]{3,})", re.I)
#: Words that follow a negation and are never the thing excluded («no me sirve», «no pase de», «not more than»).
_STOP = frozenset((
    "pase", "supere", "sirve", "quiero", "busques", "pongas", "hace", "falta", "tengo", "tiene", "importa", "sea",
    "seas", "muy", "tan", "demasiado", "solo", "mucho", "mas", "menos", "esta", "este", "esos", "esas", "estos",
    "eso", "the", "that", "more", "than", "much", "many", "only", "just", "need", "want", "those", "these",
    "such", "have", "worry", "bother", "sure", "older", "newer", "over", "less", "really", "quite", "even", "any",
    "puedo", "puedes", "hay", "vale", "gracias", "thanks", "problem", "rush", "prisa", "longer",
))


def without_negated(text) -> str:
    """`text` with every negated noun taken out («busco hotel, no hostales» → «busco hotel, »): what he ASKED for."""
    return _NEG.sub(" ", norm(text))


def exclusions(text) -> list[str]:
    """The nouns a correction rules out: «nada de maquetas de trenes ni recambios» → maquetas, recambios;
    «ignore parts/accessories» → parts, accessories. Accent-free, as written."""
    out: list[str] = []
    for m in _NEG.finditer(norm(text)):
        for w in re.split(r"[/-]", m.group(1)):
            if len(w) >= 4 and w not in _STOP and w not in out:
                out.append(w)
    return out
