"""V2-980-T8 · Every widget's line in the index carries a whole mission: what of his it holds and what it can do.

The index cuts `whenToUse` at `brief.INDEX_MISSION`; a mission cut mid-sentence lost what told widgets apart (the
messages widget read only «find past messages», the contacts one stopped at «his saved places,»). So the first
sentence of every `whenToUse` fits whole in the cut, and the index shows it whole."""
from __future__ import annotations

from widgets import brief, runtime


def _missions() -> list[tuple[str, str]]:
    return [(str(w["id"]), str(w.get("whenToUse") or w.get("title") or "").strip().replace("\n", " "))
            for w in runtime.catalog() if w.get("id")]


#: widgets whose first sentence the index still cuts — each one changes only with a routing measure that wins, so the
#: list may only shrink (V2-980-T8: messaging and documento left it measured; the rest tied or lost)
STILL_CUT = {"archivos", "contactos", "fotos", "markets", "navegador", "results", "search", "stories", "timer"}


def _cut() -> set[str]:
    return {wid for wid, text in _missions() if not _whole(brief._purpose(text, brief.INDEX_MISSION), text)}


def _whole(shown: str, text: str) -> bool:
    return shown == text or shown.endswith(".")


def test_no_new_widget_opens_with_a_sentence_the_index_cuts():
    new = _cut() - STILL_CUT
    assert not new, (f"the index cuts the first sentence of {sorted(new)}: open `whenToUse` with one sentence of at most "
                     f"{brief.INDEX_MISSION - 1} characters that says what of his it holds and what it does")


def test_the_list_of_cut_missions_only_shrinks():
    fixed = STILL_CUT - _cut()
    assert not fixed, f"{sorted(fixed)} now fit whole: take them off STILL_CUT"


def test_a_first_sentence_longer_than_the_cut_is_caught():
    long = "His files, his folders, his downloads and his torrents: find, download, open them. Then more."
    assert not _whole(brief._purpose(long, brief.INDEX_MISSION), long), "the disarm: a cut sentence must fail the rule"
