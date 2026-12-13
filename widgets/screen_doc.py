"""widgets/screen_doc.py — ONE document per screen: what its host says it shows now (V2-907 §3.1).

A screen (`dev`: one browser or app install; a MOUNT of it speaks) reports one small document of HOST facts only —
which layout it is, which app is in front, every app mounted with its layer and visibility, what its own resting
screen holds and which native panel is open. An app's inside stays in its own store (`widgets/state.py`, V2-884) and is
joined at render time by `(app, instance, dev)`.

  · THE WRITER (`write`) — called by the screen's report door alone (a structural test keeps it so). `n` only goes
    forward within a mount; a new mount's report replaces the old mount, which never speaks again; the server assigns
    `v` (it moves when the stored content differs). A malformed document is refused whole, never stored half.
  · THE READER (`canvas` — what every reader of the canvas reads, plan estado-UI N2 —, `read`, `open_ids`, `front`,
    `vis`, `screens_of`, `elsewhere`) — validity is judged when READING: a document counts
    only while its screen is open (`voice.screens.is_open`). No document is UNKNOWN (`None`), never an empty screen:
    every caller must tell «nothing is open» from «I don't know». A host still bringing its saved apps back (a reload's
    restore) reports `{layout, unknown: true}`: its new mount is registered and its screen reads UNKNOWN until the
    restore settles, never as the empty screen it shows for that instant.
  · `closed` — the apps a report took off the screen, each with when and who, kept `CLOSED_S`.

Process memory: a restart empties it and every screen is unknown until its mount's first report.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field, replace

from loguru import logger

LAYOUTS = ("windows", "deck")
#: front (focused, on top, in view) · visible (in view, not front: windows) · behind (covered) · min → rank in view
VIS = {"front": 0, "visible": 1, "behind": 2, "min": 3}
CLOSED_S = 60.0
#: A bound on what one screen's document holds: a crowd of windows is CUT to the top MAX_OPEN by layer (the app in
#: front always kept) and the document says how many it left out (`truncated`); past MAX_ROWS the report is refused.
MAX_OPEN = 24
MAX_ROWS = 200
MAX_HOLDS = 8
_ID_MAX = 80


@dataclass(frozen=True)
class Doc:
    dev: str
    layout: str
    mount: str
    n: int
    v: int
    at: float
    front: str = ""
    home: dict = field(default_factory=dict)
    panel: str = ""
    open: tuple = ()
    closed: tuple = ()
    unknown: bool = False
    truncated: int = 0


_LOCK = threading.Lock()
_DOCS: dict[str, Doc] = {}
#: dev → the mounts a newer one replaced: they never write again (a reload, a second tab)
_GONE: dict[str, list] = {}


def _clean_id(v) -> str:
    return str(v or "").strip()[:_ID_MAX]


def _shape(doc) -> tuple[dict | None, str]:
    """The host facts of `doc`, normalised, or `(None, why)` — a document is taken whole or not at all."""
    if not isinstance(doc, dict):
        return None, "not_a_document"
    layout = doc.get("layout")
    if layout not in LAYOUTS:
        return None, "layout"
    if doc.get("unknown") is True:          # the host does not know yet what it shows (its restore is running)
        return {"layout": layout, "front": "", "home": {}, "panel": "", "open": (), "unknown": True, "truncated": 0}, ""
    rows = doc.get("open")
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        return None, "open"
    open_, seen = [], set()
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            return None, "open"
        cid, vis = _clean_id(r.get("id")), r.get("vis")
        layer = r.get("layer", i)
        if not cid or cid in seen or vis not in VIS or not isinstance(layer, int) or isinstance(layer, bool):
            return None, "open"
        seen.add(cid)
        row = {"id": cid, "layer": layer, "vis": vis}
        row.update({k: True for k in ("max", "fs") if r.get(k) is True})
        open_.append(row)
    open_.sort(key=lambda r: r["layer"])
    fronts = [r["id"] for r in open_ if r["vis"] == "front"]
    if len(fronts) > 1:
        return None, "two_fronts"
    said = doc.get("front")
    if said not in (None, "") and fronts != [_clean_id(said)]:
        return None, "front"
    if layout == "deck" and any(r["vis"] == "visible" for r in open_):
        return None, "visible_on_deck"      # a deck shows one app at a time: the rest are behind
    cut, cut_ids = max(0, len(open_) - MAX_OPEN), set()
    if cut:                                 # the top of the screen stays true; the front is never the one left out
        keep = open_[:MAX_OPEN]
        if fronts and all(r["id"] != fronts[0] for r in keep):
            keep = keep[:-1] + [r for r in open_ if r["id"] == fronts[0]]
        cut_ids = {r["id"] for r in open_} - {r["id"] for r in keep}
        open_ = keep
    home = doc.get("home") if isinstance(doc.get("home"), dict) else {}
    holds = home.get("holds") if isinstance(home.get("holds"), list) else []
    return {"layout": layout, "front": fronts[0] if fronts else "",
            "home": {"shown": home.get("shown") is True,
                     "holds": [h for h in (_clean_id(x) for x in holds[:MAX_HOLDS]) if h]},
            "panel": _clean_id(doc.get("panel")), "open": tuple(open_), "unknown": False, "truncated": cut,
            "_cut": cut_ids}, ""


def write(dev, mount, n, doc, *, by: str = "") -> tuple[bool, str]:
    """Store screen `dev`'s report. `(stored, why)`: `why` is "" when stored, else the reason it was refused
    (`n_back`, `replaced`, `names`, or what was malformed)."""
    from voice import screens
    dev, mount = screens.clean(dev), str(mount or "")[:40]
    if not dev or not mount or not isinstance(n, int) or isinstance(n, bool):
        return False, "names"
    facts, why = _shape(doc)
    if facts is None:
        return False, why
    cut = facts.pop("_cut", set())          # still on screen, only left out of the document: never «closed»
    now = time.time()
    with _LOCK:
        cur = _DOCS.get(dev)
        if mount in _GONE.get(dev, ()):
            return False, "replaced"
        if cur and cur.mount == mount and n <= cur.n:
            return False, "n_back"
        if cur and cur.mount != mount:
            _GONE[dev] = (_GONE.get(dev, []) + [cur.mount])[-8:]
        before = {r["id"] for r in cur.open} if cur else set()
        after = {r["id"] for r in facts["open"]} | cut
        closed = [c for c in (cur.closed if cur else ()) if now - c["at"] < CLOSED_S and c["id"] not in after]
        if not facts["unknown"]:             # an unknown report closes nothing: it does not say what left
            closed += [{"id": cid, "at": now, "by": str(by or "")[:20]} for cid in sorted(before - after)]
        same = bool(cur) and all(getattr(cur, k) == v for k, v in facts.items())
        v = (cur.v if cur else 0) + (0 if same else 1)
        _DOCS[dev] = Doc(dev=dev, mount=mount, n=n, v=v, at=now, closed=tuple(closed), **facts)
    if not same:
        logger.debug(f"screen_doc: {dev} v{v} front={facts['front'] or '-'} open={len(facts['open'])}")
    for cid in ([] if facts["unknown"] else sorted(before - after)):   # an app closed here: its report stops speaking
        __import__("widgets.state", fromlist=["x"]).forget(cid, dev, instance=cid)
    return True, ""


def version(dev) -> int:
    """The stored `v` of screen `dev` (0 = never reported), valid or not — the report door's change detector, never a
    reader of what is on screen (that is `read`)."""
    from voice import screens
    with _LOCK:
        d = _DOCS.get(screens.clean(dev))
    return d.v if d else 0


def _valid(d: Doc | None) -> Doc | None:
    from voice import screens
    if d is None or d.unknown or not screens.is_open(d.dev):
        return None
    now = time.time()
    closed = tuple(c for c in d.closed if now - c["at"] < CLOSED_S)
    return d if closed == d.closed else replace(d, closed=closed)


def read(dev=None) -> Doc | None:
    """The document of screen `dev` (`None` → the screen of the turn, else the voice holder). `None` = UNKNOWN: never
    reported, or the screen is no longer open — never read it as an empty screen."""
    from voice import screens
    d = screens.clean(dev) if dev else (screens.current() or screens.holder() or _only())
    if not d:
        return None
    with _LOCK:
        doc = _DOCS.get(d)
    return _valid(doc)


def _only() -> str:
    """The one screen that has a document, when there is exactly one (no turn named a screen and nobody holds the
    voice): «which screen» has one answer. Two or more → "" (unknown)."""
    valid = devs()
    return valid[0] if len(valid) == 1 else ""


@dataclass(frozen=True)
class Canvas:
    """One screen as every reader reads it (plan estado-UI N2): its apps by instance id, top layer first; the one in
    front ("" = the home or the bare desk); the one at full screen (a deck's front, a desk's maximised or browser
    full-screen card); the ones out of view (a desk's rail, a deck's cards behind its front); the panel over it."""
    dev: str
    layout: str
    open: tuple
    front: str
    full: str
    minimized: tuple
    panel: str

    def bases(self, ids=None) -> list[str]:
        """Base ids (`results::t7` → `results`), in order, once each."""
        out: list[str] = []
        for i in self.open if ids is None else ids:
            if (b := _base(i)) and b not in out:
                out.append(b)
        return out


def canvas(dev=None) -> Canvas | None:
    """THE reader of what a screen shows (`None` → the screen of the turn): `None` = UNKNOWN (never reported, closed,
    or restoring) — never an empty screen. Every reader of the canvas reads this; nothing else holds a copy."""
    d = read(dev)
    if d is None:
        return None
    ids = tuple(r["id"] for r in d.open)
    if d.layout == "deck":
        full, out = d.front, tuple(i for i in ids if i != d.front)
    else:
        full = next((r["id"] for r in d.open if r.get("max") or r.get("fs")), "")
        out = tuple(r["id"] for r in d.open if r["vis"] == "min")
    return Canvas(d.dev, d.layout, ids, d.front, full, out, panel_over(d.dev))


def devs() -> list[str]:
    """Every screen whose document counts now (open, known)."""
    with _LOCK:
        docs = list(_DOCS.values())
    return [d.dev for d in docs if _valid(d) is not None]


def elsewhere(dev) -> list[dict]:
    """`[{id, dev}]`: the apps every OTHER open screen shows (a restore names what plays on one screen at a time)."""
    from voice import screens
    me = screens.clean(dev)
    with _LOCK:
        docs = list(_DOCS.values())
    return [{"id": r["id"], "dev": v.dev} for d in docs if d.dev != me and (v := _valid(d)) for r in v.open]


def recent(silent_s: float = 0.0) -> list[dict]:
    """`[{id, dev}]`: the apps every open screen shows, and every SILENT one (its stream dropped: a locked phone, a
    frozen tab) for `silent_s` after its last beat, as it last reported them — silence is not stillness (V2-969)."""
    from voice import screens
    now = time.time()
    with _LOCK:
        docs = list(_DOCS.values())
    def _counts(d: Doc) -> Doc | None:
        if screens.is_open(d.dev) or d.unknown:
            return _valid(d)
        seen = screens.last_seen(d.dev)
        return d if seen is not None and now - seen < silent_s else None
    return [{"id": r["id"], "dev": v.dev} for d in docs if (v := _counts(d)) for r in v.open]


def open_ids(dev=None) -> list[str] | None:
    """Every app mounted on the screen, top layer first; `None` = unknown, `[]` = nothing open."""
    d = read(dev)
    return None if d is None else [r["id"] for r in d.open]


def front(dev=None) -> str | None:
    """The app in front; `""` = the home (deck) or the bare desk (windows); `None` = unknown."""
    d = read(dev)
    return None if d is None else d.front


def vis(cid, dev=None) -> str | None:
    """`front` · `visible` · `behind` · `min` for an app on the screen, `""` when it is not open; `None` = unknown."""
    d = read(dev)
    if d is None:
        return None
    cid = _clean_id(cid)
    return next((r["vis"] for r in d.open if r["id"] == cid), "")


def panel_over(dev=None) -> str:
    """The native surface open over the screen that a close of everything also closes (Settings, a modal, a page,
    a wall tab other than the conversation), "" when none or unknown. The conversation itself (`chat`) is not one:
    it is where he talks, never «something on screen»; a wall tab names itself (`chat:procesos` → `procesos`)."""
    d = read(dev)
    panel = _clean_id(getattr(d, "panel", "") if d is not None else "")
    return "" if panel in ("", "chat") else panel.split(":", 1)[1] if panel.startswith("chat:") else panel


def screens_of(cid) -> list[str]:
    """The open screens whose document lists `cid`."""
    cid = _clean_id(cid)
    with _LOCK:
        docs = list(_DOCS.values())
    return [d.dev for d in docs if (v := _valid(d)) and any(r["id"] == cid for r in v.open)]


def _base(cid) -> str:
    return str(cid or "").split("::", 1)[0].strip().lower()


def drift(dev, legacy: dict) -> list[dict]:
    """Where the LEGACY canvas state (`memory.state()`: `open_widgets`, `maximized_widget`, `minimized_widgets`,
    `front_reported`) differs from screen `dev`'s document, in the legacy store's own terms (base ids): one row
    `{what, legacy, doc}` per fact that differs — `open`, `front` (a deck's app in front), `max` (a desk's maximised
    card — `max` only: the legacy store never knew the browser's own full screen, `fs`), `min` (a desk's minimised
    cards; a deck's cards behind). `[]` when they agree or the document is unknown
    (no document is not a drift: there is nothing to compare). Shadow (V2-907 T10): a measure, read by no decision."""
    d = read(dev)
    if d is None or not isinstance(legacy, dict):
        return []
    rows: list[dict] = []

    def _cmp(what: str, old, new) -> None:
        if old != new:
            rows.append({"what": what, "legacy": old, "doc": new})

    if not d.truncated:                     # a cut document does not list every app: its open/min are not compared
        _cmp("open", sorted({_base(w) for w in legacy.get("open_widgets") or [] if _base(w)}),
             sorted({_base(r["id"]) for r in d.open}))
    if d.layout == "deck":
        _cmp("front", _base(legacy.get("maximized_widget")) if legacy.get("front_reported") else None, _base(d.front))
        if not d.truncated:
            _cmp("min", sorted({_base(w) for w in legacy.get("minimized_widgets") or []}),
                 sorted({_base(r["id"]) for r in d.open if r["vis"] != "front"} - {_base(d.front)}))
    else:
        _cmp("max", _base(legacy.get("maximized_widget")),
             next((_base(r["id"]) for r in d.open if r.get("max")), ""))   # the browser's full screen is no legacy fact
        if not d.truncated:
            _cmp("min", sorted({_base(w) for w in legacy.get("minimized_widgets") or []}),
                 sorted({_base(r["id"]) for r in d.open if r["vis"] == "min"}))
    return rows


def _reset_for_tests() -> None:
    with _LOCK:
        _DOCS.clear()
        _GONE.clear()
