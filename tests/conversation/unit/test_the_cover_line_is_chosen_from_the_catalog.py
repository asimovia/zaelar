"""The cover line is ONE function: his words (and the tool called first) in, the line out (2026-11-21).

`nucleo/conversation_host/cover.cover_line`: Jev chooses from the language pack's catalog of covers the line that fits
what he asked; a tool named narrows it to the classes that fit that tool (`declared.json` → `cover`); with no sure
choice in time, the pack's picker for the tool's class answers. The call that asks Jev waits for it; the call that finds
it asked never waits. Jev's sureness is the CLASS's (measured live: it spreads among near-identical lines of one class).
And the host's state shows the lines owed by voice as ARRIVED, each key only with its line whole in what is kept.
"""
from __future__ import annotations

import threading
import time

import pytest

from i18n import langs
from nucleo import jev
from nucleo.conversation_host import cover, memory_read
from tests.lang import LANGS


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(cover, "_asked", {})
    monkeypatch.setattr(cover, "_code", lambda text: "es")
    monkeypatch.setattr(langs, "_RECENT_FILLERS", [])
    monkeypatch.setattr(langs, "_RECENT_COVERS", [])


def _pool(cls: str) -> tuple:
    return getattr(langs.spec("es"), cover.fields()[cls])


@pytest.mark.parametrize("code", LANGS)
def test_the_catalog_has_every_situation_in_every_language(code):
    spec = langs.spec(code)
    pools = {cls: tuple(getattr(spec, field, ()) or ()) for cls, field in cover.fields().items()}
    assert all(pools.values()), [cls for cls, p in pools.items() if not p]
    lines = [line for p in pools.values() for line in p]
    assert 50 <= len(lines) <= 90


def test_jevs_choice_is_said_when_it_fits_the_tool(monkeypatch):
    wait = _pool("wait")[0]
    monkeypatch.setattr(cover, "_choose", lambda text, code: (wait, "wait"))
    assert cover.cover_line("pregúntale a w_name", "") == wait            # the call that asked: not counted as said
    assert wait not in langs.recent_lines()
    assert cover.cover_line("pregúntale a w_name", "a2a_connect") == wait    # found asked, fits: said, and counted
    assert wait in langs.recent_lines()


def test_a_choice_that_does_not_fit_the_tool_gives_way_to_the_tools_class(monkeypatch):
    monkeypatch.setattr(cover, "_choose", lambda text, code: (_pool("wait")[0], "wait"))
    cover.cover_line("w_x", "")
    assert cover.cover_line("w_x", "web_search") in _pool("search")


def test_words_handed_to_a_task_are_never_covered_by_a_line_that_says_it_is_doing_it(monkeypatch):
    """«Vale, lo hago…» sounded over a `task_say` whose yes was then refused as not his: the act only hands his words
    on, so even a sure choice of an «I'm doing it» line gives way to a bare acknowledgement."""
    monkeypatch.setattr(cover, "_choose", lambda text, code: (_pool("act")[-1], "act"))
    cover.cover_line("w_x", "")
    assert cover.cover_line("w_x", "task_say") in _pool("short")


@pytest.mark.parametrize("tool,cls", [("web_search", "search"), ("start_task", "long"), ("a2a_connect", "wait"),
                                      ("read_widget", "look"), ("recall", "recall"), ("close_widget", "act"),
                                      ("task_say", "short"), ("", "short")])
def test_without_jev_the_tools_class_picks(monkeypatch, tool, cls):
    monkeypatch.setattr(cover, "_choose", lambda text, code: None)
    assert cover.cover_line("w_x", tool) in _pool(cls)


def test_a_call_that_finds_the_question_asked_never_waits(monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(cover, "_choose", lambda text, code: (gate.wait(5), (_pool("long")[0], "long"))[1])
    asker = threading.Thread(target=cover.cover_line, args=("w_x", ""))
    asker.start()
    while "w_x" not in cover._asked:
        time.sleep(0.001)
    t0 = time.monotonic()
    got = cover.cover_line("w_x", "start_task")
    assert time.monotonic() - t0 < 0.2 and got in _pool("long")      # the picker, at once
    gate.set()
    asker.join()


def _verdict(lines, probs):
    return {"choice": max(probs, key=probs.get), "confidence": max(probs.values()), "probs": probs, "latency_ms": 1}


def test_jevs_sureness_is_the_class_it_chose(monkeypatch):
    monkeypatch.setattr(jev, "enabled", lambda: True)
    lines = cover.catalog("es")
    search = [f"c{n}" for n, (_l, cls) in enumerate(lines, 1) if cls == "search"][:4]
    other = [f"c{n}" for n, (_l, cls) in enumerate(lines, 1) if cls != "search"][:4]
    spread = {c: 0.15 for c in search}                                   # 0.6 on one class, no line above 0.15
    monkeypatch.setattr(jev, "choose_sync", lambda *a, **k: _verdict(lines, {**spread, other[0]: 0.1}))
    assert cover._choose("w_x", "es")[1] == "search"
    mixed = {search[0]: 0.2, **{c: 0.2 for c in other}}                  # one line ahead, no class sure
    monkeypatch.setattr(jev, "choose_sync", lambda *a, **k: _verdict(lines, mixed))
    assert cover._choose("w_x", "es") is None


def test_a_line_said_lately_is_never_offered_again():
    line = _pool("look")[0]
    langs.note_line(line)
    assert line not in [l for l, _c in cover.catalog("es")]


def test_arrived_keeps_a_key_only_with_its_line_whole(monkeypatch):
    monkeypatch.setattr(memory_read, "READERS", (
        ("ARRIVED", lambda: ("w_frame\n«w_aaa»\n«" + "w_b" * 400 + "»", {"k1": "«w_aaa»", "k2": "«" + "w_b" * 400 + "»"})),))
    monkeypatch.setattr(memory_read, "BLOCK_SHARE", 1)
    got = memory_read._blocks(budget_tokens=100)
    assert got[0].title == "ARRIVED" and got[0].ref == "k1"


def test_arrived_shows_the_lines_claimed_for_the_voice_that_nobody_took(monkeypatch):
    from memory.api import notices as store
    from nucleo.conversation_host import owed
    monkeypatch.setattr(store, "claimed", lambda: [{"dedupe_key": "k1", "body": "w_one"},
                                                    {"dedupe_key": "k2", "body": "w_two"}])
    monkeypatch.setattr(owed, "_handed", {"k2"})                         # the free moment already took this one
    assert [(o.key, o.text) for o in owed.NoticesOwed().arrived("")] == [("k1", "w_one")]
