#
# Search / Weather widget — backend. Reflects REAL internet access: returns the URLs being consulted, each with
# 2-3 lines of status/analysis (HANDOFF refinement from the debug log). Weather → real source URLs; general
# query → real web search (DuckDuckGo HTML, keyless, best-effort). The widget shows them as live parallel cards.
#
import html
import json
import re
import time
import urllib.parse
import urllib.request
from functools import partial
from loguru import logger

from connectors import outcome as _outcome   # every provider call reports what happened (V2-833)
from i18n import runtime as _rt
from widgets.say import say

_s = partial(say, "search")   # the card's own lines, in the UI language

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
WEATHER_KW = ("tiempo", "clima", "temperatura", "grados", "calor", "frío", "frio", "llueve", "lluvia", "weather", "sol")


def _get(url: str, timeout: float = 6.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return _outcome.call(f"search-card:{urllib.parse.urlsplit(url).netloc}", "get",
                         lambda: urllib.request.urlopen(req, timeout=timeout).read(),
                         measure=lambda b: {"bytes": len(b)}).decode("utf-8", "replace")


def _his_place() -> str:
    """Where HE is, from the agent's state: the place a screen of his reported (`here`, V2-875), else the home he said
    (`location`). Empty when the engine knows neither — never a town of ours (V2-877 #12: a constant «Soria» answered
    every operator's «what's the weather» with one person's town)."""
    try:
        from memory import api as memory
        st = memory.state() or {}
    except Exception as e:  # noqa: BLE001 — a card never dies because the state is unreadable
        logger.debug(f"search: his place unread — {type(e).__name__}: {e}")
        return ""
    here = st.get("here") if isinstance(st.get("here"), dict) else {}
    home = st.get("location")
    if isinstance(home, dict):
        home = home.get("place") or home.get("city") or ""
    return str(here.get("place") or home or "").strip()[:60]


def _location_from(q: str) -> str:
    m = re.search(r"\ben ([A-Za-zÁÉÍÓÚáéíóúñ .\-]{2,40})", q or "")
    return (m.group(1).strip(" .?").title() if m else "")


# ---------- weather sources (each returns lines for the on-screen card, in the UI language) ----------
def _src_wttr(loc: str) -> dict:
    code = _rt.active_code()
    cur = json.loads(_get(f"https://wttr.in/{urllib.parse.quote(loc)}?format=j1&lang={code}", timeout=5))["current_condition"][0]
    w = {"temp": float(cur["temp_C"]), "feels": float(cur["FeelsLikeC"]), "humidity": int(cur["humidity"]),
         "desc": (cur.get(f"lang_{code}") or cur["weatherDesc"])[0]["value"], "wind": float(cur["windspeedKmph"])}
    return {"w": w, "lines": [_s("src_reading", "reading current conditions…"), _s("src_now_humidity",
            "{temp}°, {desc}, humidity {humidity}%", temp=round(w["temp"]), desc=w["desc"].lower(), humidity=w["humidity"])]}


def _src_open_meteo(loc: str) -> dict:
    g = json.loads(_get(f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote(loc)}&count=1&language=es"))
    if not g.get("results"):
        raise RuntimeError("place not found")
    r0 = g["results"][0]
    f = json.loads(_get(f"https://api.open-meteo.com/v1/forecast?latitude={r0['latitude']}&longitude={r0['longitude']}"
                        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code"))
    c, wc = f["current"], f["current"].get("weather_code")
    w = {"temp": c["temperature_2m"], "feels": c.get("apparent_temperature", c["temperature_2m"]),
         "desc": _s(f"wx_{wc}", _WX[wc]) if wc in _WX else "—", "humidity": c.get("relative_humidity_2m", 0),
         "wind": c.get("wind_speed_10m", 0)}
    return {"w": w, "lines": [_s("src_geocoding", "geocoding {place}…", place=loc), _s("src_now_wind",
            "{temp}°, {desc}, wind {wind} km/h", temp=round(w["temp"]), desc=w["desc"], wind=round(w["wind"]))]}


_WX = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 51: "drizzle", 61: "rain", 63: "rain",
       65: "heavy rain", 80: "showers", 95: "thunderstorm"}
_TIPS = ((32, "tip_hot", "it's quite hot — go out late and take water."),
         (24, "tip_warm", "a good time to go out; drink water if you move around."),
         (12, "tip_mild", "pleasant temperature, ideal for going out."), (-99, "tip_cool", "it's chilly — wrap up if you go out."))


def _conclusion(loc: str, w: dict) -> str:
    tip = next(_s(k, d) for lim, k, d in _TIPS if w["temp"] >= lim)
    return _s("weather_conclusion", "In {place} it's {temp}° ({desc}), feels like {feels}°. {tip}",
              place=loc, temp=round(w["temp"]), desc=w["desc"], feels=round(w["feels"]), tip=tip)


def _weather(loc: str) -> dict:
    """Consult BOTH weather sources (shown as parallel URL cards). Result/conclusion from the first that answers."""
    if not loc:
        # No place in the words and none in his state: an honest question, never a fetch for somebody's town.
        return {"kind": "weather", "location": "", "sources": [], "result": None, "conclusion": "", "needs": "place"}
    sources, result, conclusion = [], None, ""
    for url, fn in ((f"https://wttr.in/{loc}", _src_wttr), ("https://api.open-meteo.com/v1/forecast", _src_open_meteo)):
        t0 = time.time()
        try:
            r = fn(loc)
            sources.append({"url": url, "title": url.split("//")[1].split("/")[0], "status": "ok",
                            "lines": r["lines"], "ms": round((time.time() - t0) * 1000)})
            if not result:
                result = {"location": loc, **r["w"]}; conclusion = _conclusion(loc, r["w"])
        except Exception as e:
            sources.append({"url": url, "title": url.split("//")[1].split("/")[0], "status": "fail", "ms": round((time.time() - t0) * 1000),
                            "lines": [_s("src_no_answer", "not responding / not loading"), str(e)[:70]]})
    if not result:
        conclusion = _s("weather_none", "I couldn't read the weather for {place} from any source right now.", place=loc)
    return {"kind": "weather", "location": loc, "sources": sources, "result": result, "conclusion": conclusion}


def _failed(t0: float, lines: list, concl: str) -> dict:
    return {"kind": "web", "result": None, "conclusion": concl, "sources": [{"url": "duckduckgo.com", "status": "fail",
            "title": _s("src_title", "search"), "lines": lines, "ms": round((time.time() - t0) * 1000)}]}


# ---------- general web search (real, keyless, best-effort) ----------
def _web_search(q: str, n: int = 3) -> dict:
    t0 = time.time()
    try:
        raw = _get("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q), timeout=7)
    except Exception as e:
        return _failed(t0, [_s("web_failed_line", "couldn't start the search"), str(e)[:70]],
                       _s("web_failed", "I couldn't search «{q}» right now.", q=q))
    items = re.findall(r'result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?result__snippet"[^>]*>(.*?)</a>', raw, re.S)
    sources = []
    for href, title, snip in items[:n]:
        url = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg", [href])[0]
        title = html.unescape(re.sub("<.*?>", "", title)).strip()
        snip = html.unescape(re.sub("<.*?>", "", snip)).strip()
        sources.append({"url": url, "title": (urllib.parse.urlparse(url).netloc or title)[:60], "status": "ok",
                        "lines": [_s("web_analyzing", "analyzing the web…"), (snip[:170] + "…") if len(snip) > 170 else snip],
                        "ms": round((time.time() - t0) * 1000)})
    if not sources:
        return _failed(t0, [_s("web_nothing_line", "no clear results")],
                       _s("web_nothing", "I found nothing clear about «{q}».", q=q))
    concl = sources[0]["lines"][1]
    return {"kind": "web", "sources": sources, "result": {"query": q}, "conclusion": concl}


def _request(q: str) -> tuple[str, str, str]:
    """The host carries one string on desktop and mobile. A structured request owns its place and display text."""
    if q.startswith("{"):
        try:
            request = json.loads(q)
        except (ValueError, RecursionError):
            return "empty", "", ""
        kind, query, place = (request.get(key, "") for key in ("kind", "query", "place"))
        if kind in ("weather", "web") and isinstance(query, str) and isinstance(place, str):
            return kind, query.strip(), place.strip()[:60]
        return "empty", "", ""
    # Legacy text-only callers predate structured queries. Never parse the caption of a structured request.
    words = "".join(c if c.isalpha() else " " for c in q.casefold()).split()
    if not set(WEATHER_KW).isdisjoint(words):
        return "weather", q, _location_from(q)
    return "web", q, ""


def run(q: str = "") -> dict:
    kind, q, place = _request((q or "").strip())
    if not q:
        # Opened from the catalog with no request (V2-877 #12): the card shows its EMPTY state — nothing is searched,
        # no default place, no spinner. A search lives only while somebody asked for one.
        return {"kind": "empty", "query": "", "location": "", "sources": [], "result": {}, "conclusion": "",
                "at": time.strftime("%H:%M")}
    out = _weather(place or _his_place()) if kind == "weather" else _web_search(q)
    out.update({"query": q, "at": time.strftime("%H:%M")})
    return out


def view_data(q: str = ""):
    return run(q)


def apply_action(action: str, payload: dict | None = None):
    # A transient search is opened with a query. Its manifest declares no mutations.
    return {"ok": False, "error": "unknown_action", "action": action}
