"""Writing plans, editorial checkpoints and resumable chapter drafts.

The worker writes and evaluates the manuscript. These estimates count only
readable prose, never its outline, interview notes or stage directions.
"""
from math import ceil
from uuid import uuid4

PROFILES = {
    "child": dict(minutes=12, wpm=110, chapters=1, guide=(
        "Choose an age-appropriate voice and a tangible wish. Build three escalating "
        "attempts, a refrain listeners can join, a choice and a reassuring resolution.")),
    "story": dict(minutes=20, wpm=135, chapters=3, guide=(
        "Open in a scene, complicate the central desire, then pay off the opening. "
        "Use dialogue and sensory details. Resolve the main question.")),
    "novel": dict(minutes=420, wpm=145, chapters=24, guide=(
        "Plan acts, cast, motivations and turning points. Write linked scenes in "
        "batches. Track timeline, promises and changes of viewpoint in summaries. "
        "Resolve each arc and review continuity across the complete draft.")),
    "essay": dict(minutes=30, wpm=140, chapters=4, guide=(
        "Frame a question and thesis, develop evidence with concrete examples, "
        "test the strongest objection and synthesize. Flag unsupported claims "
        "and never invent citations.")),
    "memoir": dict(minutes=300, wpm=130, chapters=12, guide=(
        "Interview, one focused question at a time. Ask which memories to feature or omit. "
        "Offer origins, childhood, adolescence, career, relationships, maturity and later "
        "life as optional starting points. Capture each answer as notes before drafting "
        "in the author's voice. Never invent life events, dates or quotations. On return "
        "recap the last scene, identify one gap and invite a specific memory of a place, "
        "person, decision or consequence. Save the next question. Clear it when resolved "
        "or skipped. Stop at a question when a fact is missing.")),
}


def _text(value, field, *, optional=False):
    if not isinstance(value, str) or not (optional or value.strip()):
        raise ValueError(f"{field} must be text" if optional else f"{field} needs nonempty text")
    return value.strip()


def _chapter(title):
    return dict(id=uuid4().hex, title=_text(title, "title", optional=True), lines=[],
                notes=[], summary="", question="")


def create(title, profile="story", lang="en", brief="", minutes=None, outline=None):
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("Choose a profile from " + ", ".join(PROFILES))
    if minutes is None:
        minutes = PROFILES[profile]["minutes"]
    if type(minutes) is not int or minutes < 1:
        raise ValueError("minutes must be a positive whole number")
    if outline is not None and not isinstance(outline, list):
        raise ValueError("outline must be a list of chapter titles")
    return dict(id=uuid4().hex, title=_text(title, "title"), profile=profile,
                lang=_text(lang, "lang"), brief=_text(brief, "brief", optional=True),
                minutes=minutes, chapters=[_chapter(_text(t, "outline")) for t in outline or []],
                cast={}, music="", final=False)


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
        chapters.append(_chapter(title or ""))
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
            raise ValueError(f"Draft: {state['words']}/{state['target_words']} words. {state['guidance']}")
    book.update(chapters=chapters, final=final)
    return row


def _checkpoint(chapter, target, interview):
    words = sum(len(line["text"].split()) for line in chapter["lines"])
    gap = chapter["question"]
    if not gap and interview and not chapter["notes"]:
        gap = "Ask for an actual memory for this chapter and save it as notes."
    if not gap and words < ceil(target / 4):
        gap = "Develop this chapter with concrete scenes or examples."
    return dict(id=chapter["id"], title=chapter["title"], words=words, target_words=target,
                summary=chapter["summary"], question=chapter["question"], gap=gap)


def progress(book):
    profile = PROFILES[book["profile"]]
    budget = book["minutes"] * profile["wpm"]
    size, extra = divmod(budget, max(1, len(book["chapters"])))
    rows = [_checkpoint(c, size + (i < extra), book["profile"] == "memoir")
            for i, c in enumerate(book["chapters"])]
    words = sum(r["words"] for r in rows)
    focus = next((r for r in rows if r["question"]), None)
    if not focus:
        focus = next((r for r in rows if r["gap"]), None)
    if not focus and rows and words < ceil(budget * .9):
        focus = min(rows, key=lambda r: r["words"])
    guidance = "Review the full text for continuity, requested length and closure."
    if not rows:
        guidance = "Plan the chapters in the author's language."
    elif focus:
        guidance = focus["gap"] or "Expand the shortest section toward the requested duration."
    ready = bool(rows) and not focus
    return dict(words=words, target_words=budget, minutes=round(words / profile["wpm"], 2),
                remaining_words=max(0, budget - words), ready=ready,
                complete=ready and book["final"], next_chapter=focus["id"] if focus else "",
                guidance=guidance + " " + profile["guide"], chapters=rows)
