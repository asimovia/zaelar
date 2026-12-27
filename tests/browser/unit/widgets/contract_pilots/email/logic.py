"""Email, as far as the contract has to carry it: lists by a connector, a letter on demand, sends by parts, a long import."""
from host import Failed
from logic.letters import body_of

MIGRATIONS = {2: lambda rows: rows}


def open(ctx):
    return {"ok": True, "show": {}}


def back(ctx):
    return {"ok": True, "show": {}}


def open_message(ctx, id):
    return {"ok": True, "show": {"message": id}}


def search(ctx, query, since, until):
    found = ctx.connector("email", "search", {"query": query, "since": since, "until": until})
    return {"ok": True, "facts": {"found": found}}


def read_message(ctx, id):
    row = ctx.rows("messages").get(id)
    if row is None:
        return {"ok": False, "error": "no_message"}
    return {"ok": True, "facts": {"from": row["from"], "body": body_of(ctx, row)}}


def send_email(ctx, to, cc, subject, body, files):
    return {"send": [{"to": to, "cc": cc, "subject": subject, "body": body, "files": files}]}


def reply_message(ctx, id, all, body):
    row = ctx.rows("messages").get(id)
    if row is None:
        return {"ok": False, "error": "no_message"}
    return {"send": [{"ref": row["ref"], "all": all, "body": body}]}


def forward_message(ctx, id, to, note):
    row = ctx.rows("messages").get(id)
    if row is None:
        return {"ok": False, "error": "no_message"}
    return {"send": [{"ref": row["ref"], "to": to, "note": note}]}


def archive_messages(ctx, ids):
    return {"send": [{"ref": ctx.rows("messages").get(id)["ref"]} for id in ids]}


def bin_messages(ctx, ids):
    return archive_messages(ctx, ids)


def mark_messages(ctx, ids, read):
    return {"send": [{"ref": ctx.rows("messages").get(id)["ref"], "read": read} for id in ids]}


def save_draft(ctx, to, cc, subject, body, files):
    ctx.rows("drafts").put({"to": to, "subject": subject, "body": body, "files": files})
    return {"ok": True}


def discard_draft(ctx, id):
    ctx.rows("drafts").delete(id)
    return {"ok": True}


def import_mailbox(ctx):
    ctx.job("import", {"before": None})
    return {"ok": True}


def step(ctx, job):
    try:
        page = ctx.connector("email", "page", {"folder": "inbox", "before": job["cursor"]["before"], "limit": 50})
    except Failed:
        return {"wait": "connector", "cursor": job["cursor"]}
    if page["restart"]:
        return {"cursor": {"before": None}}
    if page["before"] is None:
        return {"ok": True}
    return {"cursor": {"before": page["before"]}, "progress": 1 - page["left"] / page["total"]}


def on(ctx, event):
    if event["type"] == "connector" and event["event"] == "arrived":
        for id in event["facts"]["ids"]:
            ctx.emit("arrived", {"message": id})


def state(ctx):
    return {"unread": len(ctx.rows("messages").list(where={"unread": True}))}


def view(ctx, q):
    message = q.get("message")
    return {"messages": ctx.rows("messages").list(sort="-at", limit=60), "letter": message and ctx.rows("letters").list(where={"message": message}),
            "people": ctx.widget("zaelar.contacts", "people").list(limit=50)}
