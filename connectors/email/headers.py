"""Reading a mail's HEADERS and plain text: names, addresses, the sender's authentication (V2-778 F1).

Pure functions over header strings and `email.message.Message` parts — no IMAP or SMTP here. The `mailbox` package
re-exports every public name, so callers import them from either place.
"""
from __future__ import annotations

import re
from email.header import decode_header, make_header
from email.utils import parseaddr
from html.parser import HTMLParser


# ── Machine-sent mail (never a personal message to triage or answer) ───────────────────────────────────────────
# One pattern over the lowercased address: the local parts robots send from, plus the few role mailboxes whose
# name only means «automatic» when it is the WHOLE local part (`notifications@`, `automated@`).
_ROBOT_ADDRESS = re.compile(
    r"no[-_]?reply|do-?not-?reply|mailer-daemon|postmaster|bounce|automailer|auto-(?:reply|confirm)"
    r"|(?:notifications|automated)@")


def _is_bulk(headers: dict) -> bool:
    """RFC 3834 / list headers that mark a message as automatic or bulk. Header names are case-insensitive."""
    h = {str(k).lower(): str(v or "").strip().lower() for k, v in (headers or {}).items()}
    if h.get("auto-submitted") and h["auto-submitted"] != "no":
        return True
    if h.get("precedence") in ("bulk", "list", "junk"):
        return True
    return bool(h.get("list-unsubscribe") or h.get("x-auto-response-suppress"))


def is_automated_sender(address: str, headers: dict) -> bool:
    """True when the mail comes from a robot address or carries a bulk/auto-submitted header."""
    return bool(_ROBOT_ADDRESS.search((address or "").lower())) or _is_bulk(headers)


# ── Names and addresses ─────────────────────────────────────────────────────────────────────────────────────────
def decode_header_value(raw: str) -> str:
    """An RFC 2047 header (`=?UTF-8?B?…?=`) as plain text; an unknown charset degrades to UTF-8 with replacement."""
    if not raw:
        return ""
    try:
        return str(make_header(decode_header(raw)))
    except (LookupError, UnicodeError, ValueError):
        pieces = []
        for chunk, charset in decode_header(raw):
            if isinstance(chunk, bytes):
                chunk = chunk.decode("utf-8", errors="replace")
            pieces.append(chunk)
        return "".join(pieces)


def extract_email_address(raw: str) -> str:
    """'Name <addr@x>' → 'addr@x', lowercased; a bare value that does not parse is returned as given (lowercased)."""
    raw = str(raw or "")                                # one with raw bytes in it comes as a `Header`: it left a whole folder unread
    return (parseaddr(raw)[1] or raw).strip().lower()


def display_name(raw: str, fallback: str) -> str:
    """The visible sender name ('Name <addr>' → 'Name'), or `fallback` (the address) when there is none."""
    text = decode_header_value(raw or "")
    before, bracket, _rest = text.partition("<")
    name = before.strip().strip('"').strip() if bracket else text
    return name or fallback


# ── Body text ───────────────────────────────────────────────────────────────────────────────────────────────────
class _Text(HTMLParser):
    """Markup → the text a person reads: block ends become line breaks, <style>/<script>/<head> leave nothing
    behind, entities are decoded by the parser."""

    _BREAK = {"br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote"}
    _SILENT = {"style", "script", "head", "title"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._mute = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SILENT:
            self._mute += 1
        elif tag in self._BREAK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SILENT:
            self._mute = max(0, self._mute - 1)
        elif tag in self._BREAK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self._mute:
            self.out.append(data)


def strip_html(html: str) -> str:
    """Markup → plain text (the fallback when a mail has no text/plain part, or when its «plain» part is HTML)."""
    p = _Text()
    try:
        p.feed(html or "")
        p.close()
    except Exception:
        return html or ""
    lines = [" ".join(ln.split()) for ln in "".join(p.out).replace("\xa0", " ").splitlines()]
    out, blank = [], 0
    for ln in lines:
        blank = blank + 1 if not ln else 0
        if blank <= 1:
            out.append(ln)
    return "\n".join(out).strip()


def _looks_like_markup(txt: str) -> bool:
    """A text/plain part that is really HTML (some senders put their HTML there): it opens with a tag and most of it
    is markup."""
    head = (txt or "").lstrip()
    return head.startswith("<") and len(strip_html(head)) < 0.6 * len(head)


def _part_text(part) -> str:
    """A leaf part's payload decoded with its own charset ('' when empty), HTML already turned into text."""
    payload = part.get_payload(decode=True)
    if not payload:
        return ""
    try:
        txt = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    except LookupError:                                 # one nobody knows, as in a header
        txt = payload.decode("utf-8", errors="replace")
    if part.get_content_type() == "text/html" or _looks_like_markup(txt):
        return strip_html(txt)
    return txt


def extract_text_body(msg) -> str:
    """The readable body: the first non-attachment text/plain part with content, else the first text/html one."""
    if not msg.is_multipart():
        return _part_text(msg)
    best: dict[str, str] = {}
    for part in msg.walk():
        kind = part.get_content_type()
        if kind not in ("text/plain", "text/html") or kind in best:
            continue
        if "attachment" in str(part.get("Content-Disposition", "")):
            continue
        txt = _part_text(part)
        if txt:
            best[kind] = txt
    return best.get("text/plain") or best.get("text/html") or ""


# ── Sender authentication (trust metadata, never a gate) ────────────────────────────────────────────────────────
def _domain(value: str) -> str:
    """The domain of an address, or the value itself when it already is one; lowercased, no trailing dot."""
    v = (value or "").strip().strip('"').lower()
    return v.rsplit("@", 1)[-1].rstrip(".")


def _same_organization(a: str, b: str) -> bool:
    """Relaxed alignment: equal domains, or one is a subdomain of the other (`mail.ex.com` ~ `ex.com`)."""
    la, lb = [x for x in _domain(a).split(".") if x], [x for x in _domain(b).split(".") if x]
    if not la or not lb:
        return False
    n = min(len(la), len(lb))
    return la[-n:] == lb[-n:]


def _results(header: str) -> list[tuple[str, str, dict]]:
    """One Authentication-Results value → [(method, result, {property: value})], one entry per `;` clause. A clause
    whose first token is not `method=result` (the authserv-id, `none`) carries no verdict and is skipped; some
    receivers (Exchange Online) write no authserv-id, so the first clause can be a verdict too."""
    out = []
    for clause in " ".join(str(header).split()).split(";"):
        tokens = clause.strip().split()
        if not tokens or "=" not in tokens[0]:
            continue
        method, _, result = tokens[0].partition("=")
        props = {}
        for tok in tokens[1:]:
            key, eq, val = tok.partition("=")
            if eq:
                props[key.lower()] = val
        out.append((method.lower(), result.lower(), props))
    return out


def verify_sender_authentication(msg, from_addr: str) -> tuple[bool, str]:
    """Did OUR receiving server authenticate the From: domain (SPF/DKIM/DMARC)? From: itself is forgeable; the
    Authentication-Results the receiver PREPENDS (so the first one) is the signal. Returns (ok, reason). No header
    → (False, 'not stamped by the receiving server'): it only marks metadata, it blocks nothing."""
    sender = _domain(from_addr)
    if not sender:
        return False, "the From address has no domain"
    stamped = msg.get_all("Authentication-Results") or []
    if not stamped:
        return False, "not stamped by the receiving server"
    top = " ".join(str(stamped[0]).split())
    verdicts = _results(top)
    if any(m == "dmarc" and r == "pass" for m, r, _p in verdicts):
        return True, "DMARC passed"
    for method, result, props in verdicts:
        if result != "pass":
            continue
        if method == "spf":
            envelope = props.get("smtp.mailfrom") or props.get("smtp.from") or props.get("envelope-from") or ""
            if _same_organization(envelope, sender):
                return True, "SPF passed for the sender's domain"
        if method == "dkim":
            signer = props.get("header.d") or props.get("header.from") or ""
            if _same_organization(signer, sender):
                return True, "DKIM signed by the sender's domain"
    return False, f"not authenticated ({top[:80]})"
