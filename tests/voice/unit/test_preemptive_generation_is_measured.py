"""The model does not start on an unfinished sentence: LiveKit's preemptive generation is off by default (V2-931)."""
from __future__ import annotations


def test_the_model_does_not_start_on_an_unfinished_sentence_by_default():
    """V2-931 — a turn ACTS (it commissions work, answers a waiting question, sends). Started on the ear's EAGER end
    of turn it did all of that for a sentence he had not finished: measured 2026-11-17, a draft never spoken opened
    an errand and asked him about it. The model starts when the ear CONFIRMS the turn."""
    import inspect

    from voice.engine.core.config import Settings
    from voice.engine.pipeline import child_session
    assert Settings.model_fields["preemptive_generation"].default is False if hasattr(Settings, "model_fields") \
        else Settings().preemptive_generation is False
    for mod in (child_session,):
        src = inspect.getsource(mod)
        assert '"preemptive_generation": {"enabled": SETTINGS.preemptive_generation}' in src, mod.__name__
        assert '{"enabled": True}' not in src
