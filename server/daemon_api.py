"""server/daemon_api.py — the engine's view of the Zaelar Local Daemon (V2-575 · P1).

WHY THE ENGINE PROXIES INSTEAD OF THE BROWSER CALLING 45817 DIRECTLY. Three problems disappear at once. The
page is served over https on a cloud account and the daemon speaks plain http, so a direct call is
mixed-content and the browser refuses it. A direct call is cross-origin, so it needs CORS headers the daemon
must never send — its whole browser defence is that it answers no page, ever (`daemon/security/guards.py`).
And the daemon's bearer token would have to reach JavaScript to be sent, which would put a credential that
reads the user's documents into a place any injected script can read. The engine already holds the token on
the server side, and it is the only thing that ever talks to 45817.

⚠️ WHAT THIS ROUTER DELIBERATELY DOES NOT EXPOSE: `files.list`, `files.read`, `files.search`. The browser has
no use for them — the UI shows which folders are granted, not what is inside them — and proxying them would
hand every page that can reach the engine exactly the capability the daemon spends five guards refusing. The
agent reads files SERVER-SIDE, in-process, never over this surface. Adding a file route here would undo
`zaelar-daemon-security.md` §3.1 through the engine's own front door.

SAME-ORIGIN IS ENFORCED HERE TOO, for the same reason. Without CORS a hostile page cannot READ our answer, but
it can still FIRE a `POST` it never reads — and `grant` is a state change, so a blind cross-site POST could add
a folder to the allowlist and the user would never see the request. `_same_origin()` is the guard; it is not
the daemon's (that one refuses every browser, and this surface's legitimate caller IS a browser) but the
narrower question a proxy can ask: is this page ours?

A CLOUD ENGINE CANNOT REACH THE DAEMON AT ALL, and says so rather than pretending. The daemon runs on the
user's computer; the cloud engine runs in a container somewhere else, and the path between them is the relay
(P3), which does not exist. So on a cloud account this router answers `reachable: false, local: false` and the
useful thing it still has is the DOWNLOAD — which is precisely the case the operator asked for: somebody
working against the cloud agent needs the installer, and the icon is where they get it.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from .daemon_downloads import (  # noqa: F401 — moved, imported back under their names
    _ASSETS, _BOOTSTRAP, _downloads, _guess_platform)

router = APIRouter()

# Kept in sync with `daemon/__init__.py` by a test, and duplicated rather than imported for the same reason the
# daemon never imports the engine: these two halves must stay able to run without each other.
_DEFAULT_PORT = 45817
_TIMEOUT_S = 4.0


# ── where the daemon is, without creating anything ────────────────────────────────────────────────────────

def _state_dir() -> Path:
    """`config/daemon/` under the workspace — the same rule `daemon/paths.py` uses, resolved here WITHOUT
    calling it. `paths.state_dir()` creates the directory and `config.load()` would mint a token into it, and an
    engine that has no daemon must not leave a credential file lying around on a cloud Volume just because
    somebody opened the status icon."""
    try:
        from nucleo import workspace
        root = Path(workspace.root())
    except Exception:       # noqa: BLE001 — the engine's own workspace module is not this router's business
        root = Path(os.getenv("ZAELAR_WORKSPACE") or Path(__file__).resolve().parent.parent)
    return root / "config" / "daemon"


def _daemon_config() -> dict:
    """What `daemon.json` says, or `{}` when there is none. Missing is the NORMAL case (nobody has installed
    it), so it is not an error and never logged as one."""
    try:
        data = json.loads((_state_dir() / "daemon.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:       # noqa: BLE001 — absent, unreadable or corrupt all mean the same thing here
        return {}


def _is_cloud() -> bool:
    try:
        from nucleo.energy import account as cloud_account
        return bool(cloud_account.is_cloud_account())
    except Exception:       # noqa: BLE001
        return False


def _port(cfg: dict) -> int:
    try:
        port = int(cfg.get("port") or _DEFAULT_PORT)
    except (TypeError, ValueError):
        return _DEFAULT_PORT
    return port if 1 <= port <= 65535 else _DEFAULT_PORT


async def _call(cfg: dict, path: str, payload: dict | None = None, *, timeout: float = _TIMEOUT_S) -> tuple[int, dict]:
    """One request to the daemon. Returns `(status, body)`; `(0, {})` when it could not be reached at all, which
    is what "not installed" and "not running" both look like from here and neither is an error."""
    port = _port(cfg)
    token = str(cfg.get("token") or "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = f"http://127.0.0.1:{port}{path}"
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            if payload is None:
                response = await client.get(url, headers=headers)
            else:
                response = await client.post(url, headers=headers, json=payload)
        try:
            body = response.json()
        except Exception:   # noqa: BLE001
            body = {}
        return response.status_code, body if isinstance(body, dict) else {}
    except Exception:       # noqa: BLE001 — refused, timed out, no daemon: all "not reachable"
        return 0, {}


# ── the guard ─────────────────────────────────────────────────────────────────────────────────────────────

def _same_origin(request: Request) -> bool:
    """Our own page, or something that is not a browser at all.

    `Sec-Fetch-Site` is the direct answer when the browser sends it. `Origin` is the fallback, compared against
    the `Host` the request arrived on rather than a configured hostname — the engine is reached as
    `localhost:43917`, as `127.0.0.1:43917`, and as whatever a cloud account resolves to, and a guard that
    only knew one of those would lock the user out of their own interface, which is the failure direction that
    never shows up in a leak test."""
    site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if site and site not in ("same-origin", "none"):
        return False
    origin = (request.headers.get("origin") or "").strip()
    if origin:
        host = (request.headers.get("host") or "").strip().lower()
        return bool(host) and urlsplit(origin).netloc.lower() == host
    return True


_CROSS_SITE = JSONResponse({"ok": False, "error": "cross_origin"}, status_code=403)


def _on_this_machine(request: Request) -> bool:
    """Is the caller on the computer the daemon runs on? (V2-575 P1)

    `server/api_guard.py` already holds every `/api/*` to a loopback peer — EXCEPT a caller presenting
    `ZAELAR_API_TOKEN`, the door for an operator who opened his engine to his network on purpose. That door is right
    for reading his agent from another device and wrong for THESE routes: granting a folder, opening the folder dialog
    and starting a process all act on this desktop, and a phone on the same network is not sitting at it. So the
    daemon's routes ask the narrower question themselves, whatever the token says. Starlette's in-process TestClient
    (peer `testclient`) cannot come off a socket and counts as local, as it does in the API guard."""
    import ipaddress
    peer = (request.client.host if request.client else "") or ""
    if peer == "testclient":
        return True
    try:
        return ipaddress.ip_address(peer).is_loopback
    except ValueError:
        return False


_NOT_LOCAL = JSONResponse({"ok": False, "error": "not_on_this_computer"}, status_code=403)


def _refused(request: Request) -> JSONResponse | None:
    """The two guards every acting route passes: our own page, and a caller on this computer."""
    if not _same_origin(request):
        return _CROSS_SITE
    if not _on_this_machine(request):
        return _NOT_LOCAL
    return None


# ── downloads ─────────────────────────────────────────────────────────────────────────────────────────────

def _daemon_version() -> str:
    """The version this engine's source tree carries, read from `daemon/__init__.py` WITHOUT importing it. It
    names the release tag the download links point at, so it has to be readable on a cloud engine where the
    daemon package may not even be on the path."""
    try:
        text = (Path(__file__).resolve().parent.parent / "daemon" / "__init__.py").read_text(encoding="utf-8")
        for line in text.splitlines():
            if line.startswith("VERSION"):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception:       # noqa: BLE001
        pass
    return ""


# ── routes ────────────────────────────────────────────────────────────────────────────────────────────────

@router.get("/api/daemon/status")
async def daemon_status(request: Request):
    """Everything the icon and the wizard need, in one call — deliberately, because the icon polls it and a
    second round trip per poll buys nothing.

    `state` is the icon's colour and is computed HERE rather than in JavaScript: "running but the user has
    chosen no folders" is a warning and "running with folders" is fine, and that judgement should not live in
    two places where one can drift."""
    cfg = _daemon_config()
    cloud = _is_cloud()
    version = _daemon_version()
    payload: dict = {
        "ok": True,
        "local": not cloud,
        "installed": bool(cfg),
        "reachable": False,
        "running": False,
        "configured": False,
        "version": "",
        "expected_version": version,
        "outdated": False,
        "capabilities": [],
        "roots": [],
        "candidates": [],
        "port": _port(cfg),
        "platform": _guess_platform(request),
        "downloads": _downloads(version),
        "relay": dict(_RELAY_OFF),
        "egress": dict(_EGRESS_OFF),
    }
    # A cloud engine is not on the user's machine, so probing 127.0.0.1 would either time out or — worse —
    # reach a daemon belonging to whoever else is on that host. It does not probe at all.
    if cloud:
        payload["state"] = "remote"
        payload["relay"] = await _relay_status()
        payload["egress"] = _egress_remote(payload["relay"])
        return JSONResponse(payload)
    # ⚠️ NO CONFIG MEANS NO DAEMON OF OURS, and the probe is skipped rather than attempted. `/health` is the one
    # route that answers without a token, so probing anyway would report `reachable: true` on the strength of a
    # daemon this engine cannot authenticate to — a green icon over a surface where every real call 401s, which
    # is worse than a grey one. A daemon that has actually run always wrote `daemon.json` (it mints its token at
    # boot), so requiring it locks nobody out.
    if not cfg.get("token"):
        payload["state"] = "off"
        return JSONResponse(payload)
    status, health = await _call(cfg, "/health")
    if status == 200 and health.get("ok"):
        payload.update({
            "reachable": True, "running": True,
            "version": str(health.get("version") or ""),
            "configured": bool(health.get("configured")),
            "capabilities": list(health.get("capabilities") or []),
        })
        payload["outdated"] = bool(version and payload["version"] and payload["version"] != version)
        # GET, not POST: `/permissions` is a read in the daemon's table and a POST there is a 405.
        pstatus, perms = await _call(cfg, "/permissions")
        # Which folders he granted is his desktop's business: a caller off this computer learns THAT it is
        # connected, never the paths.
        if pstatus == 200 and perms.get("ok") and _on_this_machine(request):
            payload["roots"] = list(perms.get("roots") or [])
            payload["candidates"] = list(perms.get("candidates") or [])
        has_roots = bool(perms.get("roots")) if (pstatus == 200 and perms.get("ok")) else False
        payload["egress"] = await _egress_local(cfg)
        payload["state"] = "warn" if (payload["outdated"] or not has_roots) else "ok"
    else:
        payload["state"] = "off"
    return JSONResponse(payload)


def _files_off():
    """V2-875 — the person's `privacy.files` switch is the master key above the daemon's folder grants: off, no folder
    can be added (revoking always works)."""
    from config import privacy
    return None if privacy.files() else JSONResponse({"ok": False, "reason": "files_off"}, status_code=403)


@router.post("/api/daemon/permissions/grant")
async def daemon_grant(request: Request, body: dict = Body(default={})):
    if (refusal := _refused(request) or _files_off()) is not None:   # V2-875: the person's «read files» switch
        return refusal
    return await _permissions(request, "/permissions/grant", body)


@router.post("/api/daemon/permissions/revoke")
async def daemon_revoke(request: Request, body: dict = Body(default={})):
    if (refusal := _refused(request)) is not None:
        return refusal
    return await _permissions(request, "/permissions/revoke", body)


@router.post("/api/daemon/permissions/pick")
async def daemon_pick(request: Request, body: dict = Body(default={})):
    """The system's folder dialog, opened by the daemon on this desktop; what the person picks is granted through
    the daemon's own boundary. The wait is the person browsing, so the timeout is theirs, not a network one."""
    if (refusal := _refused(request) or _files_off()) is not None:   # V2-875: the person's «read files» switch
        return refusal
    return await _permissions(request, "/permissions/pick", body, timeout=_PICK_TIMEOUT_S)


_PICK_TIMEOUT_S = 320.0          # the daemon's own dialog bound (`daemon.fs.picker.TIMEOUT_S`) plus slack
_START_COOLDOWN_S = 20.0
_last_start = [0.0]


@router.post("/api/daemon/start")
async def daemon_start(request: Request):
    """«Conectar»: start the daemon this engine carries, as the launcher does (`python -m daemon`, its log in
    `.meshkore/logs/daemon.log`). Local only — a cloud engine has no desktop to start it on. A daemon already
    answering is left alone, and a second click inside the cooldown does not start a second one on the same port."""
    import subprocess
    import time
    if (refusal := _refused(request)) is not None:
        return refusal
    if _is_cloud():
        return JSONResponse({"ok": False, "error": "no_daemon_from_cloud"}, status_code=409)
    cfg = _daemon_config()
    if cfg.get("token"):
        status, health = await _call(cfg, "/health")
        if status == 200 and health.get("ok"):
            return JSONResponse({"ok": True, "started": False})
    if time.time() - _last_start[0] < _START_COOLDOWN_S:
        return JSONResponse({"ok": True, "started": False, "starting": True})
    root = Path(__file__).resolve().parent.parent
    from nucleo import workspace as _workspace
    logs = _workspace.logs_dir()
    try:
        logs.mkdir(parents=True, exist_ok=True)
        log = open(logs / "daemon.log", "ab", buffering=0)   # noqa: SIM115 — handed to the child, which keeps it
        kwargs: dict = {"cwd": str(root), "stdout": log, "stderr": subprocess.STDOUT}
        if sys.platform.startswith("win"):
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True              # outlives an engine restart, like the launcher's
        subprocess.Popen([sys.executable, "-m", "daemon"], **kwargs)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": "start_failed", "message": str(e)[:200]}, status_code=500)
    _last_start[0] = time.time()
    return JSONResponse({"ok": True, "started": True})


def _relay_link():
    """The engine's relay transport. Imported through the browser's owner, which is how its package must load (the
    login package and the owner import each other)."""
    from widgets.navegador import owner  # noqa: F401
    from widgets.navegador.owner_login import relay_link
    return relay_link


_RELAY_OFF = {"paired": False, "connected": False, "caps": [], "version": "", "platform": "", "since": None}


async def _relay_status() -> dict:
    """`relay` in the status: his daemon as the relay sees it — `{paired, connected, caps, version, platform, since}`.
    All-false when this engine has no relay to ask (every self-hosted engine)."""
    try:
        relay_link = _relay_link()
        if not relay_link.hosted():
            return dict(_RELAY_OFF)
        return await relay_link.status_view()
    except Exception:       # noqa: BLE001 — a status icon never fails on the relay
        return dict(_RELAY_OFF)


# ── the outbound tunnel (V2-836) ──────────────────────────────────────────────────────────────────────────────

_EGRESS_OFF = {"capable": False, "enabled": False, "connected": False, "hosts_last_hour": 0}


def _egress_remote(relay: dict) -> dict:
    """On an engine away from his computer: what his daemon declares through the relay, and this engine's own
    tunnel. All-false when this engine cannot offer one."""
    try:
        from nucleo.daemon_egress import link
        return link.status(relay)
    except Exception:       # noqa: BLE001 — a status icon never fails on the tunnel
        return dict(_EGRESS_OFF)


async def _egress_local(cfg: dict) -> dict:
    """On this computer: the daemon's own answer (`GET /egress`). An older daemon without the route is not capable."""
    status, body = await _call(cfg, "/egress")
    if status != 200 or not body.get("ok"):
        return dict(_EGRESS_OFF)
    return {"capable": True, "enabled": bool(body.get("enabled")), "connected": bool(body.get("connected")),
            "hosts_last_hour": int(body.get("hosts_last_hour") or 0)}


@router.post("/api/daemon/egress")
async def daemon_egress(request: Request, body: dict = Body(default={})):
    """The tunnel switch (V2-836). It lives in the DAEMON, on his computer, and only something on his computer flips
    it: here, the engine on the same machine passes his click to the daemon over loopback — ON with `consent: true`
    (the screen showed the text and he pressed «I understand, turn it on»), OFF at once. An engine away from his
    computer answers `409 switch_on_his_computer`: no remote command switches the tunnel, so the screen tells him to
    use the Zaelar icon on his computer instead."""
    if _is_cloud():
        if not _same_origin(request):
            return _CROSS_SITE
        return JSONResponse({"ok": False, "error": "switch_on_his_computer"}, status_code=409)
    if (refusal := _refused(request)) is not None:
        return refusal
    cfg = _daemon_config()
    if not cfg.get("token"):
        return JSONResponse({"ok": False, "error": "not_installed"}, status_code=409)
    enabled = body.get("enabled") is True
    status, result = await _call(cfg, "/egress", {"enabled": enabled, "consent": enabled and body.get("consent") is True})
    if status == 0:
        return JSONResponse({"ok": False, "error": "not_running"}, status_code=409)
    if status == 404:
        return JSONResponse({"ok": False, "error": "daemon_too_old"}, status_code=409)
    return JSONResponse(result, status_code=status)


async def _pairing_code() -> JSONResponse:
    """A hosted engine asks the service it reports to for a one-time code his daemon redeems (`POST
    /daemon/pairing-code`, its own credential). The code is shown to HIM; it is not a secret worth more than its few
    minutes and its single use."""
    relay_link = _relay_link()
    if not relay_link.hosted():
        return JSONResponse({"ok": False, "error": "relay_not_available"}, status_code=409)
    status, body = await relay_link._http("POST", "/daemon/pairing-code", {}, timeout=10.0)
    code = body.get("code") if isinstance(body.get("code"), str) else ""
    if status != 200 or not code:
        error = "rate_limited" if status == 429 else "relay_unreachable"
        return JSONResponse({"ok": False, "error": error}, status_code=429 if status == 429 else 502)
    return JSONResponse({"ok": True, "mode": "relay", "code": code, "expires_at": body.get("expires_at")})


@router.post("/api/daemon/pair")
async def daemon_pair(request: Request):
    """Pairing (decision 6). Over loopback there is nothing to pair: the engine reads the daemon's token from the
    daemon's own state directory on the same disk, which is what being on this computer means — so a local caller
    is answered `paired, mode: loopback` with no code. A HOSTED engine (P3) cannot read his disk: it asks the service
    it reports to for a one-time code `{code, expires_at}` that his daemon redeems through the relay. The caller of a
    hosted engine is never on its machine, so only the same-origin guard applies there; a cloud engine with no relay
    to ask answers `relay_not_available`."""
    if _is_cloud():
        if not _same_origin(request):
            return _CROSS_SITE
        return await _pairing_code()
    if (refusal := _refused(request)) is not None:
        return refusal
    cfg = _daemon_config()
    if not cfg.get("token"):
        return JSONResponse({"ok": False, "error": "not_installed"}, status_code=409)
    status, health = await _call(cfg, "/health")
    if status != 200 or not health.get("ok"):
        return JSONResponse({"ok": False, "error": "not_running"}, status_code=409)
    return JSONResponse({"ok": True, "paired": True, "mode": "loopback", "code": None})


async def _permissions(_request: Request, path: str, body: dict, *, timeout: float = _TIMEOUT_S) -> JSONResponse:
    """A folder in, the new allowlist out. The daemon's refusal text is passed through UNCHANGED: it names the
    boundary ("that is your home folder", "that folder holds credentials") and rewriting it here would turn a
    sentence the user can act on into a generic failure — the V2-421/V2-507 lesson, and the reason the daemon
    bothers to produce one."""
    if _is_cloud():
        return JSONResponse({"ok": False, "error": "no_daemon_from_cloud"}, status_code=409)
    cfg = _daemon_config()
    if not cfg:
        return JSONResponse({"ok": False, "error": "not_installed"}, status_code=409)
    folder, prompt = body.get("path"), body.get("prompt")
    status, result = await _call(cfg, path, {"path": folder if isinstance(folder, str) else "",
                                             "prompt": prompt if isinstance(prompt, str) else ""}, timeout=timeout)
    if status == 0:
        return JSONResponse({"ok": False, "error": "not_running"}, status_code=409)
    return JSONResponse(result, status_code=status)
