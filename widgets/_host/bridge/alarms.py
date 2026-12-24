"""`ctx.at` on the present clock: each alarm is one job of the scheduler, which is what a sleeping machine is woken for.

The rows of `_alarms` say what there has to be; the jobs follow them. A job is named by its alarm, its revision and its instant, so
that moving one is another job, and an old one is nobody's.
"""
from __future__ import annotations

from loguru import logger

MARK = "wh:"
#: the scheduler reads a relative time or one to the minute; the instant is written on the job itself, to the second
_SOME_TIME = "en 1m"
OURS = "gone:"
LATE_S = 30                             # past its time by this much, and with no job waiting, nobody is bringing it


def _scheduler():
    from nucleo.pulse import scheduler
    return scheduler


def key_of(inner: str, alarm: dict) -> str:
    return f"{MARK}{inner}:{alarm['id']}:{alarm['rev']}:{alarm['at']}"


def _jobs(inner: str, pending: bool) -> dict[str, dict]:
    """The jobs of a widget by key, the newest of each."""
    out: dict[str, dict] = {}
    for job in _scheduler().list_jobs(active_only=pending):
        if job.get("origin") == inner and str(job.get("key", "")).startswith(f"{MARK}{inner}:"):
            out.setdefault(job["key"], job)
    return out


def waits(inner: str, alarm: dict) -> bool:
    return key_of(inner, alarm) in _jobs(inner, True)


def follow(inner: str, alarms: dict[str, dict], name_of) -> tuple[dict[str, int], list[dict]]:
    """Leaves one pending job for each alarm. `({alarm: job}, the alarms that somebody cancelled from outside)`.

    An alarm without its pending job was cancelled by a worker of his (the job is closed and never rang), rang and is being
    delivered, or was lost: only the last is written again."""
    s, wanted = _scheduler(), {key_of(inner, a): a for a in alarms.values()}
    live = _jobs(inner, True)
    for key in live.keys() - wanted.keys():
        ours = OURS + key                               # marked first: a closed job by its own name was cancelled by somebody else
        s.annotate(live[key]["id"], key=ours)
        s.cancel(str(live[key]["id"]), key=ours)
    jobs, cancelled = {a["id"]: live[k]["id"] for k, a in wanted.items() if k in live}, []
    missing = [k for k in wanted if k not in live]
    closed = _jobs(inner, False) if missing else {}
    for key in missing:
        a = wanted[key]
        if key in closed and not closed[key]["fire_count"]:
            cancelled.append(a)
        elif key not in closed:
            got = s.once("", _SOME_TIME, name=a["label"] or name_of(a), key=key, origin=inner)
            if not got.get("ok"):
                logger.error(f"widgets: the alarm {key} could not be written: {got.get('error')}")
                continue
            plan = s.pending_schedule(got["id"], key)
            s.annotate(got["id"], schedule={**plan, "next_run": a["at"], "display": str(a["at"])})
            s._board(got["id"])             # the instant moved: who wakes the machine is told
            jobs[a["id"]] = got["id"]
    return jobs, cancelled


def claim(ev: dict) -> dict | None:
    """The alarm whose job this is: a claimed job says nothing by itself. None, and it says its own name."""
    from widgets._host import bridge
    job = str((ev or {}).get("key") or "")
    found = next((j for j in _scheduler().list_jobs(active_only=False) if job and str(j["id"]) == job), None)
    if not found or not str(found.get("key", "")).startswith(MARK):
        return None
    _, inner, alarm, _, at = found["key"].split(":")
    live = bridge.live(inner)
    row = live and live.alarm(alarm)
    return {"id": found["key"], "widget": inner, "at": int(at)} if row and key_of(inner, row) == found["key"] else None


def on_claimed(row: dict, ev: dict, now: float) -> None:
    """The router obeys in a synchronous frame: the widget runs in a thread."""
    import threading
    from widgets._host import bridge
    threading.Thread(target=lambda: bridge.live(row["widget"]).beat(row["at"]), name="widget-alarm", daemon=True).start()
