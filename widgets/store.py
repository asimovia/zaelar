"""Each widget keeps its own data outside the replaceable code folder. A state change is atomic,
keeps the previous file in history and notifies the canvas only when the content changes.
"""
import json
import os
import time
import shutil
import threading
from pathlib import Path

from nucleo import workspace as _workspace

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(str(_workspace.root()), "widgets", "_data")
os.makedirs(DATA_DIR, exist_ok=True)
_lock = threading.Lock()
_mut_locks: dict = {}
_mut_guard = threading.Lock()


def mutating(widget_id: str):
    """THE read-modify-write of one widget's data, as one step: hold this around load → change → save.

    `load` and `save` are each atomic on their own and that is not enough: a background import that loaded the
    contacts, spent seconds merging 2,692 rows, and saved, erased a contact added in between (demo pass
    2026-09-28 — «Rowan» vanished and his Telegram message could not be sent). Reentrant, so a caller already
    holding it can call helpers that take it again. Every widget action runs inside it (`server_api`)."""
    key = _safe_id(str(widget_id or "").split("::", 1)[0])
    with _mut_guard:
        lk = _mut_locks.get(key)
        if lk is None:
            lk = _mut_locks[key] = threading.RLock()
    return lk


_last_hash: dict = {}   # widget_id -> (last published content hash, schema version)
_rev: dict[str, int] = {}
_unreadable: set[str] = set()  # A failed schema read must also stop a caller saving a fallback seed.


def _safe_id(widget_id: str) -> str:
    return "".join(c for c in widget_id if c.isalnum() or c in "-_")


#: The separator an INSTANCED widget uses on DISK. A directory name may only contain `[A-Za-z0-9_-]` (`_safe_id`
#: above), so the canvas separator «::» cannot survive here and each instancing widget writes `base--instance`.
_DISK_SEP = "--"


def canvas_id(widget_id: str) -> str:
    """Map the first disk separator to the canvas instance separator for events and revisions."""
    wid = str(widget_id or "")
    base, sep, inst = wid.partition(_DISK_SEP)
    return f"{base}::{inst}" if (sep and base and inst) else wid


def data_dir(widget_id: str) -> str:
    """The widget's OWN data directory (widgets/_data/<id>/) — the sanctioned place for anything beyond
    state.json (media/, files/, a triage-criteria doc, whatever). Created on first use. A widget must never
    write outside its own data_dir() — that boundary is the whole isolation guarantee."""
    d = os.path.join(DATA_DIR, _safe_id(widget_id))
    os.makedirs(d, exist_ok=True)
    return d


def _legacy_path(widget_id: str) -> str:
    return os.path.join(DATA_DIR, f"{_safe_id(widget_id)}.json")


def _path(widget_id: str) -> str:
    p = os.path.join(data_dir(widget_id), "state.json")
    # Lazy migration (same philosophy as the schema `_v` migration below): a widget that still has the OLD flat
    # widgets/_data/<id>.json gets moved into widgets/_data/<id>/state.json the first time it's touched. No
    # migration script, no upfront rewrite, no data loss — the new code just relocates it on first read/write.
    legacy = _legacy_path(widget_id)
    if not os.path.exists(p) and os.path.exists(legacy):
        try:
            with _lock:
                if not os.path.exists(p) and os.path.exists(legacy):
                    shutil.move(legacy, p)
        except Exception:
            pass
    return p


def _schema(data: dict) -> int:
    value = data.get("_v", 0)
    if type(value) is not int or value < 0:
        raise ValueError("Invalid stored schema")
    return value


def load(widget_id: str, default: dict | None = None, *, version: int | None = None, migrate=None) -> dict:
    """Upgrade in memory only. A compatible versioned read reopens writes after a schema failure."""
    p = _path(widget_id)
    try:
        with _lock:
            data = json.loads(Path(p).read_text(encoding="utf-8")) if os.path.exists(p) else dict(default or {})
        if not isinstance(data, dict):
            raise ValueError("Expected a stored record")
        if version is None:
            return data
        have = _schema(data)
        if have < version and p in _unreadable and not callable(migrate):
            raise ValueError("Retry the failed migration before upgrading")
        if have > version:
            raise ValueError(f"Stored schema {have} is newer than {version}")
        if have < version and callable(migrate):
            data = migrate(data, have)
            if not isinstance(data, dict):
                raise ValueError("Migration returned no record")
        data["_v"] = version
    except Exception as exc:
        if version is None:
            return dict(default or {})
        with _lock:
            _unreadable.add(p)
        raise ValueError(f"Cannot load widget schema {version}: {exc}") from exc
    with _lock:
        _unreadable.discard(p)
    return data


def revision(widget_id: str) -> int:
    """How many REAL changes this card's data has had in this process — `save` is change-gated, so an idempotent
    poll never moves it. A caller that remembers a refusal stamps this and knows when the world has changed since."""
    return _rev.get(canvas_id(widget_id), 0)


def version(widget_id: str):
    """What this card's stored data IS a function of, for a reader that memoises something built from it: the store
    file as it stands (a write replaces it, so its mtime and size move — whichever process wrote) and this process's
    own change count. None = no store to read, never memoised."""
    path = os.path.join(data_dir(widget_id), "state.json")
    if not os.path.exists(path):
        return None
    st = os.stat(path)
    return (path, st.st_mtime_ns, st.st_size, revision(widget_id))


def _state_seed(widget_id: str, path: str) -> None:
    try:
        __import__("widgets.state", fromlist=["x"]).seed(canvas_id(widget_id), path)
    except Exception as e:  # noqa: BLE001 — the save stands; the first order after a restart is just not pending
        __import__("loguru").logger.debug(f"store: state seed skipped for {widget_id}: {e!r}")


def _stamp(widget_id: str) -> dict:
    """The revision the data event carries (V2-884) — {} rather than no event at all."""
    try:
        return __import__("widgets.state", fromlist=["x"]).stamp(canvas_id(widget_id))
    except Exception as e:  # noqa: BLE001
        __import__("loguru").logger.debug(f"store: no revision stamp for {widget_id}: {e!r}")
        return {}


def _publish(path, body):
    """Publish complete state and history files, even when a write runs out of space."""
    tmp = Path(str(path) + ".tmp")
    try:
        tmp.write_text(body, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def save(widget_id: str, data: dict) -> dict:
    return _save(widget_id, data, restoring=False)


def _save(widget_id: str, data: dict, *, restoring: bool) -> dict:
    p, schema = _path(widget_id), _schema(data)
    __import__("widgets.mint", fromlist=["x"]).fill(widget_id, data)   # a minting collection's rows get their id
    body = json.dumps(data, ensure_ascii=False, indent=2)
    __import__("widgets.budget", fromlist=["x"]).state(widget_id, body)   # a late hook, or a state over its size: refused
    h = hash(body)
    with _lock:
        last, known = _last_hash.get(widget_id, (None, 0))
        if not restoring and p in _unreadable:
            raise ValueError("Read a compatible widget schema before saving")
        if os.path.exists(p):
            if not restoring and last == h:
                return data
            # Reuse the snapshot read. A compatible reader cannot authorize an older writer.
            previous = Path(p).read_text(encoding="utf-8")
            if not restoring and schema < (known if hash(previous) == last else _schema(json.loads(previous))):
                raise ValueError("Only restore can downgrade a stored schema")
            _snapshot(widget_id, previous, required=restoring)
        _state_seed(widget_id, p)                    # V2-884: what its declared order keys WERE
        _publish(p, body)
        _last_hash[widget_id] = (h, schema)
        _unreadable.discard(p)
        _rev[canvas_id(widget_id)] = _rev.get(canvas_id(widget_id), 0) + 1
    __import__("nucleo.done_ops", fromlist=["x"]).touched(canvas_id(widget_id))   # his turn's change, by its trace
    try:
        __import__("widgets.state", fromlist=["x"]).note_save(canvas_id(widget_id), data)   # V2-884: which order moved
    except Exception as e:  # noqa: BLE001 — the save stands; only the order ledger misses this change
        __import__("loguru").logger.debug(f"store: state ledger skipped for {widget_id}: {e!r}")
    __import__("nucleo.memory_agent.records", fromlist=["x"]).touched(canvas_id(widget_id))   # INI-084: its entries
    try:
        from voice.observer import emit
        from widgets.provenance import who
        # The CANVAS id, not the disk key — see `canvas_id()`. Provenance keeps looking itself up by the disk
        # key, which is the name it is recorded under.
        emit("widget", "data", extra={"id": canvas_id(widget_id), "src": who(widget_id), "rev": _stamp(widget_id)})
    except Exception:
        pass
    return data


HISTORY_KEEP = 5


def _history_dir(widget_id: str) -> str:
    return os.path.join(data_dir(widget_id), "history")


def _snapshot(widget_id: str, previous: str, *, required: bool) -> None:
    """Ordinary saves tolerate a missing backup. Explicit recovery must itself remain undoable."""
    try:
        d = _history_dir(widget_id)
        os.makedirs(d, exist_ok=True)
        # Readable stamp + a nanosecond tail: two saves inside one millisecond are two snapshots, not one.
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime()) + f"-{time.time_ns() % 1_000_000_000:09d}"
        _publish(os.path.join(d, stamp + ".json"), previous)
        for old in sorted(os.listdir(d))[:-HISTORY_KEEP]:
            try:
                os.remove(os.path.join(d, old))
            except OSError:
                pass
    except Exception:  # noqa: BLE001
        if required:
            raise


def history(widget_id: str) -> list[str]:
    """The snapshots kept for this widget, oldest first (file stems, usable with `restore`)."""
    try:
        return sorted(f[:-5] for f in os.listdir(_history_dir(widget_id)) if f.endswith(".json"))
    except OSError:
        return []


def restore(widget_id: str, stamp: str) -> dict | None:
    """Put a snapshot back as the live state (the current state is snapshotted first, so a restore is
    itself undoable). Returns the restored data, or None when the stamp does not exist."""
    src = os.path.join(_history_dir(widget_id), f"{stamp}.json")
    if stamp not in history(widget_id):
        return None
    try:
        data = json.load(open(src, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict):
        return None
    return _save(widget_id, data, restoring=True)


def exists(widget_id: str) -> bool:
    return os.path.exists(_path(widget_id))


def has_state(widget_id: str) -> bool:
    """Whether `widget_id` holds a store, asked WITHOUT creating its folder or moving a legacy file (`exists` does
    both): a free-text `?q=` or a client's instance name must leave nothing on disk (V2-884 step-3 audit P2-1)."""
    sid = _safe_id(str(widget_id or ""))
    return bool(sid) and (os.path.isfile(os.path.join(DATA_DIR, sid, "state.json"))
                          or os.path.isfile(_legacy_path(widget_id)))


def forget(widget_id: str) -> None:
    """External changes invalidate the fingerprint so the next identical save still writes the file."""
    with _lock:
        _last_hash.pop(widget_id, None)


def absent(path) -> bool:
    """Only a missing entry proves absence. A denied read or a dangling link does not."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    return False


def state_absent(widget_id: str) -> bool:
    return absent(_path(widget_id)) and absent(_legacy_path(widget_id))


def cleared(widget_id: str) -> bool:
    return absent(os.path.join(DATA_DIR, _safe_id(widget_id))) and absent(_legacy_path(widget_id))


def delete(widget_id: str, *, verify=False) -> bool:
    """Normally report whether anything was removed. Lifecycle needs proof that both locations are absent."""
    d = os.path.join(DATA_DIR, _safe_id(widget_id))
    legacy = _legacy_path(widget_id)
    had = False
    with _lock:
        _last_hash.pop(widget_id, None)
        for path, exists, remove in ((d, os.path.isdir, shutil.rmtree), (legacy, os.path.exists, os.remove)):
            if exists(path):
                try:
                    remove(path)
                    had = True
                except OSError:
                    if verify:
                        raise
            if verify and not absent(path):
                return False
        _unreadable.discard(os.path.join(d, "state.json"))
    return verify or had
