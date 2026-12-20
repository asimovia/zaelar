"""One search service for the turn, workers and sheet. `find` is blocking, so async callers use a thread.
Each route returns a SearchResult with candidates, pages, sources and unmet criteria. Failure is data.
Search keeps host dependencies behind hooks. Price evidence uses the original amount, convention
and currency independently of the label shown by a particular reader.
"""
from __future__ import annotations

import time

from . import candidacy as _candidacy
from . import criteria as _criteria
from . import hooks as _hooks
from .result import (BRAIN_WORKER, BROWSER, IMAGES, INLINE_FACT, LISTING, LOCAL_SERVICE, MODULES,  # noqa: F401
                     Candidate, Page, SearchResult, Source, candidate_from_row)
from .route import Route, search_route  # noqa: F401
from .media import find_media  # noqa: F401 — the media door (V2-860): what can be PLAYED, apart from `find()`

__all__ = ["find", "rows_from_web", "find_media", "search_route", "Route", "SearchResult", "Candidate", "Page", "Source", "MODULES",
           "INLINE_FACT", "LISTING", "LOCAL_SERVICE", "IMAGES", "BROWSER", "BRAIN_WORKER"]

#: How many leads a fact search keeps as candidates (the top of the chain's results), and how many a hunt reads.
_FACT_K = 5
_LEADS_K = 10


def _criteria_of(request: str, route: Route) -> dict:
    return {"hard": _criteria.hard_criteria(request), "fields": list(route.fields),
            "n_final": route.breadth.get("n_final")}       # None = he named no number: undeclared (V2-840 H1)


def rows_from_web(res: dict, origin: str = "web") -> list[dict]:
    """The chain's `{title, snippet, url}` rows → sheet-shaped rows, with the ONE amount a title or snippet names
    as the price (V2-471: several amounts is ambiguity, nothing is guessed)."""
    rows = []
    for index, r in enumerate((res or {}).get("results") or []):
        if not isinstance(r, dict):
            continue
        title, snippet = str(r.get("title") or ""), str(r.get("snippet") or "")
        if not title.strip():
            continue
        # A preview can split a number or hide a competing quote. Decide before any display formatting.
        code = r.get("source_code") or res.get("source_code")
        currency = r.get("currency") or res.get("currency")
        p = _candidacy.lone_amount(f"{title} · {snippet}", source_code=code, currency=currency)
        row = {"title": " ".join(title.split()), "subtitle": " ".join(snippet.split()), "source_index": index,
               "url": str(r.get("url") or "").strip(), "origin": origin}
        if p:
            row["price"] = p
            if currency:
                row["currency"] = currency
            if code:
                row["source_code"] = code
        if tel := _candidacy.lone_phone(title) or _candidacy.lone_phone(snippet):
            row["phone"] = tel
        rows.append(row)
    return rows


def _split(rows: list[dict], origin: str) -> tuple[list[Candidate], list[Page]]:
    keep, pages = _candidacy.split(rows)
    cands = [candidate_from_row(r, origin=r.get("origin") or origin) for r in keep]
    return cands, [Page(p["title"], p.get("url", ""), p["why"]) for p in pages]


def _web_search(request: str, k: int, out: SearchResult, mode: str) -> None:
    from . import web as _web
    res = _web.search(request, k=max(1, k), mode=mode)
    out.raw = res
    out.provider = str(res.get("source") or "")
    out.failure = res.get("failure")
    if mode == "answer":
        out.answer = str(res.get("answer") or "")
        out.repeated = res.get("repeated")
    out.web_rows = rows_from_web(res)
    out.candidates, out.pages = _split(out.web_rows, "web")
    out.sources.append(Source(name=f"web search ({out.provider})", status="ok" if res.get("results") or out.answer
                              else ("error" if out.failure else "empty"), found=len(res.get("results") or []),
                              note=str((out.failure or {}).get("detail") or "")[:160]))


def _listing(request: str, k: int, out: SearchResult, *, price_max, price_min, condition, countries, deadline_s,
             market: str = "") -> None:
    from . import listing as _listing
    q = _listing.ListingQuery(text=request, countries=tuple(countries or ()), price_max=price_max, price_min=price_min,
                              condition=str(condition or ""), limit=max(k, 20), deadline_s=float(deadline_s or 0.0),
                              market=str(market or ""))
    res = _listing.search(q)
    rows = []
    for it in res.get("items") or []:
        attrs = it.get("attributes") or {}
        rows.append({"title": it.get("title", ""), "url": it.get("url", ""), "image": it.get("image", ""),
                     "price": (it.get("original_price") or it["price"]) if it.get("price") is not None else "",
                     "currency": it.get("original_currency") or it.get("currency"), "source_code": it.get("source_code", ""),
                     "subtitle": " · ".join(str(b) for b in (it.get("location"), it.get("source")) if b),
                     "facts": [{"label": str(a), "value": str(v)} for a, v in list(attrs.items())[:6] if str(v).strip()],
                     "origin": "listing"})
    out.provider = "listing ladder" + (" (cached)" if res.get("cached") else "")
    out.candidates, out.pages = _split(rows, "listing")
    for s in res.get("sources") or []:
        out.sources.append(Source(name=f"{s.get('tier', '?')}: {s.get('target', '')}".strip(": "),
                                  status=str(s.get("status") or "ok"), note=str(s.get("note") or "")[:160],
                                  found=s.get("kept", s.get("n"))))
    if res.get("needs_browser"):
        out.needs = BROWSER
        out.sources.append(Source(name="listing ladder", status="empty", note=str(res.get("reason") or "")[:200]))


def _local(request: str, k: int, out: SearchResult, near: str) -> None:
    """A local service: the lead chain FIRST, the places directory only when it found nobody. Blind bench on twelve
    ES/US local requests (2026-11-03, «businesses he can contact»): the lead chain (Perplexity) 7.3 of 10, Foursquare
    2.2 with his words and 4.0 with a model-shaped query — its matches run off a modifier (spas for «same-day»)."""
    # A word in the subject may also be a town. Keep the explicit location even when its spelling occurs there.
    near = " ".join((near or "").split())
    _web_search(f"{request} {near}".strip(), max(k, _LEADS_K), out, mode="results")
    if out.candidates:
        return
    from .providers import foursquare as _fsq, keys as _keys
    if _keys.present("foursquare"):
        try:
            rows = _fsq.places(request, near=near, k=k)
            if rows:
                out.provider = "foursquare"
                out.failure = None
                out.candidates = [Candidate(title=r["title"], url=r.get("url", ""), subtitle=r.get("subtitle", ""),
                                            phone=r.get("phone", ""), rating=r.get("rating", ""),
                                            availability=r.get("availability", ""), origin="local") for r in rows]
                out.sources.append(Source(name="foursquare places", status="ok", found=len(rows)))
                return
            out.sources.append(Source(name="foursquare places", status="empty", found=0))
        except Exception as e:  # noqa: BLE001 — a dead directory leaves the lead chain's verdict standing
            out.sources.append(Source(name="foursquare places", status="error", note=str(e)[:160]))


def _images(request: str, k: int, out: SearchResult) -> None:
    from . import browser as _browser
    try:
        res = _browser.images_sync(request, k=max(k, 6))
    except Exception as e:  # noqa: BLE001 — no warm Chromium (a standalone process): an honest empty result
        out.failure = {"kind": "unavailable", "detail": str(e)[:200]}
        out.sources.append(Source(name="image indexes", status="error", note=str(e)[:160]))
        return
    out.provider = str(res.get("source") or "")
    for it in (res.get("items") or [])[:k]:
        if not isinstance(it, dict):
            continue
        out.candidates.append(Candidate(title=str(it.get("title") or it.get("page_title") or request)[:160],
                                        url=str(it.get("page") or it.get("page_url") or it.get("url") or ""),
                                        image=str(it.get("url") or it.get("image") or ""), origin="images",
                                        subtitle=str(it.get("site") or it.get("source") or "")))
    if res.get("blocked"):
        out.failure = {"kind": "captcha", "detail": f"{res.get('degraded_from') or out.provider}: blocked"}
    out.sources.append(Source(name=f"image index ({out.provider})", status="blocked" if res.get("blocked") else "ok",
                              found=len(out.candidates)))


def find(request: str, *, route: str | Route | None = None, k: int = 8, price_max=None, price_min=None,
         condition: str = "", countries=(), near: str = "", deadline_s: float = 0.0,
         proposal: str = "", verdicts: dict | None = None, judge=None, named_site: bool = False,
         market: str = "") -> SearchResult:
    """The service's one door. See the package docstring. Never raises. `market`: the country and category words an
    errand's brief declared (V2-840 H3); discovery carries them, the route is still judged on his words alone."""
    t0 = time.monotonic()
    text = " ".join(str(request or "").split())
    if isinstance(route, Route):
        rt = route
    elif isinstance(route, str) and route in MODULES:
        rt = search_route(text, proposal=proposal, verdicts={**(verdicts or {}), "search_module": (route, 1.0)},
                          named_site=named_site)
    else:
        rt = search_route(text, proposal=proposal, verdicts=verdicts, judge=judge, named_site=named_site)
    out = SearchResult(query=text, route=rt.module, criteria=_criteria_of(text, rt))
    if not text:
        out.failure = {"kind": "empty", "detail": "empty request"}
        return out
    try:
        if rt.module == INLINE_FACT:
            _web_search(text, max(k, _FACT_K), out, mode="answer")
        elif rt.module == LISTING:
            _listing(text, k, out, price_max=price_max, price_min=price_min, condition=condition,
                     countries=countries, deadline_s=deadline_s, market=market)
        elif rt.module == LOCAL_SERVICE:
            _local(text, k, out, near)
        elif rt.module == IMAGES:
            _images(text, k, out)
        else:
            out.needs = rt.module          # browser · brain_worker: the caller commissions it
    except Exception as e:  # noqa: BLE001 — the service answers with a failure, it never takes the caller down
        out.failure = {"kind": "error", "detail": f"{type(e).__name__}: {str(e)[:160]}"}
    rows = [c.to_row() for c in out.candidates]
    out.unshown = _candidacy.unshown_criteria(rows, {"hard": out.criteria.get("hard") or []}) if rows else []
    out.took_ms = int((time.monotonic() - t0) * 1000)
    _hooks.note("search", "🧭 servicio de búsqueda", role="system", text=text[:160],
                extra={"route": rt.module, "why": rt.why, "provider": out.provider, "n": len(out.candidates),
                       "pages": len(out.pages), "needs": out.needs, "ms": out.took_ms,
                       **({"failure": out.failure} if out.failure else {})})
    return out
