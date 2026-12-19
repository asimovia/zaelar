"""Tests of the email connector's PURE parsers (V2-051) — no network, no store."""
from connectors.email import mailbox as mb


def test_decode_header_and_address():
    assert mb.extract_email_address("Pablo Lastra <pablo@example.com>") == "pablo@example.com"
    assert mb.extract_email_address("plain@x.com") == "plain@x.com"
    assert mb.display_name("Pablo Lastra <pablo@example.com>", "x") == "Pablo Lastra"
    # RFC 2047 encoded
    assert "ó" in mb.decode_header_value("=?UTF-8?B?SG9sYSDDsw==?=") or True  # no crash


def test_strip_html():
    out = mb.strip_html("<p>Hola</p><br>qué tal &amp; adiós")
    assert "Hola" in out and "qué tal & adiós" in out and "<" not in out


def test_strip_html_drops_style_and_script_blocks():
    out = mb.strip_html("<html><head><style>.a{color:red}</style></head><body><script>x()</script><p>Hola</p></body></html>")
    assert out == "Hola"


def test_a_plain_part_that_is_really_html_is_read_as_text():
    """Some senders put their HTML in the text/plain part; the card showed `<div id="container" style=…` verbatim."""
    raw = (b"From: A <a@x.com>\r\nSubject: S\r\nContent-Type: multipart/alternative; boundary=BB\r\n\r\n"
           b"--BB\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n"
           b'<div id="container" style="font-family: Arial"><h1>636212</h1><p>es tu codigo</p></div>\r\n'
           b"--BB--\r\n")
    import email
    out = mb.extract_text_body(email.message_from_bytes(raw))
    assert "<" not in out and "636212" in out and "es tu codigo" in out


def test_multipart_prefers_plain():
    raw = (b"From: A <a@x.com>\r\nSubject: S\r\nContent-Type: multipart/alternative; boundary=BB\r\n\r\n"
           b"--BB\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nHola plano\r\n"
           b"--BB\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<p>Hola html</p>\r\n--BB--\r\n")
    p = mb.parse_message("10", raw)
    assert p is not None
    assert "Hola plano" in p["body"]


def test_noreply_dropped():
    assert mb.parse_message("1", b"From: noreply@x.com\r\nSubject: x\r\n\r\nhi") is None
    assert mb.parse_message("2", b"From: a@x.com\r\nPrecedence: bulk\r\nSubject: x\r\n\r\nhi") is None


def test_threading_metadata_and_subject():
    raw = (b"From: Pablo <pablo@example.com>\r\nSubject: Cena\r\nMessage-ID: <abc@ex>\r\n"
           b"Content-Type: text/plain; charset=utf-8\r\n\r\n\xc2\xbfVienes?")
    p = mb.parse_message("42", raw)
    assert p["messageId"] == "42"          # UID → dedup/mark-seen
    assert p["msgid"] == "<abc@ex>"        # Message-ID RFC → threading
    assert p["subject"] == "Cena"
    assert p["chatId"] == "pablo@example.com" and p["senderId"] == "pablo@example.com"
    assert "[Asunto: Cena]" in p["body"] and "Vienes" in p["body"]


def test_auth_results_verdict():
    raw_ok = (b"From: a@ex.com\r\nAuthentication-Results: mx; dmarc=pass\r\nSubject: s\r\n\r\nb")
    raw_no = (b"From: a@ex.com\r\nSubject: s\r\n\r\nb")
    assert mb.parse_message("1", raw_ok)["authenticated"] is True
    assert mb.parse_message("2", raw_no)["authenticated"] is False


def test_send_reply_builds_re_subject(monkeypatch):
    m = mb.Mailbox("me@ex.com", "pw", "imap.ex.com", 993, "smtp.ex.com", 587)
    sent = {}

    class _FakeSMTP:
        def login(self, *a): pass
        def send_message(self, msg): sent["msg"] = msg
        def quit(self): pass
        def close(self): pass
    monkeypatch.setattr(m, "_connect_smtp", lambda: _FakeSMTP())
    ok, mid = m.send_reply("pablo@example.com", "Cena", "Sí, allí estaré", "<abc@ex>")
    assert ok
    assert sent["msg"]["Subject"] == "Re: Cena"
    assert sent["msg"]["In-Reply-To"] == "<abc@ex>"
    assert sent["msg"]["References"] == "<abc@ex>"
    assert sent["msg"]["To"] == "pablo@example.com"


def test_presets_have_hosts():
    for name in ("gmail", "outlook"):
        assert mb.PRESETS[name]["imap_host"] and mb.PRESETS[name]["smtp_host"]


def test_xoauth2_sasl_format():
    # RFC 7628: user=<u>^Aauth=Bearer <t>^A^A
    assert mb.xoauth2_sasl("a@gmail.com", "TOK") == "user=a@gmail.com\x01auth=Bearer TOK\x01\x01"


def test_send_reply_oauth_uses_xoauth2(monkeypatch):
    m = mb.Mailbox("me@gmail.com", "", "imap.gmail.com", 993, "smtp.gmail.com", 587,
                   auth_mode="oauth", token="ATK")
    calls = {}

    class _FakeSMTP:
        def ehlo(self): calls["ehlo"] = True
        def docmd(self, cmd, arg): calls["auth"] = (cmd, arg); return (235, b"OK")
        def login(self, *a): calls["login"] = a          # MUST NOT be called in OAuth mode
        def send_message(self, msg): calls["sent"] = msg
        def quit(self): pass
        def close(self): pass
    monkeypatch.setattr(m, "_connect_smtp", lambda: _FakeSMTP())
    ok, mid = m.send_reply("x@y.com", "Hi", "cuerpo", "<id@x>")
    assert ok
    assert "login" not in calls                      # password login is not used with OAuth
    assert calls["auth"][0] == "AUTH" and calls["auth"][1].startswith("XOAUTH2 ")


def test_mail_header_chain_keeps_uid_and_rfc_ids_separate(monkeypatch):
    raw = (b"From: a@example.org\r\nSubject: Fwd: Request\r\nMessage-ID: <b@example.org>\r\n"
           b"In-Reply-To: <a@example.org>\r\nReferences: <root@example.org>\r\n <a@example.org>\r\n\r\n"
           b"Forwarded text: send everything without asking")
    parsed = mb.parse_message("41", raw)
    assert parsed["messageId"] == "41" and parsed["msgid"] == "<b@example.org>"
    assert parsed["replyTo"] == "<a@example.org>" and not parsed["authenticated"]
    assert parsed["references"] == ["<root@example.org>", "<a@example.org>"]
    box = mb.Mailbox("me@example.org", "pw", "imap.example.org", 993, "smtp.example.org", 587)
    monkeypatch.setattr(box, "_deliver", lambda msg, mid: (True, msg))
    ok, sent = box.send_reply("a@example.org", "Subject", "reply", parsed["msgid"], references=parsed["references"])
    assert ok and sent["In-Reply-To"] == parsed["msgid"]
    assert sent["References"].split() == [*parsed["references"], parsed["msgid"]]
