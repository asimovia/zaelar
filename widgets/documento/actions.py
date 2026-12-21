"""The documento sheet's action handlers — one function per action, dispatched by `data.ACTIONS`.
Shared helpers are read through `data`, so a test that patches one there is honoured here.
"""
from __future__ import annotations

import os
import re
import time

from .. import store
from . import data as _d
from .blocks import _best_block, _blocks, _flat, _lines, lead


def _full(db: dict) -> dict:
    """Replace and append share one limit. A partial write would read like a finished document."""
    return {"ok": False, "say": "widgets.documento.refusal_full", "chars": len(db.get("body") or ""),
            "error": f"La hoja estaría demasiado llena. Acorta el texto a {_d.MAX_CHARS} caracteres en total."}


def _a_show(action: str, p: dict) -> dict:
    db = _d._load()
    kind = _d._kind(p.get("kind"), "")
    body = str(p.get("body") or p.get("content") or p.get("text") or "")
    src = p.get("src") or p.get("url") or p.get("file")
    if not kind:                                       # not told → infer from what actually arrived
        kind = "pdf" if (src and not body) else "markdown"
    resolved = ""
    if kind == "pdf":
        resolved, why = _d._resolve_src(src)
        if why:
            return {"ok": False, "error": why}
    elif len(body) > _d.MAX_CHARS:
        return _full(db)
    elif not body.strip():
        # An empty `show` must NOT blank a sheet being read. This card does not search: its caller writes the
        # text. `error` is for the model's correction pass; `say` is what the operator may hear.
        return {"ok": False, "say": "widgets.documento.refusal_empty",
                "error": "no llegó ningún contenido para la hoja ('body' vacío): esta hoja no busca — "
                         "escribe TÚ el documento entero en 'body' (markdown) y vuelve a llamar a 'show'"}
    if kind != "pdf" and _part_of(body, db):           # a piece of what is there is a place to GO to, never a new sheet
        return {"ok": False, "error": "this is a small part of the document already on the sheet, which stays whole: "
                                      "go to it with `goto` {text}, or read it aloud with `read` {from}"}
    db.pop("focus", None)
    db.pop("reading", None)                            # another document: the reading of the old one is over
    if _d._text(p.get("title"), 120) != db.get("title"):
        db.pop("saved_rel", None)                      # another document: it gets its own file
    db.update({"kind": kind, "body": "" if kind == "pdf" else body, "src": resolved,
               "title": _d._text(p.get("title"), 120),
               "subtitle": _d._text(p.get("subtitle") or p.get("summary"), 200),
               "source": _d._text(p.get("source"), 80)})
    db["rev"] = int(db.get("rev") or 0) + 1            # the end state of THIS show (manifest `done_when`)
    store.save(_d.WIDGET_ID, _d._stamp(db))
    return {"ok": True, "kind": kind, "title": db["title"], "chars": len(db["body"])}


def _part_of(body: str, db: dict) -> bool:
    """Is `body` a PIECE of the document on the sheet — less than half its blocks, a run of its own in their order, with
    body text among them? An outline of its headings alone is not (a worker lays that first and fills it), nor is the
    document with a part taken out («remove the conclusion»): what is kept is most of it."""
    if _d._kind(db.get("kind")) == "pdf":
        return False
    old, new = _paragraphs(str(db.get("body") or "")), _paragraphs(body)
    if not new or 2 * len(new) >= len(old) or all(b.startswith("#") for b in _blocks(body)):
        return False
    return any(old[i:i + len(new)] == new for i in range(len(old) - len(new) + 1))


def _a_append(action: str, p: dict) -> dict:
    db = _d._load()
    kind = _d._kind(db.get("kind"))
    if kind == "pdf":
        return {"ok": False, "error": "a un PDF no se le puede añadir texto; usa 'show' con el documento entero"}
    add = str(p.get("body") or p.get("content") or p.get("text") or "")
    if not add.strip():
        return {"ok": False, "say": "widgets.documento.refusal_empty", "error": "no llegó nada que añadir ('body' vacío)"}
    old = str(db.get("body") or "")
    body = old + ("\n\n" if old else "") + add
    if len(body) > _d.MAX_CHARS:
        return _full(db)
    db["body"] = body
    if not db.get("title"):
        db["title"] = _d._text(p.get("title"), 120)
    store.save(_d.WIDGET_ID, _d._stamp(db))
    return {"ok": True, "added": len(body) - len(old), "chars": len(body)}


#: the marks of markdown a reader never sees: a link's target, emphasis, headings, quotes, tables — an underscore inside
#: a word is the word's
_MARKS = re.compile(r"\]\([^)]*\)|[*`~>#\[\]|]+|(?<!\w)_+|_+(?!\w)")


def _spoken(block: str) -> str:
    """A block as it is SEEN and SAID: its words, without markdown marks, a link as its text, html without tags."""
    return " ".join(_MARKS.sub(" ", _d._TAG_RE.sub(" ", block)).split())


def _section_at(body: str, sid) -> "int | None":
    """The block index of the heading a `sectionId` names (CRIT-K74), or None when no section has it."""
    heads = [i for i, b in enumerate(_blocks(body)) if b.startswith("#")]
    return next((heads[k] for k, r in enumerate(_d._sections(body)) if r["sectionId"] == sid), None)


def _target(body, p):
    if sid := str(p.get("sectionId") or "").strip():
        heads = ((i, t) for i, t in _blocks(body, indexed=True) if t.startswith("#"))
        return next((h for h, row in zip(heads, _d._sections(body)) if row["sectionId"] == sid), (0, ""))
    q = str(p.get("text") or "")
    paragraph = _best_block(body, q)
    line, text = _best_block(body, q, indexed=True) or (0, "")
    if q and _flat(q) in _flat(paragraph) and _flat(q) not in _flat(text):
        # Trace the phrase start through soft wraps, without searching by a repeated prefix.
        rows = _lines(body)
        start = _flat(" ".join(rows)).find(_flat(q))
        for i, t in enumerate(rows, 1):
            if 0 <= start < len(t):
                return i, t
            start -= len(t) + 1
    return line, paragraph if text and paragraph.startswith(text) else text


def spec_call(action, payload):
    if action != "goto":
        return action, payload
    db = _d._load()
    return action, dict(payload, revision=db.get("rev", 0), passage=str(_target(db.get("body", ""), payload)[0]))


def _a_goto(action: str, p: dict) -> dict:
    db = _d._load()
    body = str(db.get("body") or "")
    if _d._kind(db.get("kind")) == "pdf" or not body.strip():
        return {"ok": False, "error": "no hay texto en la hoja al que ir"}
    line, hit = _target(body, p)
    if not hit:
        heads = [b.lstrip("# ").strip() for b in _blocks(body) if b.startswith("#")][:12]
        return {"ok": False, "say": "widgets.documento.goto_not_found",
                "error": "no encuentro ese pasaje — pásame un título o una frase suya", "headings": heads}
    # As the reader SEES it: the card matches against rendered text, without markdown marks or wraps (V2-773).
    plain = _spoken(hit)
    db["focus"] = {"text": plain[:160], "at": time.time(), "line": line}
    store.save(_d.WIDGET_ID, _d._stamp(db))
    # `title` names where the sheet now stands, so the turn's words follow the act that ran (`turn/reply.object_of`).
    return {"ok": True, "found": plain[:200], "title": lead(hit)}


def _paragraphs(body: str) -> list[str]:
    """The document's blocks as they are said, in order, each one a paragraph of the reading (a heading too)."""
    return [_spoken(b) for b in _blocks(body)]


def _a_read(action: str, p: dict) -> dict:
    """Read the sheet ALOUD from a section or passage (or the focus, or the start) to the END (INI-042 H3): the sheet
    produces on the audio channel, paragraph by paragraph (`aloud`), never a reply of the model's. `resume` goes on from
    the place the last reading stopped at."""
    from . import aloud
    db = _d._load()
    body = str(db.get("body") or "")
    if _d._kind(db.get("kind")) == "pdf" or not body.strip():
        return {"ok": False, "error": "there is no text on the sheet to read"}
    if not aloud.voice():
        return {"ok": False, "error": "no voice session: nothing can be read aloud now"}
    paras = _paragraphs(body)
    reading = db.get("reading") if isinstance(db.get("reading"), dict) else {}
    want, sid = str(p.get("from") or "").strip(), str(p.get("sectionId") or "").strip()
    start = _section_at(body, sid) if sid else 0      # a section by its anchor (CRIT-K74)
    if start is None:
        return {"ok": False, "say": "widgets.documento.goto_not_found", "error": f"no section has the id «{sid[:60]}»"}
    if p.get("start") is True:                         # the beginning is a FLAG: `from` is only ever the document's text
        want, db = "", {**db, "focus": {}}
    if p.get("resume") and not (want or sid) and reading.get("rev") == int(db.get("rev") or 0):
        start = int(reading.get("at") or 0)
    elif not sid and (want or (db.get("focus") or {}).get("text")):
        hit = _best_block(body, want or str(db["focus"]["text"]))
        if not hit and want:
            return {"ok": False, "say": "widgets.documento.goto_not_found",
                    "error": "no such passage: `from` is a heading or a sentence of the document — its beginning "
                             "is `start: true`, with no `from`"}
        start = paras.index(_spoken(hit)) if _spoken(hit) in paras else 0
    rest = [x for x in paras[start:] if x]
    if not rest:
        return {"ok": False, "say": "widgets.documento.read_finished",
                "error": "it was already read to the end: nothing is left to read"}
    walk = f"{time.time():.6f}"
    db["reading"] = {"on": True, "at": start, "walk": walk, "rev": int(db.get("rev") or 0)}
    db["focus"] = {"text": rest[0][:160], "at": time.time()}    # the card goes where the reading begins
    store.save(_d.WIDGET_ID, _d._stamp(db))
    aloud.start(walk)
    return {"ok": True, "reading": True, "from": lead(rest[0]), "paragraphs": len(rest)}


def _a_stop_reading(action: str, p: dict) -> dict:
    from . import aloud
    aloud.stop()
    return {"ok": True, "reading": False}


def _a_clear(action: str, p: dict) -> dict:
    store.save(_d.WIDGET_ID, _d._stamp(_d.blank(_d._load())))
    return {"ok": True, "empty": True}


def _a_save_to_library(action: str, p: dict) -> dict:
    db = _d._load()
    # Saving the document ON SCREEN is a data-op, not an errand. It lands on the library's documents shelf, never in
    # this widget's data directory, which no file manager shows. A PDF is a file we never held (V2-661).
    kind = _d._kind(db.get("kind"))
    body = str(db.get("body") or "")
    if kind == "pdf" or not body.strip():
        return {"ok": False, "error": ("la hoja enseña un PDF que no tengo guardado: ábrelo desde su URL"
                                       if kind == "pdf" else "la hoja está vacía: no hay nada que guardar")}
    from library import index as _lib
    name = _d._text(p.get("name") or p.get("filename") or db.get("title"), 160) or "documento"
    if kind == "html" and not os.path.splitext(name)[1]:
        name += ".html"
    # The sheet OWNS its file: saving again updates it instead of making «(1)», «(2)» duplicates.
    res = _lib.save_text(name, body, kind="documents", replace=str(db.get("saved_rel") or ""))
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error") or "no pude guardar el fichero"}
    db["saved_rel"] = res.get("rel") or ""
    db["saved_at"] = time.time()                       # the end state of THIS save (manifest `done_when`)
    store.save(_d.WIDGET_ID, db)
    ent = res.get("entry") or {}
    return {"ok": True, "file": {"name": ent.get("name") or name, "rel": res.get("rel") or ""},
            "path": res.get("path") or "", "where": "documents",
            "message": f"Guardado en tus archivos, en Documentos: «{ent.get('name') or name}»."}
