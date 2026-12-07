"""What the stack cannot do and what it may cost are SAID, by their owner, for any widget.

· The `widget` family text (what a worker reads before deciding whether a request fits) declares the gaps of the stack
  once and every budget, with the figures read from `widgets/check/budgets.py`, never copied: a budget that moves moves
  the text, in both languages.
· `access.fetch` cuts an answer at `budgets.FETCH_BYTES` and says so (`truncated`, and `size` when the host said it):
  a widget never takes the first part of a feed for all of it.
"""
from __future__ import annotations

import json
import string
from pathlib import Path

import pytest

from widgets import access, paths, runtime
from widgets.check import budgets

ENGINE = Path(__file__).resolve().parents[4]
FETCH_BYTES = budgets.FETCH_BYTES      # the budget as shipped, before any fixture moves it
WID = "zzfeed"


def _texts() -> dict[str, str]:
    out = {}
    for lang in ("en", "es"):
        bundle = json.loads((ENGINE / "i18n" / "genesis" / lang / "voice.json").read_text(encoding="utf-8"))
        out[lang] = _find(bundle, "family_text")["widget"]
    return out


def _find(node, key):
    """The `key` node wherever the bundle nests it."""
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for v in node.values():
            got = _find(v, key)
            if got is not None:
                return got
    return None


def _fields(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


def test_both_languages_name_the_same_figures_and_every_one_comes_from_the_budgets():
    from nucleo.workers.prompts import catalog
    named = catalog.budgets_named(budgets)
    texts = _texts()
    assert _fields(texts["en"]) == _fields(texts["es"])
    figures = _fields(texts["en"]) - {"contract", "templates"}
    assert figures <= set(named), figures - set(named)
    for kept in ("tick_min_s", "call_seconds", "tick_seconds", "fetch_mb", "calls_per_hour", "data_mb", "state_mb"):
        assert kept in figures, f"the running budget «{kept}» is not said to the worker"


def test_a_budget_that_moves_moves_the_text(monkeypatch):
    from nucleo.workers.prompts import catalog
    monkeypatch.setattr(budgets, "TICK_MIN_S", 4321)
    monkeypatch.setattr(budgets, "FETCH_BYTES", 7_000_000)
    text = catalog.full("widget")
    assert "4321 s" in text and "7 MB" in text


@pytest.fixture
def feed(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    folder = tmp_path / "widgets" / WID
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"id": WID, "title": "Feed zz", "uses": ["net:feed.example.org"]}),
                                          encoding="utf-8")
    runtime.invalidate()
    monkeypatch.setattr(budgets, "FETCH_BYTES", 10)

    def serve(body: bytes, headers: dict):
        import urllib.request

        class _Answer:
            status = 200

            def __init__(self):
                self.headers, self._body = headers, body

            def read(self, n=-1):
                return self._body if n < 0 else self._body[:n]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        class _Opener:
            def __init__(self, handler):
                pass

            def open(self, req, timeout):
                return _Answer()

        monkeypatch.setattr(urllib.request, "build_opener", _Opener)
    yield serve
    paths.forget_modules(WID)
    runtime.invalidate()


def test_a_feed_longer_than_the_budget_says_it_was_cut_and_how_long_it_was(feed):
    feed(b"x" * 25, {"Content-Length": "25"})
    got = access.of(WID).fetch("https://feed.example.org/all")
    assert got["text"] == "x" * 10 and got["truncated"] is True and got["size"] == 25


def test_a_cut_answer_whose_host_gave_no_length_says_it_was_cut(feed):
    feed(b"y" * 11, {})
    got = access.of(WID).fetch("https://feed.example.org/stream")
    assert got["truncated"] is True and "size" not in got


def test_an_answer_within_the_budget_is_whole_and_says_nothing(feed):
    feed(b"z" * 10, {"Content-Length": "10"})
    got = access.of(WID).fetch("https://feed.example.org/small")
    assert got["text"] == "z" * 10 and "truncated" not in got and "size" not in got


def test_a_feed_of_eight_megabytes_is_read_whole_and_one_byte_more_is_cut(feed, monkeypatch):
    """INI-083 D3: one `fetch` reads 8 MB — a national feed fits whole; past it, the cut is said."""
    from nucleo.workers.prompts import catalog
    monkeypatch.setattr(budgets, "FETCH_BYTES", FETCH_BYTES)
    assert "8 MB" in catalog.full("widget")
    feed(b"a" * 8_000_000, {"Content-Length": "8000000"})
    got = access.of(WID).fetch("https://feed.example.org/whole")
    assert len(got["text"]) == 8_000_000 and "truncated" not in got
    feed(b"b" * 8_000_001, {"Content-Length": "8000001"})
    got = access.of(WID).fetch("https://feed.example.org/more")
    assert got["truncated"] is True and got["size"] == 8_000_001
