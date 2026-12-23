"""The voice brain is DeepSeek direct with DeepSeek's model on inference.net behind, and every path turns reasoning
off at the HOST that serves the rung.

The two rungs serve the same model and take different fields: DeepSeek obeys `thinking: disabled`; inference.net
ignores it (the model kept reasoning, measured 2026-12-15) and obeys `reasoning_effort: none`. Both answer with 0
reasoning tokens, re-measured 2026-12-22. The field is the host's row (`nucleo/energy/providers.py`); a path deciding
by the model's name would send the ignored field to one of them and the voice would reason in silence.
Pinned: the table's two rungs, and the field each path sends to each of them.
Disarm (seen red): the inference.net row's `off` set to DeepSeek's `thinking` → every check on the stand-in fails.
"""
from __future__ import annotations

import json
from pathlib import Path

from nucleo.energy import egress, keys, providers
from nucleo.llm import fast_client
from nucleo.llm.model_spec import ModelSpec, _provider_label

ROOT = Path(__file__).resolve().parents[4]
INF = "https://api.inference.net/v1"
OFF = {"reasoning_effort": "none"}


def _vb():
    return json.loads((ROOT / "config" / "models.default.json").read_text(encoding="utf-8"))["services"]["voice_brain"]


def test_the_voice_brain_is_deepseek_direct_with_inference_net_behind():
    vb = _vb()
    assert (vb["titular"]["provider"], vb["titular"]["model"], vb["titular"]["base_url"]) == \
        ("deepseek", "deepseek-flash", "https://api.deepseek.com")
    assert vb["titular"]["key_env"] == "DEEPSEEK_API_KEY"
    assert (vb["failover"]["provider"], vb["failover"]["model"], vb["failover"]["base_url"]) == \
        ("inference_net", "deepseek-v4.1-flash", INF)
    assert vb["failover"]["key_env"] == "INFERENCE_NET_API_KEY"
    assert "lead" not in vb, "titular and ONE stand-in"


def test_inference_net_has_its_key_family_label_and_upstream(monkeypatch):
    monkeypatch.setenv("INFERENCE_NET_API_KEY", "k-inf")
    assert keys.key_for_endpoint(INF) == "k-inf"
    assert egress.provider_of(INF) == "inference_net"
    assert _provider_label("", INF) == "inference_net"
    assert ("inference_net", INF) in egress._UPSTREAMS
    assert "INFERENCE_NET_API_KEY" in egress._STANDS_IN_FOR


def test_every_path_sends_the_field_inference_net_obeys():
    spec = ModelSpec(model="deepseek-v4.1-flash", base_url=INF, api_key="k")
    assert fast_client._extra_body_for(spec) == OFF, "the voice turn"
    assert spec.reasoning_off(asked=True) == OFF, "a `complete` call that asks"
    assert spec.reasoning_off(asked=False) == {}, "and nothing when nobody asks"
    assert providers.reasoning_off(INF, asked=True) == OFF, "a judge"


def test_and_the_titular_keeps_deepseeks_own_field():
    spec = ModelSpec(model="deepseek-flash", base_url="https://api.deepseek.com", api_key="k")
    assert fast_client._extra_body_for(spec) == {"thinking": {"type": "disabled"}}


def test_the_stand_in_has_a_price():
    from nucleo.energy import meter_rates
    assert meter_rates._MODEL_RATES["deepseek-v4.1-flash"] == (0.103, 0.60)
