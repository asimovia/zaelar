"""Every action a card declares says how its «done» is checked: a `done_when` (its end state, judged by the circuit), a
`done_when_unreadable` with the reason nothing can be read back (said as not checked, never as done), or an explicit
`instant` with its reason (the op's own answer IS the end state: a view, the card's bookkeeping).

Desktop, 2026-11-14: `mensajeria:open` declared nothing, the circuit logged «sin condición declarada» and the turn said
«Hecho.» anyway. «Done» stands only on a checked end state, so an action with neither is refused here — for EVERY card,
every action, every manifest. The actions found undeclared on 2026-11-14 are listed in `_UNDECLARED`: the list only
SHRINKS (a listed action that now declares one fails until it leaves the list), and nothing new may join it.

Disarm: drop the `instant` of any view in a manifest → that action is undeclared and not listed → red.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[4]

#: Undeclared on 2026-11-14, the debt this guard was born with. Shrinks only (V2-903, «Session 2026-11-14 fixes»).
_UNDECLARED: dict[str, set[str]] = {
    "agenda": {"add_reminder", "dedupe_meetings", "restore_meeting", "done", "drop", "snooze", "not_now", "drop_project", "clear_all", "clear_range", "decline_proposal", "set_default_calendar", "update_task", "delete_task", "restore", "add_list", "rename_list", "clear_list", "delete_list"},
    "archivos": {"copy_file", "torrent_save", "torrent_remove", "torrent_poll"},
    "contactos": {"restore_contact", "set_favorite", "set_flag", "link_contact", "set_alias", "hide_contact", "add_phone", "add_email", "rename_group", "delete_group", "add_to_group", "set_agent"},
    "fotos": {"label_batch"},
    "imagenes": {"slideshow_stop", "clear", "wallpaper_clear"},
    "map": {"clear"},
    "mensajeria": {"chat_digest", "discard_draft"},
    "musica": {"favorite_current", "remove_from_playlist", "rename_playlist", "delete_playlist", "move_track", "release", "next", "seek", "previous", "volume_up", "volume_down", "set_volume", "queue", "queue_remove", "queue_move", "queue_clear", "shuffle", "repeat", "refresh"},
    "navegador": {"close", "scroll", "click", "type", "press", "automate"},
    "results": {"present", "append", "sources", "rejected", "progress", "criteria", "auth_done"},
    "timer": {"start", "pause", "reset"},
    "youtube": {"add", "ended", "remove", "move", "sort_list", "filter_list", "clear_list", "sync_platforms", "block_channel", "unblock_channel", "name_list", "captions_on", "captions_off", "clear_history", "follow_channel", "unfollow_channel", "channel_videos", "open_channel", "channel_tab", "close_channel", "refresh_channel", "channel_more", "channel_playlist", "sync_channels", "save_list", "open_list", "delete_list", "set_preference", "clear_preference", "add_results", "queue_search", "clear_search"}
}


#: Declared, but only in part until the state reports what they move (the state's filter cell, level 1 of the widget
#: protocol): `show_view` is checked when it names a `kind` and not when it names only a channel; `mail_folder` not at all.
_PARTIAL_UNTIL_F1: dict[str, set[str]] = {"mensajeria": {"show_view", "mail_folder"}}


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
    instant = spec.get("instant")
    if "instant" in spec:
        assert isinstance(instant, str) and instant.strip(), f"{wid}:{action} — `instant` needs its reason, as a sentence"
    why = spec.get("done_when_unreadable")
    if "done_when_unreadable" in spec:
        assert isinstance(why, str) and why.strip(), f"{wid}:{action} — `done_when_unreadable` needs its reason"
    declared = "done_when" in spec or "instant" in spec or "done_when_unreadable" in spec
    listed = action in _UNDECLARED.get(wid, set())
    if declared:
        assert not listed, f"{wid}:{action} now declares how its done is checked — take it off `_UNDECLARED`"
    else:
        assert listed, (f"{wid}:{action} says «done» with nothing to check it: declare `done_when` (its end state) or "
                        f"`instant: \"<why the op's answer is the end state>\"`")


def test_the_debt_names_only_actions_that_exist():
    real = {(w, a) for w, a, _s in _ALL}
    assert not (stale := sorted((w, a) for w, acts in _PARTIAL_UNTIL_F1.items() for a in acts if (w, a) not in real)), stale
    gone = sorted((w, a) for w, acts in _UNDECLARED.items() for a in acts if (w, a) not in real)
    assert not gone, f"listed actions no manifest declares any more — take them off: {gone}"


# L5 (search plan, 2026-11-24): what puts something on ends when it plays or shows. An act that starts output (the
# derived effect `output.start`, `widgets.effects.of`) declares a `done_when` with at least one FIELD clause read live
# from what sounds or shows — never a row, and never a name of what was ordered (`state.order`, its keys or its store
# paths). Measured 2026-11-24 (engine bbd42806d); the debt only shrinks. Internal acts (the card's own bookkeeping,
# `ended`) are not his.
_NOT_LIVE: dict[str, set[str]] = {
    "imagenes": {"slideshow"},
    "musica": {"next", "previous"},
    "youtube": {"queue_search", "ended"},   # `ended`: the player's own report, not declared `internal`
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
