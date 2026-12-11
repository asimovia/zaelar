"""nucleo/cli/worker_api_schedule.py — the scheduler's worker acts, split from `worker_api_exec._exec_allow` by concern.

Every name that lives in `worker_api` is read as `_m.<name>`, so a test patching it there still governs this code.
"""
from __future__ import annotations

import asyncio


async def run(action: str, payload: dict, rec) -> dict:
    """The scheduler's three worker acts: `schedule` creates a reminder (capped per task), `schedules` lists the
    jobs by reference and `unschedule` cancels ONE (V2-883). Split out of `_exec_allow` so it only shrinks."""
    from nucleo.cli import worker_api as _m
    if action == "schedule":
        # INI-090 S1 F1: a reminder is a timed ROW (`later.schedule`, does=say): its #n, its lifetime, its clock derived
        # from it. `say` is the sentence HE hears when it rings, spoken as written, with no model at that time.
        when = str(payload.get("when") or payload.get("schedule") or "").strip()
        goal = str(payload.get("goal") or "").strip()      # F2: fresh work each time (a worker), not a sentence
        what = goal or str(payload.get("say") or payload.get("prompt") or payload.get("text") or payload.get("what") or "").strip()
        tid = str(getattr(rec, "task_id", "") or "")
        uid = str(getattr(rec, "uid", "") or "") or tid       # its timed rows name the errand's ROW: a relaunch finds them
        if not what:
            return {"ok": False, "error": "falta `say`: la frase que él oirá cuando llegue el momento, escrita para él."}
        if not when:
            return {"ok": False, "error": "falta `when`: cuándo. " + _m._CUANDO_VALE}
        try:
            from nucleo.circuit import later
            from nucleo.pulse import scheduler
            # Machine forms first (`parse_schedule`: every/cron/ISO), then spoken ones (`parse_when`).
            spec = when if scheduler.parse_schedule(when) else (scheduler.parse_when(when) or "")
            if not spec:
                # Ambiguous input parses to "": a reminder on a guessed date is worse than none.
                return {"ok": False, "error": f"«{when}» no me dice un momento exacto y no lo adivino: un aviso "
                                              f"sobre una fecha inventada es peor que ninguno. " + _m._CUANDO_VALE}
            # THE CAP, counted over this task's live timed rows: a looping worker cannot fill the agenda.
            mias = [r for r in later.live() if str(r.get("parent_id") or "") == uid and uid]
            if len(mias) >= _m._SCHEDULE_CAP:
                return {"ok": False, "error": f"ya has programado {len(mias)} avisos en esta tarea, que es el "
                                              f"tope. Si necesitas otro, cancela uno o dilo en tu entrega."}
            does = "goal" if goal else "say"
            out = await asyncio.to_thread(later.schedule, does, spec, **{does: what}, until=str(payload.get("until") or ""),
                                          title=str(payload.get("name") or what)[:80], parent=uid,
                                          if_late=str(payload.get("if_late") or ""))
            if not out.get("ok"):
                return {"ok": False, "error": f"no se pudo programar ({out.get('error')}). " + _m._CUANDO_VALE}
            ref = f"#{out['num']}" if out.get("num") else out["task"]
            try:                     # V2-249 — VISIBLE, with the proof of the effect: the row and its #n
                from voice.observer import emit
                emit("task", "⏰ aviso programado", text=f"{out['when']} — {what[:120]}",
                     extra={"id": tid, "src": f"worker:{tid}", "row": out["task"], "ref": ref, "when": out["when"]})
            except Exception as e:  # noqa: BLE001 — the reminder exists; only its visible row failed
                from loguru import logger
                logger.debug(f"worker_api_schedule: the scheduled-notice event was not emitted ({e!r})")
            return {"ok": True, "result": {"task": ref, "cuando": out["when"], "que": what, "hasta": out["until"],
                                           "ref": ref}}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"no pude programarlo: {e}"}
    if action == "later_goal":           # his yes to a missed goal row (`later.GOAL_RUN`): its on-time fire
        from nucleo.circuit import later_goal
        return await later_goal.goal_on_his_yes(str(getattr(rec, "uid", "") or ""))
    if action == "schedule_form":        # INI-090 S1 F3: a scheduled run records its row's form (recipe | worker)
        from nucleo.circuit import later_goal, ledger
        me = ledger.store().task_get(str(getattr(rec, "uid", "") or "")) or {}
        return await later_goal.choose_form(str(me.get("parent_id") or ""), payload or {})
    # V2-883: `schedules` / `unschedule` — the jobs' one reader and one door by reference
    from nucleo.pulse import scheduler_refs
    return await asyncio.to_thread(scheduler_refs.worker_act, action, payload)
