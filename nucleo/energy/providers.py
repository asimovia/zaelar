"""nucleo/energy/providers.py — ONE row per provider host: what this engine knows about calling it.

A provider's facts used to live in host tables that drifted apart: its key (`keys._ENDPOINTS`), its egress family
(`egress._PROVIDER_BY_HOST`), its label (`model_spec._provider_label`), and how its reasoning is turned off, decided
in three places by three different rules (by host in `ModelSpec`, by the MODEL's name on the voice path, by host and
model name for the judges). A host one table knew and another did not failed in silence: a reasoner told to stop with
a field it ignores keeps reasoning, and nothing turns red. Each row says it once; every reader asks `row_for`.

A row:
  needles   substrings of the lowercased base URL; rows are tried IN ORDER and the first row with a matching needle
            wins (a more specific host comes first: `www.googleapis.com/youtube` before Gemini's `googleapis`)
  label     the provider label a spec carries; "" keeps the label the caller stored
  key_env   the environment variable holding its API key; "" → none (the caller's default)
  family    the family name mediated egress routes by (`X-Zaelar-Provider`); "" → none
  off       the request fields that turn its reasoning OFF, field AND value as the provider takes them; `None` → the
            default below. WHETHER to turn it off is the caller's decision (the voice turn always, a task by its
            measured flag); this row only says HOW.
  always    the fields go on every call, asked or not (a provider whose every seat here wants reasoning off)

A host with NO row: no key (the caller's default), no family, the stored label, and the default `off` — DeepSeek's
`thinking` field, which is what an unknown endpoint was sent before this table existed.
"""
from __future__ import annotations

from dataclasses import dataclass

THINKING_OFF = {"thinking": {"type": "disabled"}}     # DeepSeek's own API, Z.AI's: obeyed (measured 2026-08-14)
EFFORT_NONE = {"reasoning_effort": "none"}            # Gemini's OpenAI-compatible extension; inference.net's


@dataclass(frozen=True)
class Provider:
    needles: tuple[str, ...]
    label: str = ""
    key_env: str = ""
    family: str = ""
    off: dict | None = None
    always: bool = False


ROWS: tuple[Provider, ...] = (
    # OpenAI rejects an unknown `thinking` field with a 400, and its seats here are non-reasoners: nothing to send.
    Provider(("openai.com",), "openai", "OPENAI_API_KEY", "openai", off={}),
    # The Brain Worker's Claude-subscription rung: its label stays the stored one (`claude_code`).
    Provider(("api.anthropic.com",), "", "", "anthropic", off={}),
    Provider(("x.ai",), "xai", "XAI_API_KEY", "xai"),
    Provider(("groq.com",), "groq", "GROQ_API_KEY"),
    Provider(("mistral.ai",), "mistral", "MISTRAL_API_KEY", "mistral"),
    Provider(("z.ai",), "zai", "Z_AI_API_KEY", "zai", off=THINKING_OFF),
    # Before Gemini's bare `googleapis`: the video door's Data API is not an LLM.
    Provider(("www.googleapis.com/youtube",), "", "YOUTUBE_API_KEY"),
    # Gemini 2.5 reasons by default; every Gemini seat here (the image reader's stand-in) wants the answer only.
    Provider(("generativelanguage.googleapis.com", "generativelanguage", "gemini", "googleapis"), "gemini",
             "GEMINI_API_KEY", "gemini", off=EFFORT_NONE, always=True),
    Provider(("moonshot",), "", "MOONSHOT_API_KEY"),
    Provider(("deepseek.com",), "deepseek", "DEEPSEEK_API_KEY", "deepseek", off=THINKING_OFF),
    # Serves DeepSeek's open weights on its own OpenAI-compatible API. It IGNORES `thinking` (the model kept
    # reasoning, measured 2026-12-15) and obeys `reasoning_effort: none` (0 reasoning tokens).
    Provider(("inference.net",), "inference_net", "INFERENCE_NET_API_KEY", "inference_net", off=EFFORT_NONE),
    # Voice (2026-10-23), read by the voice builders through SETTINGS: listed for their keys, so a mediated
    # deployment's egress credential stands in for them too (`egress.stand_in_for_provider_keys`).
    Provider(("deepgram.com",), "", "DEEPGRAM_API_KEY"),
    Provider(("elevenlabs.io",), "", "ELEVENLABS_API_KEY"),
    Provider(("inworld.ai",), "", "INWORLD_API_KEY"),
    # The decision model (`nucleo/jev.py`).
    Provider(("typesafe.ai",), "", "TYPESAFE_API_KEY"),
    # The search indexes (`search/providers`).
    Provider(("perplexity.ai",), "", "PERPLEXITY_API_KEY"),
    Provider(("search.brave.com",), "", "BRAVE_API_KEY"),
    Provider(("tavily.com",), "", "TAVILY_API_KEY"),
    Provider(("foursquare.com",), "", "FOURSQUARE_SERVICE_KEY"),
    Provider(("brightdata.com",), "", "BRIGHTDATA_API_TOKEN"),
    # A local Ollama: no key, nothing to mediate, and no provider's reasoning field sent to a local server.
    Provider(("11434", "localhost", "127.0.0.1"), "ollama", off={}),
)

#: The reasoning-off fields for a host with no row, or a row that declares none (`off=None`).
DEFAULT_OFF = THINKING_OFF


def row_for(base_url: str) -> Provider | None:
    """The first row one of whose needles is in `base_url` (lowercased); None when no row knows the host."""
    u = (base_url or "").lower()
    if not u:
        return None
    for row in ROWS:
        if any(n in u for n in row.needles):
            return row
    return None


def reasoning_off(base_url: str, *, asked: bool) -> dict:
    """The request fields that turn reasoning off at `base_url`: the row's, when the caller `asked` or the row
    sends them `always`; `{}` otherwise. A copy: callers merge it into their body."""
    row = row_for(base_url)
    if not (asked or (row is not None and row.always)):
        return {}
    off = row.off if row is not None and row.off is not None else DEFAULT_OFF
    return {k: (dict(v) if isinstance(v, dict) else v) for k, v in off.items()}


def key_env_for(base_url: str) -> str:
    row = row_for(base_url)
    return row.key_env if row else ""


def family_of(base_url: str) -> str:
    row = row_for(base_url)
    return row.family if row else ""


def label_for(base_url: str) -> str:
    row = row_for(base_url)
    return row.label if row else ""
