"""No screen leaks from one test to the next: `voice.screens` is a process registry, and presence read from it must not
depend on the order the suite runs in (a notice said `shown` instead of `owed` after another test touched a screen,
2026-12-05). The two tests below run in file order: the first leaves a screen open and touched, the second must not
see it."""
from __future__ import annotations

from nucleo.pulse import notices
from voice import screens


def test_a_test_that_opens_a_screen_and_touches_it():
    screens.attach("leaky-dev")
    screens.beat("leaky-dev", visible=True)
    screens.touched("leaky-dev")
    assert notices.someone_looking(), "the screen this test opened is seen while it runs"


def test_the_next_test_starts_with_no_screen_open():
    assert screens.open_screens() == [] and not notices.someone_looking()
