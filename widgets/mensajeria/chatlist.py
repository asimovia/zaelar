#
# chatlist.py — the CHAT LIST of a platform: every conversation the account has, newest first, independent of
# what triage kept. The inbox answers «what wants my attention»; this answers «what conversations do I have»,
# the first screen of the real app. Rows come from the connector (`chat_index`, one page at a time over
# `msg.chats`) and are moved forward live by the conversations this widget holds.
#
# The window is the operator's: what moved in the last RECENT_H hours shows on entry, and «Cargar más» walks
# back PAGE rows at a time — asking the connector for the next page when the index runs out. Everything here is
# server state, so a click and a voice order («enséñame más chats de WhatsApp») land on the same list.
#
# Same widget-package contract as data.py: stdlib plus the `widgets` package, never `connectors`.
#
import logging
import time

_log = logging.getLogger("zaelar.mensajeria.chatlist")

LIST_PLATFORMS = ("whatsapp", "telegram")
RECENT_H = 72
PAGE = 20
MIN_SHOWN = 10
REFRESH_S = 60           # showing the card (or a platform) refreshes each first page at most this often
ASK_TIMEOUT_S = 45       # an unanswered ask stops counting as «loading» after this
#: The beat's window after an answer that carried an error (a flood wait, a dropped session): a platform that just
#: refused is not asked again by a beat nobody reads for half an hour; a read of the card still asks after REFRESH_S.
BEAT_AFTER_ERROR_S = 1800


#: The filters every list has; a platform adds the chat kinds it DECLARES (`abilities.kinds` in its catalogue).
BASE_KINDS = ("all", "for_you", "unread")


def kinds(platform: str) -> tuple:
    """The kind filters of one platform's list — or, for the ONE inbox (`""`), of every chat platform together."""
    from widgets.messages import abilities
    plats = LIST_PLATFORMS if not platform else (platform,) if platform in LIST_PLATFORMS else ()
    if not plats:
        return ()
    own = [k for p in plats for k in (abilities.of(p).get("kinds") or ())]
    return BASE_KINDS + tuple(dict.fromkeys(own))


def kind_of(platform: str, raw) -> tuple[str | None, str | None]:
    """`(kind, None)` for a kind this list filters by, `(None, None)` when none was asked, else `(None, why)` — the
    one reading of `show_view {kind}`, for its answer and its act. `platform` "" is the one inbox."""
    k = str(raw or "").strip().lower()
    if not k:
        return None, None
    k = _declared_kind(k) or k.removesuffix("s")           # «groups» = «group»: no kind ends in s
    have = kinds(platform)
    if k in have:
        return k, None
    if not have:
        return None, "`kind` filters a chat list: the inbox (platform 'all') or a chat platform"
    return None, f"`kind` for {platform or 'the inbox'} is one of: {' | '.join(have)}"


def _declared_kind(word: str) -> str:
    """The kind `word` names in the manifest's own `show_view {kind}` text — a value or an alias declared beside it
    («chats» is the whole list, `all`) — through `widgets.enums`: one declaration, both readers. "" when it names none."""
    from .. import enums as _enums, runtime as _rt
    act = ((_rt.get("mensajeria") or {}).get("actions") or {}).get("show_view") or {}
    return _enums.resolve(str((act.get("payload") or {}).get("kind") or ""), word)


def matches(r: dict, kind: str) -> bool:
    """A row of the list (or a conversation of the inbox) under a kind filter, without the typed search."""
    if kind == "unread":
        return bool(r.get("unread") or r.get("pending"))
    if kind == "for_you":
        return bool(r.get("forMe") or r.get("urgent"))
    return kind == "all" or (r.get("kind") or "person") == kind


def of_kind(db: dict, platform: str, kind: str) -> dict:
    """What the list shows under `kind`: how many rows match, and the first names, for the turn's answer."""
    if not platform:                  # the one inbox: its conversations
        from .views import inbox
        rows = [r for r in inbox.listed(db) if matches(r, kind)]
    else:
        rows = [r for r in view(db, platform)["rows"] if matches(r, kind)]
    made = [{"name": r.get("name"), "created": _when(r["created"])} for r in _made(rows)]
    return {"kind": kind, "list_count": len(rows), "list": [r.get("name") for r in rows[:12]], **({"created_for_him": made} if made else {})}


#: How many of the chats an order of his created an answer names: the newest ones, never every group of his life.
CREATED_SHOWN = 5


def _made(rows: list[dict]) -> list[dict]:
    """The rows an order of his created, newest creation first, at most `CREATED_SHOWN`."""
    return sorted((r for r in rows if r.get("created")), key=lambda r: -float(r["created"]))[:CREATED_SHOWN]


def _when(ts) -> str:
    """A creation time as an answer says it, in HIS zone: the process's local time is his (`config/settings`, one source)."""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts or 0)))


def _index(db: dict, platform: str) -> dict:
    return db.setdefault("chat_index", {}).setdefault(platform, {})


def _loading(idx: dict) -> bool:
    try:
        return bool(idx.get("asked_at")) and time.time() - float(idx["asked_at"]) < ASK_TIMEOUT_S
    except (TypeError, ValueError):
        _log.warning("chat list: unreadable ask time, treated as not loading")
        return False


def _window_s(idx: dict, by: str) -> float:
    """How long a first page stays fresh for this ask. A read of the card: REFRESH_S. The beat, with nobody reading:
    the idle period every passive widget already ticks at (`background_idle_every_s`), and BEAT_AFTER_ERROR_S after
    an answer that carried an error — a chat list asked every minute all day is a hot method to its platform."""
    if by != "beat":
        return REFRESH_S
    if idx.get("error"):
        return BEAT_AFTER_ERROR_S
    from ..background import _idle_every_s
    return max(REFRESH_S, _idle_every_s())


def ask(db: dict, platform: str, *, older: bool = False, by: str = "") -> bool:
    """Queue one page for the connector. The first page is refreshed at most once a window (`_window_s`: REFRESH_S
    for a read, longer for the beat); an older page is asked only while the connector has not said the list is
    complete. `by="beat"` marks an ask nobody is waiting on (the owner's own beat): its answer is stored on the
    engine's own clock (`paced_answer`). Returns whether anything was queued."""
    if platform not in LIST_PLATFORMS:
        return False
    idx = _index(db, platform)
    if _loading(idx):
        return False
    if older:
        if idx.get("complete") or not idx.get("cursor"):
            return False
        before = idx["cursor"]
    else:
        try:
            if idx.get("answered_at") and time.time() - float(idx["answered_at"]) < _window_s(idx, by):
                return False
        except (TypeError, ValueError):
            _log.warning("chat list: unreadable answer time, refreshing")
        before = None
    db.setdefault("pending_chats", []).append({"platform": platform, "before": before, "limit": PAGE})
    idx["asked_at"] = time.time()
    idx["asked_by"] = by
    return True


def paced_answer(db: dict, platform: str) -> bool:
    """Was the first page now being answered asked by the beat, with nobody waiting? Its store write is then the
    engine's own work, never a person's activity: a list refreshed every REFRESH_S must not keep an idle engine up."""
    return ((db.get("chat_index") or {}).get(platform) or {}).get("asked_by") == "beat"


def refresh(db: dict, by: str = "") -> bool:
    """The card is being read (shown, or asked about): every connected platform's first page is asked again, so
    the list follows the platform — newest chats, last message, unread counters — instead of the snapshot taken the
    last time he entered that platform. Bounded by `ask` (REFRESH_S, one ask in flight); the screen never waits for
    it: what is stored is drawn now and the answer updates it in place. A platform not connected is not asked —
    nothing would drain the order. Returns whether anything was queued."""
    plats = db.get("platforms") or {}
    asked = False
    for p in LIST_PLATFORMS:
        if (plats.get(p) or {}).get("status") == "connected":
            asked = ask(db, p, by=by) or asked
    return asked


def _rows(db: dict, platform: str) -> list[dict]:
    """Index rows, moved forward by the conversations held here and marked with what the inbox holds."""
    idx = (db.get("chat_index") or {}).get(platform) or {}
    rows = {cid: dict(r) for cid, r in (idx.get("rows") or {}).items() if isinstance(r, dict)}
    for k, th in (db.get("threads") or {}).items():
        p, _, cid = str(k).partition("|")
        if p != platform or not cid or not isinstance(th, dict) or not th.get("msgs"):
            continue
        last = th["msgs"][-1]
        r = rows.get(cid) or {"chatId": cid, "kind": "group" if th.get("isGroup") else "person"}
        ts = float(last.get("ts") or 0)
        if ts >= float(r.get("ts") or 0):
            r.update({"ts": ts, "preview": last.get("body") or "", "mediaType": last.get("mediaType") or "",
                      "fromMe": last.get("dir") == "out"})
        r["name"] = r.get("name") or th.get("name") or ""
        rows[cid] = r
    for it in db.get("items") or []:
        if it.get("platform") != platform or it.get("chatId") is None:
            continue
        r = rows.get(str(it["chatId"]))
        if r is None:
            continue
        r["pending"] = int(r.get("pending") or 0) + 1
        r["forMe"] = bool(r.get("forMe") or it.get("dirigido_a_mi"))
        r["urgent"] = bool(r.get("urgent") or str(it.get("urgencia") or "").lower() in ("alta", "high"))
    out = [r for r in rows.values() if r.get("chatId")]
    for r in out:
        r["name"] = r.get("name") or str(r["chatId"]).split("@")[0]
        r["preview"] = str(r.get("preview") or "")[:160]
    out.sort(key=lambda r: (-float(r.get("ts") or 0)))
    return out


def view(db: dict, platform: str) -> dict:
    """What the list shows: everything inside the recent window plus `shown` older rows the operator asked
    for. `more` = there is something to load (held here or still at the connector)."""
    idx = (db.get("chat_index") or {}).get(platform) or {}
    rows = _rows(db, platform)
    cutoff = time.time() - RECENT_H * 3600
    recent = sum(1 for r in rows if float(r.get("ts") or 0) >= cutoff)
    try:
        extra = max(0, int(idx.get("shown") or 0))
    except (TypeError, ValueError):
        extra = 0
    # Never an empty first screen for an account that has chats: a quiet week still shows the latest MIN_SHOWN.
    visible = rows[:max(recent, MIN_SHOWN) + extra]
    return {"rows": visible, "recent_h": RECENT_H, "total": len(rows),
            "more": len(rows) > len(visible) or not idx.get("complete"),
            "complete": bool(idx.get("complete")), "loading": _loading(idx),
            "asked": bool(idx.get("answered_at") or idx.get("asked_at")), "error": idx.get("error") or ""}


def more(db: dict, platform: str) -> dict:
    """«Cargar más»: PAGE more rows on screen, and the next page from the connector when the index runs short."""
    idx = _index(db, platform)
    try:
        idx["shown"] = max(0, int(idx.get("shown") or 0)) + PAGE
    except (TypeError, ValueError):
        idx["shown"] = PAGE
    v = view(db, platform)
    asked = False
    if v["total"] - len(v["rows"]) < PAGE:
        asked = ask(db, platform, older=True)
    return {"shown": len(v["rows"]), "asked": asked, "complete": v["complete"]}


def shown(db: dict, platform: str, kind: str = "all") -> list[dict]:
    """The chat rows his platform list SHOWS, in its order, as the card draws them (`js/chats.js` `fill`): the list,
    under his window criterion only what moved in it plus the conversations the thread store saw move, then the kind
    filter. «The group 23» is the 23rd of these. His typed search is the card's own and not known here."""
    from .views.chats import _activity_chats, _criteria_for
    rows = view(db, platform)["rows"]
    crit = _criteria_for(db, platform)
    if crit:
        cutoff = time.time() - float(crit["window_h"]) * 3600
        ids = {str(r.get("chatId")) for r in rows}
        moved = [{"chatId": a["chatId"], "name": a["name"], "kind": "group" if a.get("isGroup") else "person",
                  "ts": a["lastTs"], "unread": a["unread"]}
                 for a in _activity_chats(db, platform, crit["window_h"]) if str(a["chatId"]) not in ids]
        rows = sorted([r for r in rows if float(r.get("ts") or 0) >= cutoff] + moved, key=lambda r: -float(r.get("ts") or 0))
    return [r for r in rows if matches(r, kind or "all")]


from widgets.messages.shape import chat_row as row  # noqa: E402,F401 — the one store's reading of a chat's index row


#: A chat this recent always rides a read of the card: a group just created is the one he is about to ask about.
JUST_NOW_S = 15 * 60


def answer(db: dict, terms: list[str], norm) -> list[str]:
    """The chats of his LIST (what the connector says the account has, not what triage kept) that a question names,
    plus the ones that appeared in the last JUST_NOW_S — so «is the group there?» is answered from the real list —
    and the newest ones an order of his created (`CREATED_SHOWN`), with when: «which group did I create yesterday?»
    names none of them."""
    from nucleo import untrusted as _u          # a chat's name is a stranger's string
    from widgets.chat_names import name_of
    now, out, seen = time.time(), [], {}       # one line per name: twins say how many (2026-11-22, «… 2», «… 3»)
    lists = {p: _rows(db, p) for p in LIST_PLATFORMS}
    made = {id(r) for r in _made([r for rows in lists.values() for r in rows])}
    for platform in LIST_PLATFORMS:
        for r in lists[platform]:
            said = str(r.get("name") or "")
            name = said if r.get("kind") in ("group", "channel") else name_of(platform, r.get("chatId"), said)
            try:
                fresh = now - float(r.get("ts") or 0) < JUST_NOW_S
            except (TypeError, ValueError):
                fresh = False
            if not (fresh or id(r) in made or (terms and any(t in norm(name + " " + said) for t in terms))):
                continue                           # the newest chats an order of his made ride every read of the list
            kind = "grupo" if r.get("kind") == "group" else ("canal" if r.get("kind") == "channel" else "chat")
            if (same := (platform, kind, norm(name))) in seen:
                i, many = seen[same] = (seen[same][0], seen[same][1] + 1)
                out[i] = out[i].split(" · ×")[0] + f" · ×{many} con este mismo nombre (nombrado así, son todos)"
                continue
            n, seen[same] = len(r.get("members") or []), (len(out), 1)
            out.append(f"· {platform} · {kind} «{_u.neutralize(name[:60])}»" + (f" · {n} miembros" if n else "")
                       + (" · acaba de aparecer en su lista" if fresh else "")
                       + (f" · you created it at his request on {_when(r['created'])}" if r.get("created") else ""))
            if len(out) >= 8:
                return out
    return out
