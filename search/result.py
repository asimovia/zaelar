"""search/result.py — the ONE shape every search door returns (V2-782 T1.3).

Before this module the engine had five doors into the results sheet and five row shapes: a web search wrote
`{title, subtitle, url, facts:[Origen]}` (`workers/findings.hand_search_rows`), the listing pass wrote
`{title, subtitle, price, url, image, facts}` (`flash/listing_turn._to_row`), the browser wrote
`{title, price, url, image, tel}` (`results/intake._to_item`), a MeshKore agent wrote `{title, price, url}`
(`mesh_cli._rows_in`) and the worker's own `present` wrote whatever it liked. None of them said WHAT the row
was — a candidate the operator can act on, or the page that lists candidates — and none carried the criterion
the operator had asked for, so a sheet full of «Las 10 mejores empresas de alquiler…» was presented as rental
cars (measured 2026-10-10, see the initiative §1).

The contract, in one sentence: **a result is a list of CANDIDATES, each naming one thing with a datum of its
own, plus the PAGES that were not candidates (kept, with the reason), plus the SOURCES tried, plus the
CRITERIA the search was asked for and which of them NO row could show.** Every door returns this; the sheet
writes `rows()`; the turn reads `answer`, `candidates` and `unshown`; the worker reads `needs`.

Prices, ratings and phones travel AS THE SOURCE WROTE THEM («159,00 €», «4,6/5», «+34 …»). Normalising is the
reader's job and converting a currency silently is the boat use case's forbidden move (V2-556).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

#: The modules a request can be routed to. Closed vocabulary — `route.py` chooses among these, nothing else.
INLINE_FACT = "inline_fact"
LISTING = "listing"
LOCAL_SERVICE = "local_service"
IMAGES = "images"
BROWSER = "browser"
BRAIN_WORKER = "brain_worker"
MODULES = (INLINE_FACT, LISTING, LOCAL_SERVICE, IMAGES, BROWSER, BRAIN_WORKER)


def _labels() -> dict:
    """The sheet's fact labels in the engine's language. The sheet shows them to the operator, so they are
    product text (the `voice` pack's `search.fact_labels`), not vocabulary — `candidacy` reads them back."""
    from i18n import langs as _langs
    return _langs.words("search.fact_labels", default={})


def _origin_values(code: str | None = None) -> dict:
    """What each origin says in the Origin fact — the value `hand_search_rows` has written since V2-376, kept so
    the rows already on operators' sheets and the new ones read the same (`search.origin_values`)."""
    from i18n import langs as _langs
    return _langs.words("search.origin_values", code=code, default={})


def _kept(v, cap: int | None = None):
    """A text is stripped and capped; a STRUCTURE (an agent's `rating: {value, count}`) travels as it is — its repr
    painted Python on the card (V2-831 R9). The results door is the one place that flattens it to text."""
    return v if isinstance(v, (dict, list)) else str(v or "").strip()[:cap or None]


@dataclass
class Candidate:
    """ONE thing the operator could act on, with at least one datum of its own."""
    title: str
    url: str = ""
    subtitle: str | dict | list = ""     # str, or a structure as the source sent it (`_kept`)
    price: str | dict | list = ""
    rating: str | dict | list = ""
    phone: str | dict | list = ""
    availability: str = ""
    image: str = ""
    origin: str = ""
    facts: list = field(default_factory=list)

    def preview(self):
        limit = {"web": 160, "local": 160, "images": 120}.get(self.origin)
        return self.subtitle[:limit] if limit and self.subtitle else self.subtitle

    def to_row(self) -> dict:
        """The sheet's closed item schema (`widgets/results/data._ITEM_FIELDS`). Phone, rating, availability and
        origin travel as FACTS because the schema has no field for them — the way the phone has travelled since
        V2-240 — so the sheet contract does not change and `candidacy` can still read them back."""
        lab = _labels()
        row: dict = {"title": str(self.title or "").strip()[:300]}
        row.update({k: v for k in ("price", "url", "image") if (v := _kept(getattr(self, k)))})
        if subtitle := _kept(self.preview()):
            row["subtitle"] = subtitle
        facts: list[dict] = []
        if self.phone:
            facts.append({"label": lab["phone"], "value": _kept(self.phone, 40)})
        if self.rating:
            facts.append({"label": lab["rating"], "value": _kept(self.rating, 40)})
        if self.availability:
            facts.append({"label": lab["availability"], "value": _kept(self.availability, 60)})
        facts.extend(f for f in (self.facts or []) if isinstance(f, dict) and f.get("label"))
        if self.origin:
            facts.append({"label": lab["origin"], "value": _origin_values().get(self.origin, self.origin)})
        if facts:
            row["facts"] = facts[:8]
        return row


@dataclass
class Page:
    """A page that LISTS or DISCUSSES candidates — a ranking, an article, a policy page. Never counted as a
    result; kept one click away in the Sources tab with the reason, so a worker opens it instead of presenting it."""
    title: str
    url: str = ""
    why: str = ""

    def to_source(self) -> "Source":
        return Source(name=self.title, url=self.url, status="page", note=self.why)


@dataclass
class Source:
    """One door tried: a provider, a fetched host, a page filed as not-a-candidate."""
    name: str
    url: str = ""
    status: str = "ok"      # ok · blocked · error · empty · page
    note: str = ""
    found: int | None = None

    def to_row(self) -> dict:
        row: dict = {"name": str(self.name or "")[:160], "status": self.status}
        if self.url:
            row["url"] = str(self.url)[:500]
        if self.note:
            row["detail" if self.status == "page" else "note"] = str(self.note)[:200]
        if self.found is not None:
            row["found"] = int(self.found)
        return row


@dataclass
class SearchResult:
    """What `search.find()` returns, whichever module ran."""
    query: str
    route: str = ""
    provider: str = ""
    answer: str = ""
    candidates: list = field(default_factory=list)
    pages: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    criteria: dict = field(default_factory=dict)
    unshown: list = field(default_factory=list)
    needs: str = ""            # "" · browser · brain_worker — what the service could not do by itself
    failure: dict | None = None
    took_ms: int = 0
    repeated: dict | None = None
    raw: dict | None = None      # the chain's own dict (fact / leads), for callers that still read that shape
    web_rows: list | None = None  # Full leads before the page split, shared with the worker sheet.

    def ok(self) -> bool:
        return bool(self.candidates or self.answer)

    def rows(self) -> list[dict]:
        return [c.to_row() for c in self.candidates]

    def shown(self, history, ttl_ms, limit=None):
        """Freeze this presentation, including its order. A later page never renumbers an earlier one."""
        from copy import deepcopy
        import time
        from nucleo.runtime_ids import request_token
        revision = time.time_ns()
        stamp = revision // 1_000_000
        sid = request_token()
        rows = deepcopy(self.rows()[:limit])
        state = ("partial" if self.failure or self.unshown or len(rows) < len(self.candidates) else "ok") if (
            rows or self.answer or self.pages or (self.raw or {}).get("results")) else ("error" if self.failure else "empty")
        data = {"set_id": sid, "revision": revision, "observed_ms": stamp, "expires_ms": stamp + ttl_ms, "state": state,
                "candidates": rows, "detail_by": "candidate_id", "route": self.route}
        for n, row in enumerate(rows, 1):
            ref = request_token()
            row.update(candidate_id=ref, position=n, source=row.get("url") or self.provider,
                       evidence_id="ev_offer_" + ref)
            candidate = self.candidates[n - 1]
            web = self.web_rows is not None and candidate.origin == "web"
            if candidate.subtitle != candidate.preview():
                row["subtitle_clipped"] = True
            if fact := _price(row.get("price"), stamp, None if web else candidate.subtitle):
                row["fact"] = {**fact, "entity": row["title"], "evidence_id": row["evidence_id"],
                               "candidate_id": ref, "set_id": sid}
            history[ref] = deepcopy({**data, "candidates": [row]})
        while len(history) > 256:  # Same window as the claim checker's recent evidence.
            history.pop(next(iter(history)), None)
        return data

    def source_rows(self) -> list[dict]:
        return [s.to_row() for s in self.sources] + [p.to_source().to_row() for p in self.pages]

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("raw", None)
        d.pop("web_rows", None)
        for c, row in zip(self.candidates, d["candidates"]):
            row["subtitle"] = c.preview()
        d.update(ok=self.ok(), n=len(self.candidates))
        return d


def origin_fact(code: str) -> dict:
    """The Origin fact a row carries, in the session's language (`search.fact_labels` / `search.origin_values`)."""
    return {"label": _labels().get("origin") or "Origin", "value": _origin_values().get(code, code)}


def is_origin_label(label: str) -> bool:
    """Is `label` the Origin fact's label in either product language or his — read from the packs, never a table."""
    from i18n import langs as _langs
    low = str(label or "").strip().lower()
    return bool(low) and any(low == str(_langs.words("search.fact_labels", code=c, default={}).get("origin") or "").lower()
                             for c in ("es", "en", _langs.current_code()))


def origin_of(row: dict) -> str:
    """The origin code a sheet row carries (`web`, `listing`, …): its own field, else its Origin fact read back."""
    if str((row or {}).get("origin") or "").strip():
        return str(row["origin"]).strip().lower()
    return next((_origin_code(str(f.get("value") or "")) for f in ((row or {}).get("facts") or [])
                 if isinstance(f, dict) and is_origin_label(str(f.get("label") or ""))), "")


def candidate_from_row(row: dict, origin: str = "") -> Candidate:
    """A sheet-shaped row (any door's) → a Candidate. Phone/rating/availability are read back from the facts in
    either language; unknown facts are kept as facts."""
    facts = [f for f in (row.get("facts") or []) if isinstance(f, dict)]
    keep: list[dict] = []
    phone = str(row.get("tel") or row.get("phone") or "")
    rating = str(row.get("rating") or row.get("score") or "")
    avail = str(row.get("availability") or "")
    found_origin = origin
    for f in facts:
        lab = str(f.get("label") or "").strip().lower()
        val = str(f.get("value") or "").strip()
        if lab.startswith(("tel", "phone")) and not phone:
            phone = val
        elif lab in ("valoración", "valoracion", "rating", "score", "puntuación", "puntuacion") and not rating:
            rating = val
        elif lab in ("disponibilidad", "availability") and not avail:
            avail = val
        elif lab in ("origen", "origin", "fuente", "source"):
            found_origin = found_origin or _origin_code(val)
        else:
            keep.append(f)
    return Candidate(title=str(row.get("title") or "").strip(), url=str(row.get("url") or "").strip(),
                     subtitle=str(row.get("subtitle") or "").strip(), price=str(row.get("price") or "").strip(),
                     rating=rating, phone=phone, availability=avail, image=str(row.get("image") or "").strip(),
                     origin=found_origin, facts=keep)


def _origin_code(value: str) -> str:
    low = str(value or "").strip().lower()
    from i18n import langs as _langs
    for code in ("es", "en", _langs.current_code()):     # rows written in either product language, or his
        for k, v in _origin_values(code).items():
            if v == low:
                return k
    return ""


def _price(price, stamp, subtitle=None):
    """A structured price can lack a currency. Free text reaches here only through lone_amount."""
    from datetime import datetime, timezone
    from . import asked, candidacy
    raw = str(price or (candidacy.lone_amount(subtitle) if subtitle else "")).strip()
    if (value := asked.amount(raw, quote=True)) is None:
        return None
    unit = "".join(c for c in raw if c.isalpha() or c in "$€£").upper()
    return {"metric": "price", "unit": {"€": "EUR", "£": "GBP"}.get(unit, unit),
            "value": value, "period": datetime.fromtimestamp(stamp / 1000, timezone.utc).date().isoformat()}


def detail(history, ref):
    """Resolve only a reference supplied to this reader, without extending its lifetime."""
    from copy import deepcopy
    import time
    row = history.get(str(ref))
    if not row:
        return {"state": "unknown", "candidates": []}
    if row["expires_ms"] <= int(time.time() * 1000):
        return {"state": "expired", "set_id": row["set_id"], "selected": str(ref), "candidates": []}
    return {**deepcopy(row), "selected": str(ref)}
