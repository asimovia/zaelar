"""The lab seeds the ladders THE PRODUCT reads, never a copy of its own (INI-083 N0).

Pass 2 of the navigation fire test (2026-12-06) ran every lab worker on the relay: the seed built the worker
ladder with its own `chain_for(...)` call, without the table's `lead` rung, so the Claude-subscription rung the
product puts first never reached a lab or a `--sandbox` run. The seed now calls the product's own readers; this
test changes the TABLE (reorders, adds, swaps the lead) and the seeded config must follow, name for name.
Disarm: put a hand-built `chain_for(...)` back in `seed_provider_chain` → the lead case goes red.
"""
import json

import pytest

from config import models
from nucleo.llm import provider_chain
from nucleo.workers import providers
from tests.use_cases.e2e.agent import run

_TABLES = {
    "as shipped, with a lead": {
        "voice_brain": {"titular": {"provider": "deepseek", "model": "v-a"},
                        "failover": {"provider": "openai", "model": "v-b"}},
        "brain_worker": {"lead": {"provider": "anthropic", "model": "w-lead"},
                         "titular": {"provider": "zai", "model": "w-a"},
                         "failover": {"provider": "deepseek", "model": "w-b"}}},
    "reordered, another lead, no failover": {
        "voice_brain": {"titular": {"provider": "openai", "model": "v-z"}},
        "brain_worker": {"lead": {"provider": "other", "model": "w-other"},
                         "titular": {"provider": "deepseek", "model": "w-b"}}},
    "no lead at all": {
        "voice_brain": {"titular": {"provider": "deepseek", "model": "v-a"},
                        "failover": {"provider": "openai", "model": "v-b"}},
        "brain_worker": {"titular": {"provider": "zai", "model": "w-a"},
                         "failover": {"provider": "deepseek", "model": "w-b"}}},
}


@pytest.mark.parametrize("which", sorted(_TABLES))
def test_the_seeded_ladders_are_the_products(which, tmp_path, monkeypatch):
    monkeypatch.setitem(models._CACHE, "t", {"services": _TABLES[which]})
    monkeypatch.setattr(run, "_live_rung_first", lambda chain: (chain, ""))   # no network: the order is the table's
    assert run.seed_provider_chain(tmp_path)
    seeded = json.loads((tmp_path / "config" / "v2.json").read_text(encoding="utf-8"))

    def names(rows):
        return [(r.get("name"), r.get("model")) for r in rows]

    assert names(seeded["fast"]["providers"]) == names(provider_chain.table_chain())
    assert names(seeded["code_agent"]["providers"]) == names(providers._known_from_table())
    lead = _TABLES[which]["brain_worker"].get("lead")
    assert seeded["code_agent"]["model"] == (lead or _TABLES[which]["brain_worker"]["titular"])["model"]


def test_the_lab_says_which_rung_each_worker_actually_ran_on():
    """INI-083 N0-a: a worker that fell to a relay is named, never assumed to be on the lead rung."""
    import json as _json
    from tests.use_cases.lab import stage
    ev = lambda tid, rung, model: {"kind": "task", "label": "end",
                                   "payload": _json.dumps({"id": tid, "provider": rung, "model": model})}
    events = [ev("7", "claude-subscription", "claude-opus-5-5"), {"kind": "task", "label": "start", "payload": "{}"},
              ev("8", "z.ai", "glm-5.4"), {"kind": "widget", "label": "end", "payload": "{}"}]
    got = stage.ran_on(events, "claude-subscription")
    assert [(r["task"], r["rung"], r["lead"]) for r in got] == [("7", "claude-subscription", True), ("8", "z.ai", False)]
    assert not any(r["lead"] for r in stage.ran_on(events, "")), "no seeded lead: nothing is claimed to be on it"
