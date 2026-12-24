"""Every key the engine itself writes into a widget call is one the contract knows, so the act it stamped still runs.

The class: the worker's exit door stamps the playbook a send continues as (`exit_gate`, `playbook`: a meeting, a
booking) onto the call, and the contract refused that very call as naming a field the act does not declare. A send
to arrange a meeting was asked, said yes to, and never left: «it can't read "playbook" as it came». An engine key is
named once in the contract (`contract._ENGINE_KEYS`); a stamp the engine writes into a call is read off the code of
the doors that write it, so a new stamp that the contract does not know is seen here, not on his yes.
"""
from __future__ import annotations

import re
from pathlib import Path

from widgets import contract

ROOT = Path(__file__).resolve().parents[4]
#: The doors that write a key of their own into the payload of a worker's widget call.
STAMPING = ("nucleo/workers/exit_gate.py",)
_STAMP = re.compile(r'\{\*\*inner,\s*"(\w+)"')


def _stamps(src: str) -> set[str]:
    return set(_STAMP.findall(src))


def test_every_stamp_the_engine_writes_is_an_engine_key():
    stamps = {k for f in STAMPING for k in _stamps((ROOT / f).read_text(encoding="utf-8"))}
    assert stamps, "the exit door's stamp is no longer read here — follow it"
    assert stamps <= contract._ENGINE_KEYS, sorted(stamps - contract._ENGINE_KEYS)


def test_the_scan_sees_a_stamp():
    assert _stamps('out["payload"] = inner = {**inner, "playbook": named}') == {"playbook"}


def test_a_send_stamped_with_its_playbook_is_not_refused():
    call = {"contact": "Lucía", "text": "¿Un café el martes?", "channel": "telegram", "playbook": "meeting"}
    assert contract.guard("mensajeria", "send_to", call) is None
    assert contract.would_refuse("mensajeria", "send_to", call) is None or \
        contract.would_refuse("mensajeria", "send_to", call).get("error") != contract.FIELD_UNKNOWN


def test_a_key_nobody_declares_is_still_refused():
    call = {"contact": "Lucía", "text": "hola", "channel": "telegram", "zz_invented": "x"}
    assert (contract.guard("mensajeria", "send_to", call) or {}).get("error") == contract.FIELD_UNKNOWN
