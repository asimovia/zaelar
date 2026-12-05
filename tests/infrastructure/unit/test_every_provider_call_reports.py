"""Every call to an outside provider says what happened — never an empty answer in silence (V2-833 F0).

Measured 2026-11-01 on a hosted engine: ten song lookups came back empty from the in-page player's resolver
(`except: return "", ""`) and no event said whether YouTube was unreachable, refused or simply had nothing — so «I
could not ask» reached the operator as «I could not find your song». One door, `connectors/outcome.py`, reports each
call (`provider · op · ok · reason · ms · status/bytes/hits`, kind `provider`, both surfaces) and re-raises, so every
caller keeps its own fallback.

The ratchet: a product function that makes a network call (urllib's `urlopen`, `httpx`, `requests`) and neither it
nor an enclosing function reports through the door is counted; the count may only fall, per file and in total.
"""
from __future__ import annotations

import ast
import subprocess
import urllib.error
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[3]

#: Measured 2026-11-01 when the door landed — the calls still outside it, per file. Lower a number when a call joins
#: the door (that edit is the point); never raise one. Most are the engine's OWN services (its local bridge, its LLM
#: and memory clients — they report through their own events) rather than third-party providers.
_MEASURED = {
    "config/balances.py": 2, "config/doctor.py": 1, "memory/embeddings/cloud.py": 1, "memory/embeddings/local.py": 1,
    "nucleo/cli/bridge.py": 2, "nucleo/cli/__main__.py": 1, "nucleo/cli/mem.py": 1, "nucleo/cli/nav.py": 1,
    "nucleo/cli/report.py": 1, "nucleo/cli/widget.py": 1, "nucleo/energy/egress.py": 1, "nucleo/llm/titular_watch.py": 1,
    "nucleo/memory_agent/processor/llm.py": 1, "nucleo/memory_agent/processor/llm_rungs.py": 1, "nucleo/pulse/offhost.py": 1,
    "search/health.py": 1, "server/livekit_api.py": 1, "voice/engine/pipeline/prewarm.py": 1, "voice/llm.py": 1,
}


def _net_call(n) -> bool:
    if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
        return False
    attr, base = n.func.attr, n.func.value
    if attr == "urlopen":
        return True
    return isinstance(base, ast.Name) and base.id in ("httpx", "requests") and attr in (
        "get", "post", "put", "delete", "patch", "request", "stream")


def _reports(fn) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("call", "report")
               and isinstance(n.func.value, ast.Name) and n.func.value.id == "_outcome" for n in ast.walk(fn))


def unreported(files: dict[str, str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for rel, src in files.items():
        tree = ast.parse(src)
        parents = {c: p for p in ast.walk(tree) for c in ast.iter_child_nodes(p)}
        for call in (n for n in ast.walk(tree) if _net_call(n)):
            node, covered = call, False
            while node in parents:
                node = parents[node]
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _reports(node):
                    covered = True
                    break
            if not covered:
                out[rel] = out.get(rel, 0) + 1
    return out


# `daemon/` is NOT the engine: it is the program installed on his computer, which imports nothing from the engine
# (guarded by its own tests) and so cannot report through `connectors/outcome`; its calls are recorded in its own
# audit log (`daemon/audit.py`). Its loopback/relay calls landed on main uncounted (V2-575 P3, desktop shell), which
# turned this ratchet red for a door the daemon can never use.
def _product() -> dict[str, str]:
    names = subprocess.run(["git", "ls-files", "*.py"], cwd=ENGINE, capture_output=True, text=True).stdout.split()
    return {n: (ENGINE / n).read_text(encoding="utf-8") for n in names
            if not n.startswith(("tests/", "scripts/", "daemon/")) and "/tests/" not in n and (ENGINE / n).exists()}


def test_a_provider_call_outside_the_door_only_gets_rarer():
    got = unreported(_product())
    grown = {f: n for f, n in got.items() if n > _MEASURED.get(f, 0)}
    assert not grown, f"a network call answers in silence where it did not before — report it through connectors/outcome: {grown}"
    assert sum(got.values()) <= sum(_MEASURED.values())


def test_the_guard_sees_an_unreported_call():
    bad = "import httpx\n\ndef f():\n    try:\n        return httpx.get('https://x')\n    except Exception:\n        return None\n"
    good = bad.replace("return httpx.get('https://x')", "return _outcome.call('x', 'get', lambda: httpx.get('https://x'))")
    assert unreported({"a.py": bad}) == {"a.py": 1} and unreported({"a.py": good}) == {}


# ── the door itself ───────────────────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def events(monkeypatch):
    from voice import observer
    got: list = []
    monkeypatch.setattr(observer, "emit", lambda kind, label, **k: got.append((kind, (k.get("extra") or {}))))
    return got


def test_found_empty_refused_and_unreachable_are_told_apart(events):
    from connectors import outcome
    assert outcome.call("p", "op", lambda: b"x", empty=lambda b: not b) == b"x"
    outcome.call("p", "op", lambda: b"", empty=lambda b: not b)
    outcome.call("p", "op", lambda: type("R", (), {"status_code": 429})(), refused=lambda r: r.status_code >= 400,
                 measure=lambda r: {"status": r.status_code})

    def _down():
        raise urllib.error.HTTPError("https://x", 503, "down", {}, None)
    with pytest.raises(urllib.error.HTTPError):
        outcome.call("p", "op", _down)
    reasons = [(e["reason"], e.get("status")) for k, e in events if k == "provider"]
    assert reasons == [("found", None), ("empty", None), ("unreachable", 429), ("unreachable", 503)], reasons
    assert [e["ok"] for k, e in events if k == "provider"] == [True, False, False, False]
    outcome.call("p", "op", lambda: b"", empty=lambda b: not b, empty_ok=True)
    assert (events[-1][1]["reason"], events[-1][1]["ok"]) == ("empty", True), "a settled empty answer is no failure"


def test_a_report_never_breaks_the_call_it_describes(events):
    """The gate caught it: an answer without `status_code` (a client's own response object) made `refused` raise, and
    the OAuth exchange failed because of its REPORT. A test that cannot read the answer is not a verdict on it."""
    from connectors import outcome
    answer = type("Plain", (), {"json": lambda self: {"access_token": "x"}})()
    assert outcome.call("oauth:x", "token", lambda: answer, refused=lambda r: r.status_code >= 400,
                        measure=lambda r: {"status": r.status_code}) is answer
    assert [e["reason"] for k, e in events if k == "provider"] == ["found"]


@pytest.mark.parametrize("page,reason", [(b"<html>consent wall</html>", "empty"), (None, "unreachable")])
def test_the_song_lookup_says_why_it_came_back_empty(events, monkeypatch, page, reason):
    """The case that was invisible: the in-page player's resolver reports the page it got (bytes, hits) or the
    failure — while still answering «nothing» to its caller, whose chain goes on."""
    import urllib.request

    from connectors.music import youtube_resolve as yr

    class _Resp:
        def read(self):
            return page

    def _open(req, timeout=0):
        if page is None:
            raise TimeoutError("timed out")
        return _Resp()
    monkeypatch.setattr(urllib.request, "urlopen", _open)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    from search import browser
    monkeypatch.setattr(browser, "_loop", None)                          # no warm Chromium: the page is the only source
    assert yr._resolve("Shakira Bzrp Music Sessions 53")[:2] == ("", "")
    got = [e for k, e in events if k == "provider" and e["provider"] == "youtube"]
    assert got and got[0]["reason"] == reason, got
    if reason == "empty":
        assert got[0]["hits"] == 0 and got[0]["bytes"] == len(page)


def test_the_kind_is_classified_on_the_engine_side():
    from voice import observer
    assert observer._CAT.get("provider") == "system"


# L1 (search plan, 2026-11-24): a built-in widget never calls a service — a service's functions live in its connector,
# or in a provider of the search library for an index anyone can ask. Every network call under `widgets/` is counted,
# REPORTED OR NOT (the door says what happened; it does not make the widget the right home). Measured 2026-11-24 on
# engine bbd42806d: the count per file only falls, and no file joins. `widgets/_user/` is out of scope: a widget he
# writes is a self-contained `data.py` by contract (stdlib, no connector), so it fetches its own public data.
_WIDGET_CALLS = {
    "widgets/youtube/channel_fetch.py": 2,   # YouTube channel pages and feeds → connectors/video (plan step 6)
    "widgets/youtube/embed_check.py": 1,     # oEmbed, also in helpers.py → once, in connectors/video (step 6)
    "widgets/youtube/helpers.py": 1,         # oEmbed → connectors/video (step 6)
    "widgets/map/data.py": 1,                # geocoding → a provider of search/ (step 8)
    "widgets/markets/data.py": 1,            # quotes → a provider of search/ (step 8)
    "widgets/search/data.py": 1,             # weather → a provider of search/ (step 8)
    "widgets/cycling/net.py": 1,             # V2-901 (2026-11-27): weather, town, road route → providers of search/ (step 8)
}
#: Not a widget calling a service: the widget framework's own seam (`desktop_props`) fetches the image he chose as his
#: wallpaper — listed with its reason, never counted against the widgets.
_WIDGET_FRAMEWORK = {"widgets/desktop_props.py": "the framework downloads the wallpaper image he picked"}


def _door_fetch(n) -> bool:
    """`access.of(<id>).fetch(url)`: the widget's door to the network is still the widget calling a service."""
    return (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "fetch"
            and isinstance(n.func.value, ast.Call) and isinstance(n.func.value.func, ast.Attribute) and n.func.value.func.attr == "of")


def _widget_calls(files: dict[str, str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for rel, src in files.items():
        if rel.startswith("widgets/") and not rel.startswith("widgets/_user/") and rel not in _WIDGET_FRAMEWORK:
            n = sum(1 for node in ast.walk(ast.parse(src)) if _net_call(node) or _door_fetch(node))
            if n:
                out[rel] = n
    return out


def test_no_built_in_widget_calls_a_service_and_the_count_only_falls():
    got = _widget_calls(_product())
    grown = {f: n for f, n in got.items() if n > _WIDGET_CALLS.get(f, 0)}
    assert not grown, f"a built-in widget calls a service itself — move it to its connector or a provider of search/: {grown}"
    fallen = {f: n for f, n in _WIDGET_CALLS.items() if got.get(f, 0) < n}
    assert not fallen, f"fewer calls now — lower `_WIDGET_CALLS` to what it measures (the table only falls): {fallen}"


def test_the_widget_rail_sees_a_new_call():
    """The disarm, kept as a case: a widget that starts calling a service is counted."""
    src = "import urllib.request\n\ndef f():\n    return urllib.request.urlopen('https://x')\n"
    assert _widget_calls({"widgets/w_new/data.py": src}) == {"widgets/w_new/data.py": 1}
    assert _widget_calls({"widgets/_user/w_his/data.py": src}) == {}, "his own widget fetches its own public data"
    door = "from widgets import access\n\ndef f():\n    return access.of('w_new').fetch('https://x')\n"
    assert _widget_calls({"widgets/w_new/data.py": door}) == {"widgets/w_new/data.py": 1}, "through its door, still a call"
