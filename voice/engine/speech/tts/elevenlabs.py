"""ElevenLabs TTS — remote streaming (V2-035, RELIABLE cloud TTS).

Reason (2026-07-13 report): LOCAL Kokoro (mlx-audio Metal) failed frequently due to GPU contention with Ollama →
slow/choppy/silent voice. For production (and cloud deployment), the voice must ALWAYS work properly; ElevenLabs is
a good cloud TTS with a fast multilingual model (`DEFAULT_MODEL` below, native voice per language). Streaming;
`AgentSession` auto-cancels it on barge-in, just like Cartesia. The key lives in the credential store
(`ELEVENLABS_API_KEY`), NEVER in the repo. It is selected through the UI (⚙ `tts_provider=elevenlabs`) or `ZAELAR_TTS`.
"""
from __future__ import annotations

from livekit.agents import tokenize as _tokenize
from livekit.plugins import elevenlabs as _eleven

from ...core.config import SETTINGS
from ...core import langs as _langs
from .. import voices as _voices
from . import registry

# INI-088, declared once by their owner: v4 Turbo; a 6-character sentence minimum (the stock 20 held a streamed answer
# until a long sentence built up, 0.4-1.4 s); 24 kHz like the table's other voices, so the failover never resamples.
DEFAULT_MODEL, MIN_SENTENCE_LEN, ENCODING = "eleven_v4_turbo", 6, "pcm_24000"


@registry.register("elevenlabs")
def build(**plugin):   # `plugin`: what a caller adds to the plugin (a sample brings its own `http_session`)
    # Multilingual model (`DEFAULT_MODEL`, env ELEVENLABS_MODEL overrides) + language LOCK to the operator's language. Accent drift
    # (English/Portuguese over Castilian Spanish) was addressed in V2-035: (1) native CASTILIAN voice (not the plugin's
    # default Anglo voice), (2) explicit `language` set to the active language → the model does not "guess" or drift.
    # EGRESS: a mediated deployment speaks through egress with its own credential (`nucleo.energy.egress`).
    from nucleo.energy import egress as llm_egress
    base_url, api_key = llm_egress.route_url(llm_egress.base_of("elevenlabs"), SETTINGS.elevenlabs_api_key or "")
    kwargs = dict(
        model=SETTINGS.elevenlabs_model or DEFAULT_MODEL,
        api_key=api_key or None,
        base_url=base_url,
        word_tokenizer=_tokenize.blingfire.SentenceTokenizer(min_sentence_len=MIN_SENTENCE_LEN),
        encoding=ENCODING,
    )
    # Voice: the operator's ⚙ pick > the language's own default (V2-672) > env ELEVENLABS_VOICE_ID.
    voice = _voices.current_voice("elevenlabs") or SETTINGS.elevenlabs_voice_id
    if voice:
        kwargs["voice_id"] = voice
    # Language LOCK: without it the multilingual model drifts to another accent on short or ambiguous text.
    try:
        lang = _langs.current_code()
        if lang:
            kwargs["language"] = lang
    except Exception:
        pass
    return _eleven.TTS(**kwargs, **plugin)
