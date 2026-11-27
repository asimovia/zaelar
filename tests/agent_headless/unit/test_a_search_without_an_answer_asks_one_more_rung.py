"""A fact search whose rung brings pages and no answer spends ONE more call on the next rung (V2-950 A1).

Before, the first rung with rows closed the chain: an index that returns links but no synthesised answer was `ok`,
and the mouth said «the search is failing» over pages that were there. Now the rows are kept, the next rung is asked
once, and the receipt says whether anything answered (`answered`), so «pages, no answer» is not read as a failure.
"""
from __future__ import annotations

import pytest

from search import web as W


@pytest.fixture(autouse=True)
def _clean():
    W._recent.clear()
    yield
    W._recent.clear()


def _chain(monkeypatch, rungs: dict, asked: list):
    def make(name, out):
        def _b(q, k):
            asked.append(name)
            return {"query": q, "source": name, "ai": False, **out}
        return _b
    monkeypatch.setattr(W, "_order", lambda mode="answer": list(rungs))
    for name, out in rungs.items():
        monkeypatch.setitem(W._BACKENDS, name, make(name, out))
    monkeypatch.setattr(W, "_meter_search", lambda src: None)


_ROWS = {"answer": "", "results": [{"title": "t", "url": "https://a.example/p", "snippet": "s"}]}


@pytest.mark.parametrize("query", ["previsión del tiempo en Soria mañana", "weather forecast for Boise tomorrow"])
def test_pages_without_an_answer_ask_the_next_rung(monkeypatch, query):
    asked: list = []
    _chain(monkeypatch, {"brave": _ROWS, "ddg": {"answer": "sunny, 21", "results": []}}, asked)
    out = W.search(query, 5)
    assert asked == ["brave", "ddg"] and out["answer"] == "sunny, 21"


def test_only_one_more_call_then_the_first_rows_come_back(monkeypatch):
    asked: list = []
    _chain(monkeypatch, {"brave": _ROWS, "tavily": dict(_ROWS, results=[{"title": "x", "url": "u", "snippet": ""}]),
                         "ddg": {"answer": "never asked", "results": []}}, asked)
    out = W.search("horario de la piscina municipal", 5)
    assert asked == ["brave", "tavily"], "a rows-only search spends ONE more call, not the whole chain"
    assert out["answer"] == "" and out["results"] == _ROWS["results"]


def test_a_page_search_is_not_held_for_an_answer(monkeypatch):
    asked: list = []
    _chain(monkeypatch, {"brave": _ROWS, "ddg": _ROWS}, asked)
    W.search("pisos en alquiler", 5, mode="results")
    assert asked == ["brave"]


def test_the_receipt_says_whether_it_answered():
    from nucleo.conversation_host import tools_read

    class _Res:
        answer, route, failure = "", "web", None
        def source_rows(self): return [{"url": "https://a.example/p"}]
        def rows(self): return []

    got = tools_read._search({"query": "q"}, lambda *a, **k: _Res())
    assert got.data["answered"] is False
    _Res.answer = "21 degrees"
    assert tools_read._search({"query": "q"}, lambda *a, **k: _Res()).data["answered"] is True
