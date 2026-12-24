#
# version.py — ENGINE VERSION SEAL (V2-074). To KNOW, without ambiguity, what code is running in an
# instance and which version generated each line of observability. It arose from a real need (2026-07-26): after
# several restarts with new code, there was no way to confirm that the live instance and the timeline lines
# belonged to the updated version.
#
# Exposes: VERSION (the release tag's number) + the short git SHA (changes only on each
# commit) + the process start time. Everything is cached (the SHA is read once; subsequent reads take µs).
#
import os
import subprocess
import time

# The number of the release TAG this tree ships as ("3.234" for `v3.234`). The tag owns it: `python -m update bump`
# writes it in the release's build commit, and the local push gate refuses a tag that is not `v<VERSION>`.
# Never edited by hand.
VERSION = "3.244"

_HERE = os.path.dirname(os.path.abspath(__file__))
_CACHE: dict = {}
_STARTED_MS = round(time.time() * 1000)


#: The commit an image was BUILT from (V2-837 G1). A container has no `.git`, so the build passes the commit in
#: (`docker build --build-arg ZAELAR_COMMIT=$(git rev-parse --short HEAD)`, kept as an ENV by the Dockerfile). A
#: self-host clone does not set it and keeps reading its own repository below.
COMMIT_ENV = "ZAELAR_COMMIT"


def sha() -> str:
    """Short SHA of the code being executed (cached): the commit baked into the image, else the repository's HEAD,
    else 'nogit'. Without the first, every container said `bNN+nogit` and a rebuild of the same build number was
    indistinguishable from the original."""
    if "sha" not in _CACHE:
        baked = "".join(ch for ch in os.getenv(COMMIT_ENV, "").strip()[:12] if ch.isalnum())
        if baked:
            _CACHE["sha"] = baked
            return baked
        try:
            r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=_HERE,
                               capture_output=True, text=True, timeout=2)
            _CACHE["sha"] = (r.stdout or "").strip() or "nogit"
        except Exception:
            _CACHE["sha"] = "nogit"
    return _CACHE["sha"]


def build() -> int:
    """The build number that is RUNNING (`update/BUILD`, the one a user is shown). 0 when unreadable.

    V2-807 T-15: the stamp used to be `VERSION` — a constant that then lagged dozens of releases behind, so
    every event of an up-to-date deployment said an old version. The build file is the one
    version that ships with every release (the release gate refuses a tag that did not move it)."""
    import update               # `update.build()` never raises: an unreadable file is 0 there
    return int(update.build() or 0)


def label() -> str:
    """The version part of the stamp: 'b69' from the running build, `VERSION` only when no build is known."""
    b = build()
    return f"b{b}" if b > 0 else VERSION


def short() -> str:
    """Compact label for sealing EVERY observability event: 'b69+a1b2c3d'. Cheap (constant at runtime)."""
    if "short" not in _CACHE:
        _CACHE["short"] = f"{label()}+{sha()}"
    return _CACHE["short"]


def instance() -> dict:
    """WHICH process ran an event (V2-837 G3), as the compact `inst` block every event carries: the host it runs
    on, its pid and the second it booted (two processes of one account, or the old and the new image, are told
    apart by these), plus a region and an image reference when the deployment provides them in the environment
    (`ZAELAR_REGION`, `ZAELAR_IMAGE`). Read ONCE and cached: the stamp is on every event, so it costs a dict read."""
    if _CACHE.get("inst_pid") != os.getpid():         # a forked child is ANOTHER process: re-read, never inherit
        import socket
        try:
            host = socket.gethostname().split(".")[0][:32]
        except Exception:  # noqa: BLE001 — an unnamed host is still an instance
            host = ""
        out = {"host": host, "pid": os.getpid(), "boot": _STARTED_MS // 1000}
        for key, env in (("region", "ZAELAR_REGION"), ("image", "ZAELAR_IMAGE")):
            v = os.getenv(env, "").strip()[:48]
            if v:
                out[key] = v
        _CACHE["inst"] = {k: v for k, v in out.items() if v not in ("", None)}
        _CACHE["inst_pid"] = os.getpid()
    return _CACHE["inst"]


def started_ms() -> int:
    """Epoch ms when THIS process started (to distinguish instances/restarts in observability)."""
    return _STARTED_MS


def info() -> dict:
    """Details for /api/status and the frontend."""
    return {"version": VERSION, "build": build(), "sha": sha(), "short": short(), "started_ms": _STARTED_MS,
            "instance": instance(),
            "uptime_s": round((time.time() * 1000 - _STARTED_MS) / 1000)}


_COMPONENTS: dict = {}


def _tool_version(cmd: list[str]) -> str:
    """The first version-looking token a tool prints for `--version`; "unknown" when the tool is missing or hung."""
    import re
    import subprocess
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):     # a missing or hung tool is reported, never raised
        return "unknown"
    m = re.search(r"\d+\.\d+(?:\.\d+)?", out or "")
    return m.group(0) if m else ""


def components() -> dict:
    """The versions of what this process RUNS — the engine build and the tools it drives: the `claude` CLI the brain
    workers use, Node, Playwright (its Chromium), and the image the host booted, when the host names one
    (`FLY_IMAGE_REF`). Read once per process: none of them changes without a restart. Values only, never paths."""
    if not _COMPONENTS:
        from importlib.metadata import PackageNotFoundError, version as _pkg
        try:
            playwright = _pkg("playwright")
        except PackageNotFoundError:                     # an image without it says so: unknown
            playwright = ""
        _COMPONENTS.update({"engine": VERSION, "build": build(), "commit": short(),
                            "claude_code": _tool_version(["claude", "--version"]),
                            "node": _tool_version(["node", "--version"]), "playwright": playwright,
                            "image": (os.getenv("FLY_IMAGE_REF") or "").strip()})
    return dict(_COMPONENTS)
