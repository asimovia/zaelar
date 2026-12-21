"""The document's text read as BLOCKS (headings, paragraphs) and the bound errand's PROCESS view.
The units the card renders and `goto` aims at, the outline `view_data` declares, and the narrative derived from the
dispatcher's live record of a REPORT errand (V2-644).
"""
from __future__ import annotations


#: The process view keeps the same bounds as the results sheet's live view (`widgets/results/live.py`).
_MAX_PHASES = 40
_MAX_PHASE_CHARS = 160


def _clean_phases(raw) -> list:
    if not isinstance(raw, (list, tuple)):
        return []
    return [str(x)[:_MAX_PHASE_CHARS] for x in raw if str(x or "").strip()][-_MAX_PHASES:]


def _process(db: dict):
    """Read live progress from the dispatcher to avoid stale copies. Otherwise show finish_task history,
    always a dict with alive=False and empty phases for a plain document."""
    tid = str(db.get("task") or "")
    stored = _clean_phases(db.get("process"))
    if not tid and not stored:
        return {"alive": False, "phases": [], "title": ""}
    live = {}
    if tid:
        try:
            from nucleo import dispatch as _disp
            live = _disp.task_progress(tid) or {}
        except Exception:  # noqa: BLE001
            live = {}
    if live.get("alive"):
        plan = _clean_phases(live.get("plan"))           # V2-820: the worker's declared steps, and how many are done
        return {"alive": True, "phases": _clean_phases(live.get("phases")), "plan": plan,
                "done": max(0, min(int(live.get("done") or 0), len(plan))),
                "title": str(db.get("task_title") or "")}
    return {"alive": False, "phases": stored, "title": str(db.get("task_title") or "")}


def _sections(body: str) -> list:
    """The headings as rows named by an ANCHOR (`sectionId`, CRIT-K74): a slug of the title, never its place."""
    out, seen = [], set()
    for b in _blocks(body):
        if b.startswith("#"):
            title = b.lstrip("# ").strip()
            base = "-".join("".join(c if c.isalnum() else " " for c in title.lower()).split()) or "section"
            sid = next(x for k in range(1, len(seen) + 2) if (x := base if k == 1 else f"{base}-{k}") not in seen)
            seen.add(sid)
            out.append({"sectionId": sid, "title": title, "level": len(b) - len(b.lstrip("#"))})
    return out


_STOP = {"the", "and", "that", "with", "this", "from", "show", "section", "part", "where", "which", "what", "about",
         "explaining", "explains", "why", "los", "las", "del", "que", "una", "sobre", "sección", "parte", "donde",
         "enséñame", "muéstrame", "llévame"}


def _lines(body):
    return [t.strip() for t in (body or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]


def _blocks(body: str, *, indexed=False, grouped=False) -> list:
    """Source lines identify targets. Only the renderer decides what element contains each line."""
    lines, out = _lines(body), []
    if indexed:
        return [(i, t) for i, t in enumerate(lines, 1) if t]
    for i, t in enumerate(lines):
        if t and i and lines[i-1] and not t.startswith("#") and not lines[i-1].startswith("#"):
            out[-1][1] += " " + t
        elif t:
            out.append([i + 1, t])
    return out if grouped else [t for _, t in out]


_HYPHENS = "-\u2010\u2011"   # a hyphen joining two letters, never a spaced dash


def _flat(text: str) -> str:
    s = str(text or "").lower().replace("_", " ")
    return "".join(" " if c in _HYPHENS and 0 < i < len(s) - 1 and s[i - 1].isalnum() and s[i + 1].isalnum() else c for i, c in enumerate(s))


def _best_block(body: str, query: str, *, indexed=False):
    """Require exact numbers. Rank whole phrases, then word prefixes, preferring section labels on ties."""
    from widgets.numbers_said import numbers_in
    q = _flat(str(query or "").strip())
    if not q:
        return ""
    import regex
    phrase = regex.compile(r"\b" + regex.escape(q) + r"\b", regex.WORD)
    nums = numbers_in(q)
    # Only an exact phrase can span rows. Fuzzy matches need one row carrying the words and numbers.
    paragraphs = dict(_blocks(body, grouped=True))
    blocks = [(i, b) for i, b in (_blocks(body, indexed=True) if indexed else paragraphs.items()) if nums <= numbers_in(b)]
    def result(i, b):
        if not indexed:
            return b.lstrip("# ").strip()
        # Map a soft-wrapped phrase back inside the winning block, never the first match on the page.
        start = match.start() if (match := phrase.search(_flat(b))) else 0
        for j, t in enumerate(_lines(body)[i-1:], i):
            if start < len(_flat(t)):
                return j, paragraphs.get(j, t)
            start -= len(_flat(t)) + 1
        return i, b
    def heading(b):
        label = b.lstrip("0123456789.)-+•> ")
        if label.startswith("* "):
            label = label[2:].lstrip()
        return b.startswith("#") or label.startswith(("**", "__")) and bool(phrase.search(_flat(label[2:].split(label[:2])[0])))
    candidates = list(paragraphs.items()) + blocks if indexed else blocks
    exact = [(i, b) for i, b in candidates if phrase.search(_flat(b)) and nums <= numbers_in(b)]
    if exact:
        return result(*max(exact, key=lambda pair: heading(pair[1])))
    words = {w.strip(".,;:«»\"'()?¿!¡") for w in q.split()}
    words = {w for w in words if len(w) >= 4 and w not in _STOP}
    if not words:
        return next((result(i, b) for i, b in blocks if b.startswith("#")), "") if nums else ""
    stems, best, score = [w[:6] for w in words], "", 0.0   # a stem: «colonies» finds «Colonies»
    for i, b in blocks:
        toks = "".join(c if c.isalnum() else " " for c in _flat(b)).split()   # its words, at every non-letter
        n = sum(1 for st in stems if any(t.startswith(st) for t in toks))
        sc = n + (0.5 if heading(b) else 0)
        if n and sc > score:
            best, score = result(i, b), sc
    return best


def lead(block: str) -> str:
    """What a reader calls the passage `goto` landed on: its heading, its bold lead («The proposal»), or its first words."""
    t = str(block or "").strip()
    rest = s[2:] if (s := t.lstrip("#").lstrip())[:2] in ("**", "__") else ""
    m = rest[:end] if (end := min([i for i in (rest.find("**", 1), rest.find("__", 1)) if i > 0] or [0])) and "\n" not in rest[:end] else ""   # a bold lead
    name = m or t.lstrip("# ")
    name = " ".join("".join(c for c in name if c not in "*_`~>#[]").split())
    return (name if m or len(name) <= 60 else name[:60].rsplit(" ", 1)[0] + "…").rstrip(".:;, ")
