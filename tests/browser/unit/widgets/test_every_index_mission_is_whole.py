"""V2-980-T8 · Every widget's line in the index carries a whole mission: what of his it holds and what it can do.

The index cuts `whenToUse` at `brief.INDEX_MISSION`, on a sentence boundary only past half the cut; a mission cut
mid-sentence loses what tells widgets apart (contacts stops at «his saved places,», results at «the report of a
search,»). So the first sentence of every `whenToUse` is whole in the cut: either the whole text fits, or its first
sentence is between half the cut and one character less than it. A whole sentence can still route badly (messaging
used to open with «Find past messages or mail→search_archive», whole and yet only about the archive): that is
measured by text, not here."""
from __future__ import annotations

from widgets import brief, runtime


def _missions() -> list[tuple[str, str]]:
    return [(str(w["id"]), str(w.get("whenToUse") or w.get("title") or "").strip().replace("\n", " "))
            for w in runtime.catalog() if w.get("id")]


#: widgets whose first sentence the index still cuts — each one changes only with a routing measure that wins, so the
#: list may only shrink (V2-980-T8: documento left it with a measure; the rest tied or lost and kept main's text)
STILL_CUT = {"archivos", "contactos", "fotos", "markets", "navegador", "results", "search", "stories", "timer"}


def _cut() -> set[str]:
    return {wid for wid, text in _missions() if not _whole(brief._purpose(text, brief.INDEX_MISSION), text)}


def _whole(shown: str, text: str) -> bool:
    return shown == text or shown.endswith(".")


def test_no_new_widget_opens_with_a_sentence_the_index_cuts():
    new = _cut() - STILL_CUT
    assert not new, (f"the index cuts the first sentence of {sorted(new)}: open `whenToUse` with one sentence of at most "
                     f"{brief.INDEX_MISSION // 2} to {brief.INDEX_MISSION - 1} characters (a shorter one is cut too: the index keeps "
                     f"a boundary only past half the cut) that says what of his it holds and what it does")


def test_the_list_of_cut_missions_only_shrinks():
    fixed = STILL_CUT - _cut()
    assert not fixed, f"{sorted(fixed)} now fit whole: take them off STILL_CUT"


def test_a_first_sentence_longer_than_the_cut_is_caught():
    long = "His files, his folders, his downloads and his torrents: find, download, open them. Then more."
    assert not _whole(brief._purpose(long, brief.INDEX_MISSION), long), "the disarm: a cut sentence must fail the rule"


def test_a_first_sentence_shorter_than_half_the_cut_is_caught_too():
    text = "Search view. For conversational weather or web questions use web_search with the place and date in it."
    assert not _whole(brief._purpose(text, brief.INDEX_MISSION), text), "a short opening sentence is cut through too"
