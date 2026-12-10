#
# views/chats.py — the read side of the chat LISTS: the per-platform activity criteria and their rows, the grouped
# inbox, the open reference, and the effective notify policy. Same one-directional seam
# as the rest of `views/`: anything that needs data.py imports it LAZILY inside the function.
#
import time


def _criteria_for(db: dict, platform: str) -> dict | None:
    """His persisted view criterion for one platform's lens (V2-624), or None (= the pending view). One criterion
    exists: `window_h`, «conversations with activity in the last N hours»."""
    raw = (db.get("lens_criteria") or {}).get(platform)
    if not isinstance(raw, dict):
        return None
    try:
        win = float(raw.get("window_h") or 0)
    except (TypeError, ValueError):
        return None
    return {"window_h": win} if win > 0 else None


def _activity_chats(db: dict, platform: str, window_h: float) -> list:
    """Conversations of `platform` with activity inside the window, newest first, read from the THREAD store (what
    he read and sent count). No `n`: addressed by name or platform+chatId, never the pending inbox's numbering."""
    cutoff = time.time() - float(window_h) * 3600
    out = []
    for k, th in (db.get("threads") or {}).items():
        plat, _, chat_id = str(k).partition("|")
        if plat != platform or not chat_id or not isinstance(th, dict):
            continue
        msgs = th.get("msgs") or []
        if not msgs:
            continue
        last = msgs[-1]
        last_ts = float(last.get("ts") or 0)
        if last_ts < cutoff:
            continue
        name = th.get("name") or next((m.get("who") for m in msgs
                                       if m.get("dir") == "in" and m.get("who")), chat_id)
        out.append({
            "platform": plat, "chatId": chat_id, "name": name, "isGroup": bool(th.get("isGroup")),
            "lastTs": last_ts, "lastFrom": last.get("who") or "",
            "lastBody": (last.get("body") or "")[:160], "lastMediaType": last.get("mediaType", ""),
            "inWindow": sum(1 for m in msgs if float(m.get("ts") or 0) >= cutoff),
            "unread": sum(1 for m in msgs if m.get("dir") == "in" and not m.get("read")),
        })
    out.sort(key=lambda c: -c["lastTs"])
    return out


def _activity_answer(db: dict, platform: str) -> dict:
    """The activity-view half of a `show_view` answer, {} when that platform has no criterion set. Carries the
    rows so the turn answers with NAMES, and names `fetch_now` when the local window looks thin — the lens
    shows what the store holds; the fetch is the door that fills it."""
    from .. import data as _d
    crit = _criteria_for(db, platform) if platform else None
    if not crit:
        return {}
    rows = _activity_chats(db, platform, crit["window_h"])
    out = {"criteria": {"window_h": crit["window_h"]}, "activity_count": len(rows),
           "activity": [{"name": r["name"], "isGroup": r["isGroup"], "unread": r["unread"],
                         "inWindow": r["inWindow"]} for r in rows[:12]]}
    if platform in _d._FETCH_PLATFORMS and len(rows) < 3:
        out["detail"] = (f"solo tengo {len(rows)} conversación(es) guardadas en esa ventana — "
                         f"fetch_now {{platform:'{platform}'}} le pide al conector la actividad real del período")
    return out


def _group_chats(items: list) -> list:
    """Group the flat, already renumbered list by (platform, chatId), preserving appearance order: one item per
    chat instead of one per message. Each chat has its own `n`, a separate addressing space from `items`
    ([[msg.open:N]]/[[msg.readchat:N]] use this; [[msg.read:N]]/[[msg.dismiss:N]] still use the `items` `n`, only
    addressable when the chat is open)."""
    from .. import data as _d
    order, by_key = [], {}
    for it in items:
        key = (it.get("platform"), str(it.get("chatId")))
        g = by_key.get(key)
        if g is None:
            g = {"platform": it.get("platform"), "chatId": it.get("chatId"),
                 "name": it.get("group") or it.get("from") or "?", "isGroup": bool(it.get("isGroup")),
                 "count": 0, "rank": 3, "dirigido_a_mi": False, "highlight": False, "last": it}
            by_key[key] = g
            order.append(key)
        g["count"] += 1
        g["rank"] = min(g["rank"], _d._URG_RANK.get(it.get("urgencia"), 3))
        g["dirigido_a_mi"] = g["dirigido_a_mi"] or bool(it.get("dirigido_a_mi"))
        # A chat belongs in the summary as soon as ONE of its messages does — the alternative silently buries a
        # message addressed to him under a chat whose other traffic is noise (V2-607).
        g["highlight"] = g["highlight"] or bool(it.get("highlight"))
        if float(it.get("ts") or 0) >= float(g["last"].get("ts") or 0):
            g["last"] = it   # the chat's newest pending message (legacy rows without `ts` keep appearance order)
    rank_to_urg = {0: "alta", 1: "media", 2: "baja"}
    # Newest activity first, as the platform's own list: a chat that moved today is never under one from last month
    # because the older one was ranked more urgent. Stable, so rows without a time keep their appearance order.
    order.sort(key=lambda k: -float(by_key[k]["last"].get("ts") or 0))
    chats = []
    for i, key in enumerate(order, 1):
        g = by_key[key]
        last = g["last"]
        chats.append({
            "n": i, "platform": g["platform"], "chatId": g["chatId"], "name": g["name"],
            "isGroup": g["isGroup"], "count": g["count"], "dirigido_a_mi": g["dirigido_a_mi"],
            "highlight": g["highlight"],
            "urgencia": rank_to_urg.get(g["rank"], "media"),
            "lastFrom": last.get("from"), "lastBody": last.get("body", ""), "lastMotivo": last.get("motivo", ""),
            # V2-543: real time + media class of the preview (0/"" for legacy rows without them).
            "lastTs": last.get("ts", 0), "lastMediaType": last.get("mediaType", ""),
        })
    return chats


# ── Reading what the CALLER referred to, and what the card must show about policy ──────────────────────────

def _open_ref(payload: dict) -> str:
    """The words `open` names a chat by (V2-965): a chat is opened by its id (`platform` + `chatId`) or by his words
    (`name`) — never by a position, which the voice's resolver (`refs.resolve`, the card's `ref_index`) has already
    turned into its `chatId`. The ref is declared `open`: words in `chatId` that are no id (no `platform`, no composite
    `platform|chatId`) are his name for it."""
    cid = str(payload.get("chatId") or "").strip()
    words = cid if cid and "|" not in cid and not payload.get("platform") else ""
    return str(payload.get("name") or payload.get("chat") or words).strip()


def _notify_policy_view(db: dict) -> dict:
    """Effective (normalized) notification policy per platform, for the card and for read_widget. Always the
    full platform set, so a reader never has to guess what an absent entry means."""
    from widgets.messages.policy import policy_for
    from .. import data as _d          # `_PLATFORMS` lives with the store shape, not with the views
    return {p: policy_for(db, p) for p in _d._platforms()}
