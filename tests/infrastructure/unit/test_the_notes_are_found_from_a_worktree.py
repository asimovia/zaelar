"""The project notes are ignored by git, so a git worktree never has them: the tests that check code against the notes
must still find the main checkout's, or every PR run from a worktree would skip them without a word.

`tests/notes.py::notes_root` looks at `ZAELAR_NOTES`, then this checkout, then the main checkout (the parent of the
repository's common git dir). A run that finds none skips with one reason, and `conftest.py` counts those skips.
"""
from __future__ import annotations

from tests import _project, notes


def test_an_explicit_ZAELAR_NOTES_wins_and_may_name_the_notes_folder_itself(tmp_path, monkeypatch):
    _project.require()
    root = _project.scratch(tmp_path / "elsewhere")
    monkeypatch.setenv("ZAELAR_NOTES", str(root))
    assert notes.notes_root() == root
    monkeypatch.setenv("ZAELAR_NOTES", str(root / ".meshkore"))
    assert notes.notes_root() == root


def test_a_ZAELAR_NOTES_without_notes_is_ignored_not_trusted(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_NOTES", str(tmp_path))
    assert notes.notes_root() != tmp_path


def test_without_any_notes_the_checkout_itself_is_answered(monkeypatch):
    """So `available()` is False and callers skip, rather than a path that does not exist being returned."""
    monkeypatch.setattr(notes, "_holds_notes", lambda folder: False)
    assert notes.notes_root() == notes.ENGINE
