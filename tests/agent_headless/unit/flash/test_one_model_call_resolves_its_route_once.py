"""One model call resolves its route ONCE: one lease admit, one `gateway` row (V2-950 follow-up).

Measured: one streamed call wrote three `gateway` rows — the metrics key, `_client_ready` and `_client_for` each asked
`llm_egress.route`, which is also the lease gate. The stream now resolves the route once and hands it on; a stand-in
the same request relays to resolves its own, once — so a call with a fallback writes two rows, never more.
Disarm: `_client_for` ignoring the route it is handed (it routes again) → three rows.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from nucleo.llm import fast_client as fc
from nucleo.llm.model_spec import ModelSpec


def _chunk(text):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text, tool_calls=None))])


class _Stream:
    def __aiter__(self):
        async def gen():
            for c in (_chunk("hola"), _chunk(" Quinn")):
                yield c
        return gen()


def _client(ck):
    """A client built for the route `ck`; the provider the route names in its header decides whether it fails."""
    down = "deepseek" in str(ck)

    async def create(**_kw):
        if down:
            err = RuntimeError("payment required")
            err.status_code = 402
            raise err
        return _Stream()
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


@pytest.fixture
def rows(monkeypatch):
    from nucleo.energy import egress as llm_egress, lease as energy_lease
    from nucleo.llm import provider_chain as pc, provider_failure
    monkeypatch.setattr(llm_egress, "mediated", lambda: True)
    monkeypatch.setattr(energy_lease, "admit", lambda *_a, **_k: None)
    monkeypatch.setenv("ZAELAR_GATEWAY_URL", "https://egress.example")
    monkeypatch.setenv("CONTROL_PLANE_SERVICE_TOKEN", "tok")
    got = []
    monkeypatch.setattr(llm_egress, "_record", lambda family, path, ok=True: got.append(family))
    monkeypatch.setattr(fc.FastClient, "_build_client", staticmethod(_client))
    monkeypatch.setattr(fc.FastClient, "_clients", {})
    monkeypatch.setattr(fc, "_CONNECT_RETRIES", 0, raising=False)
    monkeypatch.setattr(provider_failure, "handle", lambda *_a, **_k: None)
    stand_in = {"name": "relay", "base_url": "https://api.openai.com/v1", "model": "gpt-4.1-mini",
                "provider": "openai", "api_key": "k2"}
    monkeypatch.setattr(pc, "chain", lambda role=None: [dict(stand_in)])
    monkeypatch.setattr(pc, "tier_available", lambda t: True)
    monkeypatch.setattr(pc, "spec_for", lambda t: ModelSpec(model=t["model"], base_url=t["base_url"],
                                                            api_key=t["api_key"], provider=t["provider"]))
    return got


def _said(spec) -> str:
    async def run():
        out = []
        async for piece in fc.FastClient().stream([{"role": "user", "content": "hola"}], spec=spec):
            out.append(piece if isinstance(piece, str) else "")
        return "".join(out)
    return asyncio.run(run())


def test_one_call_writes_one_row(rows):
    spec = ModelSpec(model="gpt-4.1-mini", base_url="https://api.openai.com/v1", api_key="k2", provider="openai")
    assert "hola" in _said(spec)
    assert rows == ["openai"], rows


def test_a_call_that_relays_writes_one_row_per_provider(rows):
    spec = ModelSpec(model="deepseek-flash", base_url="https://api.deepseek.com", api_key="k1", provider="deepseek")
    assert "hola" in _said(spec)
    assert rows == ["deepseek", "openai"], rows
