"""connectors/music/placement.py — where the sound goes, and what is really sounding (V2-812).

The asking screen identifies where playback belongs. The placement record names the provider
and device for controls. Providers resolve nearby devices and confirm actual playback.
A confirmed placement replaces local audio only if a newer start has not taken its turn.
"""
from __future__ import annotations

import logging
import time
import unicodedata

logger = logging.getLogger("zaelar.music")

_WID = "musica"
_KEY = "source"


def asking_screen() -> str:
    """The device id of the screen this request came from, or "" when nothing says (no turn, no voice holder)."""
    try:
        from voice import screens
        return screens.current() or ""
    except Exception as e:  # noqa: BLE001 — no screen registry is «unknown», never a failure
        logger.debug(f"music.placement: screen unreadable: {e!r}")
        return ""


def screen_kind(dev: str) -> str:
    """`phone` | `computer` | "" — the kind of screen a device id names (`voice.screens.surface`)."""
    try:
        from voice import screens
        return screens.surface(dev) if dev else ""
    except Exception as _e:  # noqa: BLE001
        logger.debug("screen_kind: degraded, carrying on without it: %s", _e)
        return ""


def norm(q: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", q or "") if not unicodedata.combining(c))
    return " ".join(s.lower().split())


def recorded() -> dict:
    """The last start: {provider, device_id, device, screen, query, at}. {} when nothing was started."""
    try:
        from widgets import store
        rec = (store.load(_WID, {}) or {}).get(_KEY)
        return dict(rec) if isinstance(rec, dict) else {}
    except Exception as _e:  # noqa: BLE001
        logger.debug("recorded: degraded, carrying on without it: %s", _e)
        return {}


def control_local(*, paused=None, muted=None) -> bool:
    """Only pause and mute belong to the file. Numeric volume belongs to the device."""
    from widgets import store
    with store.mutating(_WID):
        # A failed read returns the default. Only a genuinely absent store permits fallback.
        missing = object()
        db = store.load(_WID, {"local": missing})
        if db.get("local") is missing:
            if not store.state_absent(_WID):
                raise ValueError("Unreadable playback source")
            return False
        local = db.get("local") or {}
        if not local.get("src"):
            return False
        key, value = ("paused", paused) if paused is not None else ("muted", muted)
        if value is not None and bool(local.get(key)) != value:
            local[key] = value
            store.save(_WID, db)
        return True


def stop_local(db: dict) -> None:
    if db.get("local"):
        db.setdefault("local_seq", db["local"].get("seq", 0))
        db["local"] = {}


def record(provider: str, *, device_id: str = "", device: str = "", screen: str = "", query: str = "") -> None:
    """Write what was just started, and where. Read-modify-write under the card's own lock, so it never erases the
    in-page player's block written a moment before."""
    try:
        from widgets import store
        with store.mutating(_WID):
            db = store.load(_WID, {}) or {}
            from . import superseded
            if superseded():
                return
            stop_local(db)
            # `live`: this is OUR session until he lets it go (`release`) — what the card keeps showing, locked,
            # when somebody else takes the account's playback on another device (operator, 2026-11-08).
            db[_KEY] = {"provider": provider, "device_id": device_id, "device": device, "screen": screen,
                        "query": query, "at": int(time.time()), "live": True}
            store.save(_WID, db)
    except Exception as e:  # noqa: BLE001 — a lost record degrades to the old choice, never breaks playback
        logger.warning(f"music.placement: record not written: {e!r}")


_APP = "app_missing"


def note_app(provider: str, kind: str, found: bool) -> None:
    """Whether a provider that plays in its own app found that app on the asking screen's kind of device. Kept so
    the connector says what is missing — «Spotify is connected, but no Spotify app is open on the phone» — instead
    of the music quietly coming from another source. Cleared the next time the app is found."""
    try:
        from widgets import store
        with store.mutating(_WID):
            db = store.load(_WID, {}) or {}
            missing = dict(db.get(_APP) or {})
            key = f"{provider}:{kind}"
            if found:
                if key not in missing:
                    return
                missing.pop(key, None)
            else:
                missing[key] = int(time.time())
            db[_APP] = missing
            store.save(_WID, db)
    except Exception as e:  # noqa: BLE001 — a lost flag only hides a hint, never breaks playback
        logger.warning(f"music.placement: app flag not written: {e!r}")


def app_missing(provider: str) -> list:
    """The kinds of screen (`phone`, `computer`) where `provider`'s own app was last looked for and not found."""
    try:
        from widgets import store
        missing = (store.load(_WID, {}) or {}).get(_APP) or {}
    except Exception as _e:  # noqa: BLE001
        logger.debug("app_missing: degraded, carrying on without it: %s", _e)
        return []
    return sorted(k.split(":", 1)[1] for k in missing if k.startswith(provider + ":"))


def release() -> None:
    """He lets the account's playback go: our session is over, the card goes blank while it plays elsewhere, and a
    held start is dropped."""
    try:
        from widgets import store
        with store.mutating(_WID):
            db = store.load(_WID, {}) or {}
            if isinstance(db.get(_KEY), dict):
                db[_KEY] = {**db[_KEY], "live": False}
            db.pop(_HELD, None)
            store.save(_WID, db)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"music.placement: release not written: {e!r}")


_HELD = "held_start"
_HELD_TTL_S = 600


def hold(replay: dict) -> None:
    """Keep the start that was held because the account sounds on somebody else's device, so `take_over` can run it
    if he chooses to. One at a time — a newer held start replaces the older one."""
    try:
        from widgets import store
        with store.mutating(_WID):
            db = store.load(_WID, {}) or {}
            db[_HELD] = {**(replay or {}), "at": int(time.time())}
            store.save(_WID, db)
    except Exception as e:  # noqa: BLE001 — a lost hold only means «take over» moves what sounds instead
        logger.warning(f"music.placement: held start not written: {e!r}")


def held() -> dict:
    """The held start, while it is recent; {} otherwise."""
    try:
        from widgets import store
        h = (store.load(_WID, {}) or {}).get(_HELD) or {}
    except Exception as _e:  # noqa: BLE001
        logger.debug("held: degraded, carrying on without it: %s", _e)
        return {}
    return dict(h) if isinstance(h, dict) and time.time() - int(h.get("at") or 0) < _HELD_TTL_S else {}


def clear_held() -> None:
    try:
        from widgets import store
        with store.mutating(_WID):
            db = store.load(_WID, {}) or {}
            if db.pop(_HELD, None) is not None:
                store.save(_WID, db)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"music.placement: held start not cleared: {e!r}")
