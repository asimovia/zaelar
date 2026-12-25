"""What he said once is never asked of him again: when we could not do it, the fault is ours and the line says so.

Read over every line of the voice pack, in both languages, and not by the keys that were wrong. To ask for a new decision («tell me to
send it») is not to ask him to repeat himself. The briefs of a worker are read by a model, and he never hears them.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

GENESIS = Path(__file__).resolve().parents[4] / "i18n" / "genesis"
ASKS = {"es": r"me lo (repites|dices otra vez|vuelves a decir)|repítemel|repite lo|(dí|píde)melo (otra vez|de nuevo)|me la pides otra vez|vuelve a (pedír|decír)melo",
        "en": r"(say|repeat) (it|that)( again)?\?|(say|tell me) (it |that )?again|ask me (for it )?again|repeat (it|that|yourself)"}
#: his words did not reach us: there is nothing of his to take up
HEARD_NOTHING = {"say_again"}
#: a task that ended and he may order anew: whether that is to repeat himself is not decided. It only gets shorter
OPEN = {"worker_context_lost", "task_life_over", "task_pause_expired", "task_orphaned", "errand_not_started_stopped"}
FOR_A_MODEL = {"worker_brief", "meshkore"}


def _lines(value, key=""):
    if isinstance(value, str):
        yield key, value
    elif isinstance(value, (dict, list)):
        for _, v in value.items() if isinstance(value, dict) else enumerate(value):
            yield from _lines(v, key)


def _asking(code: str) -> set[str]:
    pack = json.loads((GENESIS / code / "voice.json").read_text(encoding="utf-8"))
    return {k for top, v in pack.items() if top not in FOR_A_MODEL for k, line in _lines(v, top) if re.search(ASKS[code], line, re.I)}


@pytest.mark.parametrize("code", ["es", "en"])
def test_no_line_asks_him_to_say_again_what_he_said(code):
    asking = _asking(code)
    assert asking == HEARD_NOTHING | OPEN, "a new one that asks, or one that no longer does and leaves the list"


@pytest.mark.parametrize("code, line", [("es", "¿Me lo repites?"), ("es", "Dímelo otra vez y lo miro."), ("en", "Could you say it again?"),
                                        ("en", "Tell me again and I'll take a look.")])
def test_the_reader_sees_one_that_asks(code, line):
    assert re.search(ASKS[code], line, re.I)


@pytest.mark.parametrize("code, line", [("es", "Dime que lo envíe cuando lo esté."), ("en", "Tell me to send it again when it is."),
                                        ("es", "¿Lo intento otra vez?"), ("en", "Shall we try signing in again?")])
def test_a_new_decision_is_not_to_repeat_himself(code, line):
    assert not re.search(ASKS[code], line, re.I)
