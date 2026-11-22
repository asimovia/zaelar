"""The forensic capture of a turn must preserve the part that CHANGES (V2-195).

`observer.turn_detail` exists to answer “what did the model see?”—its own docstring says: “why did it
re-escalate during an ambient turn? = look at which window/prompt it saw.” And it was saving `system[:8000]`
from a prompt measuring ~19,000 characters.

The static persona comes first and **`prompt.live_state()` is composed at the END**, so what got cut was
exactly the half that changes every turn: the time, background tasks, the browser block, a wall, a pending
confirmation.

On 2026-08-20, that truncation made five turns from a measured run appear never to have the browser block—
while the browser emitted 74 events in that same run. Three steps into concluding that an entire night of
fixes was invisible to the model, when the only thing missing was the artifact. A diagnosis that truncates
the very evidence it is asked for is worse than having none: it looks like an answer.
"""
from __future__ import annotations

from voice import observer


def _prompt(head: str = "PERSONA", tail: str = "ESTADO", filler: int = 30_000) -> str:
    return head + ("x" * filler) + tail


def test_two_screens_reporting_one_app_are_two_records():
    """V2-884: the flood guard of `widget` events keeps the screen — the second screen's report within 150 ms is a
    report of its own, not a repeat."""
    observer.emit("widget", "state", extra={"id": "youtube", "dev": "phone", "changed": {"playing": "True"}})
    second = observer.emit("widget", "state", extra={"id": "youtube", "dev": "desk", "changed": {"playing": "True"}})
    again = observer.emit("widget", "state", extra={"id": "youtube", "dev": "desk", "changed": {"playing": "True"}})
    assert second is not None and again is None


