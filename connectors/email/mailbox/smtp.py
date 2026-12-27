"""SMTP: opening the connection (with an IPv4-only second attempt), authenticating it, and the three sends. Mixed into
`Mailbox`; `_connect_smtp` / `_smtp_login` / `_deliver` are the seams a test stubs to keep the network out."""
import base64
import io
import smtplib
import socket
import ssl
from email.generator import BytesGenerator
from email.header import decode_header, make_header
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.parser import BytesHeaderParser
from email.utils import formatdate, getaddresses, make_msgid

_SMTP_CONNECT_TIMEOUT = 30


def xoauth2_sasl(user: str, token: str) -> str:
    """The SASL XOAUTH2 initial response (RFC 7628) used by Gmail and Outlook over plain IMAP/SMTP: the access
    token stands in for the password. Fields are separated by ^A and the response ends with two of them."""
    sep = "\x01"
    return sep.join((f"user={user}", f"auth=Bearer {token}", "", ""))


# ── Connecting ──────────────────────────────────────────────────────────────────────────────────────────────────
# Some networks resolve the server to an IPv6 address they cannot route: the first connect then hangs until its
# timeout. The second attempt resolves IPv4 addresses only. `smtplib` opens its socket in `_get_socket`, the one
# documented-by-source hook, so the IPv4 variants override just that.
def _connect_ipv4(host: str, port: int, timeout: float) -> socket.socket:
    failure: OSError = OSError(f"sin IPv4 para {host}:{port}")
    for family, kind, proto, _canon, address in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
        sock = socket.socket(family, kind, proto)
        sock.settimeout(timeout)
        try:
            sock.connect(address)
        except OSError as e:
            sock.close()
            failure = e
            continue
        return sock
    raise failure


class _IPv4Only:
    """Mixin for `smtplib.SMTP` / `SMTP_SSL`: the TCP socket goes to an IPv4 address; implicit TLS still checks the
    certificate against the host NAME."""

    def _get_socket(self, host, port, timeout):
        sock = _connect_ipv4(host, port, timeout)
        if isinstance(self, smtplib.SMTP_SSL):
            return self.context.wrap_socket(sock, server_hostname=host)
        return sock


class _SMTPv4(_IPv4Only, smtplib.SMTP):
    pass


class _SMTPSv4(_IPv4Only, smtplib.SMTP_SSL):
    pass


class Uncertain(str):
    """Why nobody knows whether a mail left: the connection went once its text had been handed over, and no answer came.
    Trying it again could make two of it."""


class NotSent(str):
    """Why a mail did not leave, in the server's words. `code`: what it means (`ingest`), '' when it does not say."""
    code = ""


def _not_sent(error: Exception, at: str) -> NotSent:
    """`at`: how far it got, `connecting`, `entering` or `sending`. An address is named only when the server refused it for good."""
    from connectors.messaging import ingest
    why, gone = NotSent(str(error) or type(error).__name__), not isinstance(error, smtplib.SMTPException)   # smtplib's own are `OSError` too
    if isinstance(error, smtplib.SMTPAuthenticationError):
        why.code = ingest.NO_ACCESS
    elif at == "connecting" or gone and isinstance(error, OSError) or isinstance(error, smtplib.SMTPServerDisconnected):
        why.code = ingest.NO_CONNECTION
    elif isinstance(error, smtplib.SMTPRecipientsRefused):
        why.code = ingest.NOT_TO_THEM if all(code >= 500 for code, _ in error.recipients.values()) else ingest.REFUSED
    elif isinstance(error, smtplib.SMTPResponseException):
        why.code = ingest.TOO_BIG if any(mark in str(error.smtp_error) for mark in ("5.3.4", "5.2.3")) else ingest.REFUSED
    return why


class Taken(str):
    """The Message-ID of a mail the server took. `refused`: the recipients it did not take it for."""
    refused: tuple = ()


def _close_quietly(s) -> None:
    try:
        s.quit()
    except Exception:
        s.close()


def _tell_the_text(s, handed: list) -> None:
    """`handed` gets an item when the connection starts to give the text of a mail: before that, nothing can have left."""
    give = getattr(s, "data", None)

    def data(msg):
        handed.append(True)
        return give(msg)
    if give is not None:
        s.data = data


def _written(msg) -> bytes:
    """A mail as it travels: what is kept to leave is exactly this."""
    out = io.BytesIO()
    BytesGenerator(out, policy=msg.policy.clone(linesep="\r\n")).flatten(msg)
    return out.getvalue()


def _hand_over(s, msg, kept: bytes | None) -> dict:
    """Gives the mail to the server: one that was kept, byte by byte. Who it did not take it for."""
    if kept is None:
        return s.send_message(msg)
    return s.sendmail(msg["From"], _named(msg, "To", "Cc"), kept)


def _named(msg, *headers: str) -> list[str]:
    """The addresses a mail has in those headers."""
    return [a for _, a in getaddresses([str(make_header(decode_header(h))) for name in headers for h in msg.get_all(name, [])])]


# ── Building a message ──────────────────────────────────────────────────────────────────────────────────────────
def _cc_header(cc: list | None, to_addr: str) -> list[str]:
    """The Cc list without blanks and without the main recipient."""
    out = []
    for a in cc or []:
        a = str(a).strip()
        if a and a.lower() != to_addr.lower():
            out.append(a)
    return out


def _with_text(body: str, attachments: list | None):
    """The message body: a bare text/plain part, or a multipart/mixed holding it plus the files. (msg, error)."""
    text = MIMEText(body or "", "plain", "utf-8")
    if not attachments:
        return text, None
    from connectors.email import attachments as _att
    msg = MIMEMultipart("mixed")
    msg.attach(text)
    return msg, _att.attach(msg, attachments)


class _SmtpMixin:
    def _smtp_login(self, s: smtplib.SMTP) -> None:
        """Authenticate an open SMTP connection: password, or XOAUTH2 in OAuth mode."""
        if self.auth_mode != "oauth":
            s.login(self.address, self.password)
            return
        s.ehlo()
        initial = base64.b64encode(xoauth2_sasl(self.address, self.token).encode()).decode("ascii")
        code, resp = s.docmd("AUTH", f"XOAUTH2 {initial}")
        if code not in (235, 334):
            raise smtplib.SMTPAuthenticationError(code, resp)

    def _open_smtp(self, plain_cls, tls_cls, ctx) -> smtplib.SMTP:
        """One connection attempt: implicit TLS on 465, STARTTLS on any other port."""
        if self.smtp_port == 465:
            return tls_cls(self.smtp_host, self.smtp_port, timeout=_SMTP_CONNECT_TIMEOUT, context=ctx)
        s = plain_cls(self.smtp_host, self.smtp_port, timeout=_SMTP_CONNECT_TIMEOUT)
        try:
            s.starttls(context=ctx)
        except Exception:
            s.close()
            raise
        return s

    def _connect_smtp(self) -> smtplib.SMTP:
        """A TLS-protected SMTP connection, ready for `_smtp_login`. A certificate error is final; any other
        network failure gets one more attempt over IPv4."""
        ctx = ssl.create_default_context()
        try:
            return self._open_smtp(smtplib.SMTP, smtplib.SMTP_SSL, ctx)
        except ssl.SSLError:
            raise
        except OSError:
            return self._open_smtp(_SMTPv4, _SMTPSv4, ctx)

    def new_message_id(self) -> str:
        """The Message-ID a mail will carry. Whoever has to find it later writes it down before the mail leaves."""
        domain = self.address.rsplit("@", 1)[-1] if "@" in self.address else "zaelar.local"
        return make_msgid(idstring="zaelar", domain=domain)

    def _stamp(self, msg, to_addr: str, subject: str, cc: list | None = None, mid: str = "") -> str:
        """Address and date `msg` from this mailbox; returns its Message-ID: `mid`, or a new one."""
        msg["From"] = self.address
        msg["To"] = to_addr
        cc_list = _cc_header(cc, to_addr)
        if cc_list:
            msg["Cc"] = ", ".join(cc_list)
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = mid = mid or self.new_message_id()
        return mid

    def _deliver(self, msg, mid: str, kept: bytes | None = None) -> tuple[bool, str]:
        """One connection per send: connect, log in, send, close. Returns (ok, message_id|error), the error `Uncertain` when
        the mail may have left: an answer of the server is a refusal, a silence after the text is not. The one SMTP seam,
        so the connector call is recorded here (`connectors/messaging/calls.sent`): reply or send, ok, ms, cause."""
        import time as _t
        from connectors.messaging import calls as _calls, ingest
        account = ingest.account_ref("email", getattr(self, "address", ""))
        t0 = _t.monotonic()
        op = "reply" if msg.get("In-Reply-To") else "send"
        error, handed, refused, at = None, [], {}, "connecting"
        try:
            s = self._connect_smtp()
            try:
                at = "entering"
                self._smtp_login(s)
                at = "sending"
                _tell_the_text(s, handed)
                refused = _hand_over(s, msg, kept) or {}
            finally:
                _close_quietly(s)
        except Exception as e:
            error = e
        ms = int((_t.monotonic() - t0) * 1000)
        if error is None:
            _calls.sent("email", op, ok=True, ms=ms, to=msg.get("To"), mid=mid, account=account)
            taken = Taken(mid)
            taken.refused = tuple(refused) if isinstance(refused, dict) else ()
            return True, taken
        _calls.sent("email", op, ok=False, ms=ms, to=msg.get("To"), error=error, mid=mid, account=account)
        unknown = handed and not isinstance(error, smtplib.SMTPResponseException)
        return False, Uncertain(str(error) or type(error).__name__) if unknown else _not_sent(error, at)

    def compose(self, to_addr: str, subject: str, body: str, in_reply_to: str = "", cc: list | None = None,
                attachments: list | None = None, *, references=(), parts=()) -> tuple[bytes | None, str]:
        """A mail written whole, to be kept and to leave as it is, once or twice: (its bytes, its Message-ID), or (None, why not).
        A reply when it says to what. `parts`: files of another mail, that go in a new one as they came."""
        msg, mid = self._reply(to_addr, subject, body, in_reply_to, cc, attachments, references=references) if in_reply_to else \
            self._message(to_addr, subject, body, attachments, cc)
        for part in parts if msg is not None else ():
            msg.attach(part)
        return (_written(msg), mid) if msg is not None else (None, mid)

    def send_kept(self, mail: bytes, to_addr: str, cc: list | None = None) -> tuple[bool, str]:
        """Sends what `compose` wrote, to `to_addr` and `cc`, who are those of the order he was shown: a mail that names anybody
        else, or fewer, or has a sender that is not this mailbox, does not leave. Nothing is added or changed: neither its date nor his signature."""
        msg = BytesHeaderParser().parsebytes(mail)
        for named, shown in ((("From",), [self.address]), (("To",), [to_addr]), (("Cc", "Bcc"), cc or [])):
            if sorted(a.casefold() for a in _named(msg, *named)) != sorted(a.casefold() for _, a in getaddresses(shown)):
                why = NotSent(f"not_as_shown: {named[0]}")
                why.code = "not_written"
                return False, why
        return self._deliver(msg, str(msg["Message-ID"]), mail)

    def send_invitation(self, to_addr: str, subject: str, body: str, ics_text: str,
                        method: str = "REQUEST", cc: list | None = None, *, mid: str = "") -> tuple[bool, str]:
        """Send a meeting invitation the recipient's CALENDAR can accept, not a link in a paragraph (V2-718).

        The second rung of the ladder in `connectors/calendar/ics.py`: no calendar account holds this meeting, so
        the invitation is built and carried here. Its SHAPE is what calendar clients read:

          · `multipart/alternative` with `text/plain` AND `text/calendar; method=REQUEST` — Apple Mail, Outlook and
            Gmail show Accept / Decline from it; a client that reads neither still shows the text.
          · the same object again as an `.ics` attachment, for clients that only offer «add to calendar» from a file.
          · `method=` on the Content-Type too: a `text/calendar` part without it reads as a published calendar and
            shows no buttons.

        ⚠️ The ORGANIZER inside `ics_text` must be THIS mailbox, or filters reject it and replies go nowhere.
        """
        to_addr = (to_addr or "").strip()
        if not to_addr:
            return False, "sin destinatario"
        if not str(ics_text or "").strip():
            return False, "sin invitación que mandar"
        cal = MIMEText(ics_text, "calendar", "utf-8")
        cal.replace_header("Content-Type", f'text/calendar; charset="utf-8"; method={method}')
        alt = MIMEMultipart("alternative")
        for part in (MIMEText(body or "", "plain", "utf-8"), cal):
            alt.attach(part)
        att = MIMEApplication(ics_text.encode("utf-8"), _subtype="ics", name="invite.ics")
        att.add_header("Content-Disposition", "attachment", filename="invite.ics")
        msg = MIMEMultipart("mixed")
        for part in (alt, att):
            msg.attach(part)
        mid = self._stamp(msg, to_addr, subject or "Invitación", cc, mid)
        return self._deliver(msg, mid)

    def send_message(self, to_addr: str, subject: str, body: str, attachments: list | None = None, *,
                     mid: str = "") -> tuple[bool, str]:
        """A NEW message (no «Re:», no thread) carrying files — what forwarding an invoice to somebody is.

        `attachments` are local paths, each with its own filename and a type guessed from it. A path that cannot be
        read fails the send rather than dropping the file in silence. Returns (ok, message_id|error)."""
        msg, mid = self._message(to_addr, subject, body, attachments, mid=mid)
        return self._deliver(msg, mid) if msg is not None else (False, mid)

    def _message(self, to_addr, subject, body, attachments=None, cc=None, mid=""):
        """(the mail, its Message-ID), or (None, why not)."""
        from connectors.email import attachments as _att
        to_addr = (to_addr or "").strip()
        if not to_addr:
            return None, "sin destinatario"
        msg = MIMEMultipart("mixed")
        msg.attach(MIMEText(body or "", "plain", "utf-8"))
        err = _att.attach(msg, attachments)
        if err:
            return None, err
        return msg, self._stamp(msg, to_addr, subject or "", cc, mid)

    def send_reply(self, to_addr: str, subject: str, body: str, in_reply_to: str = "",
                   cc: list | None = None, attachments: list | None = None, *, references=(), mid: str = "") -> tuple[bool, str]:
        """A reply in the original's thread: «Re:» subject, In-Reply-To/References. Returns (ok, message_id|error).

        `cc` (V2-680) makes it a reply-ALL: the original's other recipients, already stripped of the sender and of
        our own address at parse time. Absent or empty → a plain reply. The Cc HEADER is all that is needed:
        `send_message` derives the envelope from To+Cc+Bcc itself."""
        msg, mid = self._reply(to_addr, subject, body, in_reply_to, cc, attachments, references=references, mid=mid)
        return self._deliver(msg, mid) if msg is not None else (False, mid)

    def _reply(self, to_addr, subject, body, in_reply_to="", cc=None, attachments=None, *, references=(), mid=""):
        """(the mail, its Message-ID), or (None, why not)."""
        to_addr = (to_addr or "").strip()
        if not to_addr:
            return None, "sin destinatario"
        subj = subject or ""
        if not subj.lower().startswith("re:"):
            subj = f"Re: {subj}" if subj else "Re:"
        msg, err = _with_text(body, attachments)
        if err:
            return None, err
        mid = self._stamp(msg, to_addr, subj, cc, mid)
        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
            msg["References"] = " ".join(dict.fromkeys([*references, in_reply_to]))
        return msg, mid
