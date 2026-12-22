"""The PROVIDER catalog per piece and what the UI needs to show it (from `server/config_api.py`, refactor2710-13
T-03): the hints for each dropdown, which Brain Worker CLI is installed on THIS machine, and the catalog in the
instance language with that detection injected. `config_api._model_mismatch` validates a save against it."""
from __future__ import annotations


# PROVIDER catalog per piece (hints for UI dropdowns). It is not exhaustive and does not force anything — the user
# can type a model/base_url manually; this only speeds up selection. Cloud vs local is marked.
_PROVIDER_CATALOG = {
    "fast": {                       # FlashBrain — NON-reasoner, per invocation
        # CLOSED ON PURPOSE (2026-08-12, operator rule): the FlashBrain model is CHOSEN from a list, not typed, and
        # the list only contains benchmark-approved choices. A bad model here does not throw a clean error: it gives
        # an agent that does the wrong thing (the grok veto exists exactly for that), which is indistinguishable from
        # a bug. Therefore excluded: `xai`/grok (VETOED in the voice layer — it misroutes memory questions and sends
        # research to `web_search`, re-measured §9.1.b), direct `openai` and `mistral` (not benchmark-endorsed as
        # the voice brain), and `zai` (reasoner → violates voice=non-reasoner).
        "providers": [
            # 2026-08-14 — DeepSeek DIRECT is the production default: its endpoint OBEYS `thinking:{"type":"disabled"}`.
            # Measured with the real voice prompt, 6 turns: TTFT p50 1.01s, worst case 1.30s, 0 reasoning tokens —
            # voice=non-reasoner is a hard invariant, not a preference.
            # 2026-12-22 — the model table's voice titular again (operator): measured with the real manager prompt it
            # called the tool 19 of 20 times at p95 1.7 s. inference.net (same model, `reasoning_effort: none`) is
            # its stand-in.
            {"id": "deepseek", "label": "DeepSeek (recommended)",
             "base_url": "https://api.deepseek.com", "key_env": "DEEPSEEK_API_KEY", "cloud": True,
             "models": ["deepseek-v4-flash", "deepseek-v4-pro"]},
            {"id": "inference_net", "label": "inference.net",
             "base_url": "https://api.inference.net/v1", "key_env": "INFERENCE_NET_API_KEY", "cloud": True,
             "models": ["deepseek-v4.1-flash"]},
            # Groq left this list on 2026-10-28: the one model it served here no longer exists (the models table's
            # `retired.groq`, 404 model_not_found), and a dropdown entry that cannot work is a stale datum.
            {"id": "ollama", "label": "Ollama (local and free — slower)",
             "base_url": "http://localhost:11434/v1", "key_env": "", "cloud": False,
             "models": ["qwen3.8:27b"]},
        ],
        "closed_models": True,      # the UI renders a dropdown, not a text field
        # User-facing (shown under the section). Why these and only these: non-reasoners only (the voice turn must
        # close fast); each listed endpoint obeys its own reasoning-off field (`nucleo/energy/providers.py`).
        "note": "Fast models that answer without a reasoning pause, so spoken replies stay quick. "
                "The provider sets the address: there is no URL to type.",
    },
    "code_agent": {                 # Brain Workers — the headless agent that DRIVES tasks
        # REAL models per provider (2026-08-12). This list used to be EMPTY for both, so the UI rendered a free
        # field: the operator switched to Codex and the previous provider's `glm-5.2` values remained — a model
        # Codex does not serve — and the task died with "There's an issue with the selected model". A provider may
        # only offer ITS models.
        "providers": [
            {"id": "claude_code", "label": "Claude Code (CLI)", "cloud": True,
             # TWO families, and both are legitimate for THIS provider: the own-license aliases, and the
             # Anthropic-compatible RELAY rung models (`workers/providers/`), because Claude Code still drives —
             # only the endpoint underneath changes. Leaving relay models out would mark the operator's working
             # TODAY config as invalid (claude_code + glm-5.2 + Z.AI endpoint), and that config is correct.
             # glm-5.3 (live 2026-08-14) VERIFIED against the real coding-plan endpoint. Two things worth knowing,
             # both measured: (1) asking for `glm-5.2` already returns `model: "glm-5.3"` — the plan upgraded under
             # us, so the old value was describing something that no longer ran; (2) the endpoint DOES validate the
             # name (an invented model gets error 1214), so this is an alias, not a free-for-all. `glm-5.2` stays
             # listed because it is still accepted. NOTE: 5.3 is a REASONER (its first content block is `thinking`)
             # — fine for workers, never for the voice layer.
             "models": ["opus", "sonnet", "sonnet[1m]", "opus[1m]", "glm-5.4",
                        "glm-5.3", "glm-5.2", "glm-4.6", "kimi-k2.6"],
             # It can restrict Bash to our bridges only (single-writer invariant) → the only backend valid for
             # untrusted input (deny_tools) and cluster dev workers; glm-*/kimi-* are the relay tiers' models
             # (nucleo/workers/providers/), live only while that endpoint is the active tier.
             "note": "Its tools can be limited to the agent's own, so it is the one used for content that comes "
                     "from outside. The glm-* and kimi-* models need their provider's plan."},
            {"id": "codex", "label": "Codex (CLI)", "cloud": True,
             # VERIFIED against the list returned by the model server itself (2026-08-12): these are the three.
             # There is no 5.6 family available — a `gpt-5.6-*` in config.toml is not served by the API.
             "models": ["gpt-5.5", "gpt-5.4", "gpt-5.4-mini"],
             # No tool allowlist, only sandbox modes: refused for untrusted input and dev workers.
             "note": "Runs with a full shell and no tool limits, so it is never used for content that comes "
                     "from outside."},
            {"id": "grok_build", "label": "Grok Build (CLI)", "cloud": True, "key_env": "XAI_API_KEY",
             # VERIFIED with `grok models` against the real account (2026-08-13).
             "models": ["grok-4.5", "grok-4.6", "grok-build-0.1", "grok-4.3",
                        "grok-4.20-0309-non-reasoning"],
             # Same wire format and allowlist syntax as Claude Code (it enforces `--deny Bash(...)`), so it can
             # hold the single-writer invariant, unlike Codex.
             "note": "Its tools can be limited like Claude Code's. Billed per use: a short turn costs about $0.03."},
        ],
        "closed_models": True,
        # PRESETS (2026-08-13, operator request): a Brain Worker option is not "a provider"; it is the COMBINATION
        # of who drives (the CLI) and who reasons underneath (the endpoint + its model). Picking the three pieces by
        # hand is where mismatches happened (`glm-5.2` on Codex, `gpt-5.5` on Z.AI): a preset moves them TOGETHER in
        # one step. The operator can still fine-tune manually afterwards.
        "presets": [
            {"id": "cc_zai", "label": "Claude Code + Z.AI (GLM-5.2)", "provider": "claude_code",
             "base_url": "https://api.z.ai/api/anthropic", "model": "glm-5.2", "key_env": "Z_AI_API_KEY",
             "billing": "subscription", "cost": "GLM coding plan (flat rate)",
             "note": "Flat-rate coding plan, not pay-per-token. Quota is WEEKLY and when it "
                     "runs out everything on this tier dies at once — that is what the relay chain exists for."},
            {"id": "cc_deepseek", "label": "Claude Code + DeepSeek V4", "provider": "claude_code",
             "base_url": "https://api.deepseek.com/anthropic", "model": "deepseek-v4-flash",
             "key_env": "DEEPSEEK_API_KEY",
             "billing": "per_token", "cost": "~$0.14/$0.28 per Mtok (v4-flash)",
             # Its gateway answers a Claude alias with `400 — The supported API model names are deepseek-v4-pro
             # or deepseek-v4-flash`: compatible in the protocol is not compatible in the catalog.
             "note": "Use the DeepSeek model names: its endpoint does not accept Claude aliases. The cheapest of the "
                     "presets."},
            {"id": "grok45", "label": "Grok Build + Grok 4.5", "provider": "grok_build",
             "base_url": "", "model": "grok-4.5", "key_env": "XAI_API_KEY",
             "billing": "per_token", "cost": "pay per use (~$0.03 a short turn)",
             "note": "Native xAI agent CLI. Grok 4.6 ($2/$6 per Mtok, 500k ctx, reasoning) is selectable as the "
                     "model if quality beats cost."},
            {"id": "cc_local", "label": "Claude Code + local licence", "provider": "claude_code",
             "base_url": "", "model": "", "key_env": "",
             "billing": "licence", "cost": "your own Claude licence",
             "note": "LOCAL ONLY — a browser login does not exist inside a container, so this tier cannot be the "
                     "cloud's coverage. It is the last rung of the relay chain."},
        ],
        "note": "Headless agent that drives tasks (memory/web/code). Per-task-type model optional. "
                "Each provider serves ONLY its own models. Pick a preset to move CLI + endpoint + model together.",
    },
    "memory_processor": {           # write HEART (mem_processor / pill distiller)
        "providers": [
            # the titular of config/models.default.json §memory_writer
            {"id": "deepseek", "label": "DeepSeek (default)",
             "base_url": "https://api.deepseek.com", "key_env": "DEEPSEEK_API_KEY", "cloud": True,
             "models": ["deepseek-flash", "deepseek-v4-flash"]},
            {"id": "openai", "label": "OpenAI (fallback)",
             "base_url": "https://api.openai.com/v1", "key_env": "OPENAI_API_KEY", "cloud": True,
             "models": ["gpt-4.1-mini"]},
            {"id": "ollama", "label": "Ollama (local — only if local usage is accepted)", "base_url": "http://localhost:11434/v1",
             "key_env": "", "cloud": False, "models": ["qwen3.8:27b"]},
        ],
        # Chosen with data, not by provider reputation; the defaults live in the model table. gpt-4o-mini is vetoed:
        # it files an allergy under slot=operator.diet, and a slot invalidates every earlier pill with that slot.
        "note": "Runs off the voice path; how completely it writes is what recall depends on most. "
                "deepseek-v4-flash by default, gpt-4.1-mini as fallback. gpt-4o-mini is not offered: it files an "
                "allergy under the diet slot, and a later diet change would erase it.",
    },
    "triage": {                     # messaging classifier (WhatsApp/Telegram relevance)
        "providers": [
            {"id": "xai", "label": "xAI grok (cheap, uses existing credit)", "base_url": "https://api.x.ai/v1",
             "key_env": "XAI_API_KEY", "cloud": True, "models": ["grok-4.20-0309-non-reasoning"]},
            {"id": "openai", "label": "OpenAI", "base_url": "https://api.openai.com/v1",
             "key_env": "OPENAI_API_KEY", "cloud": True, "models": ["gpt-4o-mini"]},
            {"id": "ollama", "label": "Ollama (local — PRIVATE, nothing leaves the machine)", "base_url": "http://localhost:11434/v1",
             "key_env": "", "cloud": False, "models": ["qwen3.8:27b"]},
        ],
        "note": "⚠️ PRIVACY: in external mode, personal messages LEAVE to the cloud (that is why it used to be local). "
                "Simple classification task (no tool-routing) → grok is fine. Operator accepted the tradeoff (battery).",
    },
    "memory_embed": {
        "providers": [
            {"id": "auto", "label": "Auto (ollama→fastembed→hash)", "cloud": False},
            {"id": "ollama", "label": "Ollama (local)", "cloud": False, "models": ["embeddinggemma", "bge-m3"]},
            {"id": "fastembed", "label": "fastembed (local CPU)", "cloud": False},
            {"id": "openai", "label": "OpenAI (cloud)", "cloud": True, "key_env": "OPENAI_API_KEY"},
            {"id": "voyage", "label": "Voyage (cloud)", "cloud": True, "key_env": "VOYAGE_API_KEY"},
        ],
        "note": "Changing the embedding REQUIRES re-embed (memory/reembed.py). Local by default.",
    },
    "memory_rerank": {
        "providers": [
            {"id": "local", "label": "Local (jina, CPU/free)", "cloud": False},
            {"id": "openai", "label": "OpenAI (listwise, cloud)", "cloud": True, "key_env": "OPENAI_API_KEY"},
            {"id": "cohere", "label": "Cohere (cloud)", "cloud": True, "key_env": "COHERE_API_KEY"},
            {"id": "voyage", "label": "Voyage (cloud)", "cloud": True, "key_env": "VOYAGE_API_KEY"},
            {"id": "off", "label": "Disabled", "cloud": False},
        ],
        "note": "Reorders LONG recall (off-hot-path). Local raises recall@1 at no cost.",
    },
}


def _detected_code_agents() -> dict:
    """Which Brain Worker CLI is installed on THIS machine, and with which default version/model?

    This exists because the UI offered both providers equally without checking whether the binary was present: the
    operator picked Codex, saved, and the failure appeared minutes later inside a dead task. Choosing a provider that
    is not installed must be visible BEFORE saving, in the dropdown itself.

    Cheap (local `--version`) and NEVER raises: if detection fails, the UI simply marks nothing."""
    det: dict = {}
    try:
        from nucleo.workers.providers import codex as _cx
        det["codex"] = _cx.detect()
    except Exception:
        det["codex"] = {"installed": False}
    try:
        import subprocess

        from nucleo.workers.providers import claude as _cc
        path = _cc._find_claude()
        det["claude_code"] = {"installed": bool(path), "path": path, "version": "", "default_model": ""}
        if path:
            # Show the version HERE too. Codex and Grok showed it while Claude Code did not, so in the panel the
            # PRODUCTION provider was the only one without a badge — exactly the asymmetry that makes you doubt
            # whether it was really detected. `claude --version` answers "2.1.212 (Claude Code)": the first token is
            # the version.
            try:
                r = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=8)
                det["claude_code"]["version"] = ((r.stdout or r.stderr or "").strip().split() or [""])[0]
            except Exception:
                pass
    except Exception:
        det["claude_code"] = {"installed": False}
    try:
        from nucleo.workers.providers import grok as _gk
        det["grok_build"] = _gk.detect()
    except Exception:
        det["grok_build"] = {"installed": False}
    return det


def _localized(catalog: dict) -> dict:
    """The catalog's human prose (labels, notes, preset costs) in the INSTANCE language: `config.catalog.<section>…`
    in the ui pack, with the English literal above as the fallback. Ids, models and URLs are never translated, and a
    pure brand label simply has no key. Copies all the way down: the module catalog is a constant."""
    from i18n import runtime as _rt

    def words(d: dict, base: str) -> dict:
        return {**d, **{f: _rt.text(f"{base}.{f}", d[f]) for f in ("label", "note", "cost") if d.get(f)}}

    out = {}
    for sec, conf in catalog.items():
        c = words(conf, f"config.catalog.{sec}")
        for lst in ("providers", "presets"):
            if lst in c:
                c[lst] = [words(p, f"config.catalog.{sec}.{lst[:-1]}.{p['id']}") for p in c[lst]]
        out[sec] = c
    return out


def _catalog_for_ui() -> dict:
    """The catalog, in the instance language, with CLI detection INJECTED into each `code_agent` provider (copies:
    the module catalog is a constant and is not mutated)."""
    cat = _localized(_PROVIDER_CATALOG)
    try:
        det = _detected_code_agents()
        ca = dict(cat["code_agent"])
        provs = []
        for p in ca.get("providers", []):
            p = dict(p)
            d = det.get(p["id"]) or {}
            p["detected"] = bool(d.get("installed"))
            if d.get("version"):
                p["version"] = d["version"]
            # A default already used by the CLI beats anything we would choose — BUT only if that model exists. The
            # real case motivating this guard: `~/.codex/config.toml` requested `gpt-5.6-sol`, which the API does
            # not serve for this account; using it as the default would have proposed a model in the UI that was
            # doomed to fail, while silently discarding it would have hidden that the config points at something
            # nonexistent.
            dm = d.get("default_model") or ""
            if dm:
                if dm in (p.get("models") or []):
                    p["default_model"] = dm
                else:
                    p["stale_default"] = dm
            provs.append(p)
        ca["providers"] = provs
        # PRESETS: each one is marked READY or not, and why. A preset that cannot work (missing CLI or missing key)
        # must be visible BEFORE selection: choosing it blindly is what produced a dead task with no apparent
        # relation to what the operator had saved.
        import os as _os
        pres = []
        for p in ca.get("presets", []):
            p = dict(p)
            d = det.get(p["provider"]) or {}
            cli_ok = bool(d.get("installed"))
            env = p.get("key_env") or ""
            key_ok = (not env) or bool((_os.getenv(env) or "").strip())
            p["cli_ok"], p["key_ok"], p["ready"] = cli_ok, key_ok, bool(cli_ok and key_ok)
            p["blocked_by"] = ("cli" if not cli_ok else ("key" if not key_ok else ""))
            pres.append(p)
        ca["presets"] = pres
        cat["code_agent"] = ca
    except Exception:
        pass
    return cat
