"""Nobody but its owner says a question again (INI-103-T14, CT23). The pulse used to re-tell the newest open question at
his next words, whatever they were about and past the conversation that asked it; its line then bound his next words
to an old question of another task. The question stays shown on its row; only the task that asked may ask again, with
a NEW question. Disarm: restore `nucleo/pulse/ask_remind.py` (or its line, its delay) → red."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_the_pulse_has_no_reminder_of_an_open_question():
    assert importlib.util.find_spec("nucleo.pulse.ask_remind") is None
    from nucleo import style_policy
    assert not hasattr(style_policy, "remind_after_s")
    assert "remind_after_s" not in json.loads((ROOT / "nucleo/genesis.json").read_text())


def test_no_language_carries_a_line_that_says_a_question_again():
    for pack in (ROOT / "i18n/genesis").glob("*/voice.json"):
        assert "worker_ask_reminder" not in json.loads(pack.read_text()), pack
