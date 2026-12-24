"""V2-980-T8 · Every widget's line in the index carries a whole mission: what of his it holds and what it can do.

The index cuts `whenToUse` at `brief.INDEX_MISSION`; a mission cut mid-sentence lost what told widgets apart (the
messages widget read only «find past messages», the contacts one stopped at «his saved places,»). So the first
sentence of every `whenToUse` fits whole in the cut, and the index shows it whole."""
from __future__ import annotations

import pytest

from widgets import brief, runtime


def _missions() -> list[tuple[str, str]]:
    return [(str(w["id"]), str(w.get("whenToUse") or w.get("title") or "").strip().replace("\n", " "))
            for w in runtime.catalog() if w.get("id")]


@pytest.mark.parametrize("wid,text", _missions(), ids=lambda v: v if isinstance(v, str) and len(v) < 20 else "")
def test_the_index_shows_the_first_sentence_whole(wid, text):
    shown = brief._purpose(text, brief.INDEX_MISSION)
    assert shown == text or shown.endswith("."), (
        f"{wid}: the index shows «{shown}» — open `whenToUse` with one sentence of at most "
        f"{brief.INDEX_MISSION - 1} characters that says what of his it holds and what it does")


def test_a_first_sentence_longer_than_the_cut_is_caught():
    long = "His files, his folders, his downloads and his torrents: find, download, open them. Then more."
    assert not brief._purpose(long, brief.INDEX_MISSION).endswith("."), "the disarm: a cut sentence must fail the rule"
