"""Distinguish a candidate from a page that lists or discusses candidates.
The row needs its own datum or a way to act. A shared switchboard does not qualify.
Ranking leads and policy pages remain sources even if a snippet carries a price.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from i18n.quantities import CURRENCY_MARK, price_spans
from search import asked, result as _result

#: Path tokens of a page that LISTS or DISCUSSES things (an article, a ranking, a help page).
_LISTING_TOKENS = frozenset((
    "best", "mejores", "top", "ranking", "picks", "blog", "articulos", "articles", "article", "news",
    "noticias", "guia", "guide", "faq", "faqs", "contacto", "contact", "comparativa", "comparison", "review",
    "reviews", "opiniones",
))
#: Path tokens of a page that is never an offer: policy, legal, account.
_POLICY_TOKENS = frozenset((
    "privacidad", "privacy", "cookies", "legal", "terms", "terminos", "disclosures", "licenses", "login",
    "signin", "aviso",
))
#: A title that COUNTS a category: «10 mejores…», «The 6 Best…», «TOP 35…», «7 Cheapest…».
_COUNTED = re.compile(r"\b\d{1,3}\s+(?:best|top|cheapest|mejores|mejor|baratos|baratas|compañías|companias|empresas"
                      r"|opciones|options)\b|\btop\s*\d{1,3}\b", re.IGNORECASE)
#: A title that RANKS a category without a count: «The Best Computer Monitors…», «Los mejores…».
_RANKED = re.compile(r"^\s*(?:the\s+|los\s+|las\s+|el\s+|la\s+)?(?:best|mejores|mejor|cheapest|top)\b", re.IGNORECASE)


#: A monetary amount as sources write one: $1,299.99 · 199,99 € · €249 · USD 249 · 249 USD · £99 (V2-471). Its number
#: ENDS IN A DIGIT: a separator left dangling is a list ordinal, not part of an amount. V2-835 (search-buy-used-car
#: ES, 2026-11-02): a portal's snippet «44. € 32.990 · 02/2019» numbers its listings; «44.» took the «€» that belongs
#: to the price after it, the row was priced «44. €» and rejected as «below what a whole vehicle costs».
# Capture the entire numeric span, even malformed grouping. Only asked.quote can validate it.
_NUM, _UNIT = asked.NUMBER_SPAN, CURRENCY_MARK
_AMOUNT_RE = re.compile(rf"(?<![\w.,])[+−-]?(?:{_UNIT}\s*[+−-]?{_NUM}(?:\s*{_UNIT})?|{_NUM}\s*{_UNIT})(?!\w)", re.I)


#: A phone number as a business WRITES it in a title or a snippet, by SHAPE — never «nine to fourteen digits», which
#: is the trap V2-321 paid for (a date read as a phone). Spanish: nine digits starting 6/7/8/9, in pairs or threes
#: («622 65 44 32», «910 27 72 81», «+34 630 443 211»). US: «(415) 724-7083», «415-724-7083», «+1 415 906 2456».
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+34[\s.-]?)?[6789]\d{2}[\s.-]?\d{2}[\s.-]?\d{2}[\s.-]?\d{2}(?!\d)"
    r"|(?<!\d)(?:\+1[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?!\d)")


def lone_phone(text: str) -> str:
    """The ONE phone `text` names, or "" when it names none — or several (a directory line is not one business)."""
    hits = [" ".join(h.split()) for h in _PHONE_RE.findall(str(text or ""))]
    return hits[0][:24] if len(hits) == 1 else ""


def has_amount(text: str) -> bool:
    return any(price_spans(_AMOUNT_RE, str(text or "")))


def lone_amount(text: str, *, structured=False, source_code="", currency="") -> str:
    """Only one unambiguous amount. A bare number requires a dedicated price field, never free text."""
    raw = str(text or "")
    if not structured:
        hits = price_spans(_AMOUNT_RE, raw, currency)
        if not (m := next(hits, None)) or next(hits, None):
            return ""
        left, right = raw[:m.start()].rstrip(), raw[m.end():].lstrip()
        joined = any(c.isdecimal() or c in "+-−–—…/’'~±$€£" for c in left[-1:] + right[:1])
        raw = "" if joined or left.endswith("..") or right.startswith("..") else m.group()
    # Undeclared prose can contain long identifiers. A dedicated field or known convention is explicit.
    if not (structured or source_code) and sum(c.isdigit() for c in raw) > 15:
        return ""
    return raw if asked.quote(raw, source_code, currency) else ""


def _digits(v) -> str:
    return re.sub(r"\D", "", str(v or ""))[-9:]


def _is_phone(label: str) -> bool:
    lab = label.strip().lower()
    return lab.startswith("tel") or lab.startswith("phone")


def _path_tokens(url: str) -> set[str]:
    try:
        path = urlparse(str(url or "")).path.lower()
    except ValueError:
        return set()
    return {t for t in re.split(r"[/\-_.]+", path) if t}


def _shared_phones(rows: list[dict]) -> set[str]:
    """Phones that appear under two or more different titles in this batch (plus what the sheet holds)."""
    seen: dict[str, set[str]] = {}
    for r in rows:
        for f in (r.get("facts") or []):
            if isinstance(f, dict) and _is_phone(str(f.get("label") or "")):
                d = _digits(f.get("value"))
                if len(d) >= 6:
                    seen.setdefault(d, set()).add(str(r.get("title") or "").strip().lower())
    return {d for d, titles in seen.items() if len(titles) > 1}


def _has_datum(row: dict, shared: set[str]) -> bool:
    if row.get("price") or row.get("score") or row.get("parts") or row.get("lines"):
        return True
    for f in (row.get("facts") or []):
        if not isinstance(f, dict):
            continue
        label = str(f.get("label") or "")
        if _result.is_origin_label(label):
            continue
        if _is_phone(label) and _digits(f.get("value")) in shared:
            continue
        if str(f.get("value") or "").strip():
            return True
    return False


def _is_web_lead(row: dict) -> bool:
    """A web-search lead: its origin, read through the language packs (`search.result.origin_of`), is `web`."""
    return _result.origin_of(row) == "web"


def why_a_page(row: dict, shared: set[str] = frozenset()) -> str:
    """The reason this row is a PAGE and not a candidate, or "" when it is a candidate."""
    title = str(row.get("title") or "")
    tokens = _path_tokens(row.get("url") or "")
    if tokens & _POLICY_TOKENS:
        return "a policy or account page, never an offer"
    counted = bool(_COUNTED.search(title))
    if counted and _is_web_lead(row):
        return "a ranking article (its title counts the category)"
    if _has_datum(row, shared):
        return ""
    if counted or _RANKED.search(title):
        return "a ranking article (its title ranks the category), no datum of one candidate"
    if tokens & _LISTING_TOKENS:
        return "an article, ranking or help page (its url), no datum of one candidate"
    return ""


def split(items: list[dict], prior: list[dict] | None = None) -> tuple[list[dict], list[dict]]:
    """(candidates, pages). `pages` carry `why`; `prior` is what the sheet already holds (for shared phones)."""
    shared = _shared_phones(list(prior or []) + list(items or []))
    keep, pages = [], []
    for it in items or []:
        why = why_a_page(it, shared)
        if why:
            pages.append({"title": it.get("title", ""), "url": it.get("url", ""), "why": why})
        else:
            keep.append(it)
    return keep, pages


def as_sources(pages: list[dict]) -> list[dict]:
    """The pages, in the Sources tab's shape: still one click away, no longer counted as results."""
    return [{"name": p["title"], "url": p.get("url") or "", "status": "ok", "detail": "page, not a candidate: "
             + p["why"]} for p in pages]


def note_for_worker(pages: list[dict], kept: int) -> str:
    if not pages:
        return ""
    head = (f"{len(pages)} row(s) are PAGES, not candidates — moved to the Sources tab: "
            + "; ".join(f"«{p['title'][:50]}» ({p['why']})" for p in pages[:4]))
    tail = (" Open them and present the entries they list, each with its own price/rating/phone."
            if kept else " The sheet has NO candidate yet: say so, and open those pages for real entries.")
    return head + "." + tail


def unshown_criteria(items: list[dict], criteria: dict) -> list[str]:
    """The hard criteria when NO candidate carries any datum at all: nothing on the sheet can show them met.

    Structural on purpose: whether a «Rating» fact answers «best-rated» is the model's reading; that the rows
    carry NOTHING but a name and a link is a fact, and presenting them as meeting a criterion is the lie."""
    crit = [str(c) for c in ((criteria or {}).get("hard") or []) + ((criteria or {}).get("quality_bar") or [])]
    if not crit or not items:
        return []
    shared = _shared_phones(items)
    if any(_has_datum(i, shared) for i in items):
        return []
    return crit[:6]
