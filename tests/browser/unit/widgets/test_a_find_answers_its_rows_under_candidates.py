"""L4 · a find answers the rows it found under one key, `candidates` (search plan, 2026-11-24).

The receipt the model reads is cut at its ceiling and puts the `receipt_answer` fields first; with one key for found
rows, the rows are never what gets cut, and «the third one» means the same thing on every card. A find is an act that
declares the effect `output.answer` (it exists to answer him). Each one is run here, on an empty temporary store, with
a minimal payload from `_RUN`, and its answer is read the way the receipt reads it: a backed card's `answer_action`
first (what its owner answers), else its `apply_action`, and inside its `result` when it answers one (the first
`receipt_answer` field). No act runs with the network: an act that leaves the machine
would run with its connector's function replaced at the connector's facade.

An act that declares `output.answer` and is not in `_RUN` turns this red — nobody declares an answer without its
measure. The acts that answer under another key are the debt, `_OTHER_KEY`: it only shrinks.
Disarm: rename a listed act's answer key in its handler, or declare `output.answer` on an act not in `_RUN` → red.
"""
from __future__ import annotations

import importlib

import pytest

from widgets import effects, runtime, store

#: Every find, with the minimal payload it runs with here.
_RUN = {
    ("agenda", "find_free"): {"date": "2026-11-25"},
    ("mensajeria", "search_archive"): {"q": "w_dinner"},
}
#: The finds that answer their rows under another key, measured 2026-11-24 (engine bbd42806d). Only shrinks.
_OTHER_KEY = {
    ("agenda", "find_free"): "free",            # step 7 decides: `candidates`, or an exception with its reason
    ("mensajeria", "search_archive"): "matches",
}


def _finds() -> list[tuple[str, str]]:
    """A widget of the contract is not here: its reads answer declared facts, and its own gate and host hold them to it (V2-981)."""
    return sorted((str(m.get("id")), a) for m in runtime.catalog() if not m.get("contract") for a in (m.get("actions") or {})
                  if effects.OUTPUT_ANSWER in effects.of(str(m.get("id")), a))


def _answer(wid: str, action: str, payload: dict) -> dict:
    data = importlib.import_module(f"widgets.{wid}.data")
    hook = getattr(data, "answer_action", None)
    got = hook(action, dict(payload)) if callable(hook) else None
    got = got if isinstance(got, dict) else data.apply_action(action, dict(payload))
    return {"ok": got.get("ok"), **got["result"]} if isinstance(got.get("result"), dict) else got   # `result` is read first


def test_every_find_is_measured():
    missing = [f for f in _finds() if f not in _RUN]
    assert not missing, f"these acts declare `output.answer` with no measure here — add their payload to _RUN: {missing}"
    gone = [f for f in _RUN if f not in _finds()]
    assert not gone, f"listed acts no longer declare `output.answer` — take them off _RUN: {gone}"


@pytest.mark.parametrize("wid,action", sorted(_RUN), ids=[f"{w}:{a}" for w, a in sorted(_RUN)])
def test_a_find_answers_its_rows_under_candidates(wid, action, tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    got = _answer(wid, action, _RUN[(wid, action)])
    assert got.get("ok") is not False, f"{wid}:{action} refused its minimal payload: {got}"
    key = _OTHER_KEY.get((wid, action), "candidates")
    assert isinstance(got.get(key), list), f"{wid}:{action} answers no row list under `{key}`: {sorted(got)}"
    if key != "candidates":
        assert "candidates" not in got, f"{wid}:{action} answers `candidates` now — take it off _OTHER_KEY"
