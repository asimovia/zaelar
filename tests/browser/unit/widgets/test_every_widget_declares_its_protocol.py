"""Every widget declares its protocol: where one can GO inside it, what it KEEPS, and what can be DONE — each handler of
today covered by exactly one class of a closed set (`widgets/validator_protocol.py`).

Desktop, 2026-11-25 («entra en el grupo»): the model had 42 verbs on the messages card, nine of them navigation with
their own names and fields, and while it tried them it ran `readchat` — a write in his real WhatsApp — twice. A widget
says in its own words where one can go and how each item is named, and every handler has ONE class; the class is
derived from that coverage, never written twice.

The sweep goes widget by widget: a card with no `protocol` block yet is listed in `_NO_PASS`, which only SHRINKS (a
listed card that now declares one fails until it leaves the list; nothing new may join it). The checks are of the
declaration each card makes — not that every card has the same targets.

Disarms: drop a handler from the coverage → «covered by no target»; a target with a `via` that leaves → red; take a
`report.screen` value out of `card_only` → «reached by nothing»; a `resolver` naming no function → red.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from widgets import actions as wactions, brief, effects, state_decl
from widgets import validator_protocol as vp

ENGINE = Path(__file__).resolve().parents[4]

#: Cards whose pass has not been made yet (2026-11-25). Shrinks only.
_NO_PASS = {"clock", "search"}

#: How many actions each card offers the model today (`brief.offered_by_screen`, every screen). Only goes DOWN: the
#: protocol's levels replace verbs by targets and variants, never add one beside them.
_OFFERED = {"stories": 11, "activity": 2, "cycling": 26, "agenda": 34, "archivos": 22, "clock": 0, "contactos": 24, "documento": 6, "fotos": 6,
            "imagenes": 11, "map": 19, "markets": 3, "mensajeria": 40, "musica": 33, "navegador": 12, "results": 14,
            "search": 0, "timer": 4, "youtube": 54}
# 2026-12-24 map 17 → 19: V2-980-T6 tell_place and quiet_place, his notice on one saved place turned on and off (a
# `set` act, `place_voice`); the card's toggle on each saved place calls them, so neither is internal.
# 2026-12-23 map 16 → 17: V2-980-T5 road_ahead, what is on the road ahead from the public traffic sources (his
# question, and the guiding screen's heartbeat), offered on the route only.
# 2026-12-23 map 12 → 16: landed before this row moved, the route's own voice (mute_guidance, unmute_guidance;
# operator, 2026-12-22) and V2-980-T3 repeat_turn; then V2-980-T4 set_view, how a guided trip is drawn (never how he
# travels: set_mode). All four are offered on the route only.
# 2026-12-17 V2-976-T16: the map declares its saved places and trip fields.
# map 6 → 12: saving, forgetting and resolving places operate independently of temporary pins.
# Travel options change mode or origin without picking another destination. Diagnostics probe public points.
# map 4 → 6: driving guidance has a start and a stop. Neither selecting a pin nor clearing the list
# controls a GPS session. The route calculation is internal to the screen.
# youtube 47 → 54 on 2026-12-10 (V2-952 T4): saved lists became collections with their own page; creating one,
# playing one, adding a shown video to one, removing, moving, renaming and leaving its page had no act on any layer.
# One act each, the variants of the protocol's `add_list`/`edit_list`/`play`, plus `list_closed`.
# cycling 25 → 26 on 2026-12-10 (V2-961 L2, §12.4): `save` — stop no longer saves (it holds the ride and asks), so saving
# had no act of its own; continue is resume, not a new act.
# cycling 24 → 25 on 2026-12-09 (V2-961 P4b, R1): `restore_ride` — the way back from a trim had no act; confirmed, no
# `on` scope (measured by text ES+EN from the rides list).
# cycling 23 → 24 on 2026-12-09 (V2-961 P4b): `trim_ride` — cutting a saved ride's start or end had no act on any
# layer; one confirmed act with no `on` scope (measured by text ES+EN from the ride's page and from the rides list).
# cycling 22 → 23 on 2026-12-09 (V2-961 P3b): `lap` — a lap had no act on any layer; one control scoped `on`
# `recording` at first; measured by text, a lap asked from another screen was not served (a stop and a start ran
# instead), so it is offered from every screen like `pause`. Its figures are worked out at the save.
# mensajeria 38 → 39 on 2026-11-26 (4.635): `discard_draft` was a row verb nothing could reach (the OPEN row names no
# verbs, the widget door refuses a row verb), so a held draft could not be dropped by voice; it is offered now.
# mensajeria 39 → 40 on 2026-12-01 (V2-955 M5c): `edit_group` — a group's name, description, a member's role and
# its link revoked had no act at all on any layer; one act with roles as data, the variants of the protocol's own
# `edit_group`, not one verb each.
# documento 5 → 6 on 2026-12-01 (4.720, INI-042 H3): `read` says the sheet aloud to its end — no verb or target
# could: `goto` moves the card, and the model's own reply is two short sentences.


def _manifests():
    for p in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        if not p.parent.name.startswith(("_", ".")):
            yield p.parent.name, json.loads(p.read_text(encoding="utf-8"))


_ALL = list(_manifests())
_DECLARED = [(w, m) for w, m in _ALL if "protocol" in m]
_IDS = [w for w, _m in _ALL]


@pytest.mark.parametrize("wid,man", _ALL, ids=_IDS)
def test_a_card_declares_its_protocol_or_is_owed(wid, man):
    declares = "protocol" in man
    if wid in _NO_PASS:
        assert not declares, f"{wid} declares its protocol now — take it off `_NO_PASS`"
    else:
        assert declares, f"{wid} declares no `protocol`: its targets, collections and acts (validator_protocol.py)"
        assert vp.problem(man) is None, vp.problem(man)


def test_the_debt_names_only_cards_that_exist():
    assert not (gone := sorted(_NO_PASS - set(_IDS))), f"no such card any more — take it off `_NO_PASS`: {gone}"


@pytest.mark.parametrize("wid,man", _ALL, ids=_IDS)
def test_what_a_card_offers_only_goes_down(wid, man):
    acts = man.get("actions") if isinstance(man.get("actions"), dict) else {}
    offered = len({n for names in brief.offered_by_screen(acts).values() for n in names}) if acts else 0
    assert wid in _OFFERED, f"{wid} is a new card: give it its row in `_OFFERED`"
    assert offered <= _OFFERED[wid], f"{wid} offers {offered} actions, {_OFFERED[wid]} before — the sweep only shrinks"
    assert offered == _OFFERED[wid], f"{wid} offers {offered} now: lower its row in `_OFFERED` to keep the ratchet"


#: Targets resolved by the generic scorer (`widgets/refs.py`) instead of the card's own function. Shrinks only.
_GENERIC_RESOLVER = {("contactos", "contact"), ("contactos", "members"), ("archivos", "folder"),
                     ("archivos", "file_folder"), ("youtube", "channel"), ("youtube", "list"),
                     ("results", "item"), ("imagenes", "photo"),
                     ("map", "place")}
#: Targets the card cannot confirm (`done_when_unreadable`): its report does not carry what they move yet (the state's
#: level 1 adds those fields). Shrinks only.
_UNCONFIRMED = {("mensajeria", "folder"), ("mensajeria", "group_tab"), ("mensajeria", "more"), ("mensajeria", "tab"),
                ("agenda", "back"), ("agenda", "day"), ("agenda", "list"), ("agenda", "meeting"),
                ("contactos", "list"), ("archivos", "file_folder"), ("archivos", "search_cleared"),
                ("documento", "section"), ("youtube", "channel_tab"), ("youtube", "filter"),
                ("youtube", "more"), ("results", "layout"), ("results", "scroll")}
_TARGETS = [(w, n, t) for w, m in _DECLARED for n, t in (vp.block(m).get("targets") or {}).items()]
_ITEMS = [(w, n, t) for w, n, t in _TARGETS if t.get("kind") == "item"]


@pytest.mark.parametrize("wid,name,target", _ITEMS, ids=[f"{w}:{n}" for w, n, _t in _ITEMS])
def test_a_card_resolves_its_own_items(wid, name, target):
    if (wid, name) in _GENERIC_RESOLVER:
        assert target.get("resolver") == vp.GENERIC_RESOLVER, f"{wid}:{name} has its own resolver now — take it off"
        return
    assert callable(vp.resolver_of(wid, target)), (
        f"{wid}:{name}: `resolver` names no function of the card ({target.get('resolver')!r})")


@pytest.mark.parametrize("wid,name,target", _TARGETS, ids=[f"{w}:{n}" for w, n, _t in _TARGETS])
def test_a_target_the_card_cannot_confirm_is_owed(wid, name, target):
    owed = "done_when_unreadable" in target
    assert owed == ((wid, name) in _UNCONFIRMED), (
        f"{wid}:{name} " + ("cannot be confirmed: list it in `_UNCONFIRMED`" if owed else
                            "is confirmed now — take it off `_UNCONFIRMED`"))


def test_the_target_debts_name_only_targets_that_exist():
    real = {(w, n) for w, n, _t in _TARGETS}
    assert not (gone := sorted((_GENERIC_RESOLVER | _UNCONFIRMED) - real)), f"no such target any more: {gone}"


def _with_class(cls: str):
    return [(w, h, m) for w, m in _DECLARED for h, cs in vp.class_of(m).items() if cs == {cls}]


_GO = _with_class("go")


@pytest.mark.parametrize("wid,handler,man", _GO, ids=[f"{w}:{h}" for w, h, _m in _GO])
def test_going_somewhere_never_leaves_and_never_asks(wid, handler, man):
    spec = man["actions"][handler]
    assert not effects.spec_leaves(spec), f"{wid}:{handler} is a target's handler and reaches the world outside"
    assert effects.OUTPUT_START not in effects.of(wid, handler), f"{wid}:{handler} goes somewhere and starts sound: `control`"
    assert wactions.classify(spec, handler) == wactions.FAST, f"{wid}:{handler} takes the card somewhere and asks first"


_INTERNAL = _with_class("internal")


@pytest.mark.parametrize("wid,handler,man", _INTERNAL, ids=[f"{w}:{h}" for w, h, _m in _INTERNAL])
def test_the_cards_own_bookkeeping_is_never_offered(wid, handler, man):
    offered = {n.split("(")[0] for names in brief.offered_by_screen(man["actions"]).values() for n in names}
    assert handler not in offered, f"{wid}:{handler} is `internal` and the model is offered it"


@pytest.mark.parametrize("wid,man", _DECLARED, ids=[w for w, _m in _DECLARED])
def test_every_screen_the_card_reports_is_reached_or_only_from_the_card(wid, man):
    field = vp.screen_field(man)
    if not field:
        return
    _kind, values = state_decl.type_of(state_decl.report_fields(man.get("state"))[field])
    reached = vp.screens_reached(man) | set(vp.block(man).get("card_only") or [])
    assert not (lost := sorted(set(values) - reached)), (
        f"{wid}: the screens {lost} are reached by no target — declare the target, or list them in `card_only`")


# ── the format itself, on a card nobody shipped ──────────────────────────────────────────────────────────────────


def _sample() -> dict:
    """A generated-style card: two handlers to go, one to edit, one internal."""
    return {"id": "notes", "uses": [],
            "state": {"order": {"view": "view"}, "report": {"screen": {"type": "enum:list|note", "follows": "view"}}},
            "actions": {"show": {"direct": True, "view": True}, "open": {"direct": True, "view": True},
                        "star": {"direct": True}, "sync": {"internal": True}},
            "protocol": {
                "collections": {"notes": {"home": "zaelar", "named_by": ["name", "number"]}},
                "targets": {
                    "list": {"kind": "section", "values": ["all", "starred"], "via": "show", "args": {"value": "filter"},
                             "lands_on": ["list"],
                             "done_when": {"widget": "notes", "field": "report.screen", "is": "list"}},
                    "note": {"kind": "item", "collection": "notes", "resolver": "notes/find:by_name", "via": "open",
                             "args": {"name": "title", "number": "n"},
                             "done_when": {"widget": "notes", "field": "report.screen", "is": "note"}}},
                "acts": {"edit_note": {"class": "edit", "collection": "notes", "by": "as", "to": {"starred": "star"}}},
                "internal": ["sync"]}}


def test_a_card_nobody_shipped_declares_by_the_same_format():
    man = _sample()
    assert vp.problem(man) is None
    assert vp.class_of(man) == {"show": {"go"}, "open": {"go"}, "star": {"edit"}, "sync": {"internal"}}


@pytest.mark.parametrize("break_it,said", [
    (lambda p: p["internal"].clear(), "covered by no target"),
    (lambda p: p["internal"].append("star"), "more than one class"),
    (lambda p: p["acts"]["edit_note"].update({"class": "delete"}), "class is one of"),
    (lambda p: p["acts"]["edit_note"].pop("collection"), "names the declared `collection`"),
    (lambda p: p["targets"]["note"].update({"via": "zoom"}), "is not one of the card's actions"),
    (lambda p: p["targets"]["note"].update({"args": {"id": "noteId"}}), "args keys are"),
    (lambda p: p["targets"]["note"].pop("done_when"), "one of the two"),
    (lambda p: p["targets"]["list"].pop("values"), "closed `values`"),
    (lambda p: p["collections"]["notes"].update({"home": "dropbox"}), "home is `zaelar`"),
    (lambda p: p["targets"]["note"].pop("resolver"), "resolver names the card's own function"),
    (lambda p: p["targets"]["list"].update({"via": ["show", "open"]}), "no two share one"),
], ids=["uncovered", "twice", "class", "collection", "via", "args", "unconfirmed", "values", "home", "resolver",
        "two_handlers"])
def test_a_broken_declaration_is_refused_with_its_reason(break_it, said):
    man = _sample()
    break_it(man["protocol"])
    assert said in str(vp.problem(man) or ""), vp.problem(man)
