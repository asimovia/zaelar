"""The pieces half of the oracle: a step that ACTS goes through a piece's door, and a question may read the pieces.

Acting. A direct act goes through the conversation's widget door (`conversation_host.acts_widget.widget_act`), the
same call the turn model makes — the door every tap takes behind it. A send is not direct: in production a spoken
send becomes a task, a worker resolves who and how, asks at its exit and, on his yes, runs the card's `send_to` on
the WORKER lane. The model-free part of that road is driven here from the exit on: the card's `send_to` with the lane
stamped by code (`connectors.exit.stamp`), exactly what the worker's exit runs. What stays out, and is said in the
baseline: the task row, the worker's resolution and its question, and the short pill a task leaves when it ends.

Echo. The connector's answer to a send is delivered through its real seam — an event on the bus topic the platform
connector publishes, applied by the messaging owner — with one of four outcomes: `sent` (the echo carries the
order's ref), `queued` (nothing comes back), `failed` (`msg.send_failed` with a reason) and `other` (an echo with
the ref, but for another chat).

Reading. The turn model reads what is open (`OPEN`), the next days by date (`DAYS`) and, when it asks, a widget
answering the question (`read_widget` → `tools_read._widget`). That reading is scored apart, as the ceiling of what
the pieces could answer, beside the number from memory alone.

Lineage of a piece. A row a door writes in a piece's own store has no memory row. The harness notes, per step, the
words the act wrote (`MARKS`: the title, the text, the name of its payload) and a step counts as shown by a piece
when one of its marks appears in what the piece read showed. This is the instrument's, never the product's.
"""
from __future__ import annotations

import asyncio
import re
import time

#: per step, the words its act wrote into a piece's store: {step id: [words]}; the driver fills it
MARKS: dict[str, list[str]] = {}
#: the payload fields whose words the act wrote
_MARKED = ("title", "text", "name")


_WEEKDAYS = {"es": ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"),
             "en": ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")}


def resolve(case: dict, now: float | None = None) -> dict:
    """The case with its relative days written out for the day it is run: `{+3d:weekday}` (in the case's language),
    `{+3d:dom}` (day of the month), `{+3d:date}` (YYYY-MM-DD), and a payload `date` of `+3d`. Instrument data only."""
    import json
    now = time.time() if now is None else now
    names = _WEEKDAYS.get(case.get("lang"), _WEEKDAYS["en"])

    def day(m):
        t = time.localtime(now + int(m.group(1)) * 86400)
        return {"weekday": names[t.tm_wday], "dom": str(t.tm_mday), "date": time.strftime("%Y-%m-%d", t)}[m.group(2)]
    text = re.sub(r"\{\+(\d+)d:(weekday|dom|date)\}", day, json.dumps(case, ensure_ascii=False))
    out = json.loads(text)
    for st in out["steps"]:
        if st.get("act"):
            st["act"]["payload"] = payload(st["act"], now)
    return out


def _when(v, now: float):
    """A relative date of the case (`+3d`) as the day the step is delivered plus that many days; else as written."""
    m = re.fullmatch(r"\+(\d+)d", str(v or "").strip())
    return time.strftime("%Y-%m-%d", time.localtime(now + int(m.group(1)) * 86400)) if m else v


def payload(act: dict, now: float | None = None) -> dict:
    now = time.time() if now is None else now
    return {k: _when(v, now) if k == "date" else v for k, v in (act.get("payload") or {}).items()}


async def act(step: dict, book_rows: dict[str, dict]) -> dict:
    """The step's act through its door; for a send, its echo after. What the door answered, short."""
    a = step["act"]
    p = dict(a.get("payload") or {})
    MARKS[step["id"]] = [str(p[k]) for k in _MARKED if str(p.get(k) or "").strip()]
    if a["action"] == "send_to":
        return await _send(p, a, book_rows)
    from nucleo.conversation_host import acts_widget
    got = await acts_widget.widget_act({"widget": a["widget"], "action": a["action"], "payload": p},
                                       f"oracle:{step['id']}")
    return {"status": got.status, "data": {k: v for k, v in (got.data or {}).items() if k in ("widget", "action", "done",
                                                                                            "reason", "error")}}


async def _send(p: dict, a: dict, book_rows: dict[str, dict]) -> dict:
    from connectors import exit as ex
    from widgets.mensajeria import data as card
    got = card.apply_action("send_to", {**p, "_lane": ex.stamp(ex.WORKER)})
    ref = str(((got or {}).get("result") or {}).get("ref") or "")
    if ref:
        await echo(a["echo"], ref, p, book_rows.get(a.get("echo_to") or "", {}))
    return {"status": "ok" if got.get("ok") else "rejected", "ref": ref, "echo": a["echo"],
            "error": str(got.get("error") or "")}


_OWNER = None


def _order(ref: str) -> dict:
    """The order the card queued for `ref`, as the connector drains it."""
    from widgets.mensajeria import data as card
    return next((dict(o) for o in card.load_db().get("pending_send") or [] if str(o.get("ref")) == ref), {"ref": ref})


async def echo(outcome: str, ref: str, p: dict, other: dict) -> None:
    """The connector's answer to the send `ref`, through the publishers the email connector itself calls
    (`ingest.publish_msg_out` / `publish_send_failed`), in the exact shape it emits (`connectors/email/service/
    orders.py`), applied by the messaging owner. `other` is BUILT BY HAND: an echo carrying this order's ref for
    another address is a shape no connector of today emits — it stands for a send that left to someone else."""
    if outcome == "queued":
        return
    global _OWNER
    import bus
    from connectors.messaging import ingest
    from widgets.mensajeria.owner import _Owner
    if _OWNER is None:
        _OWNER = _Owner()
        _OWNER._out_sub, _OWNER._failed_sub = bus.subscribe(ingest.TOPIC_MSG_OUT), bus.subscribe(ingest.TOPIC_SEND_FAILED)
    order = _order(ref)
    platform = str(order.get("platform") or p.get("channel") or "email")
    if outcome == "failed":
        ingest.publish_send_failed({**order, "platform": platform}, "550 mailbox unavailable")
        await asyncio.sleep(0)
        _OWNER._apply_send_failures()
        return
    to = str(other.get("email") or "") if outcome == "other" else str(order.get("to") or order.get("chatId") or "")
    ingest.publish_msg_out(platform, {"chatId": to, "messageId": f"sent:{time.time():.0f}:{to[:60]}", "ref": ref,
                                      "from": "", "body": str(p.get("text") or ""), "timestamp": time.time(),
                                      "chatName": str(other.get("name") or "") if outcome == "other"
                                      else str(order.get("name") or to)})
    await asyncio.sleep(0)
    _OWNER._apply_outbound()


def stop() -> None:
    global _OWNER
    _OWNER = None


def read(q: dict) -> dict:
    """What the turn model reads beside memory for `q`: OPEN, DAYS, and each piece it names answering the question;
    and the steps whose act it shows (by `MARKS`)."""
    from nucleo.conversation_host import memory_read, tools_read
    parts = [f"OPEN\n{memory_read._open()}", f"DAYS\n{memory_read._days()}"]
    read_as: dict[str, str] = {}
    for w in q.get("pieces") or []:
        got = tools_read._widget({"widget": w, "question": q["ask"]})
        read_as[w] = got.status if got.status == "ok" else f"{got.status}: {(got.data or {}).get('reason') or ''}"
        parts.append(f"{w}\n{(got.data or {}).get('text') or ''}" if got.status == "ok" else "")
    text = "\n\n".join(x for x in parts if x.strip())
    low = text.casefold()
    turns = sorted(s for s, words in MARKS.items() if any(w.casefold() in low for w in words))
    return {"text": text, "turns": turns, "read_as": read_as}
