#
# archive — the CANONICAL communications store (V2-628 F0). Append-only, catalogued, cross-platform.
#
# The design rule it exists to serve (operator directive, 2026-09-09): every domain has exactly ONE canonical
# store. Before this module, every message body was written TWICE and kept NOWHERE: the thread store expires
# (KEEP=40/chat · 14 d · 80 threads — its correct behavior as a replay cache) and the `kind='msg'` pill in
# central memory decays in ~2 days (its correct behavior as recall salience). A question about a message from
# a month ago was unanswerable from any store we control. This log is the permanent home; both existing
# surfaces stay what they are — bounded, EXPIRING views over it.
#
# What it is NOT: not a widget store (no UI state, no queues), not memory (nothing here is a personal fact —
# the heart keeps distilling those through its own door), and not an index of the past (nothing is backfilled
# by default; the log grows forward from the same seams that feed the views, including the on-demand
# `fetch_now`/`load_more` landings, per the V2-624 directive).
#
# Own SQLite file in the domain's data dir, WAL, FTS5 external-content kept in sync by an AFTER INSERT
# trigger — append-only means insert is the only write, so triggers cover the whole contract. Every public
# entry point is best-effort and returns instead of raising: the archive must never break the UI store or a
# connector drain (the same stance `store._to_memory` already takes).
#
# This package is the FACADE: the connection, the schema and the writes live here; the siblings read `_conn`
# (and so the patchable `_db_path`) back through this module.
#   lookup.py — search, word frequency, the ranked answer     backfill.py — the walk back through a chat's past
#   stats.py  — the health line, a viewer's page, the counts behind an overview
#
import hashlib
import logging
import os
import sqlite3
import threading
import time

_LOCK = threading.RLock()
_CONN: sqlite3.Connection | None = None
_PATH: str | None = None

_SCHEMA = """
CREATE TABLE IF NOT EXISTS messages(
  id        INTEGER PRIMARY KEY,
  platform  TEXT NOT NULL,
  chat_id   TEXT NOT NULL,
  chat_name TEXT NOT NULL DEFAULT '',
  is_group  INTEGER NOT NULL DEFAULT 0,
  sender    TEXT NOT NULL DEFAULT '',
  direction TEXT NOT NULL CHECK(direction IN ('in','out')),
  ts        REAL NOT NULL,
  body      TEXT NOT NULL,
  media_type TEXT NOT NULL DEFAULT '',
  msg_id    TEXT NOT NULL,
  account_id TEXT NOT NULL DEFAULT '',
  rfc_id TEXT NOT NULL DEFAULT '',
  reply_to TEXT NOT NULL DEFAULT '',
  refs TEXT NOT NULL DEFAULT '',
  UNIQUE(account_id, platform, chat_id, msg_id)
);
CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(platform, chat_id, ts);
CREATE INDEX IF NOT EXISTS idx_messages_ts   ON messages(ts);
CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
  body, sender, chat_name, content='messages', content_rowid='id');
CREATE TABLE IF NOT EXISTS backfill(
  platform  TEXT NOT NULL,
  chat_id   TEXT NOT NULL,
  done      INTEGER NOT NULL DEFAULT 0,
  pages     INTEGER NOT NULL DEFAULT 0,
  updated   REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(platform, chat_id)
);
CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
  INSERT INTO messages_fts(rowid, body, sender, chat_name)
  VALUES (new.id, new.body, new.sender, new.chat_name);
END;
"""


def _db_path() -> str:
    from widgets import store as _wstore
    return os.path.join(_wstore.data_dir("mensajeria"), "archive.db")


def _conn() -> sqlite3.Connection:
    global _CONN, _PATH
    path = _db_path()
    with _LOCK:
        if _CONN is not None and _PATH == path:
            return _CONN
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        # Keep rowids (the FTS index points to them) while widening the old uniqueness constraint.
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            cols = {r[1] for r in conn.execute("PRAGMA table_info(messages)")}
            if cols and "account_id" not in cols:
                conn.execute(_SCHEMA.split(";")[0].replace("messages(", "messages_next("))
                fields = "id, platform, chat_id, chat_name, is_group, sender, direction, ts, body, media_type, msg_id"
                conn.execute(f"INSERT INTO messages_next ({fields}) SELECT {fields} FROM messages")
                conn.execute("DROP TABLE messages")
                conn.execute("ALTER TABLE messages_next RENAME TO messages")
        conn.executescript(_SCHEMA)
        if "want" not in {r[1] for r in conn.execute("PRAGMA table_info(backfill)")}:
            conn.execute("ALTER TABLE backfill ADD COLUMN want REAL NOT NULL DEFAULT 0")   # V2-936: asked on demand
        _CONN, _PATH = conn, path
        return conn


def reset() -> None:
    """Forget the cached connection (tests move the data dir between cases)."""
    global _CONN, _PATH
    with _LOCK:
        if _CONN is not None:
            try:
                _CONN.close()
            except Exception:  # noqa: BLE001
                pass
        _CONN, _PATH = None, None


def _msg_id(m: dict, platform: str, chat_id, ts: float, body: str) -> str:
    """The platform's own id when it gave one; a content hash otherwise. Some transports hand us rows with no
    id (a fetched mail grouped by sender) — those must still be idempotent on a re-fetch, and hashing what
    identifies the message (where, when, what) is exactly that."""
    for k in ("messageId", "id"):
        v = m.get(k)
        if v is not None and str(v).strip():
            return str(v)
    raw = f"{platform}|{chat_id}|{ts:.0f}|{body}"
    return "h:" + hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:16]


def _norm(m: dict, platform: str, chat_id, *, direction: str | None, chat_name: str, is_group) -> tuple | None:
    """One archive row from EITHER shape this system speaks: an inbox item (`from`/`body`/`ts`/`messageId`/
    `isGroup`/`group`) or a thread message (`who`/`body`/`ts`/`dir`/`id`). Empty bodies are not archived —
    a media-only row still lands, carrying its media_type."""
    body = str(m.get("body") or "").strip()
    media = str(m.get("mediaType") or "")
    if not body and not media:
        return None
    try:
        ts = float(m.get("ts") or m.get("timestamp") or time.time())
    except (TypeError, ValueError):
        ts = time.time()
    d = direction or ("out" if m.get("dir") == "out" else "in")
    sender = str(m.get("from") or m.get("who") or m.get("senderName") or "")
    name = str(chat_name or m.get("group") or "")
    grp = bool(is_group) if is_group is not None else bool(m.get("isGroup"))
    return (str(platform), str(chat_id), name, 1 if grp else 0, sender, d, ts, body, media,
            _msg_id(m, platform, chat_id, ts, body), str(m.get("accountId") or ""), str(m.get("msgid") or ""),
            str(m.get("replyTo") or ""), " ".join(m.get("references") or []))


def record(platform: str, chat_id, msgs: list[dict], *, direction: str | None = None,
           chat_name: str = "", is_group=None) -> int:
    """Append messages of one chat. Idempotent by (account, platform, chat_id, msg_id) — a connector retry, a
    re-fetch of the same window or a thread echo inserts nothing twice. Returns how many rows are new."""
    if not msgs:
        return 0
    try:
        rows = [r for r in (_norm(m, platform, chat_id, direction=direction, chat_name=chat_name,
                                  is_group=is_group) for m in msgs if isinstance(m, dict)) if r]
        if not rows:
            return 0
        with _LOCK:
            conn = _conn()
            with conn:
                # Only a replay of the same original can qualify an unscoped legacy row.
                for plat, chat, _, _, sender, direction_, ts, body, _, mid, account, rfc, parent, refs in rows:
                    if account:
                        if parent or rfc:
                            conn.execute("UPDATE messages SET reply_to=coalesce(nullif(reply_to,''),?), "
                                         "rfc_id=coalesce(nullif(rfc_id,''),?), refs=coalesce(nullif(refs,''),?) "
                                         "WHERE account_id=? AND platform=? AND chat_id=? AND msg_id=? AND direction=? "
                                         "AND (reply_to='' OR reply_to=?) AND (rfc_id='' OR rfc_id=? OR ?='')",
                                         (parent, rfc, refs, account, plat, chat, mid, direction_, parent, rfc, rfc))
                        conn.execute("UPDATE OR IGNORE messages SET account_id=?, rfc_id=?, reply_to=?, refs=? "
                                     "WHERE account_id='' AND platform=? AND chat_id=? AND msg_id=? AND "
                                     "sender=? AND direction=? AND ts=? AND body=?",
                                     (account, rfc, parent, refs, plat, chat, mid, sender, direction_, ts, body))
                rows = [r for r in rows if r[10] or not conn.execute(
                    "SELECT 1 FROM messages WHERE platform=? AND chat_id=? AND msg_id=? AND sender=? AND "
                    "direction=? AND ts=? AND body=?", (r[0], r[1], r[9], r[4], r[5], r[6], r[7])).fetchone()]
                # NOT total_changes: the FTS trigger fires per new row and doubles that count. rowcount
                # counts only the statement's own inserts, and OR IGNORE keeps skipped rows out of it.
                cur = conn.executemany(
                    "INSERT OR IGNORE INTO messages"
                    " (platform, chat_id, chat_name, is_group, sender, direction, ts, body, media_type, msg_id,"
                    " account_id, rfc_id, reply_to, refs) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
                return max(0, cur.rowcount)
    except Exception:  # noqa: BLE001 — the archive must never break the store that feeds it
        return 0


def record_items(items: list[dict]) -> int:
    """The inbound-triage seam: inbox items carry their platform/chat per item."""
    n = 0
    for it in items or []:
        if isinstance(it, dict):
            n += record(str(it.get("platform") or "?"), it.get("chatId") or "?", [it], direction="in")
    return n


def replied(platform: str, chat_id, after_ts: float, *, message_id="", account="") -> dict | None:
    """Only a direct provider link is a reply. An IMAP UID locates the parent but is never an RFC id."""
    from observability.evidence import exchange
    began, row, verdict = time.monotonic(), None, "unlinked"
    try:
        if message_id and account:
            row = _conn().execute(
                "SELECT o.* FROM messages i JOIN messages o ON o.account_id=i.account_id AND o.platform=i.platform "
                "AND o.chat_id=i.chat_id AND o.direction='out' AND o.reply_to<>'' AND o.reply_to="
                "CASE WHEN i.platform='email' THEN i.rfc_id ELSE i.msg_id END "
                "WHERE i.account_id=? AND i.platform=? AND i.chat_id=? AND i.direction='in' AND i.msg_id=? "
                "AND (i.platform!='email' OR 1=(SELECT count(*) FROM messages j WHERE j.direction='in' "
                "AND j.account_id=i.account_id AND j.platform=i.platform AND j.chat_id=i.chat_id AND j.rfc_id=i.rfc_id)) "
                "ORDER BY o.ts LIMIT 1", (account, platform, str(chat_id), str(message_id))).fetchone()
        verdict = "matched" if row else "unlinked"
        return dict(row) if row else None
    except sqlite3.Error:
        verdict = "error"
        return None
    finally:
        exchange("archive", "widget", verdict, began, began,
                 parent=(account, platform, chat_id, message_id), channel="flow")


def later(platform: str, chat_id, after_ts: float, *, account="") -> dict | None:
    """A later outgoing message may concern a different subject."""
    try:
        row = _conn().execute(
            "SELECT * FROM messages WHERE platform=? AND chat_id=? AND account_id=? AND direction='out' AND ts>? "
            "ORDER BY ts LIMIT 1", (str(platform), str(chat_id), account, float(after_ts))).fetchone()
        return dict(row) if row else None
    except Exception:  # noqa: BLE001
        return None


def chats(platform: str, limit: int = 600) -> list[dict]:
    """Every conversation of `platform` this log has a message of, newest first, with its LAST message — the
    chat list's memory of what the connector can no longer enumerate (WhatsApp tells a device its chats once)."""
    try:
        rows = _conn().execute(
            "SELECT m.account_id, m.chat_id, m.chat_name, m.is_group, m.ts, m.body, m.media_type, m.direction, m.msg_id "
            "FROM messages m JOIN (SELECT account_id, chat_id, MAX(ts) ts FROM messages WHERE platform=? "
            "GROUP BY account_id, chat_id) l "
            "ON m.account_id=l.account_id AND m.chat_id=l.chat_id AND m.ts=l.ts WHERE m.platform=? ORDER BY m.ts DESC LIMIT ?",
            (str(platform), str(platform), int(limit))).fetchall()
    except Exception as e:  # noqa: BLE001
        logging.getLogger("zaelar.messaging.archive").warning(f"archive chats unreadable: {type(e).__name__}")
        return []
    out, seen = [], set()
    for r in rows:
        key = (r["account_id"], r["chat_id"])
        if key in seen:
            continue
        seen.add(key)
        out.append({"accountId": r["account_id"], "chatId": r["chat_id"], "name": r["chat_name"] or "",
                    "kind": "group" if r["is_group"] else "person", "ts": float(r["ts"] or 0),
                    "preview": (r["body"] or "")[:160], "mediaType": r["media_type"] or "",
                    "fromMe": r["direction"] == "out", "lastId": r["msg_id"] or ""})
    return out


# The siblings import this module back at their bottom, so they come AFTER every name they read here.
from connectors.messaging.archive.lookup import (  # noqa: E402,F401
    _fts_term, _naming_terms, _ranked_by_name, by_id, doc_count, ranked, search)
from connectors.messaging.archive.backfill import (  # noqa: E402,F401
    backfill_mark, backfill_state, backfill_stats, count, held, oldest, served, want, wanted)
from connectors.messaging.archive.stats import PAGE_CAP, page, per_day, stats, totals  # noqa: E402,F401
