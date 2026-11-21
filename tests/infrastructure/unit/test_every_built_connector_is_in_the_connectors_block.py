"""Every connector the catalogue says is BUILT is named in the connectors block, with whether it is connected (sibling
of node 7.134 and of the widgets index, 2026-11-21).

The block the model reads about connectors (`read_state("connectors")`) carried only the live facts the open widgets
needed: a built connector nobody had open was absent, and «can you reach my Drive?» was answered from the model's
prior. Its first line now names every built connector by id (`catalogs.built_line`, read from
`connectors/catalog/*.json`, never a list by hand), each `connected` or `not connected` (`connectors.registry`).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]


def test_every_built_connector_is_named_in_the_connectors_block():
    from nucleo.conversation_host import memory_read
    from nucleo.self import catalogs
    built = sorted(m["id"] for m in (json.loads(p.read_text(encoding="utf-8"))
                                     for p in (ENGINE / "connectors/catalog").glob("*.json")) if m.get("state") == "built")
    line = catalogs.built_line()
    assert len(built) >= 10 and all(re.search(rf"(: |, ){re.escape(c)} \((not )?connected\)", line) for c in built), line
    assert memory_read._connectors().startswith(line), "the block the model reads opens with it"
