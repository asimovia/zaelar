"""What a mail is, for whoever keeps parts that leave and knows nothing of mail (`widgets/_host/bridge/sends`, its `ROADS`).

A part is a body of the shape the catalogue gives this op. These are all the questions there are about one; another connector whose
sends leave the same way answers the same ones, in a module of its own.
"""
from __future__ import annotations

from email.parser import BytesHeaderParser
from email.utils import parseaddr


def ready(body: dict) -> dict:
    """The part as it leaves and as he is shown it: with his signature."""
    from connectors.email import config
    return {**body, "body": config.signed(body["body"])}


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
    """What it is called by."""
    return body["subject"]


def text(body: dict) -> str:
    return body["body"]


def files(body: dict) -> list[str]:
    """The blobs that go with it."""
    return list(body["files"] or [])


def write(body: dict, paths: list[str]) -> tuple[bytes | None, str]:
    """It whole, and the mark it can be looked for by; or None and why it could not be written."""
    from connectors.email import config
    mb = config.mailbox()
    return mb.compose(", ".join(body["to"]), body["subject"], body["body"], cc=body["cc"], attachments=paths or None) if mb else (None, "no_account")


def order(body: dict, mail: bytes, mark: str) -> dict:
    """What the connector is told, beside whose order it is."""
    from connectors.messaging import ingest
    sender = str(BytesHeaderParser().parsebytes(mail)["From"])
    return {"to": ", ".join(body["to"]), "cc": body["cc"], "text": body["body"], "subject": body["subject"],
            "accountId": ingest.account_ref("email", sender), "mid": mark, "mail": mail}


def find(body: dict, mark: str) -> bool | None:
    """Did it leave? None when it could not be looked for. False proves nothing."""
    from connectors.email import config
    mb = config.mailbox()
    return mb.was_sent(mark) if mb else None
