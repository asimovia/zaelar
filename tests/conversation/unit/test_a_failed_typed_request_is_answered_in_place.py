"""A failed run of typed entries is answered in place, and a derived figure carries what it rests on (node 13.85,
V2-941).

A provider that fails with nothing done no longer closes the turn with «I lost that» (INI-103-T2): the turn is
pending — its request open with its stall mark, ONE owed line (on his screen for typed entries, by voice for his
voice), and the pulse gives its batch back to run again. What landed is still said in place
(`test_a_run_that_acted_and_lost_its_answer_says_what_landed`).

The live suite's first T1-en reply was blocked by two `derived` claims with no `op`: the order's schema makes a claim
EITHER a figure in the evidence OR a derived one whose `op` and `operands` are required, the operations being the
package's own (`claims.OPS`).
"""
from __future__ import annotations

from conversation.manager.claims import OPS
from conversation.ports import Failed
from nucleo.conversation_host import model
from tests.conversation.unit.convkit import ACCT, Harness


def _failing(h):
    h.model.default = lambda ids: [Failed("ReadError: ", "provider")]


def _commands(h):
    return [p.get("command") for k, lab, p in h.tel.events if k == "conv_run" and lab == "command"]


def test_a_typed_request_whose_run_fails_is_left_pending_with_one_line_on_his_screen(store):
    """Both models failed with nothing done (INI-103-T2): the turn is pending, never closed — no line in place, ONE
    owed line on his screen (typed: never by voice), the request open with its stall mark, and the pulse tries again."""
    h = Harness(store, grace=False)
    _failing(h)
    h.typed("w1", 0)
    h.settle(2000)
    assert h.mouth.orders == [] and h.closes() == []                               # nothing said, nothing closed
    assert {k: (r["text"], r["voice"]) for k, r in h.owed.rows.items()} == {"conv:pending:r_iv_000001": ("pending", False)}
    assert "pending" in _commands(h) and "relay" in _commands(h)
    assert not [p for k, lab, p in h.tel.events if k == "conv_run" and lab == "ended"]
    row = h.conv.store.view(ACCT).get("items", "r_iv_000001")
    assert row["state"] == "open" and row["data"]["stall"]["tries"] == 1
    assert list(h.conv.pending) == ["r_iv_000001"]
    h.conv.revive(h.conv.cfg.liveness_ms)                                          # the pulse gives it back once
    h.settle(2000)
    assert list(h.owed.rows) == ["conv:pending:r_iv_000001"] and h.closes() == []  # a second try: no second line
    assert h.conv.store.view(ACCT).get("items", "r_iv_000001")["data"]["stall"]["tries"] == 2


def test_his_voice_in_the_batch_owes_the_pending_line_by_voice(store):
    h = Harness(store, grace=False)
    _failing(h)
    h.utter([(["w1"], 0)])
    assert {k: (r["text"], r["voice"]) for k, r in h.owed.rows.items()} == {"conv:pending:r_iv_000001": ("pending", True)}
    assert [(o.text, tuple(o.channels), o.origin) for o in h.mouth.orders] == [("pending", ("voice",), "notice")]
    assert h.closes() == []                                                        # said by the ledger, never closed


def test_a_derived_claim_requires_its_operation_and_operands():
    items = model.ORDERS["reply"]["properties"]["claims"]["items"]["anyOf"]
    fact, derived = items
    assert {"op", "operands", "derived"} <= set(derived["required"]) and derived["properties"]["derived"]["enum"] == \
        [True]
    assert fact["properties"]["derived"]["enum"] == [False] and "op" not in fact["properties"]
    assert set(derived["properties"]["op"]["enum"]) == set(OPS) and derived["properties"]["operands"]["minItems"] == 1
