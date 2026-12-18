"""The genome says each change on the timeline (`gene`), so a session replay shows the DNA move where it moved.

V2-859 T567. The learned layer of the genome (playbook routes) used to change in silence: a route the
mesh taught, a domain it found empty, a route forgotten — none of it left an event, so the
session player could neither draw it nor show the before and after. Every write now emits ONE `gene` event with the
row as it was and as it is; a write that changed nothing is silent, a row the operator pinned is never moved (and so
never announced), and the event is stamped with the module that emitted it (`piece_src`; the piece is the Master's reading).
"""
from __future__ import annotations

import pytest

from memory import api as memory
from memory import db as memdb
from nucleo import routes as wf
from observability import pieces
from voice import observer


@pytest.fixture
def genes(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    got: list = []
    real = observer.emit

    def emit(kind, label, text="", role="", extra=None, piece=None):
        if kind == "gene":
            got.append({"label": label, **(extra or {})})
        return real(kind, label, text=text, role=role, extra=extra, piece=piece)
    monkeypatch.setattr(observer, "emit", emit)
    yield got
    memdb.reset_db()


def test_a_learned_route_says_before_and_after_and_the_same_lesson_again_is_silent(genes):
    wf.learn("massage", wf.store.CH_MESH, target="agent-7", evidence="served it", rank=10)
    assert len(genes) == 1, genes
    g = genes[0]
    assert g["layer"] == "learned" and g["type"] == "route" and g["cause"] == "learned"
    assert g["key"] == "massage/mesh" and g["before"] is None
    assert g["after"] == {"status": "active", "rank": 10, "source": "learned", "target": "agent-7"}
    wf.learn("massage", wf.store.CH_MESH, target="agent-7", evidence="served it again", rank=10)
    assert len(genes) == 1, "the same route learned again changed nothing"


def test_a_domain_found_empty_turns_the_route_into_nothing_serves(genes):
    wf.learn("massage", wf.store.CH_MESH, target="agent-7", rank=10)
    wf.note_empty("massage", evidence="oracle reached, 0 agents")
    g = genes[-1]
    assert g["type"] == "nothing_serves" and g["before"]["status"] == "active" and g["after"]["status"] == "none"
    assert g["evidence"] == "oracle reached, 0 agents"


def test_forgetting_a_domain_says_one_gene_per_route_it_dropped(genes):
    wf.learn("hotel", wf.store.CH_MESH, rank=10)
    wf.learn("hotel", wf.store.CH_BROWSER, rank=20)
    del genes[:]
    wf.forget("hotel")
    assert sorted(g["key"] for g in genes) == ["hotel/browser", "hotel/mesh"], genes
    assert all(g["after"] is None and g["cause"] == "forgotten" and g["before"] for g in genes)


def test_a_route_the_operator_pinned_is_never_moved_so_nothing_is_announced(genes):
    memory.route_upsert("hotel", wf.store.CH_BROWSER, status="active", rank=1, source="operator")
    wf.learn("hotel", wf.store.CH_BROWSER, rank=50)
    wf.note_empty("hotel", wf.store.CH_BROWSER)
    assert genes == []


def test_the_gene_event_is_stamped_with_the_module_that_emitted_it(tmp_path, monkeypatch):
    """#690 (V2-962): the engine only captures. It stamps WHERE an event comes from (`piece_src`, the emitting module);
    the map that turns that path into its piece is the Master's, read when it reads the event. (The real `emit`: the
    `genes` double would be the first engine frame on the stack.)"""
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    memdb.reset_db()
    memdb.get_db()
    try:
        before = {id(e) for e in observer.debug_events("gene")}
        wf.learn("osteopathy", wf.store.CH_MESH, target="agent-7", evidence="served it", rank=10)
        ev = [e for e in observer.debug_events("gene")               # only what this learn emitted
              if id(e) not in before and "osteopathy" in str(e.get("label") or "")]
    finally:
        memdb.reset_db()
    assert ev and ev[-1].get("piece_src") == "nucleo/routes/store.py", ev[-1:]


def test_disarm_a_source_given_by_hand_wins_over_the_stack():
    """The stamp reads the stack only when no `src` is given (a module recording another one's traffic): the
    test above sees the stack's answer, not a constant."""
    assert pieces.stamp({}, src="memory/routes_store.py")["piece_src"] == "memory/routes_store.py"
    assert pieces.stamp({})["piece_src"] == "tests/agent_headless/unit/test_the_genome_says_each_change.py"
