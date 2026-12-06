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
  4. it refuses a draft whose files carry HIS records (`access.his_records`: the fields each holder's collection
     declares as his, read through the rows door): a value of a field its collection declares identifying on its own
     (an address, a phone, an email), or two values or more of the SAME row (a name and a place of one person). His
     data reaches a widget by a declared read, never as a copy (INI-083 N1, at the door so every path that installs is
     held to it). The refusal names the file and line and the holder, never the value; a scan cut by its budget is
     said in the receipt. What it does not cover: a lone value of a field that does not identify on its own (a full
     name with no other datum of that person) — the check's sentinel rows are what catch a widget that shows a copy;
     a value is matched in the forms it compares by — the owner's key (`identifying`) and the folded text — so one
     copied in another case, spacing or format («600 11 22 33» for «+34600112233») is the same value (INI-083 N13);
  5. it writes the criteria as checked (`acceptance.json`) and the recorded shape (`golden.json`) into what it
     installed, and answers what was installed and what this machine could not check.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time

from widgets import acceptance, check, generator_folders, paths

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


def refusal(report: dict) -> str:
    """Why a checked draft may not be installed, or "": a level before its criteria failed, or its first slice is not
    green — every criterion of slice 1 met, none unchecked (INI-083 D6). Later slices that are not green yet install
    as not met: the cut is the slices green together with every earlier one."""
    if any(lv["status"] == check.FAIL for lv in report["levels"] if lv["name"] != "accept") or (
            not report["ok"] and not _criteria(report)):
        return "the check failed — nothing was installed"
    if _criteria(report) and not acceptance.installable(_criteria(report)):
        return "slice 1 is not green: a criterion is not met, or could not be checked on this machine — nothing was installed"
    return ""


def _draft_texts(folder: str):
    """(file, its text, decoded) for every text file of the draft; a JSON file also as the strings it decodes to (an
    escaped «ñ» is still his name), with `decoded` set: its lines are not the file's."""
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith((".", "__"))]
        for name in files:
            with open(os.path.join(base, name), encoding="utf-8", errors="ignore") as fh:
                text = fh.read()                          # an image reads as noise: it carries no value of his
            rel = os.path.relpath(os.path.join(base, name), folder)
            yield rel, text, False
            if name.endswith(".json"):
                try:
                    yield rel, json.dumps(json.loads(text), ensure_ascii=False), True
                except ValueError as e:                   # a JSON that does not parse is level 0's to say
                    __import__("loguru").logger.debug(f"install: {name} is not JSON ({e})")


def _edge(ch: str) -> bool:
    """Is a value's edge character one that ends a word only where a non-word character follows? A digit, or a letter
    of a script that writes case (Latin, Greek, Cyrillic…), whose words are spaced. A script without case (Han, Kana,
    Thai…) runs words together: there a value stands at any position."""
    return ch.isdigit() or (ch.isalpha() and ch.lower() != ch.upper())


def _pattern(values) -> re.Pattern | None:
    """The values that stand at ANY position (an edge in a script without case: Han, Kana, Thai… run words together)."""
    return re.compile("|".join(re.escape(v) for v in sorted(values, key=len, reverse=True))) if values else None


def _spans(toks: list[str], longest: int):
    """Every run of whole tokens up to `longest` characters, joined by one space: what a value is looked up as."""
    for i in range(len(toks)):
        run = toks[i]
        if len(run) <= longest:
            yield run
        for t in toks[i + 1:]:
            run += " " + t
            if len(run) > longest:
                break
            yield run


def copied(folder: str, budget_s: float | None = None) -> tuple[str, bool]:
    """(why the draft carries his data instead of reading it, the scan was cut). One pass over his records, outside
    the install lock: refused for one value of a field declared identifying on its own, or for two values of one row.
    The draft is read in the forms his values compare by (`access.his_records`): its runs of words folded
    (`access.fold`), and every run asked to each owner's key — never the value as it is stored. A value is a run of
    whole words, save one whose edge is in a script without case, which stands anywhere. Never said nor logged."""
    from widgets import access
    t0, budget = time.monotonic(), access.SCAN_BUDGET_S if budget_s is None else budget_s
    records, cut = access.his_records()
    rows_of: dict[str, list[int]] = {}
    keyed: dict[tuple, dict] = {}
    for i, r in enumerate(records):
        for v in r["values"]:
            rows_of.setdefault(v, []).append(i)
        for name, ks in (r.get("keys") or {}).items():
            idx = keyed.setdefault(name, {"rows": {}, "longest": 0})
            for k, n in ks.items():
                idx["rows"].setdefault(k, []).append(i)
                idx["longest"] = max(idx["longest"], n + n // 2 + 4)
    if not rows_of:
        return "", cut
    anywhere = _pattern([v for v in rows_of if not (_edge(v[0]) and _edge(v[-1]))])
    longest, seen = max(len(v) for v in rows_of), {}
    keys = {name: access.owner_key(*name) or access.fold for name in keyed}

    def said(where, i):
        return (f"{where} carries his data from {records[i]['holder']}: a widget shows his data by reading it (declared "
                "in `uses`, read with `access.of(...)`), never as a copy in its files — nothing was installed")
    for rel, text, decoded in _draft_texts(folder):
        for n, line in enumerate(text.split("\n"), 1):
            where, folded = (rel if decoded else f"{rel}:{n}"), access.fold(line)
            hits = [s for s in _spans(folded.split(" "), longest) if s in rows_of]
            hits += [m.group(0) for m in anywhere.finditer(folded)] if anywhere else []
            for v in hits:
                for i in rows_of[v]:
                    kinds = seen.setdefault(i, set())
                    kinds.add(v)
                    if records[i]["values"][v] or len(kinds) >= 2:
                        return said(where, i), cut
            raw = [t for t in (access._trim(w) for w in line.split()) if t]
            for name, idx in keyed.items():
                for span in _spans(raw, idx["longest"]):
                    if (k := keys[name](span)) and k in idx["rows"]:
                        return said(where, idx["rows"][k][0]), cut
            if time.monotonic() - t0 > budget:
                return "", True
    return "", cut


def access_budget() -> float:
    from widgets import access
    return access.SCAN_BUDGET_S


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
    if (why := acceptance.unfit(folder, answered)):
        return {"ok": False, "error": f"{why} — nothing was installed"}
    his, cut = copied(folder)
    if his:
        return {"ok": False, "error": his}
    with _lock:
        if checked is not None and revision(folder) != checked_rev:
            return {"ok": False, "error": "the draft changed since the door checked it — nothing was installed: check it again"}
        report = checked if checked is not None else check.run(folder, shots=shots)
        why = refusal(report)
        if why:
            return {"ok": False, "error": why, "report": check.lines(report)}
        current = paths.dir_for(wid)
        gone = acceptance.lost(acceptance.read(current or ""), _criteria(report))
        if gone:
            return {"ok": False, "error": (f"what is installed never goes down: {', '.join(gone)} is met in the widget he "
                                           "has and not in this draft — nothing was installed"),
                    "report": check.lines(report)}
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
            "slices_installed": f"{acceptance.installable(criteria)}/{slices}",
            "unchecked": report["unchecked"], "report": check.lines(report),
            **({"note": "the widget it replaced named no criterion by id: what it met was not compared this once"}
               if gone is None else {}),
            **({"his_data": f"the scan of his data stopped at {access_budget()} s: what it did not reach was not compared"}
               if cut else {})}
