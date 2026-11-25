"""Every action a card offers says where its «done» is read: a `done_when` (its end state, read where the effect lives) or
a `done_when_unreadable` with the reason nothing can be read back (said as not checked, never as done). `instant` no
longer counts (D3, 2026-11-25): an act's answer is never its own proof; the card's bookkeeping (`internal`) is exempt.

Desktop, 2026-11-14: `mensajeria:open` declared nothing, the circuit logged «sin condición declarada» and the turn said
«Hecho.» anyway. The debt this guard was born with (`_UNDECLARED`) reached zero on 2026-11-25 and left with D3: an
offered action with no end state is refused here AND at the build gate (`widgets/validator_actions._validate_end_states`),
so a generated widget never ships one.

Disarm: the gate's rule returning nothing → the generated card without end states passes → red.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[4]


#: Declared, but only in part until the state reports what they move (the state's filter cell, level 1 of the widget
#: protocol): `show_view` is checked when it names a `kind` and not when it names only a channel; `mail_folder` not at all.
_PARTIAL_UNTIL_F1: dict[str, set[str]] = {"mensajeria": {"show_view", "mail_folder"}, "contactos": {"show_view"}}


def _actions():
    for p in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        if p.parent.name.startswith(("_", ".")):
            continue
        for name, spec in ((json.loads(p.read_text(encoding="utf-8")).get("actions") or {}).items()):
            if isinstance(spec, dict):
                yield p.parent.name, name, spec


_ALL = list(_actions())


@pytest.mark.parametrize("wid,action,spec", _ALL, ids=[f"{w}:{a}" for w, a, _s in _ALL])
def test_every_action_says_how_its_done_is_checked(wid, action, spec):
    if spec.get("internal") is True:
        return                                         # the card's own bookkeeping: never offered, never told as done
    why = spec.get("done_when_unreadable")
    if "done_when_unreadable" in spec:
        assert isinstance(why, str) and why.strip(), f"{wid}:{action} — `done_when_unreadable` needs its reason"
    assert "done_when" in spec or "done_when_unreadable" in spec, (
        f"{wid}:{action} says «done» with nothing to check it: declare `done_when` (its end state, where the effect "
        f"lives) or `done_when_unreadable` (why it cannot be read) — `instant` no longer counts")


def test_the_debt_names_only_actions_that_exist():
    real = {(w, a) for w, a, _s in _ALL}
    assert not (stale := sorted((w, a) for w, acts in _PARTIAL_UNTIL_F1.items() for a in acts if (w, a) not in real)), stale


def test_the_build_gate_refuses_a_card_with_an_action_that_reads_nothing():
    """A generated card is refused with its reason, never shipped to fail later (D3)."""
    from widgets import validator_actions as va
    ok = {"actions": {"show": {"done_when": {"widget": "w", "field": "x", "expect": "changed"}},
                      "sync": {"internal": True},
                      "far": {"done_when_unreadable": "the far side keeps no trace of it"}}}
    assert va._validate_end_states(ok) is None
    bare = {"actions": {"show": {"instant": "a view: its answer is that screen"}}}
    assert "declare no end state" in str(va._validate_end_states(bare))
    short = {"actions": {"far": {"done_when_unreadable": "no"}}}
    assert va._validate_end_states(short)


# L5 (search plan, 2026-11-24): what puts something on ends when it plays or shows. An act that starts output (the
# derived effect `output.start`, `widgets.effects.of`) declares a `done_when` with at least one FIELD clause read live
# from what sounds or shows — never a row, and never a name of what was ordered (`state.order`, its keys or its store
# paths). Measured 2026-11-24 (engine bbd42806d); the debt only shrinks. Internal acts (the card's own bookkeeping,
# `ended`) are not his.
_NOT_LIVE: dict[str, set[str]] = {
}


def _reads_live(wid: str, spec: dict) -> bool:
    from nucleo.circuit import verify
    from widgets import runtime
    order = ((runtime.get(wid) or {}).get("state") or {}).get("order") or {}
    ordered = set(order) | {str(v) for v in order.values()}
    _mode, clauses = verify._clauses(spec.get("done_when") or {})
    return any(verify.kind_of(c) == "field" and str(c.get("field") or "") not in ordered for c in clauses)


def _starts():
    from widgets import effects
    return [(w, a, s) for w, a, s in _ALL if s.get("internal") is not True and effects.OUTPUT_START in effects.of(w, a)]


def test_what_puts_something_on_ends_on_what_plays_or_shows():
    starts = _starts()
    for wid, action, spec in starts:
        listed = action in _NOT_LIVE.get(wid, set())
        if _reads_live(wid, spec):
            assert not listed, f"{wid}:{action} now ends on what plays or shows — take it off `_NOT_LIVE`"
        else:
            assert listed, (f"{wid}:{action} starts output and ends on nothing read live: declare a `done_when` field "
                            f"of what sounds or shows (not a row, not a `state.order` name)")
    gone = sorted((w, a) for w, acts in _NOT_LIVE.items() for a in acts if (w, a) not in {(x, y) for x, y, _s in starts})
    assert not gone, f"listed acts no longer start output — take them off `_NOT_LIVE`: {gone}"


def test_the_live_rail_refuses_an_ordered_field():
    """The disarm, kept as a case: a start that ends on what was ORDERED is not live."""
    from widgets import runtime
    order = ((runtime.get("youtube") or {}).get("state") or {}).get("order") or {}
    some = next(iter(order.values()))
    assert not _reads_live("youtube", {"done_when": {"widget": "youtube", "field": some, "expect": "changed"}})
    assert _reads_live("youtube", {"done_when": {"widget": "youtube", "field": "report.playing", "is": "true"}})
