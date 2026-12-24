"""A card's `protocol` block is declaration only until the protocol's levels read it: at level 0 every model reads
the cards exactly as before, byte for byte (`widgets/validator_protocol.py`; plan «widgets-protocolo-y-estado» §6).

What the conversation's model reads of a card (the index line, the offered actions) and what a worker reads (its
card, and the manifest `read_widget` hands it) are computed here twice for every card that declares a protocol: as
shipped, and with the block taken out. They must be equal. And only the files named in `_READERS` may name the block
at all: a new reader arrives with its level, never on its own.

Disarm: let `read_widget` hand the worker the whole manifest (drop `_without_protocol`) → red.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[4]

#: The product files that may name the `protocol` block: its validator, and the worker's copy that leaves it out.
_READERS = {"widgets/validator_protocol.py", "widgets/_host/bridge/catalog.py", "nucleo/cli/worker_api_exec.py"}


def _declared():
    for p in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        man = json.loads(p.read_text(encoding="utf-8"))
        if not p.parent.name.startswith(("_", ".")) and "protocol" in man:
            yield p.parent.name, man


_DECLARED = list(_declared())


def _what_models_read(monkeypatch, wid: str, man: dict) -> dict:
    from nucleo.cli import worker_api_exec
    from nucleo.workers import widget_card
    from widgets import brief, runtime
    real = runtime.get
    monkeypatch.setattr(runtime, "get", lambda w: man if str(w).split("::")[0] == wid else real(w))
    line = next(x for x in brief.index(workers=True) if x.startswith(f"{wid} "))   # every widget, the workers' too
    return {"index": line, "offered": brief.offered_by_screen(man.get("actions") or {}, hints=True),
            "card": widget_card.card(wid), "read_widget": worker_api_exec._without_protocol(man)}


@pytest.mark.parametrize("wid,man", _DECLARED, ids=[w for w, _m in _DECLARED])
def test_every_model_reads_the_card_as_before(monkeypatch, wid, man):
    bare = {k: v for k, v in man.items() if k != "protocol"}
    shipped = json.dumps(_what_models_read(monkeypatch, wid, man), ensure_ascii=False, sort_keys=True, default=str)
    before = json.dumps(_what_models_read(monkeypatch, wid, bare), ensure_ascii=False, sort_keys=True, default=str)
    assert shipped == before, f"{wid}: a model reads the `protocol` block at level 0"


def test_only_its_readers_name_the_block():
    files = subprocess.run(["git", "-C", str(ENGINE), "ls-files", "*.py"], capture_output=True, text=True).stdout.split()
    named = {f for f in files if not f.startswith("tests/")
             and re.search(r"""["']protocol["']""", (ENGINE / f).read_text(encoding="utf-8", errors="ignore"))}
    assert named <= _READERS, f"these read the `protocol` block outside its level: {sorted(named - _READERS)}"
