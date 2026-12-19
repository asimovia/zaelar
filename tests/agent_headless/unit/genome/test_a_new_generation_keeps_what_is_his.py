"""V2-859 T566 · a new generation is recorded once, and leaves everything that is his.

On the first boot of a new generation its identity is recorded; the same generation booted again does nothing. His
rules and an operator-pinned route are not touched: the personal layer is never read at boot.
"""
from __future__ import annotations

import time

from genome import absorb


def test_a_new_generation_is_recorded_once_and_keeps_the_personal(mem):
    from memory import api as memory
    from rules import store as rules

    memory.route_upsert("hotel", "browser", status="active", rank=1, source="operator", target="x")
    rules.put({"id": "u:test", "scope": "global", "kind": "pref", "key": "max_sentences", "value": 1,
               "source": "user", "created_at": time.time()})
    ident = {"generation": 2, "hash": "aaaa"}
    assert absorb.on_boot(ident) == 0
    assert memory.kv_get("genome.identity") == ident
    assert [r["source"] for r in memory.routes_for("hotel")] == ["operator"]
    assert rules.get("u:test")["value"] == 1
    assert absorb.on_boot(ident) == 0 and memory.kv_get("genome.identity") == ident
    assert absorb.on_boot({"generation": 3, "hash": "bbbb"}) == 0
    assert memory.kv_get("genome.identity") == {"generation": 3, "hash": "bbbb"}, "a new generation is recorded"


def test_the_figure_packs_boot_over_generation_nine(mem, tmp_path, monkeypatch):
    import genome
    from memory import api as memory

    monkeypatch.setattr(genome, "_snapshot_path", lambda: tmp_path / "snapshot.json")
    absorb.on_boot({"generation": 9, "hash": "previous"})
    ident = genome.boot()
    assert ident["generation"] >= 10 and not genome.in_fallback()
    assert genome.boot() == ident
    assert memory.kv_get("genome.identity")["generation"] == ident["generation"]
