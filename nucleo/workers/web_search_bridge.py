"""nucleo/workers/web_search_bridge.py — a worker's `use_tool: web_search`, through the search SERVICE (V2-782).

Extracted from `worker_api._exec_allow` (audit V2-783, plan item 9) when the per-errand search budget was added:
that function was already past the size ratchet's ceiling, and the budget belongs with the bridge it bounds.

The search budget (`spend`/`forget`, audit V2-783 P1-6, plan item 9) and the page-read bridge (`read`, V2-846 F6)
live here too: one importer each, the same concern — a worker's two doors to the web.
"""
from __future__ import annotations

import asyncio
import threading
import time

# ── how many web searches ONE errand may spend (audit V2-783 P1-6, plan item 9) ─────────────────────────────────
# Search slowness was the judge's first family (175 of 745 findings) and nothing bounded a worker's query loop.
# Measured over 190 recorded errands (`tests/runs/use_cases/sandbox/*`, «🌐 web» events per errand, 2026-10-18):
# median 6 queries, p90 29, p95 38, max 61. The bound sits at the p95: it never touches the normal hunt and stops
# the tail that searches on while the conversation has ended. Spent, the worker is told to deliver with what it
# has — the rows it found are already on the sheet (`findings.hand_search_rows`), so stopping loses nothing.

#: Web searches one errand may run through the worker bridge (p95 of the recorded errands).
MAX_QUERIES = 40
_MAX_TASKS = 256

_lock = threading.Lock()
_spent: dict[str, int] = {}


def spend(task_id) -> str:
    """Count one search for `task_id`. "" while within the budget; the refusal for the worker once it is spent."""
    tid = str(task_id or "")
    if not tid:
        return ""
    with _lock:
        while len(_spent) >= _MAX_TASKS and tid not in _spent:
            _spent.pop(next(iter(_spent)))
        _spent[tid] = _spent.get(tid, 0) + 1
        n = _spent[tid]
    if n <= MAX_QUERIES:
        return ""
    return (f"search budget spent: this errand has already run {MAX_QUERIES} web searches. Do not search again — "
            f"deliver now with the candidates you already have (they are on the sheet), and say what is "
            f"still unverified.")


def forget(task_id=None) -> None:
    with _lock:
        if task_id is None:
            _spent.clear()
        else:
            _spent.pop(str(task_id), None)


def exchange(*args, **kwargs):
    from observability import evidence
    def publish(data):
        from voice.observer import emit
        emit("search", "evidence exchange", role="system", extra=data)
    evidence.exchange(*args, **kwargs, publish=publish)


async def run(payload: dict, rec) -> dict:
    """The search the worker asked for, its rows handed to the conversation and the sheet. Never raises."""
    # V2-644 — the query key is forgiving, but an EMPTY query refuses loudly. Measured 2026-09-09: a worker
    # sent its query under another key, got back `{"results": [], "source": "none"}` twice, concluded «the
    # search bridge returns nothing» and drove the browser for four minutes. The silent echo blamed the
    # module; the real fault was the payload shape, which only an error naming the key could have said.
    args = payload.get("args") or {}
    from conversation.config import Config
    from search.result import detail
    from nucleo import untrusted as _u
    began, uid = time.monotonic(), getattr(rec, "uid", "")
    history = vars(rec).setdefault("_presented", {})
    if "candidate_id" in args:
        row = detail(history, args["candidate_id"])
        exchange("search", "worker", row["state"], began, row.get("set_id") or began, task=uid, candidate=row.get("selected", ""))
        return ({"ok": True, "result": _u.fence_tree(row)} if row["candidates"]
                else {"ok": False, "error": row["state"]})
    values = (str(args.get(k) or payload.get(k) or "").strip() for k in ("query", "q", "text", "search", "consulta"))
    q = next(filter(None, values), "")
    if not q:
        exchange("worker", "search", "invalid", began, began, task=uid)
        return {"ok": False, "error": "falta `query`: la búsqueda va en "
                                      "{\"tool\":\"web_search\",\"args\":{\"query\":\"…\"}} — no adivino "
                                      "qué buscar con una query vacía."}
    if (_refused := spend(getattr(rec, "task_id", ""))):
        exchange("worker", "search", "budget", began, began, task=uid)
        return {"ok": False, "error": _refused}
    try:
        # V2-782 — through the SERVICE (route, candidates vs pages, what no row shows); `raw` = the chain's dict.
        from search import find as _find
        from nucleo.picture_errand import search_route as _route_of   # a picture errand searches IMAGES
        _sr = await asyncio.to_thread(_find, str(q), route=_route_of(rec), proposal="web_search",
                                      k=int((args.get("k") or payload.get("k") or 6)), market=market_words(rec))
        res = dict(_sr.raw or {"query": q, "answer": "", "results": [], "source": "none"})
        res.update(_sr.shown(history, Config().evidence_ttl_ms))
        res.update({"route": _sr.route, "pages": [{"title": p.title, "url": p.url,
                    "why": p.why} for p in _sr.pages], "unshown": list(_sr.unshown),
                    **({"failure": _sr.failure} if _sr.failure and not res.get("failure") else {})})
        # V2-236: and what the search brings goes INTO THE CONVERSATION immediately, not when the worker delivers
        # it — which failed to happen in 5 of 8 measured sessions. Same remedy V2-223 gave to what the browser
        # extracts through the other gate: this is OUR search, lent to the worker.
        try:
            from nucleo.workers import findings
            findings.hand_web_finding(getattr(rec, "task_id", ""), findings.render_search(res), getattr(rec, "goal", ""))
            # V2-320 — …and INTO THE SHEET, where the operator looks. A worker that solves by searching (without
            # a browser) ALWAYS left the sheet empty: the return only had a path to the note. Same gate as
            # the browser (V2-257) and the same rows carried by the note.
            findings.hand_search_rows(rec, res, _sr.web_rows)
        except Exception:  # noqa: BLE001 — the search answered; a hand-off that failed is said, never fatal
            __import__("logging").getLogger("zaelar.worker").warning("web_search rows not handed on", exc_info=True)
        # V2-846 F6 (audit N3) — what the web said is a third party's text: fenced before the worker reads it, as
        # `mesh` and `scrape` do. The sheet and the conversation took their rows above, unfenced, as data.
        result = _u.fence_tree(res)
        exchange("search", "worker", res["state"], began, res["set_id"], task=uid,
                 count=len(res["candidates"] or res.get("results") or []))
        return {"ok": res["state"] != "error", "result": result}
    except Exception:  # noqa: BLE001
        exchange("search", "worker", "error", began, began, task=uid)
        return {"ok": False, "error": "search_failed"}


def market_words(rec) -> str:
    """The errand's market — its brief's country and category (V2-840 H3) — for discovery. "" without a brief."""
    try:
        from nucleo.circuit import breadth as _breadth
        mk = (_breadth.brief_of(rec) or {}).get("market") or {}
        return " ".join(str(mk[k]) for k in ("country", "category") if mk.get(k))
    except Exception as e:  # noqa: BLE001 — a search never dies for its market words
        __import__("logging").getLogger("zaelar.worker").debug("web_search: no market words (%r)", e)
        return ""


# ── a worker's `use_tool: scrape`: reading a page through `scrape.read` (V2-846 F6).
# The one road a worker has to READ a page. Its built-in WebFetch is gone from every allowlist: it fetched from this
# machine with no unlocker, read the page with the CLI's own small model, and left no row for the meter or the audit.
# Here the page comes through the fetch ladder, its listings through the extraction ladder and the one validator, and
# everything the page says comes back FENCED as a third party's text (`nucleo/untrusted`).

#: Records handed back to the worker at most (a listings page holds 20-40; the sheet takes the rest by its own door).
_MAX_RECORDS = 40


async def read(payload: dict, rec) -> dict:
    """The page the worker asked to read: its records, or its readable text when it has none. Never raises."""
    args, _t0 = payload.get("args") or {}, time.monotonic()
    url = str(args.get("url") or payload.get("url") or "").strip()
    if not url.startswith(("http://", "https://")):
        exchange("worker", "page", "invalid", _t0, _t0, task=getattr(rec, "uid", ""))
        return {"ok": False, "error": "falta `url`: una dirección absoluta (https://…). Para buscar sin dirección, "
                                      "`act use_tool \"<qué buscas>\"`."}
    try:
        import scrape
        from nucleo import untrusted as _u
        res = await asyncio.to_thread(scrape.read, url, str(args.get("want") or "listings"))
        out = res.to_dict()
        out["records"] = out["records"][:_MAX_RECORDS]
        if not out["records"] and res.html:
            from scrape import markup
            out["text"] = markup.readable(res.html, url, limit=8000)
        ok, result = res.ok() or bool(out.get("text")), _u.fence_tree(out)
        exchange("page", "worker", "ok" if ok else "empty", _t0, _t0, task=getattr(rec, "uid", ""))
        return {"ok": ok, "result": result}
    except Exception as e:  # noqa: BLE001 — a read that broke is said to the worker, never raised into it
        exchange("page", "worker", "error", _t0, _t0, task=getattr(rec, "uid", ""))
        return {"ok": False, "error": f"scrape falló: {type(e).__name__}: {str(e)[:160]}"}
