"""The receiving server's Authentication-Results is read whatever its shape: with an authserv-id first (Gmail) or
without one (Exchange Online, whose first clause is already a verdict). A pass that aligns with From: authenticates;
a pass for another domain, a fail or no stamp does not."""
from email import message_from_bytes

from connectors.email.headers import verify_sender_authentication

GMAIL = (
    "mx.google.com;\r\n"
    "       dkim=pass header.i=@ex.com header.s=s1 header.b=AbCd;\r\n"
    "       spf=pass (google.com: domain of bounce@mail.ex.com designates 192.0.2.10 as permitted sender)"
    " smtp.mailfrom=bounce@mail.ex.com;\r\n"
    "       dmarc=pass (p=REJECT sp=REJECT dis=NONE) header.from=ex.com")
OUTLOOK_SPF_ONLY = (
    "spf=pass (sender IP is 192.0.2.20)\r\n smtp.mailfrom=ex.com; dkim=none (message not signed)\r\n"
    " header.d=none;dmarc=none action=none header.from=ex.com;compauth=pass reason=102")
OUTLOOK_OTHER_DOMAIN = (
    "spf=pass (sender IP is 192.0.2.20)\r\n smtp.mailfrom=other.org; dkim=none (message not signed)\r\n"
    " header.d=none;dmarc=none action=none header.from=ex.com;compauth=fail reason=001")


def _mail(stamp: str | None) -> object:
    head = f"Authentication-Results: {stamp}\r\n" if stamp else ""
    return message_from_bytes((head + "From: Ana <ana@ex.com>\r\nSubject: s\r\n\r\nbody").encode())


def test_gmail_stamp_with_its_authserv_id_authenticates():
    assert verify_sender_authentication(_mail(GMAIL), "ana@ex.com")[0] is True


def test_an_exchange_stamp_that_only_passes_spf_authenticates():
    ok, reason = verify_sender_authentication(_mail(OUTLOOK_SPF_ONLY), "ana@ex.com")
    assert ok is True and "SPF" in reason


def test_a_pass_for_another_domain_does_not():
    assert verify_sender_authentication(_mail(OUTLOOK_OTHER_DOMAIN), "ana@ex.com")[0] is False


def test_no_stamp_does_not():
    assert verify_sender_authentication(_mail(None), "ana@ex.com")[0] is False
