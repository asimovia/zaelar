"""nucleo/cli/worker_api_widget.py — a worker BUILDING a widget: the act `widget_build`, three verbs.

    draft    take a draft of a widget (a copy of the installed one, or an empty folder) into this task's folder
    check    run `widgets/check` on a draft of this task: the worker reads what failed
    install  ask the install door (`widgets/install.py`) to put the draft in the catalog

A draft lives in `<this task's folder>/widget/<id>/` and nowhere else: a folder outside it is refused, so the door
only ever installs what this task built. The door runs the check itself; the worker's word is not asked.
"""
from __future__ import annotations

import asyncio
import os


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


async def run(rec, payload: dict) -> dict:
    from widgets import check, install
    verb = str((payload or {}).get("verb") or "").strip()
    if verb == "draft":
        res = await asyncio.to_thread(install.draft, str(payload.get("id") or ""), drafts_of(rec))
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
    res = await asyncio.to_thread(install.install, folder, shots)
    if not res.get("ok"):
        return {"ok": False, "error": "\n".join([res["error"], *res.get("report", [])])}
    from nucleo.workers import reports
    reports.session_progress(getattr(rec, "task_id", ""), note=f"installed widget {res['widget']} ({res['revision']})")
    return {"ok": True, "result": res}
