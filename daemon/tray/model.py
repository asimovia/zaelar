"""What the tray SHOWS, as plain data — computed from `/health` and nothing else.

Pure on purpose: no GUI library, no network, no disk. Both backends (`macos.py`, `windows.py`) render the same
`View`, and the tests read it on any OS. The tray never owns state: it renders what the daemon reports and calls
the daemon's own functions when the person picks an item.

THE GLYPH (three states; the icon changes shape, not only colour, so it reads in a monochrome menu bar):
    connected  the daemon answers and has nothing pending
    waiting    the daemon answers but is not finished: no folders chosen yet, or the browser is downloading
    error      the daemon does not answer its own `/health`
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .words import say

STATES = ("connected", "waiting", "error")


@dataclass(frozen=True)
class Item:
    id: str
    label: str
    enabled: bool = True
    tooltip: str = ""


@dataclass(frozen=True)
class View:
    state: str
    title: str
    items: list = field(default_factory=list)


def glyph(health: dict | None) -> str:
    if not health or not health.get("ok"):
        return "error"
    browser = health.get("browser") or {}
    if browser.get("state") == "downloading" or not health.get("configured"):
        return "waiting"
    return "connected"


def _status_line(health: dict | None, lang: str = "en") -> str:
    if not health or not health.get("ok"):
        return say("not_running", lang)
    version = health.get("version") or "?"
    browser = health.get("browser") or {}
    if browser.get("state") == "downloading":
        return say("downloading", lang, version=version, pct=int(browser.get("progress") or 0))
    if not health.get("configured"):
        return say("choose_folders", lang, version=version)
    return say("running", lang, version=version)


def _browser_item(health: dict, signin_task: str, lang: str = "en") -> Item:
    browser = health.get("browser") or {}
    state = browser.get("state")
    if state == "ready":
        return Item("signin", say("signin_close" if signin_task else "signin_open", lang))
    if state == "downloading":
        pct = int(browser.get("progress") or 0)
        size = browser.get("size_mb") or 0
        tail = say("download_of", lang, size=f"{size:.0f}") if size else ""
        return Item("download_cancel", say("download_cancel", lang, pct=pct, tail=tail))
    if state == "absent":
        tip = "No Google Chrome on this computer: Zaelar downloads its own browser (about 170 MB)."
        return Item("download_start", say("download_start", lang), True, tip)
    return Item("signin", say("signin_off", lang), False, "This build of Zaelar cannot open browser windows.")


def _update_item(health: dict, lang: str = "en") -> Item:
    """«Check for updates», or — once a verified update is waiting — the item that installs it."""
    update = health.get("update") or {}
    state = update.get("state")
    available = update.get("available") or {}
    if state == "ready" and available:
        return Item("update_install", say("update_install", lang, version=available.get("version"),
                                          build=available.get("build")))
    if state == "downloading":
        return Item("updates", say("update_downloading", lang), False)
    return Item("updates", say("updates", lang))


#: Shown as the tunnel item's tooltip: switching it on from the menu IS his consent, so the menu says what it means.
EGRESS_CONSENT = ("With the tunnel on, your cloud agent browses the web through this computer, so websites see your "
                  "own connection and your IP is associated with that traffic.")


def _egress_item(egress: dict | None, lang: str = "en") -> Item:
    """The outbound tunnel (V2-836): «on» or «off» as the daemon's own config says, connected or not."""
    if egress is None:
        return Item("egress", say("egress_na", lang), False, "Not available in this build.")
    if not egress.get("enabled"):
        return Item("egress", say("egress_off", lang), True, EGRESS_CONSENT)
    return Item("egress", say("egress_carrying" if egress.get("connected") else "egress_on", lang), True,
                "Click to switch it off.")


def view(health: dict | None, app_target: dict | None, signin_task: str = "", egress: dict | None = None,
         relay: dict | None = None, lang: str = "en") -> View:
    """The whole menu for one `/health` reading. `app_target` is `app_window.target()`'s answer; `egress` is the
    tunnel's switch and state (`{enabled, connected}`), read in-process; `relay` is `{available, paired}` — with a
    relay to pair with, «Connect to my agent…» comes first: it is the step the install wizard points at (INI-056 I-08),
    and it stays after pairing, because a new code is how this computer is paired again."""
    state = glyph(health)
    items = [Item("status", _status_line(health, lang), False)]
    if state == "error":
        items.append(Item("quit", say("quit", lang)))
        return View(state, items[0].label, items)
    target = app_target or {"enabled": False, "reason": ""}
    if relay and relay.get("available"):
        items.append(Item("pair", say("pair", lang)))
    items += [
        Item("open", say("open", lang), bool(target.get("enabled")), str(target.get("reason") or "")),
        Item("folders", say("folders", lang)),
        _browser_item(health, signin_task, lang),
        _egress_item(egress, lang),
        _update_item(health, lang),
        Item("quit", say("quit", lang)),
    ]
    return View(state, items[0].label, items)
