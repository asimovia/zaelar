"""widgets/acceptance.py — a widget's ACCEPTANCE CRITERIA: what it was asked to do, each with the check that
proves it, kept in the widget's own folder as `acceptance.json` so they travel with it and are the regression
of its next change.

    {"criteria": [{"id": "route-by-car", "slice": 1, "criterion": "<an observable sentence>", "check": {…},
                   "status": "met" | "unmet" | "unchecked", "evidence": "…", "date": "2026-12-04"}]}

Every build is SLICES (INI-083 D6): each criterion names the slice that makes it true (`slice`: 1, 2, …), a simple
widget is one slice, a slice carries at most `budgets.SLICE_CRITERIA` criteria, and a criterion is named by its `id`,
never by its position. The install door puts in the catalog the slices that are green together with every earlier one
(`installable`); what a later slice does not do yet stays in the installed file as not met, which is what the row's
ending reads.

A check is one of (`widgets/check/accept.py` runs them):

    {"field": "city", "is": "Soria"}                        a value of `view_data()` — `is` / `has` / `expect`,
                                                             the scalar clause of `nucleo/circuit/verify.py`
    {"action": "set_city", "payload": {…}, "field": …}      …after one declared action (no `field`: it answered ok)
    {"offline": true, "field": "temp", "expect": "present"}  …with the network closed
    {"painted": "Soria"}                                     a text on the painted card, at every size
    {"state": "shown", "is": "3"}                            a field of the state it said it painted

`painted` and `state` may follow an `action` too.

What was asked stands beside them in the DRAFT, `requirements.json` (INI-083 N6), never carried into the catalog:
every requirement with how it fits the stack today, and a central one that is impossible names the question of THIS
row he answered about its substitute (`unfit`, read by the install door):

    {"requirements": [{"id": "live-traffic", "what": "…", "fit": "rails" | "degraded" | "impossible",
                       "central": true, "decided": "<ask_id>"}]} The file is read as a COLLECTION of the widget, `acceptance`
(`widgets/rows.py`), read-only: the task's end state is «every row met», in the grammar that already exists.
"""
from __future__ import annotations

import json
import os

from widgets import paths

FILE = "acceptance.json"
COLLECTION = "acceptance"
MET = "met"
#: The row slot the install door writes when it put a cut in the catalog: a build's end state needs it (`receipt`).
RECEIPT = "installed"
UNMET = "unmet"
UNCHECKED = "unchecked"


def _spec() -> dict:
    return {"id": "criterion", "label": "criterion", "ops": ["list"],
            "fields": ["id", "slice", "criterion", "status", "evidence", "date"]}


#: What `rows.declared` answers for the collection: its rows are read, never written through the data door.
SPEC = _spec()


def read(folder: str) -> list[dict]:
    """The criteria of the widget in `folder`, [] when it carries none. Raises when the file cannot be read."""
    p = os.path.join(folder or "", FILE)
    if not os.path.isfile(p):
        return []
    got = json.load(open(p, encoding="utf-8")).get("criteria")
    return [c for c in got if isinstance(c, dict)] if isinstance(got, list) else []


def _folder(widget_id: str) -> str:
    return paths.dir_for(str(widget_id or "").split("::", 1)[0].strip().lower()) or ""


def carried_by(widget_id: str) -> bool:
    folder = _folder(widget_id)
    return bool(folder) and os.path.isfile(os.path.join(folder, FILE))


def rows(widget_id: str) -> list[dict]:
    """The installed widget's criteria as rows: criterion, status, evidence, date."""
    return [{k: c.get(k) for k in SPEC["fields"]} for c in read(_folder(widget_id))]


def problem(folder: str) -> str | None:
    """What is wrong with the folder's criteria as WRITTEN, or None: each is a sentence with a check."""
    try:
        criteria = read(folder)
    except Exception as e:  # noqa: BLE001
        return f"{FILE} unreadable: {e}"
    for n, c in enumerate(criteria, 1):
        check = c.get("check")
        if not str(c.get("criterion") or "").strip():
            return f"{FILE}: criterion {n} has no sentence"
        if not isinstance(check, dict) or not any(k in check for k in ("field", "action", "painted", "state")):
            return f"{FILE}: criterion {n} («{str(c['criterion'])[:60]}») has no check that can be run"
    return _slices_problem(criteria)


def _slices_problem(criteria: list[dict]) -> str | None:
    """Every criterion has its own `id` and the `slice` that makes it true; the slices run 1, 2, … with no gap, and
    none carries more than `budgets.SLICE_CRITERIA` criteria."""
    from widgets.check import budgets
    ids = [str(c.get("id") or "").strip() for c in criteria]
    if not all(ids) or len(set(ids)) != len(ids):
        return f"{FILE}: every criterion needs its own `id` (a short name, unique in the file)"
    if not all(isinstance(c.get("slice"), int) and c["slice"] >= 1 for c in criteria):
        return f"{FILE}: every criterion names the `slice` that makes it true (1, 2, …; a simple widget is one slice)"
    sizes = {n: sum(c["slice"] == n for c in criteria) for n in {c["slice"] for c in criteria}}
    if sorted(sizes) != list(range(1, len(sizes) + 1)):
        return f"{FILE}: the slices run 1, 2, … with no gap (found {sorted(sizes)})"
    over = [n for n, k in sorted(sizes.items()) if k > budgets.SLICE_CRITERIA]
    return (f"{FILE}: slice {over[0]} carries {sizes[over[0]]} criteria; a slice is at most {budgets.SLICE_CRITERIA} — "
            f"split it") if over else None


def installable(rows: list[dict]) -> int:
    """How many slices may be installed: the longest run 1, 2, … whose criteria are all met. 0 when slice 1 is not."""
    k = 0
    for n in sorted({r.get("slice") for r in rows if isinstance(r.get("slice"), int)}):
        if n != k + 1 or any(r.get("status") != MET for r in rows if r.get("slice") == n):
            break
        k = n
    return k


def lost(installed: list[dict], checked: list[dict]) -> list[str] | None:
    """What is installed never goes down: the ids MET in the installed file that the draft drops or no longer meets.
    None when the installed file names no criterion by id (made before slices): nothing to compare by, said once."""
    before = [str(c["id"]) for c in installed if c.get("id") and c.get("status") == MET]
    if installed and not any(c.get("id") for c in installed):
        return None
    now = {str(r.get("id")): r.get("status") for r in checked}
    return [i for i in before if now.get(i) != MET]


def retired(answered: dict | None) -> set[str]:
    """The criterion ids his YES retired on this row: questions that declare one (`ask --decides <id>`) and he did not
    decline (`answered`: the row's record, by ask_id). Nothing else retires a criterion (INI-083 N3)."""
    return {str(e["decides"]) for e in (answered or {}).values()
            if isinstance(e, dict) and e.get("decides") and not e.get("declined")}


def done_when(widget_id: str) -> dict:
    """The end state of building `widget_id`: it carries criteria, none of them is anything but met, and the install
    door's receipt is on the row (`receipt`: what a check of the widget he already had cannot fake)."""
    wid = str(widget_id or "").strip().lower()
    return {"all": [{"widget": wid, "collection": COLLECTION, "count": {"min": 1}},
                    {"widget": wid, "collection": COLLECTION, "where": {"status!": MET}, "expect": "absent"}],
            "receipt": RECEIPT}


#: What was asked, with how each requirement fits the stack: in the draft only (`unfit`).
REQUIREMENTS = "requirements.json"
FITS = ("rails", "degraded", "impossible")


#: The verb that writes `requirements.json` in its shape — named by every refusal of a bad one (INI-083 N15).
WRITER = "python -m nucleo.cli.widget requirements <draft folder> <json|@file>"
_KEYS = {"id": str, "what": str, "fit": str, "central": bool, "decided": str, "by": str}
#: The id of the words that started the row, as a requirement cites them (`by: said request`).
REQUEST = "request"
SAID, DEDUCED = "said", "deduced"


def shape(reqs) -> str:
    """Why `reqs` is not the shape `requirements.json` holds, or "": THE one validator — the writer verb's, and every
    verb's that reads the file (`check`, `install`). The shape only: what fits is `unfit`'s."""
    if not isinstance(reqs, list) or not reqs:
        return "it names no requirement: `requirements` is a list of {id, what, fit, central, decided}"
    for n, r in enumerate(reqs, 1):
        if not isinstance(r, dict) or not str(r.get("id") or "").strip():
            return f"requirement {n} is not {{id, what, fit, central, decided}} with an `id`"
        bad = [k for k, t in _KEYS.items() if r.get(k) is not None and not isinstance(r[k], t)]
        by = str(r.get("by") or "").split()
        if not by or by[0] not in (SAID, DEDUCED) or (by[0] == SAID) != (len(by) == 2) or len(by) > 2:
            bad.append("by")
        if bad or r.get("fit") not in FITS:
            return (f"requirement {r['id']}: `fit` is one of {', '.join(FITS)}, `by` is `{SAID} <id>` or `{DEDUCED}`, "
                    f"`central` true/false, `what` and `decided` text{'; wrong: ' + ', '.join(bad) if bad else ''}")
    return ""


def requirements(folder: str) -> tuple[list, str]:
    """The draft's requirements and "", or [] and why not — unreadable or in another shape, naming the verb that
    writes them in theirs. No file: [] and "" (the caller decides whether one is owed)."""
    p = os.path.join(folder, REQUIREMENTS)
    if not os.path.isfile(p):
        return [], ""
    try:
        reqs = json.load(open(p, encoding="utf-8")).get("requirements")
    except Exception as e:  # noqa: BLE001 — unreadable is refused, and says why
        return [], f"{REQUIREMENTS} cannot be read ({type(e).__name__}): write it with `{WRITER}`"
    why = shape(reqs)
    return (reqs, "") if not why else ([], f"{REQUIREMENTS}: {why} — write it with `{WRITER}`")


def taken(answered: dict | None) -> set[str]:
    """What the row TOOK as a request, by id: the words that started it (`REQUEST`), his answers the door delivered
    as a change (`changes`, the manager's verdict) and his answers to a question that decides, not declined — each
    classed by the door that received it; nobody reads his words again here. A «go on», or a yes to a question that
    decides nothing, binds nothing. Not covered: citing an id does not prove the requirement says what he asked (a
    loose requirement can cite an exacting sentence); and his words delivered to a running worker, or on a reopen,
    have no id on the row, so they bind no citation (for later: the delivery door records each delivery with its id,
    and this reads them)."""
    return {REQUEST} | {aid for aid, e in (answered or {}).items()
                        if isinstance(e, dict) and (e.get("changes") or (e.get("decides") and not e.get("declined")))}


def _said(r: dict) -> str:
    by = str(r.get("by") or "").split()
    return by[1] if len(by) == 2 and by[0] == SAID else ""


def write(folder: str, reqs) -> str:
    """The writer: `reqs` into the draft's `requirements.json` when its shape holds, else why not (said at once)."""
    if (why := shape(reqs)):
        return why
    with open(os.path.join(folder, REQUIREMENTS), "w", encoding="utf-8") as f:
        json.dump({"requirements": reqs}, f, ensure_ascii=False, indent=1)
    return ""


def undecided(reqs: list, answered: dict | None) -> list[str]:
    """The ids of the CENTRAL requirements impossible today that no question of this row decides (`decides`: its id,
    not declined) — what the draft owes before it is built: the writer says them at once (INI-083 F2-EN) and `unfit`
    refuses on the first. Matched by identity; none of his words are read here."""
    owed = []
    for r in reqs:
        name, got = str(r["id"]), (answered or {}).get(str(r.get("decided") or "")) or {}
        central = bool(r.get("central") or _said(r))     # what he SAID is central by origin, whatever the label says
        if r["fit"] == "impossible" and central and (got.get("decides") != name or got.get("declined")):
            owed.append(name)
    return owed


def unfit(folder: str, answered: dict | None) -> str:
    """Why the draft in `folder` may not be installed by what it was asked, or "": its `requirements.json`, in its
    shape (`requirements`), must say how each requirement fits, and a CENTRAL one that is impossible today must name
    in `decided` a question of this row that DECIDES that requirement (`decides`: its id) and he did not decline
    (`answered`: the row's record, by ask_id; {} with no row) — matched by identity, none of his words read here. A
    decision is cited by the requirement or criterion it names, the installed widget's included (retiring one of them
    is its own citation, INI-083); one that names nothing known is not. No
    file is a refusal: a draft that does not say what it is for has nothing the door can hold it to."""
    if not os.path.isfile(os.path.join(folder, REQUIREMENTS)):
        return f"the draft has no {REQUIREMENTS}: say what each requirement is and how it fits (`{WRITER}`)"
    reqs, why = requirements(folder)
    if why:
        return why
    took, have = taken(answered), paths.dir_for(os.path.basename(folder))
    try:                       # and the widget he has: a decision retiring one of its criteria is its own citation
        criteria = read(folder) + (read(have) if have else [])     # (the install door's `lost` reads that retirement)
    except Exception:  # noqa: BLE001 — an unreadable acceptance.json is the check's to refuse, not this
        criteria = []
    ids = ({str(r["id"]) for r in reqs} | {str(c.get("id") or "") for c in criteria}) - {""}
    cited = ({_said(r) for r in reqs} | {aid for aid, e in (answered or {}).items()     # a decision is cited by the
             if isinstance(e, dict) and str(e.get("decides") or "") in ids}) - {""}  # requirement or criterion it names
    if (stray := [_said(r) for r in reqs if _said(r) and _said(r) not in took]):
        return (f"`by: {SAID} {stray[0]}` names nothing this row took as a request: cite `{SAID} {REQUEST}`, or the "
                f"ask_id of an answer the row took (a change, or a question that decides)")
    if (owed := undecided(reqs, answered)):
        return (f"requirement {owed[0]} is central and impossible today: ask him whether the substitute will do "
                f"(`ask --decides {owed[0]}`), and name in `decided` the ask_id of HIS yes on this row")
    if (uncited := sorted(took - cited)):
        return (f"what this row took as a request is not cited by any requirement: {', '.join(uncited)} — give it a "
                f"requirement with `by: {SAID} <that id>`")
    return ""
