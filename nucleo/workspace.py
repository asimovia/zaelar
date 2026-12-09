#
# WORKSPACE ROOT — one mountable root for every per-install persistent path.
#
# The engine is coded as a single-user process (one user, one machine) and stays that way —
# it must NEVER become multi-user-aware. What a container deployment needs to change is WHERE its
# data lands: by default every module resolves its own path relative to `Path(__file__)` (repo root).
# This module gives every one of those call sites a single override
# knob instead of each inventing its own — set `ZAELAR_WORKSPACE=/data` (a mounted volume) and
# memory/widgets/config/credentials all land under that root; leave it unset and behavior is BYTE
# IDENTICAL to before this module existed (falls back to the repo root, today's default).
#
# Same shape as the existing `TG_SESSION_DIR`/`WA_SESSION_DIR` overrides in
# connectors/telegram/config.py and connectors/whatsapp/config.py — this generalizes that pattern
# to the whole engine instead of two one-off connectors.
#
import os
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent


def root() -> Path:
    """The per-install data root. `ZAELAR_WORKSPACE` unset (every self-host install) → the repo
    root. Set (a container pointed at its own mounted volume) → every persistent path below moves under it, with zero
    other code change needed at any call site beyond reading this instead of `Path(__file__)`."""
    env = (os.getenv("ZAELAR_WORKSPACE") or "").strip()
    return Path(env) if env else _REPO_ROOT


# THE PER-INSTALL TREE (V2-562). `root()` alone is not enough: it answers "where", never "does it exist".
# On self-host the answer was free — the repo root ships `config/`, `i18n/`, `memory/` and `widgets/` in git, so
# every writer found its parent already there and no call site ever needed a `mkdir`. A container that mounts an
# EMPTY volume writes into directories that were never created: `/data` ended up holding only `memory/` and
# `widgets/` (made by the two writers that happen to mkdir), while `config/`, `credentials/` and `i18n/` were absent.
#
# The failure mode is what makes this worth a module-level guarantee instead of seven local fixes: writing into a
# missing directory raises `FileNotFoundError` INSIDE code that treats persistence as best-effort, so it is caught,
# logged at WARNING and stepped over. Nothing breaks loudly. What the operator sees is a preference that will not
# stick — on that Machine the language onboarding ran again on EVERY cold boot, because `settings.json` could
# never be written, and the log line for it was one WARNING among two hundred INFO lines.
#
# `SUBDIRS` is the SINGLE declaration of that tree. `tests/agent_headless/unit/test_workspace_tree.py` reads the
# real call sites out of the source and fails if any module resolves a workspace path whose root is not listed
# here — so adding a new persistent path cannot silently reintroduce the same hole.
SUBDIRS = (
    "config",            # settings.json · v2.json · connectors.json · identity.json · meshkore.json
    "credentials",       # zaelar.env · meshkore_ed25519.pem · the tokens a person grants at runtime (OAuth refresh tokens)
    "connectors/whatsapp/_session",   # the paired WhatsApp device (re-pairing is a QR the person scans again)
    "connectors/telegram/_session",   # the logged-in Telegram session
    "memory/_data",      # zaelar.db (memory + the durable event log)
    "widgets/_data",     # generated widgets, their state, _jobs.json, _system/hidden.json
    "i18n/generated",    # generated fillers + aliases
    # V2-638 — the agent's OWN filesystem, shared by every widget. The folder NAMES are operator-overridable
    # (`config/library.json`), so these are the genesis defaults: a renamed folder is created on demand by
    # `library.paths.dir_for()`. `downloads/` is the torrent client's sandbox — it writes there and nowhere
    # else, and a finished file is filed onto its shelf afterwards by us.
    "library/video",
    "library/audio",
    "library/documents",
    "library/images",
    "library/downloads",
)


# WHERE THE ENGINE KEEPS WHAT IT WRITES WHILE IT RUNS. The engine never reads or writes `.meshkore/`: that folder is the
# project notes the maintainers develop with, and a clone does not have it. Everything a running engine owns lives under
# `root()` — the same three folders on a laptop (the checkout) and in a container (`/data`):
#   <root>/credentials/   what a person grants the engine at runtime (OAuth refresh tokens, the cluster identity, the key store)
#   <repo>/logs/          its logs and journals      (`ZAELAR_LOG_DIR` overrides) — the code's own folder, not the volume
#   <repo>/.runtime/      pid files and locks of the processes it starts (machine-local, like the logs)
def credentials_dir() -> Path:
    adopt_legacy()
    return root() / "credentials"


def logs_dir() -> Path:
    env = (os.getenv("ZAELAR_LOG_DIR") or "").strip()
    adopt_legacy()
    return Path(env) if env else _REPO_ROOT / "logs"


def runtime_dir() -> Path:
    return _REPO_ROOT / ".runtime"


# What an install that predates this layout kept under `<root>/.meshkore/`. COPIED (never moved, never overwriting a file
# the new place already has, permissions kept) the first time a path is resolved, so an upgrade keeps every connector
# connected without anyone re-granting anything; the old copy is left for its owner to delete. Names, not a scan: a file
# a developer keeps there for the test tools is not the engine's.
_LEGACY_CREDENTIALS = ("zaelar.env", "*_oauth.json", "spotify.json", "*.pem", "jev.md",
                       "google-connector-client_secret_*.json", "a2a")
_LEGACY_LOGS = ("meshkore.jsonl", "system-report.json", "desktop-epoch")   # small state; the session logs are not carried over
_adopted: set[str] = set()


def adopt_legacy() -> list[str]:
    """Copy the runtime state an older install kept under `.meshkore/` into the places above. Idempotent, cheap after the
    first call per root, and NEVER raises. Returns the relative names it copied (empty on every call but the first)."""
    base = root()
    key = f"{base}|{_REPO_ROOT}"
    if key in _adopted:
        return []
    _adopted.add(key)
    import fnmatch
    import shutil
    copied: list[str] = []
    for old_dir, new_dir, patterns in ((base / ".meshkore" / "credentials", base / "credentials", _LEGACY_CREDENTIALS),
                                       (_REPO_ROOT / ".meshkore" / "logs", _REPO_ROOT / "logs", _LEGACY_LOGS)):
        if not old_dir.is_dir():
            continue
        for entry in sorted(old_dir.iterdir()):
            if not any(fnmatch.fnmatch(entry.name, pat) for pat in patterns):
                continue
            dest = new_dir / entry.name
            try:
                new_dir.mkdir(parents=True, exist_ok=True)
                if entry.is_dir():
                    if not dest.exists():
                        shutil.copytree(entry, dest, copy_function=shutil.copy2)
                        copied.append(f"{new_dir.name}/{entry.name}/")
                elif not dest.exists():
                    shutil.copy2(entry, dest)
                    copied.append(f"{new_dir.name}/{entry.name}")
            except Exception as e:      # noqa: BLE001 — booting beats migrating; the old copy is still where it was
                from loguru import logger
                logger.warning(f"workspace: {entry} could not be copied to {new_dir} ({type(e).__name__}: {e})")
    return copied


def ensure() -> Path:
    """Create the per-install tree if it is not there yet, and return the root. Idempotent and NEVER raises.

    Called once at boot (`server/__main__.py`) BEFORE anything reads or writes a persistent path. It is not a
    substitute for a writer creating its own parent — a directory can be removed while the process lives, and
    each writer still guards itself — it is the guarantee that a FIRST boot on an empty volume starts
    with somewhere to put its data.

    Never raises on purpose: a read-only or exotic filesystem must not stop the agent from booting. A directory
    that could not be created shows up later as the same best-effort write failure it is today, not as a crash
    on a path nobody has exercised yet."""
    adopt_legacy()
    base = root()
    for rel in SUBDIRS:
        try:
            (base / rel).mkdir(parents=True, exist_ok=True)
        except Exception:      # noqa: BLE001 — see the docstring: booting beats persisting
            pass
    return base


def db_wal() -> Path:
    """Put the shared `zaelar.db` in WAL once, on the main thread, before any writer thread. On a NEW file, openers
    switching it at the same moment fail at once («database is locked»: the busy timeout does not cover the switch;
    218 of 400 three-way opens). Never stops the boot: a file that cannot be opened is said, its openers say it too."""
    import sqlite3
    from contextlib import closing
    p = Path(os.getenv("ZAELAR_DB") or (root() / "memory" / "_data" / "zaelar.db"))
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(str(p), timeout=5.0)) as c:
            c.execute("PRAGMA journal_mode=WAL")
    except Exception as e:  # noqa: BLE001 — see the docstring: booting beats persisting
        from loguru import logger
        logger.warning(f"workspace: {p} could not be put in WAL at boot ({type(e).__name__}: {e})")
    return p
