"""nucleo/energy/keys.py — single source of truth for "given a base_url, which env var holds its API key?" (V2-098).

Before this module, the same substring→env-var mapping was reimplemented independently in
`nucleo/llm/fast_client.py`, `nucleo/mem_processor.py`, a since-retired auditor client and `nucleo/memllm.py` — and
had already drifted: that client and `memllm.py` only knew 4 endpoints, missing
gemini/mistral/z.ai/deepseek/moonshot entirely. Pointing either at one of the missing endpoints resolves the key
to `""`/`"local"` and fails auth SILENTLY (fail-open masks it) instead of erroring loudly. One list, everyone reads
it — a new endpoint gets added here once instead of in four places that can each forget it.

ROUTING POLICY: every LLM call goes to the provider's own DIRECT endpoint (the rows of `providers.py`) — there is no broker. This
governs *which host to call*, never *whether to reason*: the memory tasks' routes carry a separate, explicit
per-task `disable_thinking` flag, because a model's benchmarked quality can assume reasoning-on (the memory
benchmark rounds). Picking a host is a routing decision; touching `disable_thinking` is a separate,
benchmark-backed one — don't let one quietly relitigate the other.
"""
from __future__ import annotations

import os

from nucleo.energy import providers

# (needle, env var name) for every provider row with a key, in the rows' order — a VIEW of `providers.ROWS`, kept for
# the readers that list the keys (egress's stand-in set, the settings surfaces). The one table is `providers.py`.
_ENDPOINTS: tuple[tuple[str, str], ...] = tuple(
    (needle, row.key_env) for row in providers.ROWS if row.key_env for needle in row.needles)


def key_for_endpoint(base_url: str, *, default: str = "") -> str:
    """Resolve the API key for a base_url by substring match, env-first. `default` is returned both when no
    endpoint matches AND when the matching env var is unset/empty — callers differ on whether that should stay
    `""` (fast_client, an explicit "no key") or `"local"` (mem_processor/memllm, an Ollama-compatible
    sentinel their HTTP client accepts as "any non-empty string")."""
    env_name = providers.key_env_for(base_url)
    return (os.getenv(env_name, "") if env_name else "") or default
