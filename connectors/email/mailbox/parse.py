"""Raw RFC822 → the normalized dict the triage/store work on, with its attachments. Pure: no IMAP or SMTP here."""
import email as email_lib
import re

from connectors.email.headers import (decode_header_value, display_name, extract_email_address, extract_text_body,
                                      is_automated_sender, verify_sender_authentication)

MAX_BODY_LENGTH = 20_000          # triage only needs the body; trim huge emails


# ── Attachments (V2-543) ────────────────────────────────────────────────────
# BODY.PEEK[] already fetches the WHOLE MIME message; until now `extract_text_body` explicitly skipped every
# attachment and the bytes were discarded. This second walk saves them to `media_dir` (the messaging widget's
# own data dir, the one place its asset route serves) so the widget can preview a photo or link a PDF.
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
MAX_ATTACHMENTS = 5
_ATT_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def extract_attachments(msg, uid: str, media_dir: str) -> tuple[str | None, list[str]]:
    """Save attachment + inline-image parts to `media_dir`. Returns (mediaType, paths) — mediaType uses the
    shared connector vocabulary: 'image' when every saved part is an image, else 'document'. Pure enough to
    test with a built Message; only touches the filesystem it is handed. Best-effort per part."""
    import os
    from connectors.email import mailbox as _facade     # the size knob is the PACKAGE's: a test turns it there
    if not media_dir or not msg.is_multipart():
        return None, []
    limit = _facade.MAX_ATTACHMENT_BYTES
    paths: list[str] = []
    all_images = True
    n = 0
    for part in msg.walk():
        if n >= MAX_ATTACHMENTS:
            break
        ctype = part.get_content_type()
        disp = str(part.get("Content-Disposition", ""))
        filename = part.get_filename()
        is_attachment = "attachment" in disp
        is_inline_image = ctype.startswith("image/") and (filename or part.get("Content-ID"))
        if not (is_attachment or is_inline_image):
            continue
        try:
            payload = part.get_payload(decode=True)
            if not payload or len(payload) > limit:
                continue
            base = decode_header_value(filename or "") or f"adjunto.{(ctype.split('/') + ['bin'])[1]}"
            safe = _ATT_SAFE.sub("_", base)[-80:] or "adjunto"
            name = f"eml_{uid}_{n}_{safe}"
            path = os.path.join(media_dir, name)
            with open(path, "wb") as fh:
                fh.write(payload)
            paths.append(path)
            if not ctype.startswith("image/"):
                all_images = False
            n += 1
        except Exception:
            continue
    if not paths:
        return None, []
    return ("image" if all_images else "document"), paths


def _other_recipients(msg, from_addr: str) -> list:
    """Addresses in To/Cc that are neither the sender nor us — what a reply-all adds over a reply.

    Our OWN address is dropped here rather than at send time: a reply-all that copies the operator on his
    own outgoing mail is a bug every real client avoids, and the address is only knowable at this layer.
    Order is preserved and duplicates collapsed (case-insensitively — an address is case-insensitive in its
    domain and every real mailbox treats the local part that way too)."""
    from email.utils import getaddresses
    mine = {(from_addr or "").strip().lower()}
    try:
        from connectors.email import config as _cfg
        own = _cfg.address().strip().lower()
        if own:
            mine.add(own)
    except Exception:
        pass                                   # no account configured: only the sender is excluded
    out, seen = [], set()
    for _name, addr in getaddresses([msg.get("To", ""), msg.get("Cc", "")]):
        a = (addr or "").strip()
        low = a.lower()
        if not a or "@" not in a or low in mine or low in seen:
            continue
        seen.add(low)
        out.append(a)
    return out[:25]                            # a mailing-list blast is not a conversation to answer


def _is_own_address(addr: str) -> bool:
    """A mail FROM the operator's own address is the echo of one he sent — a copy that lands back in INBOX when
    the recipient is a list or alias he is on. Demo pass 2026-09-28 (full13 E3): the invoice forwarded to Quinn
    in an earlier run came back as «operator@example.com · Hi Quinn, forwarding the Inworld invoice», sat first in
    his «for you» list, and the model took it for a mail FROM Quinn and asked which thread to send from. What
    he wrote himself is not something to triage for him."""
    try:
        from connectors.email import config as _cfg
        own = _cfg.address().strip().lower()
    except Exception:
        return False
    return bool(own) and (addr or "").strip().lower() == own


def _to_him(msg) -> bool:
    """Did he address this mail to HIMSELF — his own address among its To/Cc? Then a mail from him is not the echo of
    one he sent to somebody else (a list, an alias): it is mail for him, as «send me three mails» means (V2-965)."""
    from email.utils import getaddresses
    return any(_is_own_address(a) for _n, a in getaddresses([msg.get("To", ""), msg.get("Cc", "")]))


def _sent_at(msg) -> float | None:
    """The Date: header as an epoch, or None when it is missing or unreadable."""
    from email.utils import parsedate_to_datetime
    try:
        dt = parsedate_to_datetime(msg.get("Date", ""))
    except Exception:
        return None
    return dt.timestamp() if dt is not None else None


def _media(msg, uid: str, media_dir: str | None) -> dict:
    """The media fields of a parsed mail (`hasMedia`, `mediaType`, `mediaUrls`), {} when nothing was saved."""
    if not media_dir:
        return {}
    try:
        kind, paths = extract_attachments(msg, uid, media_dir)
    except Exception as e:  # noqa: BLE001 — a broken attachment never loses the message itself
        import logging
        logging.getLogger("zaelar.email").warning(f"attachments of message {uid} not extracted: {e}")
        return {}
    return {"hasMedia": True, "mediaType": kind, "mediaUrls": paths} if kind else {}


def parse_message(uid: str, raw_bytes: bytes, media_dir: str | None = None) -> dict | None:
    """Raw RFC822 → the normalized dict triage and the store work on, or None for mail that is not for him (sent by
    a robot, or his own echo). `uid` (IMAP UID) is the `messageId` — stable per mailbox, the dedup and mark-seen
    key; the RFC Message-ID goes in `msgid` for threading. `media_dir` (V2-543): where attachments are saved;
    None keeps parsing pure."""
    msg = email_lib.message_from_bytes(raw_bytes)
    from_raw = msg.get("From", "")
    sender = extract_email_address(from_raw)
    if is_automated_sender(sender, dict(msg.items())) or (_is_own_address(sender) and not _to_him(msg)):
        return None                     # his own mail is an echo unless he addressed it to himself (V2-965)
    subject = decode_header_value(msg.get("Subject", "(sin asunto)"))
    text = (extract_text_body(msg) or "").strip()[:MAX_BODY_LENGTH]
    if subject and not subject.startswith("Re:"):
        text = f"[Asunto: {subject}]\n{text}"
    authenticated, auth_reason = verify_sender_authentication(msg, sender)
    import re
    def ids(name):
        return [mid for header in msg.get_all(name, []) for mid in re.findall(r"<[^<>\s]+>", header)]
    parents = ids("In-Reply-To")
    out = {
        "replyTo": parents[0] if len(parents) == 1 else "",
        "references": ids("References"),
        "senderName": display_name(from_raw, sender),
        "isGroup": False,                     # personal mail is 1:1: the sender IS the conversation
        "chatName": None,
        "body": text or "(vacío)",
        "messageId": str(uid),
        "chatId": sender,
        "senderId": sender,
        "subject": subject,
        "msgid": msg.get("Message-ID", ""),
        "authenticated": authenticated,
        "auth_reason": auth_reason,
        # The other recipients (V2-680): what makes a REPLY-ALL real rather than the same reply under a new name.
        "recipients": _other_recipients(msg, sender),
    }
    ts = _sent_at(msg)
    if ts is not None:
        out["timestamp"] = ts
    out.update(_media(msg, uid, media_dir))
    return out
