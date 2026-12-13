"""A field whose action declares its VALUES takes one of them — an undeclared value is refused, never run as the default.

Measured: «el vídeo de hoy de <canal>» went out as `youtube.search {query, order: "newest"}`. The card reads only
`order == "latest"`, so «newest» ran as relevance and yesterday's video came first; nothing said the value had been
dropped. The class: a declared field received a value its reader does not know, and the door let it through as the
default in silence. A value set is now DATA in the manifest (`types: {field: [values]}`) and nothing else — no list
of other words for a value, which would only grow with each failure: case, spaces and hyphens are insignificant, and
the contract refuses a value the set does not hold, naming the field and its values, so the caller calls again with
one (`contract.undeclared`, the same rule that refuses a field an irreversible act does not read).
"""
from __future__ import annotations

import asyncio
import io
import json
import urllib.request
from pathlib import Path

import pytest

from widgets import contract, field_types, store

ROOT = Path(__file__).resolve().parents[4]


def _value_sets() -> list[tuple[str, str, str, dict]]:
    out = []
    for path in sorted((ROOT / "widgets").glob("*/manifest.json")):
        acts = (json.loads(path.read_text()).get("actions") or {})
        for name, spec in acts.items():
            for field, kind in ((spec or {}).get("types") or {}).items():
                if isinstance(kind, list):
                    out.append((path.parent.name, name, field, kind))
    return out


SETS = [s for s in _value_sets() if field_types.OPEN not in s[3]]        # closed: anything else is refused
OPEN_SETS = [s for s in _value_sets() if field_types.OPEN in s[3]]      # open: his own word is kept as it came


def test_the_value_sets_are_declared_where_youtube_reads_its_order():
    declared = {(w, a) for w, a, f, _ in SETS if f == "order"}
    assert {("youtube", a) for a in ("search", "load", "add", "queue_search")} <= declared, declared


@pytest.mark.parametrize("lang", ["es", "en"])
@pytest.mark.parametrize("wid,action,field,values", SETS, ids=[f"{w}.{a}.{f}" for w, a, f, _ in SETS])
def test_an_unknown_value_is_refused_naming_its_field(monkeypatch, lang, wid, action, field, values):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    got = contract.guard(wid, action, {field: "zz_not_a_value"})
    assert got and got["ok"] is False and got["error"] == contract.VALUE_UNKNOWN, got
    assert got["field"] == field and got["values"] == list(values)
    assert field in got["message"] and all(v in got["message"] for v in values), got["message"]
    assert "{" not in got["message"], got["message"]


@pytest.mark.parametrize("wid,action,field,values", SETS, ids=[f"{w}.{a}.{f}" for w, a, f, _ in SETS])
def test_a_declared_value_in_any_case_runs(wid, action, field, values):
    for value in values:
        for spelling in (value, value.upper(), f" {value.title()} "):
            folded = field_types.coerce(wid, action, {field: spelling})
            assert folded[field] == value, (spelling, folded)
            assert contract.guard(wid, action, {field: spelling}) is None, spelling
    assert field not in field_types.coerce(wid, action, {field: ""})     # empty: absent, the handler's default


def test_disarmed_the_unknown_value_runs_as_the_default(monkeypatch):
    monkeypatch.setattr(field_types, "unknown_value", lambda *a, **k: None)
    assert contract.guard("youtube", "search", {"query": "x", "order": "viewCount"}) is None


# ── the YouTube case: `latest` is sorted by upload date, «newest» is refused before any search ─────────────────────────────────────────────────────────

_HTML = '{"videoRenderer":{"videoId":"6V2lKeUE8YA","title":{"runs":[{"text":"Hoy"}]}}}'


@pytest.fixture
def seen(monkeypatch, tmp_path):
    urls: list[str] = []

    def _u(req, timeout=6):
        urls.append(req.full_url)
        return io.BytesIO(_HTML.encode())
    monkeypatch.setattr(urllib.request, "urlopen", _u)
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    return urls


@pytest.mark.parametrize("order", ["latest", "LATEST", " Latest "])
def test_a_search_for_the_latest_is_sorted_by_date_at_the_door(seen, order):
    from widgets import server_api
    asyncio.run(server_api._dispatch("youtube", "search", {"query": "canal X", "order": order}))
    assert seen and "sp=CAI%3D" in seen[0], seen


def test_a_load_by_name_for_the_latest_picks_by_date(seen):
    from widgets.youtube import data as yt
    payload = field_types.coerce("youtube", "load", {"query": "canal X", "order": "Latest"})  # the door's step
    assert contract.guard("youtube", "load", payload) is None
    assert yt.apply_action("load", payload)["ok"] is True
    assert "sp=CAI%3D" in seen[0] and yt._load()["latest"] is True


@pytest.mark.parametrize("order", ["newest", "viewCount"])
def test_an_order_the_card_does_not_know_never_reaches_it(seen, order):
    from widgets import server_api
    got = asyncio.run(server_api._dispatch("youtube", "search", {"query": "canal X", "order": order}))
    assert got["error"] == contract.VALUE_UNKNOWN and got["field"] == "order" and "latest" in got["values"]
    assert seen == []


@pytest.mark.parametrize("wid,action,field,values", OPEN_SETS, ids=[f"{w}.{a}.{f}" for w, a, f, _ in OPEN_SETS])
def test_an_open_set_keeps_his_own_word_and_folds_its_declared_ones(wid, action, field, values):
    """An open value set (`*`) never refuses: his own word is kept as it came, a declared value still folds."""
    assert contract.guard(wid, action, {field: "zz_his_own"}) is None
    assert field_types.coerce(wid, action, {field: "zz_his_own"})[field] == "zz_his_own"
    for value in (v for v in values if v != field_types.OPEN):
        assert field_types.coerce(wid, action, {field: value.upper()})[field] == value


def test_the_open_sets_are_found():
    assert ("agenda", "add_meeting", "category") in {(w, a, f) for w, a, f, _ in OPEN_SETS}
