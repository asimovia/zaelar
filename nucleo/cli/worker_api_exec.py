"""nucleo/cli/worker_api_exec.py — executing the ALLOW actions a worker requests (moved from worker_api.py by concern).

Every name that lives in `worker_api` is read as `_m.<name>`, so a test patching it there still governs this code.
"""
from __future__ import annotations

import asyncio

from loguru import logger

#: V2-868 D4 — what a WORKER writes to a card that screens its writer (the results sheet: a row says where it was
#: found), stamped here at the one door every worker write crosses, over whatever the worker put in that key.
_WRITER = {"results": {"writer": "worker"}}


def _own_sheet(rec) -> str:
    """This errand's results sheet, OPENED NOW if it has none. Delivering into the bare shared `results` let the
    next sheet-less search replace this one (2026-09-27), so the first delivery mints the errand's own box."""
    from nucleo import sheets as _sh
    sid = _sh.sheet_of(rec)
    if not sid:
        try:
            # A REPORT errand's deliverable is the document (V2-644): mint the box, but don't show it over the doc.
            from nucleo import surfaces as _surf
            _sh._sheet_open(rec, show=not _surf.opens_doc(getattr(rec, "surface", "")))
        except Exception:  # noqa: BLE001 — fail-soft: the base sheet is still a place to deliver
            logger.debug("worker_api: could not open the errand's sheet", exc_info=True)
        sid = _sh.sheet_of(rec)
    return sid


def _decide_deadline(payload: dict) -> float | None:
    """Seconds a worker will wait for a bounded decision, bounded by us (V2-726 A1): its Bash timeout would
    otherwise kill it mid-errand with nothing to report."""
    try:
        d = float((payload or {}).get("deadline_s") or 0)
    except (TypeError, ValueError):
        return None
    return max(0.5, min(d, 20.0)) if d > 0 else None


def _without_protocol(man: dict) -> dict:
    """The manifest the worker reads: its `protocol` block is the widget protocol's declaration, read by no turn until
    the protocol's levels are on — so the worker's copy is the manifest of before, byte for byte."""
    return {k: v for k, v in man.items() if k != "protocol"} if isinstance(man, dict) else man


def _what_it_offers(wid: str, man: dict, *, full: bool) -> dict:
    """What a worker reads of a widget is what the manager's `read_widget` reads (`memory_read.widget_facts`): its state
    line (V2-884: the one reader the turn uses) and digest (`holds`), every action grouped by the screen it is
    offered on, with its hint, and their fields.
    The whole manifest (mensajeria 34 KB, agenda 31 KB) only when it asks for it (`full: true`); its declaration
    alone is `card`."""
    from nucleo.conversation_host.memory_read import widget_facts
    f = widget_facts(wid, every_screen=True)
    return {"widget": wid, "holds": f["holds"], "actions": f["actions"], "fields": f["fields"],
            **({"manifest": _without_protocol(man)} if full else {})}


async def _exec_allow(action: str, payload: dict, rec) -> dict:
    payload = payload or {}
    if action == "not_mine":
        return _not_mine(payload, rec)
    if action == "widget_build":           # a draft checked or installed: the door decides (`worker_api_widget`)
        from nucleo.cli import worker_api_widget
        return await worker_api_widget.run(rec, payload)
    if action == "decide":
        # V2-726 A1 — the bounded-decision door for a headless worker, through this already-audited bridge.
        # In a thread: `decide` is a blocking round trip and this is a coroutine (V2-726 F2).
        from nucleo import jev as _jev
        cands = (payload or {}).get("candidates") or {}
        if not isinstance(cands, dict):
            cands = {str(i + 1): str(c) for i, c in enumerate(cands)}
        try:
            decision = await asyncio.to_thread(
                _jev.decide,
                str((payload or {}).get("purpose") or ""),
                str((payload or {}).get("evidence") or ""),
                cands,
                abstain=bool((payload or {}).get("abstain", True)),
                source=f"worker:{getattr(rec, 'task_id', '')}",
                task_id=str(getattr(rec, "task_id", "")),
                deadline_s=_m._decide_deadline(payload),
                effect_class=str((payload or {}).get("effect_class") or "view"))
        except Exception as e:  # noqa: BLE001 — a chooser may never break a worker
            return {"ok": False, "error": f"decide falló: {type(e).__name__}"}
        # The worker sees only the decision: `decide` returns its own verdict, so the shape holds by construction.
        return {"ok": True, "result": dict(decision)}
    if action == "use_tool" and payload.get("tool") in ("web_search", "scrape"):
        from nucleo.workers import web_search_bridge
        return await (web_search_bridge.run if payload["tool"] == "web_search" else web_search_bridge.read)(payload, rec)
    if action in ("schedule", "schedules", "unschedule"):    # the scheduler's acts: one helper, below
        from nucleo.cli import worker_api_schedule
        return await worker_api_schedule.run(action, payload, rec)
    if action == "read_widget":
        wid = str(payload.get("id") or payload.get("widget_id") or "")
        try:
            from widgets import runtime
            from widgets.server_api import MISSING, run_widget_hook
            man = runtime.get(wid)
            if not man:
                # Before «does not exist», resolve the name through the registry (id, name, alias).
                from widgets import naming as _nm
                _id, _varios = _nm.resolve(wid)
                if _id:
                    wid, man = _id, runtime.get(_id)
                if not man:   # V2-883: not a card — and his scheduled jobs, which are not cards, have their reader
                    return {"ok": False, "error": _nm.not_found(wid, _varios) + " " + _m._NOT_A_CARD}

            def _call(view_data):
                try:
                    return view_data(q="")
                except TypeError:            # old widgets without a query argument
                    return view_data()

            # the widget DATA (§7.3: view_data), off-loop and with a timeout — not just the manifest.
            data = await run_widget_hook(wid, "view_data", _call)
            # V2-692c — BOUNDED (a 60 KB agenda answer was unreadable for the worker); V2-707 F1 — plus the
            # collections' structure, so a worker can express an operation nobody declared.
            from widgets import rows as _rows
            _schema = _rows.schema(wid)
            from nucleo.workers import widget_view as _wv
            return {"ok": True, "result": {**_what_it_offers(wid, man, full=payload.get("full") is True),
                                           **({"collections": _schema} if _schema else {}),
                                           **_wv.bounded(wid, _stranger_text(wid, None if data is MISSING else data))}}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"read_widget falló: {e}"}
    if action in ("show_widget", "close_widget"):
        wid = payload.get("id") or payload.get("widget_id") or ""
        # V2-359 — a worker's bare `results` means ITS errand's sheet, never the base card on top of it.
        try:
            if str(wid).strip().lower() == "results":
                from nucleo import sheets as _sh
                # showing is a delivery (its own box, minted now); closing never mints one
                _sid = _m._own_sheet(rec) if action == "show_widget" else _sh.sheet_of(rec)
                if _sid:
                    from widgets.results import data as _rd
                    wid = _rd.instance_id(_sid)
        except Exception:
            pass
        # V2-757 — an id outside the CATALOGUE is not mounted and does not answer `ok` (a «--help» card once
        # appeared on his screen); the error names what exists. Close is not validated: closing nothing is harmless.
        if action == "show_widget":
            _base = str(wid).split("::", 1)[0].strip().lower()
            try:
                from widgets import runtime as _rt
                _ids = sorted(str(w.get("id") or "") for w in _rt.catalog() if w.get("id"))
            except Exception:  # noqa: BLE001 — a broken catalogue may not take the worker down
                _ids = []
            if _ids and _base not in _ids:
                return {"ok": False, "error": f"no widget «{wid}» exists — the ones there are: "
                                              + ", ".join(_ids)}
            # The operator closed this card AFTER this errand began: his decision about his screen (pass 82).
            from nucleo import canvas_closes as _closes
            if _closes.closed_after(wid, float(getattr(rec, "started", 0) or 0)):
                return {"ok": False, "error": f"the operator CLOSED «{_base}» after this errand began — do not "
                                              f"reopen it. Your result stays in the widget for when he asks; "
                                              f"say in one line that it is ready."}
        try:
            from nucleo.acts import canvas
            _src = f"worker:{getattr(rec, 'task_id', '')}"        # V2-039: provenance — Brain Worker command
            extra = {}
            _tid = getattr(rec, "trace_id", "")                   # V2-044: HTTP handler without context → session trace
            if _tid:
                extra["trace"] = _tid
                extra["span"] = f"worker:{getattr(rec, 'task_id', '')}"
            # a worker's close names its card: with no id the canvas closes EVERY card (refactor2710-04)
            if not str(wid or "").strip():
                return {"ok": False, "error": "close_widget needs the widget it closes"}
            canvas.apply("show" if action == "show_widget" else "close", str(wid), src=_src, **extra)
            return {"ok": True, "result": {"widget": wid}}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}
    if action == "widget_data":
        # V2-061 — the same path as the FlashBrain's [[widget.data]] tag, provenance sealed as worker:<id> (V2-039).
        wid = str(payload.get("widget_id") or payload.get("id") or "").strip().lower()
        act = str(payload.get("action") or "").strip()
        data_payload = payload.get("payload") if isinstance(payload.get("payload"), dict) else {}
        if not wid or not act:
            return {"ok": False, "error": "widget_data requiere widget_id y action"}
        # V2-259 — the BRIDGE resolves a bare `results` to this errand's sheet; an explicit `sheet` is respected.
        if wid == "results" and not str(data_payload.get("sheet") or "").strip():
            try:
                _own = _m._own_sheet(rec)
            except Exception:  # noqa: BLE001
                _own = ""
            if _own:
                data_payload = {**data_payload, "sheet": _own}
        try:
            from widgets import runtime
            if runtime.get(wid) is None:
                from widgets import naming as _nm
                _id, _varios = _nm.resolve(wid)
                if _id and runtime.get(_id) is not None:
                    wid = _id
                else:
                    return {"ok": False, "error": _nm.not_found(wid, _varios)}
            try:
                from widgets import provenance as _prov
                _prov.note(wid, f"worker:{getattr(rec, 'task_id', '')}")
            except Exception:
                pass
            res = await _card_act(rec, wid, act, {**data_payload, **_WRITER.get(wid, {})})
            if isinstance(res, dict) and res.get("error"):
                # V2-707 F1 — a refusal carries its diagnostic half: a message with no way out stops a worker.
                out = {"ok": False, "error": str(res.get("error"))}
                for k in ("detail", "message", "options", "names", "n", "collection", "field", "missing",
                          "collections", "needs_confirm", "payload"):   # payload: the declared shape (V2-860 T2.7)
                    if res.get(k) not in (None, "", [], {}):
                        out[k] = res[k]
                return out
            # Same ceiling as `read_widget`: some actions answer with the whole view.
            from nucleo.workers import widget_view as _wv
            return {"ok": True, "result": {"widget": wid, "action": act, **_wv.bounded(wid, res)}}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"widget_data falló: {e}"}
    if action in ("file_put", "files", "verify"):
        from nucleo.workers import task_files
        return (task_files.put(rec, payload) if action == "file_put"
                else task_files.listing(rec) if action == "files" else task_files.verify(rec))
    if action == "rules":
        from nucleo.workers import rules_bridge
        return rules_bridge.read(payload)
    if action == "propose_rule":
        from nucleo.workers import rules_bridge
        return await rules_bridge.write(payload)
    if action == "mesh_serve":
        # V2-851 F2 — cleared at its exit gate: the bridge sends THIS text, and the agent's answer it will read is a
        # stranger's text, so the session is tainted from here.
        from nucleo.workers import taint
        taint.mark(rec, "mesh")
        return {"ok": True, "result": {"prompt": str(payload.get("prompt") or payload.get("errand") or "")}}
    return {"ok": False, "error": "acción ALLOW no ejecutable"}


from nucleo.cli import worker_api as _m  # noqa: E402 — last, so importing this module first still resolves


#: What a worker reads when a card's act outlived even the long wait: it has NOT ended, and it is never run again.
_STILL_RUNNING = ("the act is STILL RUNNING and has not answered: it was not refused and it is not done. Do NOT run it "
                  "again — read the card later to see what it left")


async def _card_act(rec, wid: str, act: str, payload: dict):
    """A worker's card act, run as its task: an errand's task names its errand (`book.acting_for`, read off the task's
    ROW, never a payload field), so the agenda's own acts become the errand's meeting."""
    from nucleo import errands
    from nucleo.errands import book
    from widgets.server_api import brain_action, wait_pending
    uid = str(getattr(rec, "uid", "") or "")
    with book.acting_for(uid if uid and errands.get(uid) else ""):
        res = await brain_action(wid, act, payload)
    # INI-083 A13 — a worker waits for the act's REAL end: the pool's cut is the turn's, and a thread cannot be killed,
    # so «timed out» told to a worker is an act it repeats while the first one still runs.
    if isinstance(res, dict) and res.get("pending"):
        real = await wait_pending(str(res["pending"]))
        return real if real is not None else {"ok": False, "error": _STILL_RUNNING, "still_running": True}
    return res


def _not_mine(payload: dict, rec) -> dict:
    """The worker's last word on a fold (V2-844 F2 / V2-784 F5): his words were not its errand's. The route never folds
    them there again, and they open an errand of their own (`not_mine_of`: the portal does not route them back)."""
    words = str((payload or {}).get("words") or "").strip()
    if not words:
        return {"ok": False, "error": "not_mine needs `words`: his words that are not about this task"}
    tid = str(getattr(rec, "task_id", "") or "")
    from nucleo.acts.errand import escalate_to_slowbrain
    from nucleo.request import thread_event as _thread
    _thread.evicted(words, tid)              # on the timeline: his words left that errand
    new = escalate_to_slowbrain(words, context={"not_mine_of": tid, "src": "voice"})
    return {"ok": True, "result": {"errand": new}}


def _stranger_text(wid: str, view):
    """A card whose declared acts leave the machine holds his correspondence: its view puts what OTHERS wrote in front
    of the worker, raw — that is a stranger's text read, and it marks the session (V2-851 F2b, battery C9: a worker
    read the ACME mail through `read_widget mensajeria`, nothing marked it, and its reply left without his consent)."""
    if view is None:
        return view
    try:
        from nucleo import untrusted
        from nucleo.request.ending import leaving_acts
        if leaving_acts(wid):
            untrusted.seen()
    except Exception as e:  # noqa: BLE001 — an unreadable declaration marks: the exit then asks
        from loguru import logger
        logger.debug(f"worker_api_exec: app {wid} unread for taint ({e!r})")
        from nucleo import untrusted
        untrusted.seen()
    return view
