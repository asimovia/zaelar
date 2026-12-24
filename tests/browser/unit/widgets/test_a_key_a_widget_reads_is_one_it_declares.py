"""A key a widget's code reads off a call is one its manifest declares — ratchet (INI-083 H5b) — node 4.754.

The contract refuses an undeclared key only where silence would let a fallback answer (node 4.753): it cannot refuse
every undeclared key while widget code still reads keys no manifest declares (`results.detail` reads `title`, `sheet`,
`q` and declares `index`; the player reports `videoId` on an act that declares `code`). Each such key is a field the
model is never offered and a call the contract cannot judge. Counted per widget over its code (`payload.get("k")`,
`p["k"]`…, minus declared keys, collection ids, their synonyms and the engine's own); the count only goes down.
When a widget reaches 0 its line goes; a new widget starts at 0.
Limits: (a) the count is per widget, not per action — a collection's `id` read in an act where the engine does not
fill it, and that does not declare it, is not seen (in `results` the `id` is `url`, a key the model could also send);
(b) the reader goes by variable name (`payload`, `pl`, `p`): a payload under another name is not read, and a row
named `p` is (rename the row).
"""
from __future__ import annotations

import json
import pathlib
import re

from widgets import contract, field_types

ENGINE = pathlib.Path(__file__).resolve().parents[4]
#: a read, never a write: `p["k"] = …` puts a key on the call the engine passes on (`results.spec_call` names the row it
#: resolved as `screenId`); it reads nothing the model sends
_READ = re.compile(r"""\b(?:payload|pl|p)(?:\.get\(\s*["'](\w+)["']|\[\s*["'](\w+)["']\s*\](?!\s*=[^=]))""")

#: today's count (2026-12-07; a collection's declared `id` is a declared key: the engine fills it on a group act);
#: lower it when a manifest declares what its code reads, never raise it
# 2026-12-17 V2-976-T16: the map declares its saved places and trip fields.
# 2026-12-24 V2-980-T14: mensajeria 7 → 6: `playbook` is an engine key of the contract (`contract._ENGINE_KEYS`).
# 2026-12-24 V2-980-T8: map 5 → 2 (rows it walks are named as rows, not `p`); mensajeria 6 → 7 (4f96165d3): the archive
# reads `accountId` the engine passes from the row he picked, so a reply keeps its account; the model never sends it
CEILINGS = {"activity": 2, "agenda": 31, "archivos": 6, "contactos": 9, "cycling": 13, "documento": 3, "map": 2,
            "markets": 2, "mensajeria": 6, "musica": 6, "navegador": 7, "results": 8, "youtube": 4}


def undeclared_reads(folder: pathlib.Path, extra_code: str = "") -> list[str]:
    man = json.loads((folder / "manifest.json").read_text("utf-8"))
    acts = man.get("actions") or {}
    declared = {k for s in acts.values() if isinstance(s, dict) for k in (*(s.get("payload") or {}), *(s.get("types") or {}))}
    declared |= {k for s in acts.values() for k in field_types.screen_keys(s)}   # its screen's own keys are declared
    declared |= {str(c["id"]) for c in (man.get("collections") or {}).values() if isinstance(c, dict) and c.get("id")}
    known = declared | {a for k in declared for a in contract._ALIASES.get(k, ())} | contract._ENGINE_KEYS
    code = extra_code + "".join(p.read_text("utf-8") for p in folder.rglob("*.py") if "test" not in p.name)
    return sorted({k for got in _READ.findall(code) if (k := got[0] or got[1]) not in known and not k.startswith("_")})


def _counts() -> dict[str, int]:
    return {m.parent.name: n for m in sorted(ENGINE.glob("widgets/*/manifest.json"))
            if (n := len(undeclared_reads(m.parent)))}


def test_the_undeclared_reads_never_grow():
    grew = {w: (n, CEILINGS.get(w, 0)) for w, n in _counts().items() if n > CEILINGS.get(w, 0)}
    assert not grew, f"read but not declared (now, ceiling) — declare it in the manifest: {grew}"


def test_a_ceiling_that_fell_is_lowered():
    now = _counts()
    stale = {w: (now.get(w, 0), c) for w, c in CEILINGS.items() if now.get(w, 0) < c}
    assert not stale, f"lower these ceilings to today's count: {stale}"


def test_disarm_a_new_undeclared_read_is_seen():
    folder = ENGINE / "widgets" / "agenda"
    assert len(undeclared_reads(folder, 'payload.get("zz_never_declared")')) == CEILINGS["agenda"] + 1


def test_disarm_a_collection_id_is_declared_and_the_same_key_without_it_is_not(tmp_path):
    read = 'payload.get("rowid")'
    man = {"actions": {"drop": {"payload": {"q": {}}}}, "collections": {"rows": {"id": "rowid"}}}
    (tmp_path / "manifest.json").write_text(json.dumps(man), "utf-8")
    assert undeclared_reads(tmp_path, read) == []
    man.pop("collections")
    (tmp_path / "manifest.json").write_text(json.dumps(man), "utf-8")
    assert undeclared_reads(tmp_path, read) == ["rowid"]
