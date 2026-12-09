"""nucleo/legacy_adoption.py — carry an older install's runtime state forward, once. DELETE THIS FILE when no install
predates the layout in `nucleo/workspace.py` (the hook there already tolerates its absence).

An install that predates that layout kept what it owned under `<root>/.meshkore/`. The first time a path is resolved, the
runtime files are COPIED to where they live now, so no connector is reconnected. The copy is safe against the writers
that run at the same moment:

- one lock per root: a thread lock inside the process and a file lock (`fcntl`) across processes, so two first
  resolutions never copy at once;
- each file is written to a temp name in the destination folder, then linked into place: a reader sees the whole file or
  none, and a writer that created the target first keeps it (never overwritten);
- the root counts as done only when its copy finished (a failure is said, and the next resolve tries again).

Developer-tool secrets are not the engine's and are not copied; the old copy is left for its owner to delete.
"""
from __future__ import annotations

import fnmatch
import os
import shutil
import threading
from pathlib import Path

from loguru import logger

try:
    import fcntl
except ImportError:      # pragma: no cover — Windows: the thread lock alone (one engine process per install)
    fcntl = None

CREDENTIALS = ("zaelar.env", "*_oauth.json", "spotify.json", "*.pem", "jev.md",
               "google-connector-client_secret_*.json", "a2a")
JOURNALS = ("meshkore.jsonl",)                          # the cluster diary: it must survive a restart (`<root>/logs`)
STATE = ("system-report.json", "desktop-epoch")        # small state read from the engine's log folder (`logs_dir()`)

_done: set[str] = set()
_lock = threading.Lock()


def _place(src: Path, dest: Path) -> bool:
    """Copy `src` to `dest` atomically and without overwriting. True when it placed it."""
    if dest.exists():
        return False
    tmp = dest.with_name(f".{dest.name}.adopting-{os.getpid()}-{threading.get_ident()}")
    try:
        if src.is_dir():
            shutil.copytree(src, tmp, copy_function=shutil.copy2)
        else:
            shutil.copy2(src, tmp)
        try:
            if tmp.is_dir():
                if dest.exists():
                    return False
                os.rename(tmp, dest)           # a directory cannot be hard-linked; the race window is this one call
            else:
                try:
                    os.link(tmp, dest)         # fails when the target appeared meanwhile: it is kept, ours dropped
                except FileExistsError:
                    logger.debug(f"legacy adoption: {dest} appeared first and is kept")
                    return False
                except OSError as e:           # a volume without hard links: an atomic rename, unless it appeared
                    logger.debug(f"legacy adoption: no hard link here ({e}); renaming")
                    if dest.exists():
                        return False
                    os.rename(tmp, dest)
        except FileExistsError:
            logger.debug(f"legacy adoption: {dest} appeared first and is kept")
            return False
        return True
    finally:
        if tmp.is_dir():
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            tmp.unlink(missing_ok=True)


def _copy(old_dir: Path, new_dir: Path, patterns: tuple[str, ...], copied: list[str]) -> None:
    if not old_dir.is_dir():
        return
    new_dir.mkdir(parents=True, exist_ok=True)
    for entry in sorted(old_dir.iterdir()):
        if any(fnmatch.fnmatch(entry.name, pat) for pat in patterns):
            if _place(entry, new_dir / entry.name):
                copied.append(f"{new_dir.name}/{entry.name}" + ("/" if entry.is_dir() else ""))


def adopt(root: Path, state_dir: Path | None = None) -> list[str]:
    """Copy `<root>/.meshkore/{credentials,logs}` runtime files to `<root>/{credentials,logs}` (`state_dir`, the folder
    the engine READS its small state from, takes `STATE`; default `<root>/logs`). Returns what it copied
    (empty when there was nothing, or on every call after the first that completed). Never raises."""
    key = str(root)
    if key in _done:
        return []
    copied: list[str] = []
    with _lock:
        if key in _done:
            return []
        old = root / ".meshkore"
        if not old.is_dir():
            _done.add(key)
            return []
        lock_fh = None
        try:
            if fcntl is not None:
                try:
                    root.mkdir(parents=True, exist_ok=True)
                    lock_fh = open(root / ".adopting.lock", "a")   # noqa: SIM115 — held for the copy
                    fcntl.flock(lock_fh, fcntl.LOCK_EX)
                except OSError as e:
                    logger.debug(f"legacy adoption: no file lock ({e}); the thread lock alone")
                    lock_fh = None
            _copy(old / "credentials", root / "credentials", CREDENTIALS, copied)
            _copy(old / "logs", root / "logs", JOURNALS, copied)
            _copy(old / "logs", state_dir or root / "logs", STATE, copied)
            _done.add(key)
        except Exception as e:      # noqa: BLE001 — booting beats migrating; the old copy is still where it was
            logger.warning(f"legacy adoption: {type(e).__name__}: {e} — it will be tried again at the next resolve")
        finally:
            if lock_fh is not None:
                try:
                    fcntl.flock(lock_fh, fcntl.LOCK_UN)
                finally:
                    lock_fh.close()
    return copied
