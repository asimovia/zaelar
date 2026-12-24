"""A shopping list: one function for each act, by its name, and one to paint."""
from host import Conflict


def pending(ctx):
    return ctx.rows("items").list(where={"bought": False})


def open(ctx):
    return {"ok": True, "facts": {"n": len(pending(ctx))}}


def add_item(ctx, name, count):
    row = {"name": name, "count": count or 1, "bought": False}
    ctx.rows("items").put(row)
    return {"ok": True, "facts": {"name": name}}


def mark_bought(ctx, id, bought):
    row = ctx.rows("items").get(id)
    if row is None:
        return {"ok": False, "error": "gone_already"}
    try:
        ctx.rows("items").patch(id, {"bought": bought}, if_rev=row["rev"])
    except Conflict:
        return {"ok": False, "error": "gone_already"}
    return {"ok": True, "facts": {"name": row["name"], "bought": bought}}


def remove_item(ctx, id):
    ctx.rows("items").delete(id)
    return {"ok": True}


def clear_bought(ctx):
    done = ctx.rows("items").list(where={"bought": True})
    if not done:
        return {"ok": False, "error": "nothing_bought"}
    for row in done:
        ctx.rows("items").delete(row["id"])
    return {"ok": True, "facts": {"n": len(done)}}


def count_pending(ctx):
    n = len(pending(ctx))
    return {"ok": True, "facts": {"n": n}, "say": "left_to_buy"}


def state(ctx):
    return {"pending": len(pending(ctx))}


def view(ctx, q):
    items = pending(ctx) if ctx.settings["hide_bought"] else ctx.rows("items").list()
    return {"items": items, "pending": len(pending(ctx))}
