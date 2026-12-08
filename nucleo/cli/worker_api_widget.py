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
import time

from loguru import logger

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


#: The task artefact slot with the door's last check of a draft of this row: its revision and its report. Written by
#: the engine when it checks; the worker never supplies it. His yes installs THAT revision with THAT report (INI-083 N3).
CHECKED_SLOT = "widget_checked"
#: How long a kept check stands: past it the draft is checked again before his yes is spent (his data may have moved).
CHECKED_KEPT_S = 3600.0


def _checked(folder: str, shots: str) -> tuple[dict, str]:
    """(the door's check of `folder`, the copy door's verdict on it): both slow, run together off the voice loop. The
    copy pass runs whatever the check says: a draft by slices installs its green slices with `ok` false (D6), so a
    verdict kept only for a green check let one that carries his data be put to him (#621 R2)."""
    from widgets import check, his_data
    return check.run(folder, None, shots), his_data.copied(folder)[0]


def _keep_check(rec, folder: str, rev: str, checked: tuple[dict, str]) -> dict:
    from nucleo.circuit import ledger
    kept = {"folder": os.path.realpath(folder), "revision": rev, "report": checked[0], "copied": checked[1],
            "at": time.time()}
    ledger.store().artifact_put(str(getattr(rec, "uid", "") or ""), CHECKED_SLOT, kept)
    return kept


def _kept_check(rec, folder: str) -> dict:
    """The door's check of `folder` kept on this row, when it is of the draft AS IT STANDS and younger than
    `CHECKED_KEPT_S`; else {}."""
    from nucleo.circuit import ledger
    from widgets import install
    uid = str(getattr(rec, "uid", "") or "")
    got = ledger.store().artifact_get(uid, CHECKED_SLOT) if uid else None
    if not isinstance(got, dict) or got.get("folder") != os.path.realpath(folder) or "copied" not in got:
        return {}
    if not time.time() - float(got.get("at") or 0) < CHECKED_KEPT_S:
        return {}
    return dict(got) if got.get("revision") == install.revision(folder) else {}


def holds_draft(row: dict) -> bool:
    """Does ended row `row` still HOLD a checked draft — the one his next words about its widget go back to (INI-083
    N12)? The draft's life is set by the row's end, never by a clock of its own; who retires it at each end:
    - installed (its receipt written after the check) → none: the install door retired it;
    - his no to the act that writes its receipt (`spec.withdrawn`) → discarded: the answer door retired it;
    - unfinished (failed with its end unmet) → held while that end stays reopenable (`ended.UNFINISHED_KEPT_S`), then
      it lapses with the end; its folder goes with the drafts' own TTL (`workdir`);
    - any other end (stopped, cancelled, failed otherwise) → none.
    A check older than `CHECKED_KEPT_S` is re-checked when used (`_kept_check`), never rebuilt."""
    from nucleo.circuit import ledger, spec
    from nucleo.workers import ended
    uid = str(row.get("id") or "")
    try:
        got = ledger.store().artifact_get(uid, CHECKED_SLOT) if uid else None
        if not isinstance(got, dict) or not os.path.isdir(str(got.get("folder") or "")):
            return False
        done = ledger.store().artifact_get(uid, RECEIPT_SLOT)
        if isinstance(done, dict) and float(done.get("at") or 0) >= float(got.get("at") or 0):
            return False
        if spec.withdrawn(uid, (spec.of_task(uid) or {}).get("done_when")) or ended.archived_end(row) != ended.UNFINISHED:
            return False
        return time.time() - float(row.get("finished_at") or 0) < ended.UNFINISHED_KEPT_S
    except Exception as e:  # noqa: BLE001 — unread: no draft held, a new row is born
        logger.debug(f"holds_draft: {uid} unread — {e!r}")
        return False


def checked_green(rec, folder: str) -> bool:
    """Has the door checked this draft, as it stands, and would install it? Only then is he asked (`worker_policy`)."""
    from widgets import install
    kept, answered = _kept_check(rec, folder), __import__("nucleo.circuit.asker", fromlist=["x"]).answered(str(getattr(rec, "uid", "") or ""))
    return bool(kept) and not install.refusal(kept["report"], folder, answered, kept["copied"])   # the whole verdict, kept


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


async def run(rec, payload: dict) -> dict:
    from widgets import check, install
    verb = str((payload or {}).get("verb") or "").strip()
    if verb == "draft":
        wid, why = _its_widget(rec, str(payload.get("id") or ""))
        if why:
            return {"ok": False, "error": why}
        res = await asyncio.to_thread(install.draft, wid, drafts_of(rec))
        return {"ok": True, "result": res} if res.get("ok") else res
    if verb not in ("requirements", "check", "install"):
        return {"ok": False, "error": "widget_build takes a verb: draft, requirements, check or install"}
    folder, why = _draft_folder(rec, payload.get("folder"))
    if why:
        return {"ok": False, "error": why}
    from nucleo.circuit import asker
    from widgets import acceptance
    answered = asker.answered(str(getattr(rec, "uid", "") or ""))
    if verb == "requirements":                   # the writer: its shape is said at once (INI-083 N15), and the
        if (why := acceptance.write(folder, payload.get("requirements"))):   # question a central impossible one owes
            return {"ok": False, "error": why}   # before anything is built (F2-EN): the earliest door
        owed = acceptance.undecided(acceptance.requirements(folder)[0], answered)
        return {"ok": True, "result": {"written": acceptance.REQUIREMENTS,
                                       **({"owes": [f"ask --decides {i}" for i in owed]} if owed else {})}}
    if (why := acceptance.unfit(folder, answered)):   # check and install: never checked, never put to him
        return {"ok": False, "error": why}
    if (why := acceptance.requirements(folder)[1]):      # every verb that reads it: a bad shape is refused here
        return {"ok": False, "error": why}
    shots = os.path.join(os.path.dirname(os.path.dirname(folder)), "check")     # the task's folder: its evidence
    kept, fresh = _kept_check(rec, folder), False
    if verb == "check" or not kept:              # the engine checks and keeps it on the row, with the revision checked
        rev = install.revision(folder)
        kept, fresh = _keep_check(rec, folder, rev, await asyncio.to_thread(_checked, folder, shots)), True
    if verb == "check":
        said = "\n".join(check.lines(kept["report"]))
        return {"ok": True, "result": {"report": said, "shots": shots}} if kept["report"]["ok"] else {"ok": False, "error": said}
    if (why := install.refusal(kept["report"], folder, answered, kept["copied"])):   # never put to him if refused
        return {"ok": False, "error": "\n".join([why, *check.lines(kept["report"])])}
    from widgets import access
    if fresh and access.asks(folder):            # checked green just now: NOW he is asked, for this revision
        from nucleo.cli.worker_policy import _confirm_question
        from nucleo.request import consent_ask
        payload = {**payload, "writes": RECEIPT_SLOT}  # the receipt this act writes: his no withdraws THAT end (N11)
        _row, corr = consent_ask.ask_consent("", "widget_build", payload, _confirm_question("widget_build", payload, rec),
                                             rec=rec)
        return {"ok": True, "status": "pending", "corr_id": corr}
    res = await asyncio.to_thread(install.install, folder, shots, kept["report"], kept["revision"], answered)
    if not res.get("ok"):
        return {"ok": False, "error": "\n".join([res["error"], *res.get("report", [])])}
    import time
    from nucleo.circuit import ledger
    from nucleo.workers import reports
    ledger.store().artifact_put(str(getattr(rec, "uid", "") or ""), RECEIPT_SLOT, {
        "widget": res["widget"], "revision": res["revision"], "criteria": res.get("criteria") or {},
        "tell": res.get("tell") or {}, "at": time.time()})
    reports.session_progress(getattr(rec, "task_id", ""), note=f"installed widget {res['widget']} ({res['revision']})")
    return {"ok": True, "result": res}
