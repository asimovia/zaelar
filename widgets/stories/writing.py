"""Writing plans, editorial checkpoints and resumable chapter drafts.

The worker writes and evaluates the manuscript. These estimates count only
readable prose, never its outline, interview notes or stage directions.
"""
from math import ceil, isfinite
from i18n import langs
from nucleo import runtime_ids

from . import PRESETS

PROFILES = PRESETS["writing"]


def _text(value, field, *, optional=False):
    if not isinstance(value, str) or not (optional or value.strip()):
        raise ValueError(f"{field} must be text" if optional else f"{field} needs nonempty text")
    return value.strip()


def _chapter(title, taken):  # a stored object: the one mint; ids already stored stay opaque
    return dict(id=runtime_ids.new_id("chp", taken), title=_text(title, "title", optional=True), lines=[],
                notes=[], summary="", question="")


def create(title, profile="story", lang=None, brief="", minutes=None, outline=None, *, taken=()):
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("Choose a profile from " + ", ".join(PROFILES))
    if minutes is None:
        minutes = PROFILES[profile]["minutes"]
    if type(minutes) not in (int, float) or minutes <= 0 or (isinstance(minutes, float) and not isfinite(minutes)):
        raise ValueError("minutes must be a positive duration")
    if lang is None:
        lang = langs.current_code()
    if outline is not None and not isinstance(outline, list):
        raise ValueError("outline must be a list of chapter titles")
    chapters = []
    for t in outline or []:
        chapters.append(_chapter(_text(t, "outline"), {c["id"] for c in chapters}))
    return dict(id=runtime_ids.new_id("bok", taken), title=_text(title, "title"), profile=profile,
                lang=_text(lang, "lang"), brief=_text(brief, "brief", optional=True),
                minutes=minutes, chapters=chapters, cast={}, music="", final=False)


def _line(line):
    if not isinstance(line, dict):
        raise ValueError("Each line needs {text, speaker?, effect?}")
    result = dict(text=_text(line.get("text"), "text"),
                  speaker=_text(line.get("speaker", "narrator"), "speaker"))
    if line.get("effect"):
        result["effect"] = _text(line["effect"], "effect")
    return result


def _index(chapters, chapter):
    for i, row in enumerate(chapters):
        if str(chapter) in (row["id"], str(i + 1)):
            return i
    raise ValueError("Choose an existing chapter id or number starting at 1")


def update(book, chapter=None, title=None, lines=None, replace=False, notes=None,
           summary=None, question=None, final=False):
    """Apply one revision atomically. A final-only request validates existing work."""
    chapters = list(book["chapters"])
    if type(replace) is not bool or type(final) is not bool:
        raise ValueError("replace and final must be booleans")
    if replace and not lines:
        raise ValueError("Replacement needs new lines")
    if chapter is None and final and all(v is None for v in (title, lines, notes, summary, question)):
        if not chapters:
            raise ValueError("Write at least one chapter")
        chapter = len(chapters)
    if chapter is None:
        chapters.append(_chapter(title or "", {c["id"] for c in chapters}))
        chapter = len(chapters)
    index = _index(chapters, chapter)
    row = chapters[index] = chapters[index].copy()
    for field, value in (("title", title), ("summary", summary), ("question", question)):
        if value is not None:
            row[field] = _text(value, field, optional=field != "title")
    if notes is not None:
        row["notes"] = [*row["notes"], _text(notes, "notes")]
    if lines is not None:
        if not isinstance(lines, list) or not lines:
            raise ValueError("lines must be a nonempty list")
        row["lines"] = ([] if replace else row["lines"]) + [_line(line) for line in lines]
    if final:
        state = progress(dict(book, chapters=chapters, final=False))
        if not state["ready"]:
            raise ValueError(state['guidance'])
    book.update(chapters=chapters, final=final)
    return row


def _checkpoint(chapter, target, interview):
    words = sum(len(line["text"].split()) for line in chapter["lines"])
    gap = chapter["question"]
    if not gap and interview and not chapter["notes"]:
        gap = "missing_source"
    if not gap and not words:
        gap = "missing_text"
    return dict(id=chapter["id"], title=chapter["title"], words=words, target_words=target,
                summary=chapter["summary"], question=chapter["question"], gap=gap)


def progress(book):
    profile = PROFILES[book["profile"]]
    budget = ceil(book["minutes"] * profile["wpm"])
    size, extra = divmod(budget, max(1, len(book["chapters"])))
    rows = [_checkpoint(c, size + (i < extra), book["profile"] == "memoir")
            for i, c in enumerate(book["chapters"])]
    words = sum(r["words"] for r in rows)
    focus = next((r for r in rows if r["question"]), None)
    if not focus:
        focus = next((r for r in rows if r["gap"]), None)
    ready = bool(rows) and not focus
    if ready and not book["final"] and words < budget:
        focus = min(rows, key=lambda row: row["words"])
    guidance = (focus["gap"] or "below_estimate") if focus else ("review" if rows else "outline")
    return dict(words=words, target_words=budget, minutes=round(words / profile["wpm"], 2),
                remaining_words=max(0, budget - words), ready=ready,
                complete=ready and book["final"], next_chapter=focus["id"] if focus else "",
                guidance=guidance, chapters=rows)
