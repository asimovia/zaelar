"""Countdowns: each one is a row, and a running one has an alarm by the same id."""


def running(ctx):
    return [t for t in ctx.rows("timers").list() if t["ends_at"] is not None]


def arm(ctx, id, ends_at, label):
    ctx.at(id, ends_at, {"label": label}, label=label or ctx.t("name_of_one"))


def open(ctx):
    return {"ok": True, "facts": {"n": len(running(ctx))}}


def set_timer(ctx, seconds, label):
    ends_at = ctx.now + seconds
    id = ctx.rows("timers").put({"label": label, "seconds": seconds, "ends_at": ends_at, "left": None})
    arm(ctx, id, ends_at, label)
    return {"ok": True, "facts": {"left": seconds, "label": label}}


def add_time(ctx, id, seconds):
    t = ctx.rows("timers").get(id)
    if t is None:
        return {"ok": False, "error": "no_timer"}
    if t["ends_at"] is None:
        left = max(0, t["left"] + seconds)
        ctx.rows("timers").patch(id, {"left": left})
        return {"ok": True, "facts": {"left": left}}
    ends_at = max(ctx.now + 1, t["ends_at"] + seconds)
    ctx.rows("timers").patch(id, {"ends_at": ends_at})
    arm(ctx, id, ends_at, t["label"])
    return {"ok": True, "facts": {"left": ends_at - ctx.now}}


def pause(ctx, id):
    t = ctx.rows("timers").get(id)
    if t is None:
        return {"ok": False, "error": "no_timer"}
    if t["ends_at"] is None:
        return {"ok": False, "error": "not_running"}
    ctx.rows("timers").patch(id, {"left": max(0, t["ends_at"] - ctx.now), "ends_at": None})
    ctx.cancel(id)
    return {"ok": True}


def resume(ctx, id):
    t = ctx.rows("timers").get(id)
    if t is None:
        return {"ok": False, "error": "no_timer"}
    if t["ends_at"] is not None:
        return {"ok": False, "error": "nothing_held"}
    ends_at = ctx.now + t["left"]
    ctx.rows("timers").patch(id, {"ends_at": ends_at, "left": None})
    arm(ctx, id, ends_at, t["label"])
    return {"ok": True, "facts": {"left": t["left"]}}


def stop(ctx, id):
    if ctx.rows("timers").get(id) is None:
        return {"ok": False, "error": "no_timer"}
    ctx.cancel(id)
    ctx.rows("timers").delete(id)
    return {"ok": True}


def time_left(ctx, id):
    rows = [ctx.rows("timers").get(id)] if id else ctx.rows("timers").list()
    if not rows or rows[0] is None:
        return {"ok": False, "error": "no_timer"}
    left = {t["label"] or t["id"]: t["left"] if t["ends_at"] is None else max(0, t["ends_at"] - ctx.now) for t in rows}
    held = [t["label"] or t["id"] for t in rows if t["ends_at"] is None]
    return {"ok": True, "facts": {"left": left, **({"held": held} if held else {})}}


def on(ctx, event):
    if event["type"] == "time.cancelled":
        ctx.rows("timers").delete(event["key"])
    if event["type"] == "time.due":
        t = ctx.rows("timers").get(event["key"])
        if t is not None:
            ctx.rows("timers").delete(t["id"])
            if t["label"]:
                ctx.say("done_named", {"label": t["label"]}, urgency="now", valid_for=600, ring=True)
            else:
                ctx.say("done", urgency="now", valid_for=600, ring=True)


def state(ctx):
    n = len(running(ctx))
    return {"active": n > 0, "running": n, "held": len(ctx.rows("timers").list()) - n}


def view(ctx, q):
    return {"timers": ctx.rows("timers").list(sort="ends_at"), "now": ctx.now}
