"""ONE row per provider host (`nucleo/energy/providers.py`), and the collapse changed nothing for any host in use.

The class: a provider's facts lived in host tables that drifted — its key (`keys._ENDPOINTS`), its egress family
(`egress._PROVIDER_BY_HOST`), its label (`model_spec._provider_label`), and how its reasoning is turned off, decided
in three places by three different rules (by host in `ModelSpec`, by the MODEL's name on the voice path, by host and
model name for the judges). Now every reader asks the row.

Pinned here, against the OLD rules frozen below (copied from the tree before the collapse):
  · every host this engine ships with — the model table, egress's upstreams, the settings catalogue, the judges'
    routes, a local Ollama — resolves to the same key variable, family and label as before;
  · every SEAT the engine ships with (each model table row and judge route) sends the same reasoning fields on each
    of the three paths (the voice turn, a `complete` call with and without `no_thinking`, a judge);
  · egress's stand-in key set is the same set;
  · a host with NO row: no key (the caller's default), no family, the stored label, DeepSeek's `thinking` field when
    reasoning off is asked — what an unknown endpoint was sent before; pinned, so it changes only on purpose.
Deliberate, listed: a local Ollama is sent no provider's reasoning field any more (it was sent DeepSeek's `thinking`
when the model's name or the caller asked) — no shipped seat is local.
Disarm (seen red): `_extra_body_for` adding `thinking` by the model's name again → the three-paths test fails; the
judges' `_attempt` back on «deepseek in the model and api.deepseek.com in the URL» → the same.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from nucleo.energy import egress, keys, providers
from nucleo.llm import fast_client
from nucleo.llm.model_spec import ModelSpec, _provider_label

ROOT = Path(__file__).resolve().parents[4]

# ── the OLD rules, frozen ───────────────────────────────────────────────────────────────────────────────────────────
_OLD_KEYS = (("openai.com", "OPENAI_API_KEY"), ("x.ai", "XAI_API_KEY"), ("groq.com", "GROQ_API_KEY"),
             ("mistral.ai", "MISTRAL_API_KEY"), ("z.ai", "Z_AI_API_KEY"),
             ("generativelanguage.googleapis.com", "GEMINI_API_KEY"), ("gemini", "GEMINI_API_KEY"),
             ("moonshot", "MOONSHOT_API_KEY"), ("deepseek.com", "DEEPSEEK_API_KEY"), ("deepgram.com", "DEEPGRAM_API_KEY"),
             ("elevenlabs.io", "ELEVENLABS_API_KEY"), ("inworld.ai", "INWORLD_API_KEY"),
             ("typesafe.ai", "TYPESAFE_API_KEY"), ("perplexity.ai", "PERPLEXITY_API_KEY"),
             ("search.brave.com", "BRAVE_API_KEY"), ("tavily.com", "TAVILY_API_KEY"),
             ("foursquare.com", "FOURSQUARE_SERVICE_KEY"), ("brightdata.com", "BRIGHTDATA_API_TOKEN"),
             ("www.googleapis.com/youtube", "YOUTUBE_API_KEY"))
_OLD_FAMILY = (("deepseek.com", "deepseek"), ("api.x.ai", "xai"), ("api.z.ai", "zai"), ("mistral.ai", "mistral"),
               ("api.openai.com", "openai"), ("api.anthropic.com", "anthropic"),
               ("generativelanguage.googleapis.com", "gemini"))
_OLD_LABEL = (("api.deepseek.com", "deepseek"), ("api.openai.com", "openai"), ("mistral.ai", "mistral"),
              ("x.ai", "xai"), ("groq.com", "groq"), ("api.z.ai", "zai"), ("googleapis", "gemini"),
              ("generativelanguage", "gemini"), ("11434", "ollama"), ("localhost", "ollama"), ("127.0.0.1", "ollama"))


def _first(table, url, default=""):
    u = (url or "").lower()
    return next((v for n, v in table if n in u), default)


def _old_label(stored, base):
    s = (stored or "").strip().lower()
    if s == "ollama":
        return s
    u = (base or "").lower()
    hit = _first(_OLD_LABEL, u)
    default = _provider_label("", None)   # the default endpoint's label: it moves with the table's voice titular
    return hit or (default if not u else s or default)


def _gem(u):
    return "googleapis" in u or "generativelanguage" in u


def _old_voice(url, model):
    u, out = url.lower(), {}
    if _gem(u):
        out["reasoning_effort"] = "none"
    if "deepseek" in model.lower():
        out["thinking"] = {"type": "disabled"}
    return out


def _old_complete(url, no_thinking):
    u, out = url.lower(), {}
    if _gem(u):
        out["reasoning_effort"] = "none"
    if no_thinking and not ("api.openai.com" in u or _gem(u)):
        out["thinking"] = {"type": "disabled"}
    return out


def _old_judge(url, model, disable):
    return {"thinking": {"type": "disabled"}} if disable and "deepseek" in model.lower() and "api.deepseek.com" in url.lower() else {}


# ── what the engine ships with ──────────────────────────────────────────────────────────────────────────────────────
def _table_rows():
    table = json.loads((ROOT / "config" / "models.default.json").read_text(encoding="utf-8"))
    return [r for s in table["services"].values() if isinstance(s, dict)
            for r in s.values() if isinstance(r, dict) and r.get("base_url")]


#: hosts added after the collapse: no old rule to compare with; each is pinned by its own test
_AFTER = ("inference.net",)   # test_the_voice_brain_turns_reasoning_off_at_its_host


def _table_seats():
    """The seats an OpenAI-shaped body is built for: not the Brain Worker's rungs, which the Claude Code CLI drives."""
    return [(r["base_url"], r.get("model") or "") for r in _table_rows()
            if r.get("provider") != "claude_code" and not any(h in r["base_url"] for h in _AFTER)]


def _judge_seats():
    from nucleo.memory_agent.processor import llm_routes
    seats = [(u, m, d) for u, m, d in llm_routes._DEFAULTS.values()]
    seats += [(u, m, True) for rungs in llm_routes._FAILOVER.values() for u, m in rungs]
    return seats


def _hosts():
    hosts = {r["base_url"] for r in _table_rows()} | {u for u, _m, _d in _judge_seats()}
    hosts |= {base for _n, base in egress._UPSTREAMS}
    hosts |= set(re.findall(r'"base_url": "(https?://[^"]+)"', (ROOT / "server" / "config_catalog.py").read_text()))
    hosts |= {"http://localhost:11434/v1", "http://127.0.0.1:11434/v1"}
    return sorted(h for h in hosts if not any(a in h for a in _AFTER))


HOSTS = _hosts()


@pytest.mark.parametrize("url", HOSTS)
def test_every_shipped_host_keeps_its_key_family_and_label(url, monkeypatch):
    env = _first(_OLD_KEYS, url)
    if env:
        monkeypatch.setenv(env, "k-" + env)
    assert keys.key_for_endpoint(url, default="dflt") == (os.getenv(env) or "dflt" if env else "dflt"), url
    assert egress.provider_of(url) == _first(_OLD_FAMILY, url), url
    if "googleapis.com/youtube" not in url:      # not an LLM: no spec is ever built for it
        for stored in ("", "claude_code", "custom", "ollama"):
            assert _provider_label(stored, url) == _old_label(stored, url), (stored, url)


def test_every_shipped_seat_sends_the_same_reasoning_fields_on_each_path():
    for url, model in _table_seats() + [(u, m) for u, m, _d in _judge_seats()]:
        spec = ModelSpec(model=model or "m", base_url=url, api_key="k")
        assert fast_client._extra_body_for(spec) == _old_voice(url, model or "m"), url
        for nt in (False, True):
            assert spec.reasoning_off(asked=nt) == _old_complete(url, nt), (url, nt)
    for url, model, disable in _judge_seats():
        assert providers.reasoning_off(url, asked=disable) == _old_judge(url, model, disable), (url, model)


def test_the_stand_in_key_set_is_the_same():
    old = {env for needle, env in _OLD_KEYS if any(needle in base for _n, base in egress._UPSTREAMS)}
    assert set(egress._STANDS_IN_FOR) - {"INFERENCE_NET_API_KEY"} == old


def test_the_longer_deepseek_host_keeps_its_family_and_key():
    assert egress.provider_of("https://api.deepseek.com/anthropic") == "deepseek"
    assert providers.key_env_for("https://api.deepseek.com/anthropic") == "DEEPSEEK_API_KEY"


def test_a_host_with_no_row_is_pinned():
    url = "https://llm.example.invalid/v1"
    assert providers.row_for(url) is None
    assert keys.key_for_endpoint(url, default="local") == "local"
    assert egress.provider_of(url) == ""
    assert _provider_label("custom", url) == "custom"
    assert providers.reasoning_off(url, asked=True) == {"thinking": {"type": "disabled"}}
    assert providers.reasoning_off(url, asked=False) == {}


def test_a_local_ollama_is_sent_no_providers_reasoning_field():
    spec = ModelSpec(model="deepseek-r1", base_url="http://localhost:11434/v1")
    assert spec.reasoning_off(asked=True) == {}
    assert fast_client._extra_body_for(spec) == {"keep_alive": "30m"}


def test_the_three_paths_ask_the_row_never_the_models_name():
    """Each path takes HOW from the row; WHETHER stays its own (voice: always; complete: `no_thinking`; judge: the
    task's flag). Disarm: a path that decides by the model's name again."""
    voice = fast_client._extra_body_for.__code__
    assert "reasoning_off" in voice.co_names and "lower" not in voice.co_names, "the voice path asks the row"
    src = (ROOT / "nucleo/llm/fast_client.py").read_text(encoding="utf-8")
    assert "spec.reasoning_off(asked=no_thinking)" in src
    judge = (ROOT / "nucleo/memory_agent/processor/llm.py").read_text(encoding="utf-8")
    assert "providers.reasoning_off(url, asked=disable_thinking)" in judge
    assert '"deepseek" in model.lower()' not in judge

