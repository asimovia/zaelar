"""nucleo/llm/model_spec.py — the "which model, from where" selection type (split out of fast_client.py,
2026-08-17 modularization pass). `ModelSpec` and its two composers (`spec_from_config`, `available`) are pure
provider-detection/URL/key resolution with zero I/O and zero coupling to the streaming client itself — the
audit that led to this split found them a genuinely separable concern from `fast_client.py`'s actual HTTP/SSE
transport code. Re-exported from `fast_client.py` (imported there by name across many callers: `nucleo/workers/brief.py`,
`nucleo/llm/provider_chain.py`, `voice/engine/pipeline/agent.py`, etc. — none of them needed to change).

Hard project rule (preserved from the original docstring): model PER INVOCATION, never a global model env
variable — concurrent sessions may use different models without interfering."""
from __future__ import annotations

from dataclasses import dataclass

from loguru import logger

@dataclass(frozen=True)
class ModelSpec:
    """Model selection PER INVOCATION. Never a global model env variable."""
    model: str
    base_url: str | None = None
    api_key: str | None = None
    provider: str = "inference_net"    # the default endpoint's label (`_FALLBACK_BASE`) | 'ollama' (local) | …

    def is_local(self) -> bool:
        """True when pointing to a local endpoint (Ollama) — no cloud, no per-token cost."""
        if self.provider == "ollama":
            return True
        u = (self.base_url or "").lower()
        return "11434" in u or "localhost" in u or "127.0.0.1" in u

    def resolved_base_url(self) -> str:
        if self.base_url:
            return self.base_url
        if self.is_local():
            return "http://localhost:11434/v1"
        return _FALLBACK_BASE

    def resolved_api_key(self) -> str:
        if self.api_key:
            return self.api_key
        if self.is_local():
            return "ollama"        # Ollama acepta cualquier no-vacío
        # Cloud without an explicit key → credential FROM THE ENVIRONMENT (power-user fallback). The KEY is a credential,
        # not model selection, so reading it from env does NOT violate "model per invocation". Inherited contract:
        # Explicit FAST_API_KEY wins; otherwise resolve BY ENDPOINT (single resolver, `nucleo/energy/keys.py`).
        import os
        fast = os.getenv("FAST_API_KEY")
        if fast:
            return fast
        from nucleo.energy.keys import key_for_endpoint
        return key_for_endpoint(self.resolved_base_url())

    def _is_zai(self) -> bool:
        """The coding-plan (Anthropic-compatible) endpoint ONLY. Z.ai's pay-per-use credits live at
        `/api/paas/v4`, which is OpenAI-compatible: matching it here would force it down `_complete_zai`'s
        `/v1/messages` path and buy a 404 that looks exactly like an outage. Same host, two protocols —
        the URL segment is what tells them apart (V2-462)."""
        u = self.resolved_base_url().lower()
        return "api.z.ai" in u and "/paas/" not in u

    def reasoning_off(self, *, asked: bool = True) -> dict:
        """The request fields that turn this endpoint's reasoning OFF — HOW is the provider's row
        (`nucleo/energy/providers.py`: DeepSeek's `thinking`, Gemini's `reasoning_effort`, nothing for OpenAI, which
        400s on an unknown field); WHETHER is the caller's (`asked`). A row may send them on every call (`always`)."""
        from nucleo.energy import providers
        return providers.reasoning_off(self.resolved_base_url(), asked=asked)



# Fallback si `config/v2.json` no trae modelo (fresh install) o si leerlo revienta — auditoría 2026-07-26,
# hallazgo P3: hasta ese fix era `x-ai/grok-4-fast-non-reasoning`, un modelo BANEADO en el FlashBrain (CLAUDE.md
# §fast: "grok mis-rutea memoria→widget_data, causa conversaciones absurdas") — justo el peor caso posible para un
# fallback de emergencia.
#
# It is the model table's voice titular (`voice_brain`), by the operator's rule.
# Un fallback que apunta a otro modelo distinto del titular es un cambio de cerebro SILENCIOSO justo en el
# momento en que la config no se puede leer: se nota en la calidad de las respuestas y en la factura, nunca en un
# error. `_FALLBACK_BASE` va pegado al nombre: the model id only exists on that endpoint's catalog, so separating
# them leaves a 400 waiting. It is also the default endpoint of a `ModelSpec` with no base URL.
_FALLBACK_MODEL = "deepseek-v4.1-flash"
_FALLBACK_BASE = "https://api.inference.net/v1"


def _provider_label(stored: str, base: str | None) -> str:
    """The provider LABEL the spec carries (cosmetic everywhere but `ollama`, which drives `is_local`).
    A stored label that CONTRADICTS the endpoint the traffic actually goes to loses to the URL (V2-657,
    measured live 2026-09-10: a v2.json carried a stale provider label while every request went to
    api.deepseek.com — and observability printed the stale name on every turn). `ollama`
    is honoured as stored because it IS routing, not a label."""
    s = (stored or "").strip().lower()
    if s == "ollama":
        return s
    # No base URL stored: the spec resolves to the default endpoint, so that endpoint's row names it.
    from nucleo.energy import providers
    if not (base or "").strip():
        return providers.label_for(_FALLBACK_BASE)
    # The endpoint's row names it; a row that names nothing, or a host no row knows, keeps the stored label.
    return providers.label_for(base) or s or providers.label_for(_FALLBACK_BASE)


def spec_from_config() -> ModelSpec:
    """Builds the default `ModelSpec` from `config/v2` (managed by the UI; env = power-user fallback).
    The caller may ignore it and pass its own spec (model per invocation)."""
    try:
        from config import v2 as _v2
        cfg = _v2.fast_model_spec()
        model = cfg.get("model") or _FALLBACK_MODEL
        base = cfg.get("base_url") or None
        # The fallback model TRAVELS WITH ITS ENDPOINT. Falling back on the name alone would send
        # a model to whatever endpoint happens to be the default, whose catalog may name it differently — the
        # exact naming trap that once shipped the workers' DeepSeek rung broken (400 on every request, invisible
        # because a relay rung only runs once the titular is already down).
        if model == _FALLBACK_MODEL and not base:
            base = _FALLBACK_BASE
        return ModelSpec(
            model=model,
            base_url=base,
            api_key=cfg.get("api_key") or None,
            provider=_provider_label(cfg.get("provider") or "", base),
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"fast spec_from_config fallback (usando defaults): {e}")
        return ModelSpec(model=_FALLBACK_MODEL, base_url=_FALLBACK_BASE, provider=_provider_label("", _FALLBACK_BASE))


def available(spec: ModelSpec | None = None) -> bool:
    """True if this spec has a usable credential (local always; cloud requires api_key)."""
    spec = spec or spec_from_config()
    return bool(spec.resolved_api_key())
