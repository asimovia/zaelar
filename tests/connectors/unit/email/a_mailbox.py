"""A mailbox made for the tests: IMAP and SMTP on this machine, in this process, with the standard library alone.

It keeps mails in folders and speaks what the connector asks of a real one. It can be told where to cut the connection or what to
refuse. `only_here` makes a test fail when anything asks for another host.
"""
from __future__ import annotations

import email
import imaplib
import re
import smtplib
import socket
import socketserver
import threading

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
        box, at = self.server.box, "INBOX"
        self.say("* OK here")
        while line := self.rfile.readline().decode().strip():
            tag, word, *rest = line.split(None, 2)
            word, rest, end = word.upper(), rest[0] if rest else "", "OK done"
            if word == "UID":
                word, _, rest = rest.partition(" ")
                word = "UID " + word.upper()
            mails = box.folders.get(at, {})
            if word == "CAPABILITY":
                self.say("* CAPABILITY IMAP4REV1 " + " ".join(box.can))
            elif word == "LIST":
                for name, flag in box.special.items():
                    self.say(f'* LIST ({flag}) "/" "{name}"')
            elif word in ("SELECT", "EXAMINE"):
                at = rest.strip('"')
                end = "OK open" if at in box.folders else "NO such folder"
                self.say(f"* {len(box.folders.get(at, ()))} EXISTS")
            elif word == "UID SEARCH":
                wanted = re.search("<.*>", rest)
                self.say("* SEARCH " + " ".join(str(u) for u, (t, _) in mails.items() if wanted and box.id_of(t) == wanted[0]))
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
                    box.put(to.strip('"'), mails[int(uid)][0])
                    if word == "UID MOVE":
                        del mails[int(uid)]
            elif word == "UID STORE":
                mails[int(rest.split()[0])][1].add("\\Deleted")
            elif word in ("EXPUNGE", "UID EXPUNGE"):
                for uid in [u for u, (_, flags) in mails.items() if "\\Deleted" in flags and (word == "EXPUNGE" or str(u) == rest)]:
                    del mails[uid]
            self.say(f"{tag} {end}")
            if word == "LOGOUT":
                return


class ABox:
    """`cut`: where the sending ends badly, and `says` with what words. `can`: what the mailbox server says it knows. `left`: what went out, `(to, text)`."""

    def __init__(self, folders=FOLDERS, can=("MOVE", "UIDPLUS")):
        self.special, self.can, self.cut, self.says, self.keeps_sent = dict(folders), can, "", "", True
        self.folders = {name: {} for name in folders}
        self.unknown = ()                           # who the server takes no mail for
        self.left, self._uid, self._servers = [], 0, []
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

    def put(self, folder: str, text: bytes) -> int:
        self._uid += 1
        self.folders[folder][self._uid] = (text, set())
        return self._uid

    def ids(self, folder: str) -> list[str]:
        return [self.id_of(text) for text, _ in self.folders[folder].values()]

    def mailbox(self) -> mailbox.Mailbox:
        """The connector's own `Mailbox`, but for TLS: its two connections are the plain ones of this server."""
        imap, smtp = self.ports

        class Here(mailbox.Mailbox):
            def _login(self):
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
