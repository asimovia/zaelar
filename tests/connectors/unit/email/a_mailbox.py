"""A mailbox made for the tests: IMAP and SMTP on this machine, in this process, with the standard library alone.

It keeps mails in folders and speaks what the connector asks of a real one. It can be told where to cut the connection or what to
refuse. `only_here` makes a test fail when anything asks for another host.
"""
from __future__ import annotations

import datetime
import email
import email.utils
import imaplib
import re
import smtplib
import socket
import socketserver
import threading
from email.header import decode_header, make_header

from connectors.email import mailbox

ME = "sam@example.invalid"
FOLDERS = {"INBOX": "", "Sent": "\\Sent", "Trash": "\\Trash", "Archive": "\\Archive"}


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = daemon_threads = True


class _Smtp(socketserver.StreamRequestHandler):
    def say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        box, to = self.server.box, []
        self.say("220 here")
        while line := self.rfile.readline().decode().strip():
            word = line.split()[0].upper()
            if word == "EHLO":
                self.say("250-here"), self.say("250 AUTH PLAIN")
            elif word == "AUTH":
                self.say("535 no" if box.cut == "refuses him" else "235 in")
            elif word == "MAIL":
                if box.cut == "before the text":
                    return
                self.say("250 ok")
            elif word == "RCPT":
                to.append(re.search("<(.*)>", line, re.I)[1])
                self.say(box.says or "550 nobody" if box.cut == "refuses who" or to[-1] in box.unknown else "250 ok")
            elif word == "DATA":
                self.say("354 go on")
                text = b""
                while (got := self.rfile.readline()) != b".\r\n":
                    if not got:
                        return
                    text += got
                if box.cut == "refuses the text":
                    self.say(box.says or "554 no")
                    continue
                if box.cut != "loses the text":
                    box.left.append((to, text))
                    if box.keeps_sent:
                        box.put("Sent", text)
                if box.cut in ("after the text", "loses the text"):
                    return
                self.say("250 taken")
            elif word == "QUIT":
                return self.say("221 bye")
            else:
                self.say("250 ok")


class _Imap(socketserver.StreamRequestHandler):
    def say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        box, at, known = self.server.box, "INBOX", False
        self.say("* OK here")
        while line := self.rfile.readline().decode().strip():
            tag, word, *rest = line.split(None, 2)
            word, rest, end = word.upper(), rest[0] if rest else "", "OK done"
            if word == "UID":
                word, _, rest = rest.partition(" ")
                word = "UID " + word.upper()
            mails = box.folders.get(at, {})
            if word in box.drops:                       # the line dies as it is asked for this
                box.drops.remove(word)
                return
            if word in box.refuses or word == "UID EXPUNGE" and "UIDPLUS" not in box.can or word == "UID MOVE" and "MOVE" not in box.can:
                end = "NO not that"
            elif word == "CAPABILITY":                  # a real one says less to who is not in yet
                self.say("* CAPABILITY IMAP4REV1 " + " ".join(box.can * known))
            elif word == "LOGIN":
                known = True
            elif word == "LIST":
                for name, flag in box.special.items():
                    self.say(f'* LIST ({flag}) "/" "{name}"')
            elif word in ("SELECT", "EXAMINE"):
                at = rest.strip('"')
                end = "OK open" if at in box.folders else "NO such folder"
                self.say(f"* {len(box.folders.get(at, ()))} EXISTS")
                self.say(f"* OK [UIDVALIDITY {box.epoch}] numbered")
            elif word == "STATUS":
                name = rest.rsplit(" (", 1)[0].strip('"')
                unseen = sum("\\Seen" not in flags for _, flags in box.folders.get(name, {}).values())
                self.say(f'* STATUS "{name}" (UNSEEN {unseen} UIDVALIDITY {box.epoch})')
            elif word == "UID SEARCH" and not re.search("<.*>", rest):
                if size := re.search(r"\{(\d+)\}$", rest):
                    self.say("+ go on")
                    rest = rest[:size.start()] + '"' + self.rfile.read(int(size[1])).decode() + '"'
                    self.rfile.readline()
                box.asked.append(rest)
                self.say("* SEARCH " + " ".join(str(u) for u, (t, _) in mails.items() if box.matches(rest, u, t, mails)))
            elif word == "UID SEARCH":
                wanted = re.search("<.*>", rest)
                self.say("* SEARCH " + " ".join(str(u) for u, (t, _) in mails.items() if box.id_of(t) == wanted[0]))
            elif word == "FETCH" or word == "UID FETCH" and "FLAGS" in rest:
                which, what = rest.split(" ", 1)
                numbers = list(mails) if word == "UID FETCH" else range(1, len(mails) + 1)
                for n, (uid, (text, flags)) in zip(numbers, list(mails.items())):
                    if n not in box.numbers(which, list(numbers)):
                        continue
                    said = f"UID {uid} FLAGS ({' '.join(sorted(flags))})"
                    if "BODY" not in what:
                        self.say(f"* {n} FETCH ({said})")
                        continue
                    part = text.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                    if "HEADER.FIELDS" in what:
                        part = part.split(b"\r\n\r\n")[0] + b"\r\n\r\n"
                    self.wfile.write(f"* {n} FETCH ({said} BODY[] {{{len(part)}}}\r\n".encode() + part + b")\r\n")
            elif word == "UID FETCH":
                uid = int(rest.split()[0])
                if uid in mails:
                    text = f"Message-ID: {box.id_of(mails[uid][0])}\r\n\r\n"
                    self.say(f"* 1 FETCH (UID {uid} BODY[HEADER.FIELDS (MESSAGE-ID)] {{{len(text)}}}\r\n{text})")
            elif word in ("UID MOVE", "UID COPY"):
                uid, to = rest.split(None, 1)
                if word[4:] == "MOVE" and "MOVE" not in box.can or to.strip('"') not in box.folders:
                    end = "NO cannot"
                else:
                    new = box.put(to.strip('"'), mails[int(uid)][0])
                    if box.says_where and "UIDPLUS" in box.can:
                        end = f"OK [COPYUID {box.epoch} {uid} {new}] done"
                    if word == "UID MOVE":
                        del mails[int(uid)]
            elif word == "UID STORE":
                uid, how, what = rest.split(None, 2)
                if int(uid) in mails:
                    flags = mails[int(uid)][1]
                    (flags.update if how[0] == "+" else flags.difference_update)(what.strip("()").split())
            elif word in ("EXPUNGE", "UID EXPUNGE"):
                for uid in [u for u, (_, flags) in mails.items() if "\\Deleted" in flags and (word == "EXPUNGE" or str(u) == rest)]:
                    del mails[uid]
                if "after " + word in box.drops:        # or once it was done
                    return box.drops.remove("after " + word)
            self.say(f"{tag} {end}")
            if word == "LOGOUT":
                return


class ABox:
    """`cut`: where the sending ends badly, and `says` with what words. `can`: what the mailbox server says it knows. `left`: what went out, `(to, text)`."""

    def __init__(self, folders=FOLDERS, can=("MOVE", "UIDPLUS")):
        self.special, self.can, self.cut, self.says, self.keeps_sent = dict(folders), can, "", "", True
        self.folders = {name: {} for name in folders}
        self.unknown = ()                           # who the server takes no mail for
        self.refuses, self.drops = set(), []        # the words of IMAP it says no to, and those at which the line dies, once each
        self.says_where = True                      # the number a mail has where it was moved to
        self.left, self._uid, self._servers = [], 0, []
        self.epoch, self.asked, self.logins = 7, [], 0          # `epoch`: another one, and every number is of another mail
        self.ports = [self._serve(kind) for kind in (_Imap, _Smtp)]

    def _serve(self, kind) -> int:
        server = _Server(("127.0.0.1", 0), kind)
        server.box = self
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self._servers.append(server)
        return server.server_address[1]

    @staticmethod
    def id_of(text: bytes) -> str:
        return email.message_from_bytes(text)["Message-ID"] or ""

    @staticmethod
    def numbers(which: str, there: list[int]) -> set[int]:
        """The numbers a set names, as a server reads it: `n:*` holds the last one always."""
        out, last = set(), max(there, default=0)
        for one in which.split(","):
            low, _, high = one.partition(":")
            a, b = (last if x == "*" else int(x) for x in (low, high or low))
            out |= set(range(min(a, b), max(a, b) + 1))
        return out & set(there)

    def matches(self, asked: str, uid: int, text: bytes, mails: dict) -> bool:
        msg = email.message_from_bytes(text)
        at = email.utils.parsedate_to_datetime(msg["Date"]).date() if msg["Date"] else None
        day = lambda d: datetime.datetime.strptime(d, "%d-%b-%Y").date()          # noqa: E731
        if m := re.search(r"\bUID (\S+)", asked):
            return uid in self.numbers(m[1], list(mails))
        words = re.search('TEXT "(.*)"', asked)
        plain = " ".join(str(make_header(decode_header(v))) for v in msg.values()) + (msg.get_payload(decode=True) or b"").decode()
        return (not words or words[1].casefold() in plain.casefold()) and (not (m := re.search(r"SINCE (\S+)", asked)) or at >= day(m[1])) \
            and (not (m := re.search(r"BEFORE (\S+)", asked)) or at < day(m[1]))

    def put(self, folder: str, text: bytes) -> int:
        self._uid += 1
        self.folders[folder][self._uid] = (text, set())
        return self._uid

    def ids(self, folder: str) -> list[str]:
        return [self.id_of(text) for text, _ in self.folders[folder].values()]

    def mailbox(self) -> mailbox.Mailbox:
        """The connector's own `Mailbox`, but for TLS: its two connections are the plain ones of this server."""
        imap, smtp = self.ports
        box = self

        class Here(mailbox.Mailbox):
            def _login(self):
                box.logins += 1
                im = imaplib.IMAP4("127.0.0.1", imap)
                im.login(self.address, self.password)
                return im

            def _connect_smtp(self):
                return smtplib.SMTP("127.0.0.1", smtp)
        return Here(ME, "made-up", "imap.example.invalid", 993, "smtp.example.invalid", 587)

    def close(self) -> None:
        for server in self._servers:
            server.shutdown(), server.server_close()


def only_here(monkeypatch) -> None:
    """No connection leaves this machine."""
    connect = socket.socket.connect

    def here(self, address):
        assert not isinstance(address, tuple) or address[0] in ("127.0.0.1", "::1"), f"a test asked for {address}"
        return connect(self, address)
    monkeypatch.setattr(socket.socket, "connect", here)
