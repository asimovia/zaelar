"""What a mail is, for whoever keeps parts that leave and knows nothing of mail (`widgets/_host/bridge/sends`, its `ROADS`).

A part is a body of the shape the catalogue gives this op. These are all the questions there are about one; another connector whose
sends leave the same way answers the same ones, in a module of its own.
"""
from __future__ import annotations

from email.parser import BytesHeaderParser
from email.utils import parseaddr


def ready(op: str, body: dict, where) -> tuple[dict | None, str]:
    """The part as it leaves and as he is shown it, with his signature; or None and why not. `where`: the place of what a `ref` names.
    One that is about a letter comes out with the same fields as a new mail, and `of`, what that letter is known by."""
    from connectors.email import answering, config
    if op != "send":
        return answering.ready(op, body, where)
    return {**body, "body": config.signed(body["body"])}, ""


def no_place(body: dict) -> str:
    """Why there is no mailbox it can leave from or be looked for in; '' when there is."""
    from connectors.email import config
    mb = config.mailbox()
    if mb is None:
        return "no_account"
    return "other_account" if body["account"] and body["account"].casefold() != mb.address.casefold() else ""


def cannot(body: dict) -> str:
    """Why this one could not leave, by itself; '' when it could."""
    return no_place(body) or ("" if all("@" in parseaddr(a)[1] for a in who(body)) else "no_address")


def takes_orders() -> bool:
    """Is there somebody to take it now?"""
    from connectors.email import service
    return service.takes_orders()


def to(body: dict) -> list[str]:
    return list(body["to"])


def copies(body: dict) -> list[str]:
    return list(body["cc"] or [])


def who(body: dict) -> list[str]:
    """Everybody it reaches."""
    return [*to(body), *copies(body)]


def same(one: str) -> str:
    """What two ways of writing one address have in common."""
    return parseaddr(one)[1].casefold()


def what(body: dict) -> str:
    """What it is called by; nothing when its subject comes from the letter it is about, which a stranger wrote."""
    return "" if about(body) else body["subject"]


def about(body: dict) -> dict:
    """The letter it answers or forwards: `op`, who it is `from` when it came (`at`), and whether a reply goes `elsewhere`. Empty for a new one."""
    return body.get("of") or {}


def alike(body: dict) -> tuple:
    """What two parts have in common when they may be the same mail, ordered twice. For no one to read."""
    return frozenset(a.casefold() for a in who(body)), " ".join(body["subject"].split()).casefold()


def text(body: dict) -> str:
    return body["body"]


def files(body: dict) -> list[str]:
    """The blobs that go with it."""
    return list(body["files"] or [])


def carried(body: dict) -> int:
    """How many files of the letter it forwards go with it."""
    return body.get("carried") or 0


def write(body: dict, paths: list[str], where) -> tuple[bytes | None, str]:
    """It whole, and the mark it can be looked for by; or None and why it could not be written."""
    from connectors.email import answering, config
    mb = config.mailbox()
    if mb is None:
        return None, "no_account"
    text, more, thread = body["body"], [], body.get("thread") or [""]
    if about(body).get("op") == "forward":
        got = answering.forwarded(mb, body, where)
        if got is None:
            return None, "no_letter"
        text, more = f"{text}\n\n{got[0]}".strip(), got[1]
    return mb.compose(", ".join(body["to"]), body["subject"], text, thread[-1], body["cc"], paths or None, references=thread[:-1], parts=more)


def order(body: dict, mail: bytes, mark: str) -> dict:
    """What the connector is told, beside whose order it is."""
    from connectors.messaging import ingest
    sender = str(BytesHeaderParser().parsebytes(mail)["From"])
    return {"to": ", ".join(body["to"]), "cc": body["cc"], "text": body["body"], "subject": body["subject"],
            "accountId": ingest.account_ref("email", sender), "mid": mark, "mail": mail,
            **({"msgid": thread[-1], "references": thread} if (thread := body.get("thread")) else {})}


def find(body: dict, mark: str) -> bool | None:
    """Did it leave? None when it could not be looked for. False proves nothing."""
    from connectors.email import config
    mb = config.mailbox()
    return mb.was_sent(mark) if mb else None
