"""widgets/results/find.py — which item the operator means, and what the brain is told is on the sheet:
`by_id` reads the row an act names by its stable id; `ref_index`/`prompt_digest` publish the sheets (a title, an
ordinal or a badge is the alias `ref_index` publishes and `refs.resolve` turns into that id).

Names tests patch on `data` (`view_data`, `sheets`) are read through it (`_d.<name>`), so the patch governs every
call; `data` re-exports these names because `widgets/refs.py` looks the hooks up there.
"""
import hashlib
import re as _re

from i18n import langs as _langs


def row_id(it: dict) -> str:
    """The published reference, distinct from the link when several offers share one page."""
    return str(it.get("rowId") or it.get("url") or it.get("title") or "").strip()


def screen_id(rid: str) -> str:
    """A bounded identity for the painted row. Never put source addresses in a screen report."""
    return hashlib.sha256(rid.encode()).hexdigest()[:32] if rid else ""


def identify(items: list[dict]) -> None:
    """Qualify shared links by the same (title, url) key used to gather rows. Never rewrite a source link."""
    from .pool import key
    keys = {}
    for it in items:
        it.pop("rowId", None)
        keys.setdefault(row_id(it), set()).add(key(it))
    for it in items:
        rid = row_id(it)
        if len(keys[rid]) > 1:
            it["rowId"] = "offer-" + hashlib.sha256(repr(key(it)).encode()).hexdigest()[:24]
        it["screenId"] = screen_id(row_id(it))


def by_id(items: list[dict], rid) -> dict | None:
    """Never infer which of several offers a bare shared address means."""
    want = str(rid or "").strip()
    hits = [it for it in items if want and row_id(it) == want]
    return hits[0] if len(hits) == 1 else None


def no_row() -> dict:
    """The refusal when no row is the one named (`choose`, `detail`): `error` is the model's hint (English); what HE
    hears is the pack's line, in his language (V2-831 R9)."""
    return {"ok": False, "error": "no such row on the sheet (pass its url, the id the rows give)",
            "message": _d.note_text("refusal_no_row", ""), "say": "widgets.results.refusal_no_row"}


def _find(items: list[dict], title: str = "", index=None) -> dict | None:
    """Which row of a sheet a reference names — by ordinal, exact title, contains-match, decorated title, or badge.
    The MAP's reader (`widgets/map/sheet.py`: «put rows 1 and 3 on a map», a free place that is a row); the sheet's
    own row acts name their row by id (`by_id`), never through this."""
    if isinstance(index, (int, float)) and not isinstance(index, bool):
        i = int(index)
        if 1 <= i <= len(items):                 # 1-based: the operator counts from one, not from zero
            return items[i - 1]
    t = (title or "").strip().lower()
    if not t and isinstance(index, str) and not index.strip().isdigit():
        t = index.strip().lower()           # a reference in words arrived in the index slot (the resolver's habit)
    elif not t and isinstance(index, str) and index.strip().isdigit():
        i = int(index.strip())
        if 1 <= i <= len(items):
            return items[i - 1]
    if not t:
        return None
    for it in items:
        if (it.get("title") or "").strip().lower() == t:
            return it
    for it in items:
        if t in (it.get("title") or "").strip().lower():
            return it
    # A reference may carry the view's decoration («KTC H27P22S — $254.98»): the head before it is the title; and a
    # row whose whole title sits inside the reference is named by it (one such row, never a guess).
    head = _re.split(r"\s+[—–|·]\s+|\s+-\s+", t, maxsplit=1)[0].strip()
    if head and head != t:
        for it in items:
            if (it.get("title") or "").strip().lower() == head:
                return it
        for it in items:
            if head in (it.get("title") or "").strip().lower():
                return it
    inside = [it for it in items if (tt := (it.get("title") or "").strip().lower()) and len(tt) >= 6 and tt in t]
    if len(inside) == 1:
        return inside[0]
    # …and by the BADGE printed on the card («the best value option»): one badge named = that item; two = no guess
    # (V2-776).
    named = [it for it in items if (b := str(it.get("badge") or "").strip().lower()) and b in t]
    return named[0] if len(named) == 1 else None


def _sheets_for_brain(sheet) -> list[str]:
    """WHICH sheets the brain sees. With `sheet` given, that one; without it, ALL that exist.

    «All» is deliberate: reading only one of two live sheets lets the turn answer confidently about the wrong one,
    with nothing saying another existed (V2-257).
    """
    if sheet is not None and _d._safe_sheet(sheet):
        return [_d._safe_sheet(sheet)]
    if sheet == "":
        return [""]
    found = _d.sheets()
    return found or [""]


def ref_index(sheet=None) -> list[dict]:
    """The items currently ON SCREEN, so the brain can let the operator pick one by talking about it and can SEE
    that the sheet is empty. The hint leads with the ORDINAL («number two» is how it is said aloud); with several
    sheets each reference also names its sheet, since the ordinal only disambiguates within one (V2-259).
    """
    out = []
    todas = _sheets_for_brain(sheet)
    varias = len(todas) > 1
    for sid in todas:
        data = _d.view_data(sid)
        titulo = str(data.get("title") or "").strip()
        for n, it in enumerate(data.get("items", []), 1):
            bits = [f"{n}."]
            if varias and titulo:
                bits.append(_langs.words("hints.from_sheet", default="«{title}»").format(title=titulo))
            if it.get("price"):
                bits.append(it["price"])
            if it.get("parts"):
                bits.append(" + ".join(p.get("kind") or p.get("title") or "" for p in it["parts"]))
            elif it.get("subtitle"):
                bits.append(it["subtitle"])
            out.append({"id": row_id(it), "label": it["title"], "field": "url", "sheet": sid, "no": n,   # «best value»
                        "also": [str(it.get("badge") or "").strip()], "hint": " · ".join(b for b in bits if b)})
    return out


def prompt_digest(sheet=None) -> str:
    """What is ACTUALLY on screen, compact enough to ride in every prompt while this widget is open, so the brain
    can answer about a result it already holds instead of guessing or searching again. Bounded: a digest, not the
    dossier. With several sheets, all are traversed, each block headed by its task; the item limit is PER SHEET.
    """
    todas = _sheets_for_brain(sheet)
    if len(todas) > 1:
        bloques = []
        for sid in todas:
            d = _d.view_data(sid)
            t = str(d.get("title") or "").strip() or "(sin título)"        # headed by the id its state line says
            bloques.append(f"── HOJA «{t}» ({_d.WIDGET_ID}{'::' + sid if sid else ''}) ──\n" + _digest.one(d))
        return "\n".join(bloques)
    return _digest.one(_d.view_data(todas[0]))


from . import data as _d          # noqa: E402 — the facade; read at call time, never at import
from . import digest as _digest   # noqa: E402
