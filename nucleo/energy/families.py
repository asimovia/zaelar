# SPEND FAMILIES — the one table that says what each kind of paid work IS, read by the lease gate (`lease_gate.check`).
# Running out of Energy stops what THINKS (a model, a worker, a decision, an agent, the voice), never the system: a
# SERVICE kind (an index, an embedding) refused without a lease falls to its free provider and blows nothing, and work
# that spends nothing (a widget action, a connector syncing, a contact lookup) never asks at all. A new door declares
# its kind HERE; an undeclared kind is read as thinking (fail closed: unknown spend is never free).
from __future__ import annotations

THINKS = "thinks"       # refused without a lease; the refusal is the out-of-credit state (`limits.note_exhausted`)
SERVICE = "service"     # refused without a lease, silently: the caller already degrades to a free provider

FAMILY: dict[str, str] = dict(   # a record of declared kind names, read by key
    llm=THINKS,        # any model call (egress, the hot client, triage, memory ingest)
    worker=THINKS,     # opening a Brain Worker (`runstate.blocks_new_work`)
    decision=THINKS,   # the decision model (`nucleo/jev`)
    agent=THINKS,      # a paid call to an agent on the network (`nucleo/mesh_call`)
    voice=THINKS,      # opening a voice session: speech-to-text and text-to-speech spend for its whole life
    search=SERVICE,    # a paid search index; without a lease `search/providers/keys` hands out no key
    embed=SERVICE,     # a paid embedding; without a lease `memory/embeddings` falls back to the local one
)


def family(kind: str) -> str:
    return FAMILY.get(str(kind or ""), THINKS)


def thinks(kind: str) -> bool:
    return family(kind) == THINKS
