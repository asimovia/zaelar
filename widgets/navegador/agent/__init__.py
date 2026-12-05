"""How the browser tells a sign-in page: a known login URL, or a password field with login wording. Read by the owner's
login flow (`owner_login/`). Nothing here drives the page: work of several steps on the web is a worker's task.
"""
import re
from urllib.parse import urlsplit

# LOGIN WALL: detected deterministically so credentials are never invented; the owner opens the REAL window for the
# operator (the session persists in the profile).
_LOGIN_URL_RE = re.compile(
    r"(accounts\.google\.[^/]+/.*(signin|login)|/login(\b|[/?])|/signin(\b|[/?])|/sign-in(\b|[/?])|"
    r"/auth/(login|signin)|/sso/|/session/new|/uas/login|/checkpoint/|login\.(microsoftonline|yahoo|live)\.com|"
    r"appleid\.apple\.com|/oauth/authorize|wallapop\.[^/]+/login)", re.I)
_LOGIN_DOM_RE = re.compile(r'(type="password"|"password"|contrase[nñ]a|\biniciar sesi[oó]n\b|\bsign in\b|\blog ?in\b)',
                           re.I)


def _login_site(url: str) -> str:
    """Readable login site name (host without www) for asking the operator to sign in there."""
    try:
        host = (urlsplit(url).hostname or "").lower()
        return host[4:] if host.startswith("www.") else host or url
    except Exception:
        return url or "el sitio"


def _looks_like_login(url: str, elements: str) -> bool:
    """True if the CURRENT page is a login wall. Known login URL (reliable) OR a password field in the snapshot with
    login wording. A simple sign-in button on a landing page is NOT enough because there is no password field, which
    avoids false positives on YouTube/Wallapop home pages."""
    u = (url or "").lower()
    if _LOGIN_URL_RE.search(u):
        return True
    el = (elements or "")
    return ('password' in el.lower() or 'contrase' in el.lower()) and bool(_LOGIN_DOM_RE.search(el))
