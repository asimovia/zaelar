"""His mailbox, for a widget that names `connector:email`: what it may read of it, and what it hears when it changes.

Only reads. What goes out is a part of the outbox (`sends`), and so is what changes it (`moves`). A read opens nothing as read, asks the server for at most
`WAIT_S`, and what a server wrote as an error stays in the log. The rows and the events are kept by `_host/letters`.
"""
from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as Slow

from loguru import logger

from widgets._host import catalog
from widgets._host.ctx import Failed, Refused
from widgets._host.doors import Nowhere, fitted
from widgets._host.letters import FIELDS, MID, PAGE_S, one_line

FAMILY, SET = "email", "messages"
WAIT_S = 6                              # an act has 8 s, and what the widget does with the answer is in them
PAGE = 30
ARRIVED_MOST = 100                      # of what came while nobody looked, the newest that get a row; `n` says how many came
LOOKED_S = 900                          # what he saw in this long is kept in step; what he left alone is not asked about
FILES_MOST = 20
_asks = ThreadPoolExecutor(max_workers=4, thread_name_prefix="widget-mail")
_heard: dict[str, object] = {}


def account() -> str:
    """Whose mailbox it is, by a name that is not his address; empty when there is none."""
    from connectors.email import config
    from connectors.messaging import ingest
    return ingest.account_ref(FAMILY, config.address()) if config.enabled() else ""


class World(Nowhere):
    """What the bridge opens so far of what is outside a widget: his mailbox, to be read."""

    def __init__(self, store, inst: str):
        self.store, self.inst = store, inst

    def connector_rows(self, family: str, name: str) -> dict[str, dict]:
        if (family, name) != (FAMILY, SET):
            raise Refused(f"there is no `{family}.{name}` here")
        return self.store.letters.rows(self.inst, account())

    def connector(self, family: str, op: str, args: dict) -> object:
        reads = catalog.CONNECTORS[FAMILY]["reads"]
        if family != FAMILY or op not in reads:
            raise Refused(f"`{family}` has no read `{op}`")
        args = fitted(reads[op], args, True, f"`{family}.{op}`")
        from connectors.email import config
        mb = config.mailbox() if account() else None
        if mb is None:
            raise Failed("no_account")
        from connectors.messaging import ingest
        whose = ingest.account_ref(FAMILY, mb.address)
        got = getattr(self, op)(mb, whose, int(time.time()), **args)
        if whose != account():                          # he changed it while it was asked: nothing of the other is given
            raise Failed("no_account")
        return got

    @staticmethod
    def ask(what, *args, **kwargs) -> dict:
        """What the mailbox answers, or `Failed` with a word of ours."""
        try:
            got = _asks.submit(what, *args, **kwargs).result(WAIT_S)
        except Slow:
            raise Failed("slow") from None
        if why := got.get("error"):
            logger.warning(f"widgets: the mailbox did not answer a read ({why})")
            raise Failed({"not_found": "gone", "folder_unavailable": "no_folder"}.get(why, "no_answer"))
        return got

    def kept(self, whose: str, now: int, folder: str, validity: int, rows: list[dict]) -> list[dict]:
        ids = self.store.letters.keep(self.inst, whose, folder, validity, rows, now)
        return list(self.store.letters.rows(self.inst, whose, ids).values())

    # ── the reads of the catalogue ───────────────────────────────────────────────────────────────────────────────

    def folders(self, mb, whose: str, now: int) -> dict:
        from connectors.email import folders
        return {"folders": self.ask(folders.names, mb)["folders"]}

    def page(self, mb, whose: str, now: int, folder: str, before: str | None, limit: int | None) -> dict:
        from connectors.email import folders
        if not folder or any(not c.isprintable() or c in '"\\' for c in folder):
            raise ValueError("`folder` is the name one of `folders` has")
        folder = "INBOX" if folder.upper() == "INBOX" else folder
        again = {"rows": [], "before": None, "total": 0, "left": 0, "restart": True}
        from_ = None
        if before is not None:
            from_ = self.store.letters.page(self.inst, before)
            if from_ is None or from_["folder"] != folder:
                raise Refused("that `before` is not one this folder gave")
            if from_["account"] != whose or from_["at"] < now - PAGE_S:
                return again
        got = self.ask(folders.list_page, mb, folder, from_ and str(from_["before"]), limit or PAGE, around=False)
        validity = got["validity"]
        if not validity:
            raise Failed("no_answer")
        if from_ and from_["validity"] != validity:
            return again
        next_ = int(got["nextBefore"] or 0)
        return {"rows": self.kept(whose, now, folder, validity, got["rows"]), "total": got["exists"], "left": max(0, next_ - 1), "restart": False,
                "before": self.store.letters.cursor(self.inst, whose, folder, validity, next_, now) if next_ else None}

    def letter(self, mb, whose: str, now: int, ref: str) -> dict:
        from connectors.email import folders
        place = self.store.letters.place(self.inst, whose, ref)
        if place is None:
            raise Refused("there is no such letter in this account")
        folder, validity, uid = place
        got = self.ask(folders.read_one, mb, folder, str(uid), None, validity=validity)
        self.store.letters.look(ref, now)
        said = {k: one_line(got.get("fromName" if k == "name" else k), most) for k, most in FIELDS.items()}
        files = [{"name": one_line(f["name"], 120), "type": one_line(f["type"], 80), "bytes": f["bytes"]} for f in got["files"][:FILES_MOST]]
        return {"id": ref, **said, "cc": one_line(got["cc"], 320), "at": int(got.get("ts") or 0), "body": got["body"], "files": files}

    def search(self, mb, whose: str, now: int, query: str, since: str | None, until: str | None, limit: int | None) -> dict:
        from connectors.email import search
        rows = []
        for row in self.ask(search.find_rows, mb, query, since, until, limit or PAGE)["rows"]:
            rows += self.kept(whose, now, row["folder"], row["validity"], [row])
        return {"rows": rows}


# ── what changes in it ───────────────────────────────────────────────────────────────────────────────────────────────

def listen() -> None:
    import bus
    from connectors.messaging import ingest
    for topic in (ingest.TOPIC_MAILBOX_MOVED, ingest.TOPIC_STATUS):
        if topic not in _heard:
            _heard[topic] = bus.subscribe(topic)


def news() -> dict:
    """What the connector said since the last time: `moved`, the mailbox may hold something else; `status`, the last one. Asked from
    the loop the topics are heard in."""
    from connectors.messaging import ingest
    out: dict = {"moved": False, "status": ""}
    for topic, heard in _heard.items():
        for _ in range(heard.queue.qsize()):
            got = heard.queue.get_nowait()
            if got.get("platform") == FAMILY:
                out.update({"moved": True} if topic == ingest.TOPIC_MAILBOX_MOVED else {"status": str(got.get("status") or "")})
    return out


def look(lives: list, said: dict) -> int:
    """What the connector said, and what a widget is still to be told. How many were told something."""
    did = 0
    for live in lives:
        if not live.mail:
            continue
        try:
            whose(live, said["status"])
            if said["moved"] and account():
                catch_up(live)
            did += live.hear()
        except Exception as e:  # noqa: BLE001 — a widget that fails never keeps the others waiting
            logger.warning(f"widgets: the mailbox of {live.inner} could not be looked at ({type(e).__name__}: {e})")
    return did


def whose(live, status: str) -> bool:
    """The account it is now, and whether it answers. A status on the way to one of those says nothing."""
    was, now = live.rows.letters.at(live.inner), account()
    connected = {"connected": True, "error": False, "no_creds": False, "off": False}.get(status, was["connected"] if was["account"] == now else None)
    if now and connected is None:
        return False
    return live.rows.letters.account(live.inner, now, bool(now and connected))


def catch_up(live) -> None:
    """One login: what came into the INBOX since it was left, and what became of the mails he has just been looking at."""
    from connectors.email import config, folders, membership, moves
    from connectors.messaging import ingest
    mb, box, now = config.mailbox(), live.rows.letters, int(time.time())
    if mb is None:
        return
    mine = ingest.account_ref(FAMILY, mb.address)
    token, holder = mb.begin_poll()
    try:
        at = box.at(live.inner)
        came = folders.since(mb, at["validity"], at["uid"] or 0, ARRIVED_MOST)
        asked = []
        for folder, those in box.seen_since(live.inner, mine, now - LOOKED_S).items():
            those = dict(list(those.items())[:membership.MAX_UIDS])
            asked += _became(folder, those, membership.check(mb, folder, those))
        left = [n for n, (_, flags, _, _) in enumerate(asked) if flags is None and asked[n][3]][:moves.FOLLOW_MOST]
        went = dict(zip(left, moves.follow(mb, [asked[n][3] for n in left]))) if left else {}
        asked = [(id, flags, was, went.get(n)) for n, (id, flags, was, _) in enumerate(asked)]
    finally:
        mb.close_poll(mb.end_poll(token, holder))
    if mine != account():
        return
    if came:
        box.came(live.inner, mine, came, now)
    box.changed(live.inner, asked, now)


def _became(folder: str, those: dict, answer: dict | None) -> list[tuple[str, dict | None, tuple, dict | None]]:
    """What the folder says of those rows, each with the place it was asked of and what it can be looked for by; nothing when it did not answer."""
    if answer is None or not answer.get("validity"):
        return []
    out = []
    for uid, (id, validity, body) in those.items():
        was = (folder, validity, uid)
        if validity != answer["validity"] or str(uid) not in answer["present"]:
            out.append((id, None, was, validity == answer["validity"] and body.get(MID) and {"mid": body[MID], "is": [body["from"], body["subject"], body["at"]]}))
        elif str(uid) in answer["flags"]:
            flags = {f.lower() for f in answer["flags"][str(uid)]}
            out.append((id, {"unread": "\\seen" not in flags, "answered": "\\answered" in flags}, was, None))
    return out


async def beat(lives) -> int:
    return await asyncio.to_thread(lambda said: look(lives(), said), news())
