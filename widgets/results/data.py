# results widget — backend: zaelar's GENERIC PRESENTATION SURFACE. It searches nothing; whoever did the work (a Brain
# Worker via `nucleo.cli.widget data results present`, the FlashBrain via `widget_data`) hands it a finished result
# set, and `apply_action()` persists it (store → SSE → the card re-fetches `view_data()`). Nothing pushed = an EMPTY
# sheet, never invented data. Items may be bundles (`parts`), carry a dynamic record (`blocks`, closed vocabulary,
# painted with textContent) and the four tabs plus `view`/`focus` live in the persisted payload, so voice moves them.
import json
from pathlib import Path
import time as _tm
import unicodedata as _ud

from .. import store
from i18n import langs as _langs, runtime as _i18n_rt  # noqa: F401 — V2-778 F3-30: hints are read back aloud, in the agent's language
from .sheet_names import (  # noqa: F401 — re-export: this module IS the sheet contract
    WIDGET_ID, _INSTANCE_SEP, _MAX_SHEETS, _safe_sheet, card_face, instance_id, prune_sheets, recent_faces,  # noqa: F401
    sheet_key, sheets)

# How one VALUE becomes paintable lives in `record.py` (V2-702); re-exported: this module is the sheet's contract.
from .record import (  # noqa: F401,E402 — re-export
    _BLOCK_KINDS, _MAX_BLOCKS, _MAX_CELL_CHARS, _MAX_CHIPS, _MAX_FACT_CHARS, _MAX_FACTS, _MAX_IMAGES,
    _MAX_LINE_CHARS, _MAX_LINES, _MAX_TABLE_COLS, _MAX_TABLE_ROWS,
    _clean_block, _clean_blocks, _clean_facts, _clean_images, _clean_lines, _clean_meta, _clean_score, _num)


# The closed schema of a pushed payload — fields, caps, the word-boundary clip — lives in `clean.py`; re-exported.
from .clean import (  # noqa: F401,E402 — re-export
    _CRIT_LISTS, _ITEM_FIELDS, _MAX_CRIT, _MAX_CRIT_CHARS, _MAX_DETAIL_CHARS, _MAX_ITEMS, _MAX_PART_LINES,
    _MAX_PARTS, _MAX_POOL, _MAX_REJECTED, _MAX_SOURCES, _MAX_STEP_CHARS, _MAX_STEPS, _MAX_WHY_CHARS, _PART_FIELDS,
    _REJECTED_FIELDS, _SLOT_CLIP_KEYS, _SOURCE_FIELDS, _SOURCE_STATUS, _SUMMARY_NUMS, _SUMMARY_TEXT,
    _clean_criteria, _clean_item, _clean_items, _clean_part, _clean_parts, _clean_rejected, _clean_source,
    _clean_sources, _clean_summary, _clip, _clip_slot)

# ── THE TABS THAT ARE NOT THE LIST ───────────────────────────────────────────────────────────────────────────
# Every tab the widget shows, or its click is not persisted (V2-227 C). «process» opens the processes panel (V2-822).
_TABS = ("results", "summary", "sources", "criteria")

#: WHAT KIND OF THING the sheet found (`_KINDS`) is declared in `clean.py`, which validates it on items too (V2-831).
from .clean import _KINDS  # noqa: E402,F401 — re-export

#: WHICH TEMPLATE the list is drawn with (V2-703): a NAME, never geometry; `widget.js` refuses one it cannot honour.
_LAYOUTS = ("card", "tile", "row", "list", "compare", "split", "gallery", "rows")


# ── PRESENTATION QUALITY CONTROL — the trace half (the clip half is `clean._clip`) ──────────────────────────────
def _audit(payload: dict) -> list[str]:
    try:
        from widgets import presentation
        issues = presentation.audit(WIDGET_ID, payload)
    except Exception:
        return []
    if issues:
        try:
            from voice.observer import emit
            emit("widget", "🎨 presentación: calidad de los datos", text=" · ".join(issues)[:400],
                 role="system", extra={"id": WIDGET_ID, "n": len(issues), "issues": issues[:12]})
        except Exception:
            pass
    return issues


def default_title() -> str:
    """The filler title of a sheet nothing named, in the instance's language («Results» / «Resultados»)."""
    try:
        return _i18n_rt.text("widgets.results.name", default="Results")
    except Exception:  # noqa: BLE001
        return "Results"


def note_text(key: str, default: str) -> str:
    """One of the sheet's own notes («No results.», «Searching in depth…») in the instance's language."""
    try:
        return _i18n_rt.text(f"widgets.results.{key}", default=default)
    except Exception:  # noqa: BLE001
        return default


def _empty() -> dict:
    return {"title": default_title(), "subtitle": "", "items": []}


# The live PROCESS lives in `live.py` (V2-296); the derived fields and the write that strips them in `derived.py`.
from widgets.results.live import (  # noqa: E402,F401 — re-export
    _MAX_PHASES, _MAX_PHASE_CHARS, _browser, _clean_phases, _harvest, _progress)
from .derived import _counts, _identity, _save, _tab_words  # noqa: E402,F401 — re-export


def _rejected_for_him(rows) -> list:
    """The rejected pile as HIS screen reads it (V2-877 #9). A row the ENGINE filed (provenance, the category gate)
    carries a `why` addressed to the worker — «no url and no known source — a result says where it was found» is a
    rule of the sheet's door, in the engine's English. The card paints `reason` instead: one line per FILER, in his
    language. A row the worker filed keeps its own words. Keyed by the filer id the gates stamp, never by the text."""
    from . import category_gate as _gate, provenance as _prov
    lines = {_prov.FILED_BY: ("rej_unsourced", "No link or source to check it against"),
             _gate.FILED_BY: ("rej_off_category", "Not the kind of thing you asked for")}
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        filer = lines.get(str(r.get("source") or ""))
        if filer:
            key, default = ("rej_your_rule", "Ruled out by one of your rules") if r.get("rule") else filer
            r = {**r, "reason": note_text(key, default)}
        out.append(r)
    return out


_ROW_FIELDS = json.loads(Path(__file__).with_name("manifest.json").read_text())["collections"]["items"]["fields"]


def view_data(q: str = "") -> dict:
    """The LAST result set pushed here. Nothing pushed → an empty sheet. `q` is the INSTANCE (`results::<q>`, V2-259)."""
    db = store.load(sheet_key(q), _empty())
    if not isinstance(db, dict):
        db = _empty()
    data = dict(db)
    data.setdefault("title", default_title())
    data["items"] = sorted(_clean_items(data.get("items"), stored=True), key=lambda it: not it.get("primary"))
    identify(data["items"])
    # Older sheets stored the title. Resolve it before appending a namesake makes it ambiguous.
    focus = data.get("focus")
    if focus and not by_id(data["items"], focus):
        legacy = [it for it in data["items"] if it["title"] == focus]
        if len(legacy) == 1:
            data["focus"] = row_id(legacy[0])
    # The collection keeps its declared action key even when multiple offers share the source URL.
    data["itemRefs"] = [dict({k: it[k] for k in _ROW_FIELDS if k in it}, url=row_id(it), sourceUrl=it.get("url", ""))
                        for it in data["items"]]
    data["sources"] = _clean_sources(data.get("sources"))
    data["summary"] = _clean_summary(data.get("summary"))
    data["criteria"] = _clean_criteria(data.get("criteria"))
    data["rejected"] = _rejected_for_him(data.get("rejected")) if data.get("rejected") else []   # always a list: its act reads it back
    if data.get("tab") not in _TABS:
        data.pop("tab", None)                    # without a valid tab, results wins (the widget decides)
    # V2-591: a scroll request EXPIRES (120 s, the voice round-trip with margin): a stale one would move his reading.
    _sc = data.get("scroll") or None
    if _sc:
        if not (float(_sc.get("at") or 0) and (_tm.time() - float(_sc.get("at") or 0)) <= 120):
            data.pop("scroll", None)
    data["empty"] = not data["items"]                # V2-776 L2 — the harness reads emptiness, never guesses it
    if not data["items"]:
        data.setdefault("note", note_text("no_results", "No results yet."))
        data.pop("view", None)                   # no items ⇒ there is nothing to be showing the detail OF
        data.pop("focus", None)
    stored = _clean_phases(data.get("process"))
    if stored:
        data["process"] = stored
    else:
        data.pop("process", None)            # without history, the blank sheet remains blank
    data["counts"] = _counts(data)
    data["progress"] = _progress(data, _safe_sheet(q))
    data["harvest"] = _harvest(data, _safe_sheet(q))
    data["browser"] = _browser(data, _safe_sheet(q))     # V2-571/822: what the browser needs HIM to do (wall, login)
    data["identity"] = _identity()                       # V2-601 T-10: rides the payload; widget.js may not fetch
    data["tab_words"] = _tab_words(data)                 # the `tab` action's end state: every word for the tab on screen
    return data


HELD_KEPT, HELD_REJECTED, HELD_NONE = "kept", "rejected", "none"     # what a sheet holds for him, as one word


def holding(q: str = "") -> dict:
    """What the sheet HOLDS for him, the one reading every in-turn counter uses (V2-879 O3): a producer's list is what
    it WROTE, and the door files rows in `rejected` — those are not findings. `rows`: the kept rows with a name."""
    data = view_data(q)
    rows = [i for i in data.get("items") or [] if str((i or {}).get("title") or "").strip()]
    rejected = len(data.get("rejected") or [])
    return {"state": HELD_KEPT if rows else HELD_REJECTED if rejected else HELD_NONE, "kept": len(rows),
            "rejected": rejected, "rows": rows}


# ── THE TASK OPENS AND CLOSES THE SHEET (`lifecycle.py`): the errand's gates, never a worker's action.
from widgets.results.lifecycle import (  # noqa: E402,F401 — re-export
    begin_task, end_task, rename_task)


# `by_id`, `ref_index`, `prompt_digest` live in `find.py`; `widgets/refs.py` looks the two hooks up HERE by name.
from .find import identify, _find, _sheets_for_brain, by_id, prompt_digest, ref_index, row_id  # noqa: E402,F401 — re-export

# The prompt digest is pure functions over a sheet dict (`digest.py`, V2-287); re-exported for the surface tests.
from . import digest as _digest                                                              # noqa: E402,F401
from .digest import head as _digest_head, one as _digest_one, _MAX_HEAD_CHARS, _MAX_HEAD_ITEM  # noqa: E402,F401


# The sections merged alongside present/append and the spoken tab names live in `merge.py`; handlers in `actions.py`.
from .merge import _TAB_ALIASES, _merge_sections  # noqa: E402,F401 — re-export
from .spec_call import spec_call  # noqa: E402,F401 — the end state a layout call owes, as the sheet keeps it


from .actions import (  # noqa: E402,F401
    _a_present, _a_append, _a_clear, _a_choose, _a_detail, _a_list, _a_scroll, _a_layout, _a_tab, _a_sources,
    _a_rejected, _a_progress, _a_criteria, _a_auth_done)


# `apply_action` is a table lookup; the contract gate reads the table's keys (`widgets/validator._table_actions`).


ACTIONS = {
    "present": _a_present,
    "append": _a_append,
    "clear": _a_clear,
    "choose": _a_choose,
    "detail": _a_detail,
    "list": _a_list,
    "scroll": _a_scroll,
    "layout": _a_layout,
    "tab": _a_tab,
    "sources": _a_sources,
    "rejected": _a_rejected,
    "progress": _a_progress,
    "criteria": _a_criteria,
    "auth_done": _a_auth_done,
}


# present/append/clear deliver the result set; `choose` persists his pick; `detail`/`list` flip grid ↔ dossier.
def apply_action(action: str, payload: dict | None = None) -> dict:
    payload = payload or {}
    # WHICH sheet: the canvas stamps the instance as `q`, `sheet` is the explicit name — read both (V2-259, V2-540).
    sheet = _safe_sheet(payload.get("sheet") or payload.get("q"))
    handler = ACTIONS.get(action) if isinstance(action, str) else None
    if handler is None:
        return {"ok": False, "error": f"action «{action}» not supported (present · append · clear · choose · detail · "
                                      f"list · tab · sources · progress · criteria · auth_done)"}
    return handler(action, payload, sheet)
