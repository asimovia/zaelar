"""widgets/install.py — THE door into the catalog for a widget built in a draft folder.

A worker builds in a draft (`<its task's folder>/widget/<id>/`) and nothing it writes there is a widget yet.
`install(draft)` is the only way in, and it trusts nothing the builder says:

  1. it runs `widgets/check` ITSELF, on the exact files it is about to install — a draft that fails a level,
     or carries a criterion that could not be checked, is refused with what failed;
  2. it compares the BASE the draft was taken from (`.base`, written by `draft()`) with the widget installed
     now — one that changed underneath is refused, so two builds never write over each other;
  3. it keeps the PREVIOUS installed copy (`_previous/<id>/`: the widget as it was when this draft was taken — a
     draft installed twice replaces its own first cut, never the copy it keeps), stages the new folder beside the catalog
     and switches it in with one rename — a shipped widget is never edited in place: the new folder lands in the
     generated root and shadows it;
  4. it refuses a draft whose files carry HIS records, compared by `widgets/his_data.py` (`copied`): a value of a
     field its collection declares identifying on its own (an address, a phone, an email), or two values of the
     SAME row from two of its declared fields (INI-083 A4), matched in the forms they compare by, never as stored —
     and a draft the comparison could not finish inside its budget. His data reaches a widget by a declared read,
     never as a copy (INI-083 N1/N13, at the door so every path that installs is held to it). What that comparison does not cover is said in its module;
  5. it writes the criteria as checked (`acceptance.json`) and the recorded shape (`golden.json`) into what it
     installed, and answers what was installed and what this machine could not check.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time

from widgets import acceptance, check, generator_folders, his_data, paths

BASE = ".base"
_OWN = ".installed"      # in a draft that already installed a cut: the widget in the catalog now is that cut
_PREVIOUS, _STAGING = "_previous", "_staging"
_lock = threading.Lock()                      # one install at a time: the switch is two renames


def templates() -> list[str]:
    """The folders of the shipped widgets a build reads as its templates (`"template": true` in a shipped manifest) —
    read where they are, never written."""
    return [os.path.join(paths.BUILTIN_ROOT, w) for w, man in paths.shipped().items() if man.get("template") is True]


def _files(folder: str):
    for base, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith("."))
        for name in sorted(names):
            if not name.startswith("."):
                yield os.path.join(base, name)


def revision(folder: str) -> str:
    """What the folder's files ARE, as one hash: "" for no folder. Caches and hidden files are not its files."""
    if not folder or not os.path.isdir(folder):
        return ""
    h = hashlib.sha256()
    for p in _files(folder):
        h.update(os.path.relpath(p, folder).encode("utf-8") + b"\0")
        with open(p, "rb") as fh:
            h.update(fh.read() + b"\0")
    return h.hexdigest()[:16]


def installed_revision(wid: str) -> str:
    return revision(paths.dir_for(wid) or "")


def draft(wid: str, dest: str) -> dict:
    """Take a draft of `wid` into `dest/<id>/`: a copy of the widget installed now (nothing, for a new one), with
    the revision it was taken from. The draft is where a change is built; `install` is how it comes back."""
    wid = generator_folders.safe_id(wid)
    if not wid or wid in generator_folders._RESERVED:
        return {"ok": False, "error": f"«{wid}» cannot be a widget's id"}
    folder, src = os.path.join(dest, wid), paths.dir_for(wid)
    if os.path.isdir(folder) and os.listdir(folder):
        return {"ok": False, "error": f"a draft of «{wid}» is already there: {folder}"}
    if src:
        shutil.copytree(src, folder, ignore=shutil.ignore_patterns("__pycache__", ".*"), dirs_exist_ok=True)
    else:
        os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, BASE), "w", encoding="utf-8") as fh:
        fh.write(revision(src or ""))
    return {"ok": True, "widget": wid, "folder": folder, "new": not src, "base": revision(src or "")}


def _criteria(report: dict) -> list[dict]:
    return next((lv["evidence"].get("criteria") or [] for lv in report["levels"] if lv["name"] == "accept"), [])


def refusal(report: dict, folder: str = "", answered: dict | None = None, copied: str | None = None) -> str:
    """Why a checked draft may not be installed, or "": THE door's whole verdict, read before he is asked and again
    when it installs, so a yes of his is never spent on a draft the door then refuses (INI-083 N3). With its `folder`:
    what the draft says it was asked (`acceptance.unfit`) and his data copied into it (`his_data.copied`) — the draft's
    part, `drafted` — then the check's part (`by_check`). `copied`: the copy pass's verdict kept with the check of
    this revision (`worker_api_widget`), so a read on the voice loop never runs the pass (seconds) itself."""
    return (drafted(folder, answered, copied) if folder else "") or by_check(report, folder, answered)


def drafted(folder: str, answered: dict | None, copied: str | None = None) -> str:
    """The draft's part of the verdict: what it says it was asked, held to his answers on the row, and none of his
    records copied into its files (`copied` when kept, else the pass run here). Read outside the install lock: the
    copy pass may take seconds."""
    if (why := acceptance.unfit(folder, answered)):
        return f"{why} — nothing was installed"
    return his_data.copied(folder)[0] if copied is None else copied   # an unfinished pass refuses too (INI-083 N13)


def by_check(report: dict, folder: str = "", answered: dict | None = None) -> str:
    """The check's part: a level before its criteria failed, or its first slice is not green — every criterion of
    slice 1 met, none unchecked (INI-083 D6; later slices not green yet install as not met). With its `folder`: what is
    installed never goes down — a criterion met in the widget he has and not in this draft refuses, unless his yes on
    this row retired it (`answered`, `acceptance.retired`)."""
    if any(lv["status"] == check.FAIL for lv in report["levels"] if lv["name"] != "accept") or (
            not report["ok"] and not _criteria(report)):
        return "the check failed — nothing was installed"
    if _criteria(report) and not acceptance.installable(_criteria(report)):
        return "slice 1 is not green: a criterion is not met, or could not be checked on this machine — nothing was installed"
    if folder and (gone := lost(folder, report, answered)):
        return (f"what is installed never goes down: {', '.join(gone)} is met in the widget he has and not in this draft "
                f"— nothing was installed. Only his yes retires one: `ask --decides {gone[0]}`")
    return ""


def lost(folder: str, report: dict, answered: dict | None) -> list[str] | None:
    """The criteria met in the installed widget the draft in `folder` drops, less those his yes retired; None when the
    installed widget names none by id (`acceptance.lost`)."""
    gone = acceptance.lost(acceptance.read(paths.dir_for(os.path.basename(folder)) or ""), _criteria(report))
    return gone if gone is None else [i for i in gone if i not in acceptance.retired(answered)]


def _stage(src: str, wid: str, report: dict, shipped: bool) -> str:
    """The folder exactly as it will be installed, built beside the catalog: the draft's files, its criteria as
    checked, its recorded shape, and a manifest that says whose it is."""
    staged = os.path.join(paths.generated_root(), _STAGING, wid)
    shutil.rmtree(staged, ignore_errors=True)
    shutil.copytree(src, staged, ignore=shutil.ignore_patterns("__pycache__", ".*", acceptance.REQUIREMENTS))
    open(os.path.join(staged, "__init__.py"), "a").close()     # the import shadow needs a regular package
    by_name = {lv["name"]: lv for lv in report["levels"]}
    criteria = acceptance.read(src)
    checked = {str(r.get("id")): r for r in by_name["accept"]["evidence"].get("criteria") or []}
    if criteria:
        merged = [{**c, **{k: checked[str(c.get("id"))][k] for k in ("status", "evidence", "date")}} for c in criteria]
        json.dump({"criteria": merged}, open(os.path.join(staged, acceptance.FILE), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    shape = (by_name["data"]["evidence"].get("view") or {}).get("shape")
    if shape is not None and not os.path.isfile(os.path.join(staged, "golden.json")):
        json.dump({"view_data_shape": shape}, open(os.path.join(staged, "golden.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
    man_p = os.path.join(staged, "manifest.json")
    man = json.load(open(man_p, encoding="utf-8"))
    man.update(id=wid, origin="user")
    if shipped and "forked_from" not in man:
        man["forked_from"] = {"origin": "builtin", "date": time.strftime("%Y-%m-%d")}
    json.dump(man, open(man_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return staged


def _switch(staged: str, wid: str, own: bool = False) -> bool:
    """Put the staged folder in the catalog with one rename, keeping the copy it replaces — unless that copy is an
    earlier cut of the same draft (`own`): the copy kept is the widget as it was before this build. True if one is
    kept."""
    dst = paths.new_dir(wid)
    previous = os.path.join(paths.generated_root(), _PREVIOUS, wid)
    kept = os.path.isdir(dst)
    gone = staged + ".replaced"
    if kept and own:
        shutil.rmtree(gone, ignore_errors=True)
        os.replace(dst, gone)
        kept = os.path.isdir(previous)
    elif kept:
        shutil.rmtree(previous, ignore_errors=True)
        os.makedirs(os.path.dirname(previous), exist_ok=True)
        os.replace(dst, previous)
    os.replace(staged, dst)
    shutil.rmtree(gone, ignore_errors=True)
    paths.forget_modules(wid)
    from widgets import runtime, state_decl
    runtime.invalidate()
    state_decl.forget_cache()
    _tell_the_screens(wid)
    return kept


def tellable(criteria: list[dict]) -> dict:
    """What this door's receipt says to HIM (INI-083 N9 R4): met N of M and the declared text of each criterion left —
    never an id or a hash — and `say`, the key of ITS sentence for each end, which the voice only formats. With no
    criterion measured it says it is installed, never «0 of 0»."""
    met = sum(r["status"] == acceptance.MET for r in criteria)
    keys = ({"met": "widget_installed_met", "unmet": "widget_installed_unmet"} if criteria
            else {"met": "widget_installed", "unmet": "widget_installed"})
    return {"say": keys, "met": met, "of": len(criteria),
            "left": [str(r.get("criterion") or "") for r in criteria if r["status"] != acceptance.MET]}


def _tell_the_screens(wid: str) -> None:
    """One `widget/installed` event with the revision now in the catalog: a screen drops what it cached of the widget
    (its catalog entry, its `widget.js` module) and repaints it if it is open. Never raises: it is installed."""
    try:
        from voice.observer import emit
        emit("widget", "installed", role="system", extra={"id": wid, "rev": installed_revision(wid)})
    except Exception as e:  # noqa: BLE001
        __import__("loguru").logger.debug(f"install: the screens were not told about {wid} ({e!r})")


def install(folder: str, shots: str = "", checked: dict | None = None, checked_rev: str = "",
            answered: dict | None = None) -> dict:
    """Install the draft in `folder` as the widget its folder names. Refused with the reason, or done at once. With
    `checked` (the door's own report of revision `checked_rev`, kept by the engine) the draft is not checked again:
    it is installed only while it is still that revision. `answered`: what he answered on the row that installs it
    (by ask_id; None with no row), which a central requirement impossible today must name (`acceptance.unfit`)."""
    folder = os.path.abspath(folder)
    wid = os.path.basename(folder)
    if wid != generator_folders.safe_id(wid) or wid in generator_folders._RESERVED:
        return {"ok": False, "error": f"«{wid}» cannot be a widget's id: name the draft's folder after the widget"}
    if not os.path.isdir(folder):
        return {"ok": False, "error": f"no draft at {folder}"}
    if (why := drafted(folder, answered)):
        return {"ok": False, "error": why}
    with _lock:
        if checked is not None and revision(folder) != checked_rev:
            return {"ok": False, "error": "the draft changed since the door checked it — nothing was installed: check it again"}
        report = checked if checked is not None else check.run(folder, shots=shots)
        if (why := by_check(report, folder, answered)):        # the draft's part was read before the lock
            return {"ok": False, "error": why, "report": check.lines(report)}
        current, gone = paths.dir_for(wid), lost(folder, report, answered)
        base_p = os.path.join(folder, BASE)
        base = open(base_p, encoding="utf-8").read().strip() if os.path.isfile(base_p) else ""
        if base != revision(current or ""):
            return {"ok": False, "error": (f"«{wid}» changed since this draft was taken — nothing was installed. "
                                           f"Take a new draft of it and carry your change over.")}
        staged = _stage(folder, wid, report, shipped=bool(current) and paths.is_repo_source(current))
        own_p = os.path.join(folder, _OWN)
        kept = _switch(staged, wid, own=os.path.isfile(own_p))   # the base matched: what is installed is its own cut
        for p in (base_p, own_p):                               # the draft now stands on what it installed
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(installed_revision(wid))
    criteria = _criteria(report)
    slices = max([r.get("slice") or 0 for r in criteria] or [0])
    return {"ok": True, "widget": wid, "revision": installed_revision(wid), "previous_kept": kept,
            "criteria_met": sum(r["status"] == acceptance.MET for r in criteria),
            "criteria": {str(r["id"]): r["status"] for r in criteria if r.get("id")},      # what this cut measured
            "tell": tellable(criteria),
            "slices_installed": f"{acceptance.installable(criteria)}/{slices}",
            "unchecked": report["unchecked"], "report": check.lines(report),
            **({"note": "the widget it replaced named no criterion by id: what it met was not compared this once"}
               if gone is None else {})}
