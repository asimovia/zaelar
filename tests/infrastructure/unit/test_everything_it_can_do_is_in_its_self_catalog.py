"""Each shipped widget has one topic the agent can look up (V2-932).

Check both language packs, the live fact readers and the topic enum served to the model.
Remove a widget from covers to see its manifest reported as missing.
"""
from __future__ import annotations

import re
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]

#: Declared ids no person asks about. SHRINK-ONLY: a new entry here needs the reason beside it.
NOT_USER_FACING = {
    "tool:not_understood",   # the turn's own «I did not understand» signal, answered with one line that asks him
}
NOT_USER_FACING_MAX = 1

#: The `about_self` schema's ceiling in estimated tokens (`fast_client.est_tokens`): it is paid on every turn.
TOOL_TOKENS_MAX = 190

_FIELDS = ("what", "voice", "button", "not")


def _js_ids(const: str) -> set[str]:
    js = (ENGINE / "frontend" / "app" / "components" / "ConfigPanel.js").read_text(encoding="utf-8")
    block = re.search(rf"const {const} = \[(.*?)\];", js, re.S)
    assert block, f"ConfigPanel.js no longer declares {const}"
    return set(re.findall(r'id:\s*"([^"]+)"', block.group(1)))


def _covered() -> dict[str, str]:
    from nucleo.self import about
    out: dict[str, str] = {}
    for e in about.catalog():
        for c in e.get("covers") or ():
            assert c not in out, f"«{c}» is covered twice ({out[c]} and {e['id']}): one entry answers for it"
            out[c] = e["id"]
    return out


def test_the_not_user_facing_list_only_shrinks():
    assert len(NOT_USER_FACING) <= NOT_USER_FACING_MAX, "NOT_USER_FACING grew: cover the new id in an entry instead"
    assert NOT_USER_FACING_MAX - len(NOT_USER_FACING) == 0, "NOT_USER_FACING shrank: lower NOT_USER_FACING_MAX"


def test_every_entry_has_its_words_in_english_and_spanish():
    from i18n import packs
    from nucleo.self import about
    ids = about.topics()
    assert len(ids) == len(set(ids)), "two entries share an id"
    for code in packs.PRESET:
        pack = packs.preset("self", code)
        topics = pack.get("topics") or {}
        assert set(topics) == set(ids), f"{code}/self.json topics differ from the catalogue: {set(topics) ^ set(ids)}"
        for tid in ids:
            lacking = [f for f in _FIELDS if not str((topics[tid] or {}).get(f) or "").strip()]
            assert not lacking, f"{code}/self.json «{tid}» lacks {lacking}"
        assert all(str((pack.get("live") or {}).get(k) or "").strip() for k in ("camera", "face")), code


def test_every_needed_fact_has_its_reader():
    from nucleo.self import about, snapshot
    for n in about.declared_needs():
        assert callable(getattr(snapshot, n, None)), f"«{n}» is needed by an entry and snapshot.py has no reader"


def test_every_shipped_widget_has_one_topic_in_the_live_tool():
    import json
    from nucleo.conversation_host import tools_read
    shipped = {"widget:" + json.loads(p.read_text(encoding="utf-8"))["id"]
               for p in (ENGINE / "widgets").glob("*/manifest.json")}
    owners = _covered()
    assert {key for key in owners if key.startswith("widget:")} == shipped
    tool = next(t for t in tools_read.catalog() if t.name == "about_self")
    assert {owners[key] for key in shipped} <= set(tool.schema["properties"]["topic"]["enum"])
