"""V2-710 T0.2 · The generic data door, open to the Brain Worker it was built for.

## What was measured (2026-09-16)

`widgets/rows.py` was born from a sentence the operator said ABOUT THE WORKER:

> «Si el Brainworker puede acceder a los datos de la memoria de la agenda, puede perfectamente ver la
> estructura de los datos y borrarlo todo. […] Los guardarraíles, las tools, las hash tables de las
> acciones son para agilizar ciertas cosas. Pero el resto también tiene que ser posible.»

Everything got built except the last wire. `nucleo/cli/widget.py` documents `hbwidget rows` to the worker,
`read_widget` hands it the collection schema so it can write the expression, and then:

    classify_act("widget_data", {"widget_id": "agenda", "action": "rows.delete"}) -> deny
    classify_act("widget_data", {"widget_id": "agenda", "action": "rows.list"})   -> deny
    classify_act("widget_data", {"widget_id": "agenda", "action": "cancel_meeting"}) -> allow

because the `widget_data` branch resolves the mode with `frontend.action_mode`, which answers `None` for
anything not DECLARED in the manifest — and `rows.*` is not declared there BY DESIGN: it is the door for
what nobody declared. The denial then told the worker «LEE el widget primero y usa una de sus acciones
declaradas», advice it cannot follow, about the one capability built for this exact case. Net effect: the
generic door had no live caller at all (V2-540's class — a capability nobody can reach is one the model
narrates instead of using).

## Why ALLOW and not CONFIRM

The friction of this door is the RADIUS, not the verb (V2-707 F1): `rows.apply` runs one matching row and
refuses several with the count and the names until the operator says yes. Each row is executed through the
widget's OWN declared action, so the V2-705 contract, the external mirror, the canvas refresh and the
snapshot all still happen. Marking the door CONFIRM would put a second question in front of a gate that
already asks the right one, on `rows.list` too — a read.
"""
from __future__ import annotations

import asyncio

import pytest

from nucleo.cli.worker_policy import ALLOW, CONFIRM, DENY, classify_act


def _act(_kind, **payload):
    return classify_act(_kind, payload)


# ── 1 · the door answers the worker ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("op", ["list", "put", "patch", "delete"])
def test_every_generic_op_is_allowed_to_the_worker(op):
    assert _act("widget_data", widget_id="agenda", action=f"rows.{op}") == ALLOW, (
        f"rows.{op} is the door V2-707 F1 built FOR the worker; denying it leaves the door with no caller")


def test_the_door_does_not_depend_on_the_widget_declaring_it():
    """That is the whole point: it is the path for what nobody wrote an action for."""
    assert _act("widget_data", widget_id="lista_de_la_compra", action="rows.delete") == ALLOW


def test_a_widget_that_does_not_exist_is_still_refused_downstream_not_here():
    """`classify_act` is policy, not existence: `worker_api` resolves the widget and answers `not_found`.
    Pinned so nobody re-adds a catalog lookup here and re-closes the door by a different route."""
    assert _act("widget_data", widget_id="", action="rows.list") == ALLOW


# ── 2 · what the change must NOT move ─────────────────────────────────────────────────────────────────────

def test_a_declared_FAST_action_is_still_allowed():
    """V2-965: one appointment named by its id runs (radius 1); with no id the call names nothing and asks."""
    assert _act("widget_data", widget_id="agenda", action="cancel_meeting", payload={"meetingId": "m1"}) == ALLOW
    assert _act("widget_data", widget_id="agenda", action="cancel_meeting") == CONFIRM


def test_an_UNDECLARED_named_action_is_still_denied():
    """The `rows.` prefix is the door. An invented verb is still an invented verb."""
    assert _act("widget_data", widget_id="agenda", action="nuke_everything") == DENY


def test_an_outward_facing_action_still_asks():
    """`push_channel` had no executor and is gone (V2-851 F2): a worker's send crosses the message door
    (`test_a_worker_that_read_a_stranger_asks_before_it_sends.py`)."""
    assert _act("push_channel", channel="whatsapp") == DENY


def test_an_operator_only_tool_is_still_denied():
    assert _act("use_tool", tool="delete_widget") == DENY


def test_an_action_the_widget_declares_his_own_control_is_denied_to_a_worker():
    """CRIT-K26: a manifest's `"worker": false` (his view, his player) is DENIED to a Brain Worker; the same widget's
    other declared acts still pass, and a data op is never his alone (V2-965: an alias is a contact's data)."""
    assert _act("widget_data", widget_id="youtube", action="show_tab") == DENY
    assert _act("widget_data", widget_id="youtube", action="add") == ALLOW
    assert _act("widget_data", widget_id="contactos", action="set_alias") == ALLOW


#: Every producer (a card whose state reports `playing`) splits its acts in two (V2-950 L1/L2, point 4): the plays a
#: worker DELIVERS to him stay open (V2-860 T3.2), and what drives his player — its queue, its screen, its controls,
#: a search that fills the card — is his own control, so a worker never uses the player as its own search engine.
#: Since V2-965 a producer's DATA ops (its queue edits) are the worker's too (CRIT-K26): only his screen and his speaker
#: stay his.
PRODUCER_PLAYS = {"youtube": {"load", "queue_search", "play_result", "add", "add_results", "remove", "clear_list"},
                  "musica": {"play", "play_result", "play_album", "play_playlist", "queue", "queue_clear"},
                  "stories": {"create", "write_chapter", "inspect", "configure_audio", "export_text"}}
PRODUCER_HIS = {"youtube": {"search", "channel_videos", "show_history", "suggest", "play",
                            "pause", "next", "show_tab", "volume_up", "open_channel"},
                "musica": {"search", "pause", "next", "seek", "set_volume", "open_view", "back",
                           "shuffle", "take_over"},
                "stories": {"open_book", "render_audio", "read", "play", "pause", "resume"}}


def test_every_producer_is_split():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[4] / "widgets"
    producers = {p.parent.name for p in root.glob("*/manifest.json")
                 if "playing" in ((json.loads(p.read_text()).get("state") or {}).get("report") or {})}
    assert producers == set(PRODUCER_PLAYS), f"a producer with no declared split: {producers ^ set(PRODUCER_PLAYS)}"


def _producers() -> dict:
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[4] / "widgets"
    out = {}
    for p in root.glob("*/manifest.json"):
        m = json.loads(p.read_text())
        if "playing" in ((m.get("state") or {}).get("report") or {}):
            out[p.parent.name] = m.get("actions") or {}
    return out


def test_what_changes_his_screen_is_his_on_every_producer():
    """The same split for every producer, read from its manifest: an action that changes the view he is looking at
    (`view: true`, or the `present.mount` effect) is his own control, so it declares `"worker": false`."""
    open_views = sorted(f"{w}:{a}" for w, acts in _producers().items() for a, spec in acts.items()
                        if isinstance(spec, dict) and (spec.get("view") or "present.mount" in (spec.get("effects") or []))
                        and spec.get("worker") is not False)
    assert not open_views, f"a worker could change his screen through: {open_views}"


@pytest.mark.parametrize("wid,action,want", sorted(
    [(w, a, ALLOW) for w, acts in PRODUCER_PLAYS.items() for a in acts]
    + [(w, a, DENY) for w, acts in PRODUCER_HIS.items() for a in acts]))
def test_a_worker_delivers_a_play_but_never_drives_his_player(wid, action, want):
    assert _act("widget_data", widget_id=wid, action=action) == want, f"{wid}:{action}"


# ── 3 · and the radius still is the friction, through the worker's own door ──────────────────────────────

@pytest.fixture
def agenda(tmp_path, monkeypatch):
    """ISOLATED store — never the operator's real calendar."""
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "_last_hash", {})
    from widgets.agenda import data as ag
    db = ag.load_db()
    db["meetings"] = [
        {"id": "m1", "title": "Dentist", "date": "2035-01-01", "startTime": "17:00"},
        {"id": "m2", "title": "Meeting with Cryptonite", "date": "2035-01-02", "startTime": "17:00"},
        {"id": "m3", "title": "Crypto standup", "date": "2035-01-03", "startTime": "09:00"},
    ]
    store.save(ag.WIDGET_ID, db)
    return ag


def _rows(op, body):
    from widgets import server_api
    return asyncio.run(server_api.brain_action("agenda", f"rows.{op}", body))


def test_one_row_runs(agenda):
    res = _rows("delete", {"collection": "meetings", "where": {"title": "Dentist"}})
    assert res.get("ok") is True and res.get("done") == 1, res
    assert [m["title"] for m in agenda.load_db()["meetings"]] == ["Meeting with Cryptonite", "Crypto standup"]


def test_several_rows_ask_with_the_count_and_the_names(agenda):
    res = _rows("delete", {"collection": "meetings", "where": {"title~": "crypto"}})
    assert res.get("ok") is False and res.get("needs_confirm") is True, res
    assert res.get("n") == 2 and len(res.get("names") or []) == 2
    assert len(agenda.load_db()["meetings"]) == 3, "nothing may run while the question is open"
