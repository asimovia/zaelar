"""Every action a widget OFFERS is named in the ONE widgets index (the operator, 2026-11-21: «the system must be able to
do everything»).

Measured before: of the 262 actions the widgets offered, 72 % never reached the conversation's model — its only pointer
was each widget's mission cut to 70 characters, and the worker read another catalogue with another cut. A model that
never sees an action says «I can't». So there is ONE index (`widgets.brief.index`), generated from what each manifest
offers (`_offered_action_names`: never an internal op, never written by hand, never a name cut), read by both
catalogues — the conversation's cached prefix and the worker's widgets family — under its own token ceiling. Its
sibling for the connectors: `test_every_built_connector_is_in_the_connectors_block.py`.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from nucleo.llm.fast_client import est_tokens
from widgets import brief

ENGINE = Path(__file__).resolve().parents[3]


def _expand(actions: str) -> set[str]:
    """The names a line's `actions:` carries, the folded ones («add_{a,b}») written out."""
    out = set()
    for item in re.findall(r"[^,{}]+\{[^}]*\}|[^,]+", actions):
        item = item.strip()
        if "{" in item:
            head, tails = item.split("{", 1)
            out |= {head + t for t in tails.rstrip("}").split(",")}
        elif item:
            out.add(item)
    return out


def _offered() -> dict[str, set[str]]:
    out = {}
    for m in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        man = json.loads(m.read_text(encoding="utf-8"))
        acts = man.get("actions") if isinstance(man.get("actions"), dict) else {}
        out[str(man.get("id") or m.parent.name)] = {
            n for n, sp in acts.items()
            if not (isinstance(sp, dict) and (sp.get("internal") is True or sp.get("row_verb") is True))}
    return out


def _index() -> dict[str, set[str]]:
    lines = brief.index()
    return {line.split(" — ")[0].split(" · ")[0]: _expand(line.split(" · actions: ", 1)[1]) if " · actions: " in line
            else set() for line in lines}


def test_every_action_a_manifest_offers_is_named_in_the_index_whole():
    index, offered = _index(), _offered()
    missing = {wid: sorted(names - index.get(wid, set())) for wid, names in offered.items()
               if wid in index and names - index.get(wid, set())}
    assert len(offered) >= 15 and not missing, f"offered actions the model never sees: {missing}"
    assert sum(len(v) for v in index.values()) >= 200, "the index lost its actions"


def test_the_index_stays_under_its_ceiling_and_is_byte_stable():
    text = " | ".join(brief.index())
    assert est_tokens(len(text)) <= brief.INDEX_MAX_TOKENS
    assert brief.index() == brief.index()


def test_both_catalogues_read_the_one_index():
    from nucleo.conversation_host import prefix
    from nucleo.workers.prompts import catalog
    lines = brief.index()
    got = prefix.build([], native="English", name="English", widgets=lines)
    assert "WIDGETS: " + " | ".join(lines) in got.splitlines()
    family = catalog._FULL["widgets"]()
    assert all(f"  · {line}" in family for line in brief.index(catalog._MISSION_CAP))
