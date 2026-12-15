"""A ride's trackpoints, one JSON line each, in the app's own data directory (V2-901).

They are kept OUT of `state.json` on purpose: a three-hour ride is ~2,000 points, and `state.json` is rewritten on
every save. One file per ride (`rides/<id>.jsonl`), appended while riding, read whole for the detail and the
segment matcher, rewritten only when reconstructed points are merged in.
"""
from __future__ import annotations

import json
import logging
import os
import shutil

from .. import store

_log = logging.getLogger(__name__)

WID = "cycling"


def _dir() -> str:
    d = os.path.join(store.data_dir(WID), "rides")
    os.makedirs(d, exist_ok=True)
    return d


def path(ride_id, ext: str = "jsonl") -> str:
    """A ride's file, named by its opaque id (a counter or a minted one), never a path."""
    if not str(ride_id) or not all(c.isalnum() or c in "_-" for c in str(ride_id)):
        raise ValueError(f"not a ride id: {ride_id!r}")
    return os.path.join(_dir(), f"{ride_id}.{ext}")


def append(ride_id, points: list) -> int:
    if not points:
        return 0
    with open(path(ride_id), "a", encoding="utf-8") as f:
        for p in points:
            f.write(json.dumps(p, separators=(",", ":")) + "\n")
    return len(points)


def load(ride_id) -> list:
    """Every trackpoint of a ride in time order, each fix once: a torn last line (a write cut short) is skipped, never
    fatal, and an exact duplicate (the same fix written twice: same time, place and source) is read once — every reader
    (figures, chart, map, segment matching) goes through here."""
    try:
        with open(path(ride_id), encoding="utf-8") as f:
            out = []
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError as e:
                    _log.debug("cycling.tracks: %s", e)   # said, never silent
                    continue
    except (OSError, ValueError, TypeError) as e:
        _log.debug("cycling.tracks: %s", e)   # said, never silent
        return []
    return _once(out)


def _once(points: list) -> list:
    """Time order, each fix once (same time, place and source): what `load` reads and what `rewrite` writes."""
    from .engine import ts_ms
    seen, once = set(), []
    for p in sorted(points, key=lambda p: ts_ms(p.get("ts"))):
        k = (p.get("ts"), p.get("lat"), p.get("lng"), p.get("source"))
        if k not in seen:
            seen.add(k)
            once.append(p)
    return once


def merge(ride_id, points: list) -> int:
    """Add points to a closed ride (reconstructed gaps) keeping the file in time order."""
    if not points:
        return 0
    rewrite(ride_id, load(ride_id) + list(points))      # the same points merged twice are written once
    return len(points)


def rewrite(ride_id, points: list) -> None:
    """Replace a closed ride's track in one step (written aside, then moved over), in time order and each fix once."""
    tmp = path(ride_id) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for p in _once(points):
            f.write(json.dumps(p, separators=(",", ":")) + "\n")
    os.replace(tmp, path(ride_id))


def orig_path(ride_id) -> str:
    """The track as it was saved, kept once by the first trim (a second trim never overwrites it)."""
    return path(ride_id, "orig.jsonl")


def keep_original(ride_id) -> None:
    if not os.path.exists(orig_path(ride_id)) and os.path.exists(path(ride_id)):
        shutil.copyfile(path(ride_id), orig_path(ride_id))


def has_original(ride_id) -> bool:
    return os.path.exists(orig_path(ride_id))


def restore_original(ride_id) -> bool:
    """Put the track as it was saved back in place (the kept original is moved over); False when none was kept."""
    if not os.path.exists(orig_path(ride_id)):
        return False
    os.replace(orig_path(ride_id), path(ride_id))
    return True


def thumb_path(ride_id) -> str:
    """Where the ride's derived thumbnail is cached, beside its track (rides.thumb)."""
    return path(ride_id, "thumb.json")


def delete(ride_id) -> None:
    for p in (path(ride_id), thumb_path(ride_id), orig_path(ride_id)):
        try:
            os.remove(p)
        except (OSError, ValueError, TypeError) as e:
            _log.debug("cycling.tracks: %s", e)   # said, never silent
