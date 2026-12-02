#
# Connector CATALOG (V2-561, implementing the V2-526 design) — what is merely LISTED, never live.
#
# `connectors/registry.py` is the LIVE inventory: built connectors, their real connection state, redacted
# config. This module is its opposite half: connectors we do NOT have (`state="planned"`) or CANNOT have
# (`state="not-possible"`, with why the door is shut). Declaration is DATA on purpose — a manifest here
# costs zero prompt bytes, zero tool entries and zero imports at startup; only what `registry.py` reports
# as CONNECTED (or a lookup that just ran) costs anything on a turn.
#
# Scope note, same as the design doc: this module is MECHANISM. Which connectors are worth building next
# is not an engine question and is not decided here — the manifests below are a small, illustrative set
# proving the shelf works, not a roadmap.
#
from __future__ import annotations

import json
from pathlib import Path

from loguru import logger

from i18n import runtime as _rt

_DIR = Path(__file__).resolve().parent / "catalog"


def load_manifests() -> list[dict]:
    """Every `catalog/*.json`, tolerant of one bad file — same isolation as `registry.py`'s per-family
    reads: a broken manifest must not blank the whole wishlist."""
    out: list[dict] = []
    if not _DIR.is_dir():
        return out
    for p in sorted(_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id"):
                out.append(data)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"connectors.catalog: skipping bad manifest {p.name}: {e}")
    return out


def label(m: dict) -> str:
    """A manifest's name on screen, in the UI language (`connectors.<id>.label`); its `label` is the English base."""
    return _rt.text(f"connectors.{m.get('id')}.label", default=str(m.get("label") or m.get("id") or ""))


def why_not(m: dict) -> str:
    """Why a door is shut, in the UI language — never the manifest's `notes`, which are maintainers' prose."""
    return _rt.text(f"connectors.{m.get('id')}.why_not", default="")


_ABILITIES: dict = {}


def abilities(connector_id: str) -> dict:
    """What one connector's platform can do, as its manifest DECLARES it (V2-955): its `label` plus its `abilities`
    block. The ONE reader of that block — the shared message machinery, the cards' data, the screen and the voice ask
    here, never a second parse of the JSON. {} for an id the catalogue does not list. Kept per manifest mtime.

    Declared today: `address` — the pattern of a complete address of that platform said out loud (a bare one is
    enough to reach somebody); `label_is_common_noun` — the platform's name is a common noun said in his language,
    not a brand (its value is the English noun, the `<platform>_word` key says it in his); `voice_note` — a note's
    format there («ogg/opus», V2-955 M4b). Still to declare: writing per chat kind, member paging, file limits."""
    p = _DIR / f"{connector_id}.json"
    if not p.is_file():
        return {}                               # the catalogue does not list it: nothing declared
    mtime = p.stat().st_mtime
    hit = _ABILITIES.get(connector_id)
    if hit and hit[0] == mtime:
        return dict(hit[1])
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        logger.debug(f"connectors.catalog: unreadable manifest {p.name}: {e}")
        return {}
    block = data.get("abilities") if isinstance(data.get("abilities"), dict) else {}
    out = {"label": str(data.get("label") or connector_id), **block}
    _ABILITIES[connector_id] = (mtime, out)
    return dict(out)


def wishlist() -> list[dict]:
    """The NOT-live half of the catalog: `planned` + `not-possible` entries only. A `built` entry's
    manifest exists purely so `search()` can find a connected connector by capability words too — it never
    renders here, `registry.descriptors()` already owns rendering what is actually connected."""
    return [{**m, "label": label(m)} for m in load_manifests() if m.get("state") in ("planned", "not-possible")]


def _tokens(text: str) -> set[str]:
    return {w for w in "".join(c if c.isalnum() else " " for c in str(text).lower()).split() if w}


def search(query: str, limit: int = 5) -> list[dict]:
    """Lexical, stdlib-only lookup over label+family+capabilities — no embeddings, no model, no network
    (the design's own acceptance test: a lookup must make ZERO model calls). Ranked connected (via the live
    registry) > built > planned > not-possible, ties broken by keyword overlap. At most `limit` hits:
    choosing 1 of 5 is a decision a model makes well, 1 of 10.000 is one it makes badly."""
    q = _tokens(query)
    if not q:
        return []
    try:
        from connectors import registry
        connected_ids = {d.get("id") for d in registry.descriptors() if d.get("connected")}
    except Exception:  # noqa: BLE001
        connected_ids = set()
    rank_by_state = {"built": 1, "planned": 2, "not-possible": 3}
    scored = []
    for m in load_manifests():
        hay = _tokens(" ".join([m.get("label", ""), m.get("family", ""), *m.get("capabilities", [])]))
        overlap = len(q & hay)
        if overlap <= 0:
            continue
        rank = 0 if m.get("id") in connected_ids else rank_by_state.get(m.get("state"), 4)
        scored.append((rank, -overlap, m))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [m for _, __, m in scored[:limit]]
