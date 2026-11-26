#
# connectors/email/mailbox — PURE IMAP/SMTP logic for the email connector (V2-051). VENDORED + adapted from Hermes'
# email adapter (~/.hermes/hermes-agent/plugins/platforms/email/adapter.py), which is pure stdlib (imaplib/smtplib).
# There is NO asyncio or bus here: these are SYNCHRONOUS and blocking functions/classes (the service runs them in
# asyncio.to_thread), and 100% testable without network (parsers are pure). Does not depend on any internal Hermes
# class.
#
# Differences from Hermes (on purpose):
#   · We read the operator's OWN MAILBOX (we do not accept commands from senders) → SPF/DKIM/DMARC verification is
#     a trust METADATA field (`authenticated`), NOT an authorization gate.
#   · FETCH with BODY.PEEK[] → does NOT mark \Seen when reading; marking read is an EXPLICIT operator action
#     (mark_seen).
#   · Dedup by IMAP UID (stable per mailbox) = the store `messageId`; RFC Message-ID is stored separately (`msgid`)
#     for reply threading.
#
# One concern per module (refactor2710-13): `parse`, `smtp`, `reads`, `dispose`, `flags`; `Mailbox` mixes them in.
#
import contextvars
import imaplib

# ── Provider presets (IMAP/SMTP host) ───────────────────────────────────────────────────────────────────────────
# The SINGLE provider registry lives in `providers.py` (V2-055). Here we re-export the legacy hosts map `PRESETS`
# for compatibility with callers that imported it from this module (config.py).
from connectors.email.providers import PRESETS  # noqa: F401  (compatibility re-export)
from connectors.email.headers import (  # noqa: F401 — V2-778 F1: moved, imported back under their names
    decode_header_value, display_name, extract_email_address, extract_text_body, strip_html)
from .dispose import _DisposeMixin
from .flags import _FlagsMixin
from .parse import MAX_ATTACHMENT_BYTES, _other_recipients, extract_attachments, parse_message  # noqa: F401
from .reads import _ReadsMixin, _logout
from .smtp import _SmtpMixin, xoauth2_sasl

_IMAP_TIMEOUT = 30

#: The poll's one IMAP session (V2-950 L4). Set by the poll's task (`begin_poll`); `asyncio.to_thread` copies the
#: context, so every step the poll runs in a thread sees the same holder, and a task started outside it does not.
_POLL: contextvars.ContextVar = contextvars.ContextVar("email_poll_session", default=None)


class _Lent:
    """The poll's connection lent to one step: the step's `logout()` is the poll's to do, not the step's; a
    connection that broke mid-step is dropped, so the next step logs in again instead of failing on a dead socket."""

    def __init__(self, im, holder: dict):
        self._im, self._holder = im, holder

    def logout(self):
        return "OK", [b""]

    def __getattr__(self, name):
        attr = getattr(self._im, name)
        if not callable(attr):
            return attr

        def call(*a, **k):
            try:
                return attr(*a, **k)
            except (imaplib.IMAP4.abort, OSError):
                self._holder["im"] = None
                raise
        return call


# ── The mailbox: connection + operations (blocking; service runs them in to_thread) ─────────────────────────────
class Mailbox(_ReadsMixin, _FlagsMixin, _DisposeMixin, _SmtpMixin):
    """IMAP (read) + SMTP (send) connection. No persistent network state: an operation opens/closes its own
    connection, except inside a poll (`begin_poll` … `end_poll`), whose steps share ONE login (polling is every N
    seconds, not a live IDLE connection)."""

    def __init__(self, address: str, password: str, imap_host: str, imap_port: int,
                 smtp_host: str, smtp_port: int, auth_mode: str = "password", token: str = ""):
        self.address = (address or "").strip()
        self.password = password or ""
        self.imap_host = (imap_host or "").strip()
        self.imap_port = int(imap_port or 993)
        self.smtp_host = (smtp_host or "").strip()
        self.smtp_port = int(smtp_port or 587)
        self.auth_mode = (auth_mode or "password").strip().lower()   # "password" | "oauth"
        self.token = token or ""                                     # access token (OAuth) — used with XOAUTH2

    # -- IMAP ------------------------------------------------------------------------------------------------------
    def begin_poll(self) -> tuple:
        """Open the poll's session: one IMAP login, made by its first step and shared by every step after it, until
        `end_poll`. No network here; returns what `end_poll` takes."""
        holder = {"owner": id(self), "im": None}
        return _POLL.set(holder), holder

    def end_poll(self, token, holder: dict):
        """Close the poll's session in the task that opened it; returns the connection for `close_poll` (blocking)."""
        _POLL.reset(token)
        im, holder["im"] = holder.get("im"), None
        return im

    @staticmethod
    def close_poll(im) -> None:
        _logout(im)

    def _imap(self):
        """An IMAP connection for one step: the poll's shared one while a poll session is open, else its own login."""
        holder = _POLL.get()
        if holder is None or holder.get("owner") != id(self):
            return self._login()
        if holder.get("im") is None:
            holder["im"] = self._login()
        return _Lent(holder["im"], holder)

    def _login(self) -> imaplib.IMAP4_SSL:
        im = imaplib.IMAP4_SSL(self.imap_host, self.imap_port, timeout=_IMAP_TIMEOUT)
        if self.auth_mode == "oauth":
            # SASL XOAUTH2: imaplib base64-encodes what the authobject returns; return raw SASL bytes.
            im.authenticate("XOAUTH2", lambda _=None: xoauth2_sasl(self.address, self.token).encode())
        else:
            im.login(self.address, self.password)
        return im

    def test_connection(self) -> tuple[bool, str]:
        """Test IMAP+SMTP login. Returns (ok, reason) — to validate the connection when connecting from the UI."""
        cred = ("token", self.token) if self.auth_mode == "oauth" else ("contraseña", self.password)
        missing = [n for n, v in (("dirección", self.address), cred,
                                   ("IMAP host", self.imap_host), ("SMTP host", self.smtp_host)) if not v]
        if missing:
            return False, "falta: " + ", ".join(missing)
        try:
            im = self._imap()
            im.logout()
        except Exception as e:
            return False, f"IMAP: {e}"
        try:
            s = self._connect_smtp()
            try:
                self._smtp_login(s)
            finally:
                s.quit()
        except Exception as e:
            return False, f"SMTP: {e}"
        return True, "ok"
