"""sent.py — what this card SENT, as rows a verifier can read (V2-776 L2).

`threads[*].msgs` with `dir == "out"` is the record of what left, and `pending_send` what is still leaving.
Neither was a declared collection (`threads` is a dict), so «a Telegram to Rowan saying 4:30 went out» — the
postcondition `send_to` declares — could not be attested. This flattens both into `view_data()["sent"]`.
"""
from __future__ import annotations

import time
from . import rowid

_MAX = 60


def rows(db: dict) -> list[dict]:
    out: list[dict] = []
    for k, th in (db.get("threads") or {}).items():
        if not isinstance(th, dict):
            continue
        plat, _sep, chat_id = str(k).partition("|")
        for m in th.get("msgs") or []:
            if not isinstance(m, dict) or m.get("dir") != "out":
                continue
            try:
                ts = float(m.get("ts") or 0)
            except (TypeError, ValueError):
                ts = 0.0
            out.append({"id": str(m.get("id") or ""), "platform": plat, "chatId": chat_id,
                        "name": str(th.get("name") or ""), "body": str(m.get("body") or ""), "ts": ts,
                        **{k: m[k] for k in ("ref", "accountId", "replyTo") if m.get(k)}, "queued": False})
    for o in db.get("pending_send") or []:
        if isinstance(o, dict):
            out.append({"id": str(o.get("ref") or ""), "platform": str(o.get("platform") or ""),
                        "chatId": str(o.get("chatId") or o.get("to") or ""), "name": str(o.get("name") or o.get("to") or ""),
                        "body": str(o.get("text") or ""), "ts": float(o.get("at") or time.time()), "queued": True,
                        # V2-800: a send he asked for LATER — the card shows when, and `cancel_send` stops it.
                        **({"scheduled_for": float(o["not_before"])} if o.get("scheduled") and float(o.get("not_before") or 0) > time.time() else {})})
    out.sort(key=lambda r: -float(r.get("ts") or 0))
    return out[:_MAX]


#: V2-807 T-12 — how much of a body that LEFT goes on the timeline: enough to hold a whole ordinary message.
LEFT_BODY_MAX = 4000


def left_event(ev: dict) -> dict | None:
    """What the timeline records when a send made HERE comes back from its connector as sent: the body as it left
    (signature included — the connector adds it), who it went to, and the order's `ref`. A message he typed in his
    own app is not this card's send and records nothing here. None when `ev` is not one of ours."""
    ev = ev if isinstance(ev, dict) else {}
    ours = bool(ev.get("ref")) or str(ev.get("messageId") or "").startswith("sent:")
    body = str(ev.get("body") or ev.get("text") or "")
    if not ours or not body.strip():
        return None
    return {"text": body[:LEFT_BODY_MAX],
            "extra": {"platform": str(ev.get("platform") or ""), "to": str(ev.get("chatId") or ""),
                      "name": str(ev.get("chatName") or ""), "ref": str(ev.get("ref") or ""),
                      "chars": len(body), "cut": len(body) > LEFT_BODY_MAX}}


# ── V2-819 · a send from his own hand is answered: sent, or not and why ────────────────────────────────────
# The card's Send used to clear the box the moment the order was QUEUED. Nothing after that reached the card: the
# owner applies the order in its mailbox and drops what the action returns, the reply drains of the connectors only
# told the brain, and `msg.send_failed` had no subscriber at all. So a send that never left looked exactly like one
# that did. The OUTBOX is one row per send the card made, keyed by the order's `ref`, settled by whoever learns the
# outcome first (the owner's own refusal, the connector's echo, the connector's failure) — and the card keeps his
# text until its row says «sent».

#: A row nobody settled in this long is reported as unconfirmed: a connector that is not running never answers.
OUTBOX_STALE_S = 120.0
#: How long a settled row stays readable by the card, so a repaint after the outcome still sees it.
OUTBOX_KEEP_S = 600.0
_OUTBOX_MAX = 40


def outbox_queue(db: dict, ref: str, platform: str, chat_id, key: str, text: str, *, name: str = "",
                 contact_id: str = "", not_before: float = 0.0, kind: str = "") -> dict:
    """Record a send the card just made. `key` is the composer's own conversation key, so the card finds its row.

    The row also names WHO the order was for (`name`, `contactId`): it is the record of OUR order, so the end state
    of a send (`send_to`, `forward`, `send_draft`) is read here — a message he typed on his phone lands in the conversation but never opens a row of this outbox."""
    row = {"ref": str(ref), "platform": str(platform or ""), "chatId": str(chat_id or ""), "key": str(key or ""),
           "name": str(name or ""), "contactId": str(contact_id or ""),
           "text": str(text or "")[:4000], "state": "queued", "reason": "", "at": time.time()}
    if not_before:
        row["not_before"] = float(not_before)      # a held send is not «unconfirmed» before it was due to leave
    if kind:
        row["kind"] = str(kind)    # an order that is not a message to a person names its class (V2-919): `group`
    rows = [r for r in (db.get("outbox") or []) if isinstance(r, dict) and r.get("ref") != row["ref"]]
    db["outbox"] = (rows + [row])[-_OUTBOX_MAX:]
    return row


def outbox_open(db: dict, ref: str, target: dict, text: str, *, not_before: float = 0.0, kind: str = "") -> None:
    """Open the outbox row of an order queued by an action (not the card's own Send, which opens its row with its
    composer key first): a row that already exists for `ref` is kept as it is. `kind` is declared by the action that
    opens it when its order is not a message to a person (a `group`): an end state names the class it is the
    receipt of, so a group named like a person never settles that person's send."""
    if not ref or any(isinstance(r, dict) and r.get("ref") == str(ref) for r in db.get("outbox") or []):
        return
    t = target if isinstance(target, dict) else {}
    outbox_queue(db, ref, str(t.get("platform") or ""), t.get("chatId") or t.get("to") or "", "", text,
                 name=str(t.get("name") or t.get("chatName") or t.get("from") or ""),
                 contact_id=str(t.get("contactId") or ""), not_before=not_before, kind=kind)


#: The end state of a send that LEFT, but its receipt names a chat of somebody else than the person of the order.
OTHER = "other"


def outbox_settle(db: dict, ref, ok: bool, reason: str = "", *, retried: bool = False, reached: dict | None = None,
                  part: str = "") -> bool:
    """The outcome of the send `ref`. Only a QUEUED row moves: a late echo never turns a failure into a success,
    nor a failure reported twice into two — save the connector's own retry of a send that failed on the link
    (`retried`, V2-854 F4): that echo IS the message leaving, so its failed row becomes sent. `reached` ({id, name})
    is the person the receipt's chat belongs to when that is NOT the person of the order: the row is then `other`,
    her id kept beside his. A mail batch waits for one verdict per message, even after a failure.
    Other sends still fail on the first refusal. True when a row changed."""
    movable, moved = ("queued", "failed") if (retried and ok) else ("queued",), False
    for r in db.get("outbox") or []:      # the order's row, and every order that was not queued because it was this one
        if isinstance(r, dict) and str(ref or "") in (r.get("ref"), r.get("same_as")) and r.get("state") in movable:
            mail = r.get("kind") in ("archive", "trash")
            if mail and not all(rowid.split(part)):
                field = "pending_" + r["kind"]
                db[field] = [k for k in db.get(field) or [] if k.get("ref") != ref]
                r.update(state="unconfirmed", settled=time.time(), reason="message identity unavailable")
                return True
            if r.get("parts") and r.get("state") == "queued" and (ok or mail):
                # Separate queues can deliver failures first. A duplicate cannot consume another mail in the chat.
                left = r["waiting"]
                if not left or (mail and part not in left):
                    return False
                left.remove(part if part in left else left[0])
                r["done"] += int(ok)
                if not ok:
                    r["reason"] = str(reason or "failed")[:300]
                if left:
                    return True
                ok, reason = r["done"] == r["parts"], r.get("reason", "")
            r["state"] = (OTHER if reached else "sent") if ok else "failed"
            r["reason"] = str(reason or "")[:300]      # on a success, how it left (a reply outside its thread)
            if r.get("parts") and not ok:      # the receipt says how many of the N had left before it failed
                r["reason"] = f"{r['done']}/{int(r['parts'])} · {r['reason'] or 'failed'}"
            if ok and reached:
                r.update(reached=str(reached.get("id") or ""), reachedName=str(reached.get("name") or ""))
            r["settled"] = moved = time.time()
    return bool(moved)


def outbox_same(db: dict, ref: str, first: str, target: dict, text: str) -> None:
    """The order `ref` was NOT queued: `first` carried the same message a moment ago. Its row stands for it and takes
    that order's outcome — now when it is settled, else with it (`outbox_settle`) — so whoever follows `ref` reads a
    receipt."""
    if not ref or not first or ref == first:
        return
    outbox_open(db, ref, target, text)
    one = next((r for r in db.get("outbox") or [] if isinstance(r, dict) and r.get("ref") == first), {})
    for r in db.get("outbox") or []:
        if isinstance(r, dict) and r.get("ref") == ref:
            r.update(same_as=first, state=str(one.get("state") or "sent"), reason=str(one.get("reason") or ""))


def outbox_wait(db: dict, ref: str, keys: list[str], **details) -> None:
    """The keys still awaiting a receipt for this order."""
    for r in db.get("outbox") or []:
        if isinstance(r, dict) and r.get("ref") == str(ref):
            r.update(waiting=list(map(str, keys)), **details)


def outbox_parts(db: dict, ref: str, keys: list[str], names: list[str] | None = None) -> None:
    """ONE order made of N parts (V2-965: a batch of replies, the archive of N mails): its ONE row waits on each part's
    chat key for sends or full message key for mail disposal. Only N successes make the row sent."""
    outbox_wait(db, ref, keys, parts=len(keys), done=0, **({"names": list(map(str, names))} if names else {}))


def upgrade_disposals(db):
    """Only a complete, undrained queue can identify a legacy chat-only wait list. Never recreate orders."""
    changed = False
    for row in db.get("outbox") or []:
        kind, waiting = row.get("kind"), row.get("waiting") or []
        if kind not in ("archive", "trash") or row.get("state") != "queued" or not row.get("parts"):
            continue
        if waiting and all(all(rowid.split(k)) for k in waiting):
            continue
        pending = [k for k in db.get("pending_" + kind) or [] if k.get("ref") == row["ref"]]
        keys = [rowid.key(k) for k in pending if k.get("accountId") and k.get("messageId")]
        if (len(set(keys)) == len(pending) == row["parts"] and not row.get("done")
                and waiting == [f"{k.get('platform')}|{k.get('chatId')}" for k in pending]):
            row["waiting"] = keys
        else:
            outbox_settle(db, row["ref"], False)
        changed = True
    return changed


def outbox_gone(db: dict, ref, platform: str, chat_ids) -> bool:
    """A connector says these chats of the order `ref` are gone: crossed off its row, which settles sent only when
    nothing is left to wait on. True when the row changed."""
    gone = {f"{platform}|{c}" for c in chat_ids or []}
    for r in db.get("outbox") or []:
        if isinstance(r, dict) and r.get("ref") == str(ref or "") and r.get("state") == "queued":
            left = [k for k in r.get("waiting") or [] if k not in gone]
            changed = left != list(r.get("waiting") or [])
            r["waiting"] = left
            return (outbox_settle(db, ref, True) if not left else False) or changed
    return False


def outbox_view(db: dict, now: float | None = None) -> list[dict]:
    """The rows the card reads. A queued row past `OUTBOX_STALE_S` is shown as `unconfirmed`: not a claim that it
    failed, only that nothing has said it left."""
    now = float(now if now is not None else time.time())
    out = []
    for r in db.get("outbox") or []:
        if not isinstance(r, dict):
            continue
        at = float(r.get("settled") or max(float(r.get("at") or 0), float(r.get("not_before") or 0)))
        if now - at > OUTBOX_KEEP_S:
            continue
        row = dict(r)
        due = max(float(row.get("at") or 0), float(row.get("not_before") or 0))
        if row.get("state") == "queued" and now - due > OUTBOX_STALE_S:
            row["state"] = "unconfirmed"
        out.append(row)
    return out
