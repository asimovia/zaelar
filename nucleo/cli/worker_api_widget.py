"""nucleo/cli/worker_api_widget.py — a worker BUILDING a widget: the act `widget_build`, three verbs.

    draft    take a draft of a widget (a copy of the installed one, or an empty folder) into this task's folder
    check    run `widgets/check` on a draft of this task: the worker reads what failed
    install  ask the install door (`widgets/install.py`) to put the draft in the catalog

A draft lives in `<this task's folder>/widget/<id>/` and nowhere else: a folder outside it is refused, so the door
only ever installs what this task built. The door runs the check itself; the worker's word is not asked.

A NEW widget takes its id from its first draft — the name its REQUIREMENTS give it: the id the row was born with is a
handle cut from his words. What the door installed is kept on the row (`RECEIPT_SLOT`): its ending reads it.
"""
from __future__ import annotations

import asyncio
import os

from widgets.acceptance import RECEIPT


def drafts_of(rec) -> str:
    """Where this task's drafts live — under the ROW's folder, so a relay of the task finds them."""
    from nucleo.workers import workdir
    return os.path.join(workdir.for_task(getattr(rec, "uid", "") or getattr(rec, "task_id", "")), "widget")


def _draft_folder(rec, raw: str) -> tuple[str, str]:
    """(the draft's real folder, why it is refused)."""
    drafts = os.path.realpath(drafts_of(rec))
    folder = os.path.realpath(str(raw or ""))
    if os.path.dirname(folder) != drafts or not os.path.isdir(folder):
        return "", f"a widget is built in {drafts}/<id>/ — «{raw}» is not a draft of this task"
    return folder, ""


#: The task artefact slot with what the install door last put in the catalog for this row: widget, revision, when.
RECEIPT_SLOT = RECEIPT


def installed_by(uid: str) -> dict:
    """The install door's receipt on row `uid`, or {}: the cut of the widget this task left installed."""
    try:
        from nucleo.circuit import ledger
        got = ledger.store().artifact_get(str(uid), RECEIPT_SLOT) if uid else None
        return dict(got) if isinstance(got, dict) else {}
    except Exception as e:  # noqa: BLE001 — unread: the row is told as before
        __import__("loguru").logger.debug(f"widget_build: the receipt of {uid} unread ({e!r})")
        return {}


def _its_widget(rec, asked: str) -> tuple[str, str]:
    """(the id this task's draft takes, why it is refused). One row builds one widget: the one it was born with when
    he has it or its draft is taken; a new one is NAMED by its first draft, and the row's end state follows the name."""
    from nucleo.dispatch import confirm
    from widgets import generator_folders, paths
    uid = str(getattr(rec, "uid", "") or "")
    born = str(confirm.started_with(uid).get(confirm.WIDGET) or "")
    wid = generator_folders.safe_id(asked) or (generator_folders.of_row(uid) if str(asked or "").strip() else "")
    if not wid or wid == born:                     # born with no id: its first draft names it, and binds its end below
        return wid or asked, ""
    if born and (paths.dir_for(born) or os.path.isdir(os.path.join(drafts_of(rec), born))):
        return "", f"this task builds «{born}»: take its draft (`draft {born}`), never one of «{wid}»"
    if paths.dir_for(wid) or confirm.building(wid):
        return "", f"«{wid}» is a widget he already has, or one being built: give the new one another name"
    from nucleo.circuit import spec
    from widgets import acceptance
    end = acceptance.done_when(wid)
    confirm.confirmed_on_row(uid, "", **{confirm.WIDGET: wid})
    for e in [x for x in spec.open_specs() if x.get("task_id") == uid] or [spec.of_task(uid) or {}]:
        if e:
            e.update(done_when=end, target=spec.target_of(end))
            spec.persist(uid, e)
    rec.done_when = end
    return wid, ""


def _draft_texts(folder: str):
    """(file, its text) for every text file of the draft; a JSON file also as the strings it decodes to (an escaped
    «ñ» is still his name)."""
    import json
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith((".", "__"))]
        for name in files:
            with open(os.path.join(base, name), encoding="utf-8", errors="ignore") as fh:
                text = fh.read()                          # an image reads as noise: it carries no value of his
            rel = os.path.relpath(os.path.join(base, name), folder)
            yield rel, text
            if name.endswith(".json"):
                try:
                    yield rel, json.dumps(json.loads(text), ensure_ascii=False)
                except ValueError as e:                   # a JSON that does not parse is level 0's to say
                    __import__("loguru").logger.debug(f"widget_build: {name} is not JSON ({e})")


def _his_data(rec, folder: str) -> tuple[str, list[str]]:
    """(why the draft carries his data instead of reading it, what the door says beside it) — INI-083, copied seed. A
    value this task was handed of his records (`nucleo/workers/handed.py`) found as a whole word in a file of the draft
    is refused, naming the file and where the value came from, never the value (the answer is logged). A task that read
    his data building a widget that declares no read of it is told so, and a cut record is said."""
    import json
    import re
    from nucleo.workers import handed
    from widgets import access
    wid = os.path.basename(folder)
    kept = handed.of(str(getattr(rec, "uid", "") or ""))
    by = {src: vals for src, vals in (kept.get("by") or {}).items() if src != wid}
    texts = list(_draft_texts(folder))
    for src, vals in by.items():
        for v in vals:
            word = re.compile(r"(?<!\w)" + re.escape(v) + r"(?!\w)")
            hit = next((f for f, text in texts if word.search(text)), "")
            if hit:
                return (f"{hit} carries a value this task read from his {src}: a widget shows his data by reading it "
                        "(declared in `uses`, read with `access.of(...)`), never as a copy in its files"), []
    try:
        man = json.load(open(os.path.join(folder, "manifest.json"), encoding="utf-8"))
    except (OSError, ValueError):
        man = {}                                          # the door's check says what is wrong with it
    said = [f"this task read his {', '.join(sorted(by))} and the widget declares no read of his data in `uses`: what "
            "it shows of him should come from a declared read (contacts.read, agenda.read, messages.read, memory.read)"
            ] if by and not access.personal(man) else []
    if kept.get("cut"):
        said.append(f"the record of what this task read stops at {handed.CAP} values: what it read after was not compared")
    return "", said


async def run(rec, payload: dict) -> dict:
    from widgets import check, install
    verb = str((payload or {}).get("verb") or "").strip()
    if verb == "draft":
        wid, why = _its_widget(rec, str(payload.get("id") or ""))
        if why:
            return {"ok": False, "error": why}
        res = await asyncio.to_thread(install.draft, wid, drafts_of(rec))
        return {"ok": True, "result": res} if res.get("ok") else res
    if verb not in ("check", "install"):
        return {"ok": False, "error": "widget_build takes a verb: draft, check or install"}
    folder, why = _draft_folder(rec, payload.get("folder"))
    if why:
        return {"ok": False, "error": why}
    shots = os.path.join(os.path.dirname(os.path.dirname(folder)), "check")     # the task's folder: its evidence
    if verb == "check":
        report = await asyncio.to_thread(check.run, folder, None, shots)
        said = "\n".join(check.lines(report))
        return {"ok": True, "result": {"report": said, "shots": shots}} if report["ok"] else {"ok": False, "error": said}
    copied, notices = _his_data(rec, folder)
    if copied:
        return {"ok": False, "error": copied}
    res = await asyncio.to_thread(install.install, folder, shots)
    if notices:
        res["notices"] = notices
    if not res.get("ok"):
        return {"ok": False, "error": "\n".join([res["error"], *res.get("report", [])])}
    import time
    from nucleo.circuit import ledger
    from nucleo.workers import reports
    ledger.store().artifact_put(str(getattr(rec, "uid", "") or ""), RECEIPT_SLOT, {
        "widget": res["widget"], "revision": res["revision"], "at": time.time()})
    reports.session_progress(getattr(rec, "task_id", ""), note=f"installed widget {res['widget']} ({res['revision']})")
    return {"ok": True, "result": res}
