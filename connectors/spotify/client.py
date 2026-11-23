"""connectors/spotify/client.py — REST client for the Spotify Web API (V2-041).

Thin SYNCHRONOUS wrapper (httpx) around the endpoints voice playback needs: search for a track and control the
operator's player (play/pause/next/prev/volume/state). Token is resolved by `connectors.spotify.auth` (automatic
refresh). Covers only what we use — not a full SDK.

API notes (all verified against official docs):
  · Controlling playback requires **Premium + an active Spotify Connect device**. Without an active device,
    `PUT /me/player/play` returns **404 NO_ACTIVE_DEVICE** -> the provider resolves it by finding a device and
    passing `device_id` (or asking the operator to open Spotify).
  · Search (`/search`) works with any user token, with no special scope.
"""
from __future__ import annotations

import httpx

from . import auth
from connectors import outcome as _outcome   # every provider call reports what happened (V2-833)

_API = "https://api.spotify.com/v1"


class SpotifyError(Exception):
    def __init__(self, status: int, code: str = "", message: str = ""):
        self.status = status
        self.code = code                     # stable: no_device | premium | restricted | auth | rate_limit | http
        self.message = message
        super().__init__(f"{status} {code}: {message}")


def _headers() -> dict:
    tok = auth.access_token()
    if not tok:
        raise SpotifyError(401, "auth", "sin sesión de Spotify")
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


def _classify(status: int, path: str, body: str) -> str:
    if status == 401:
        return "auth"
    if status == 429:
        return "rate_limit"
    if status == 404 and "/me/player" in path:
        return "no_device"                   # NO_ACTIVE_DEVICE
    if status == 403 and "/me/player" in path:
        # Spotify names a missing Premium in the body (`PREMIUM_REQUIRED`); any other 403 on the player is a
        # restriction of the moment («Restriction violated»: pausing what is already paused, a device that will not
        # take the command) — telling him to buy Premium for that is a lie (measured 2026-11-08).
        return "premium" if "PREMIUM_REQUIRED" in (body or "").upper() else "restricted"
    return "http"


def _request(method: str, path: str, *, params: dict = None, json_body: dict = None, retry_401: bool = True,
             facts=None):
    """Raw request. Returns JSON (or {} on 204). Raises SpotifyError on >=400 (with stable code)."""
    url = _API + path
    params = {k: v for k, v in (params or {}).items() if v is not None}
    json_body = {k: v for k, v in (json_body or {}).items() if v is not None} or None
    try:
        r = _outcome.call("spotify", f"{method} {path}", lambda: httpx.request(method, url, headers=_headers(), params=params,
                                                                                json=json_body, timeout=15),
                          refused=lambda r: r.status_code >= 400,
                          measure=lambda r: {"status": r.status_code, **(facts(r.json()) if facts and r.content else {})})
    except httpx.HTTPError as e:
        raise SpotifyError(0, "http", str(e)[:120])
    if r.status_code == 401 and retry_401:
        auth.access_token()                  # force refresh and retry once
        return _request(method, path, params=params, json_body=json_body, retry_401=False, facts=facts)
    if r.status_code >= 400:
        raise SpotifyError(r.status_code, _classify(r.status_code, path, r.text), r.text[:160])
    if r.status_code == 204 or not r.content:
        return {}
    try:
        return r.json()
    except Exception:
        return {}


# ── search ───────────────────────────────────────────────────────────────────────────────────────────────
def search(query: str, types: str = "track", limit: int = 5) -> dict:
    return _request("GET", "/search", params={"q": query, "type": types, "limit": limit})


# ── devices ──────────────────────────────────────────────────────────────────────────────────────────────
def devices() -> list:   # the report lists each device's type and flags, never its name: why a start missed one
    return (_request("GET", "/me/player/devices", facts=lambda b: {"devices": [str(d.get("type") or "?").lower() + (
        ":active" if d.get("is_active") else "") + (":restricted" if d.get("is_restricted") else "") + (
        "" if d.get("id") else ":no_id") for d in b.get("devices") or []]}) or {}).get("devices", [])


def transfer(device_id: str, play: bool = True) -> dict:
    return _request("PUT", "/me/player", json_body={"device_ids": [device_id], "play": play})


# ── playback ─────────────────────────────────────────────────────────────────────────────────────────────
def play(uris: list = None, context_uri: str = "", device_id: str = "") -> dict:
    body = {}
    if uris:
        body["uris"] = uris
    if context_uri:
        body["context_uri"] = context_uri
    return _request("PUT", "/me/player/play", params={"device_id": device_id or None}, json_body=body or None)


def pause(device_id: str = "") -> dict:
    return _request("PUT", "/me/player/pause", params={"device_id": device_id or None})


def resume(device_id: str = "") -> dict:
    return _request("PUT", "/me/player/play", params={"device_id": device_id or None})


def next_track(device_id: str = "") -> dict:
    return _request("POST", "/me/player/next", params={"device_id": device_id or None})


def previous_track(device_id: str = "") -> dict:
    return _request("POST", "/me/player/previous", params={"device_id": device_id or None})


def set_volume(percent: int, device_id: str = "") -> dict:
    return _request("PUT", "/me/player/volume",
                    params={"volume_percent": max(0, min(100, int(percent))), "device_id": device_id or None})


def seek(position_ms: int, device_id: str = "") -> dict:
    return _request("PUT", "/me/player/seek",
                    params={"position_ms": max(0, int(position_ms)), "device_id": device_id or None})


def playback_state() -> dict:
    # An episode is only described when asked for (V2-861: a list of episodes sounded and the player read «nothing»).
    return _request("GET", "/me/player", params={"additional_types": "track,episode"}) or {}


def add_to_queue(uri: str, device_id: str = "") -> dict:
    """Append one track to the player's queue (V2-795). The Web API can add; it cannot remove, reorder or clear."""
    return _request("POST", "/me/player/queue", params={"uri": uri, "device_id": device_id or None})


# ── play modes and the queue (V2-795) — all under the playback scopes the app already holds ───────────────
def shuffle(state: bool, device_id: str = "") -> dict:
    return _request("PUT", "/me/player/shuffle",
                    params={"state": "true" if state else "false", "device_id": device_id or None})


def repeat(state: str, device_id: str = "") -> dict:
    """`state`: track | context | off (Spotify's own words)."""
    return _request("PUT", "/me/player/repeat", params={"state": state, "device_id": device_id or None})


def queue() -> dict:
    """{currently_playing, queue:[items]} — read-only: the Web API cannot remove, reorder or clear it."""
    return _request("GET", "/me/player/queue") or {}


# ── catalogue (V2-795) — no scope needed beyond a user token ─────────────────────────────────────────────
def artist(artist_id: str) -> dict:
    return _request("GET", f"/artists/{artist_id}") or {}


def artist_top_tracks(artist_id: str) -> list:
    return (_request("GET", f"/artists/{artist_id}/top-tracks", params={"market": "from_token"}) or {}).get(
        "tracks", [])


def artist_albums(artist_id: str, limit: int = 12) -> list:
    return (_request("GET", f"/artists/{artist_id}/albums",
                     params={"include_groups": "album,single", "limit": limit}) or {}).get("items", [])


def album(album_id: str) -> dict:
    return _request("GET", f"/albums/{album_id}") or {}


def playlist(playlist_id: str) -> dict:
    """The playlist's own name/owner/images (its first page of items comes inside, under `tracks` or `items`)."""
    return _request("GET", f"/playlists/{playlist_id}", params={"market": "from_token"}) or {}


def playlist_items(playlist_id: str, limit: int = 50) -> list:
    """The items of ONE playlist — `[{track|item: {...}}]`. The Web API named the path `/tracks` and now also
    `/items`; the second is asked only when the first is refused."""
    params = {"limit": limit, "market": "from_token"}
    try:
        got = _request("GET", f"/playlists/{playlist_id}/tracks", params=params) or {}
    except SpotifyError as e:
        if e.status not in (403, 404, 410):
            raise
        got = _request("GET", f"/playlists/{playlist_id}/items", params=params) or {}
    return got.get("items", [])


def show(show_id: str) -> dict:
    """A podcast (show) with its first page of episodes under `episodes`."""
    return _request("GET", f"/shows/{show_id}", params={"market": "from_token"}) or {}
