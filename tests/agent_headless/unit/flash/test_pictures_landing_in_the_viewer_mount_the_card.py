"""Pictures landing in the viewer are a MOUNT, not a drag (2026-10-11, `show-real-photo-of-a-new-car__us`).

The round filed three `⛔ show-drag` verdicts on `imagenes` in a plain show/select flow. Who emitted them: the
picture search (`image_turn.execute`) emitted a bare `show` after loading the viewer, and the generic data-op path
(`widget_data_turn`) emitted a bare `show` after `select` on a card already open. Neither said WHICH action put the
card up, and the arbiter can only call a mount a mount when the emit names the action the card declares.

Three mechanisms, each one a measured half of the fix:
  1. `effects.of("imagenes", "show")` carries `present.mount`, derived from the action's own `done_when`
     (`field: items, expect: present`) — the card goes from empty to holding what he asked to SEE.
  2. the arbiter answers `content-mount` for a `show` that carries that effect; a bare show and a lens (`select`)
     still earn nothing.
  3. the two emitters name the action: the search goes through the one door (`canvas_visibility.present`), and the
     data-op path does not raise a card already in front of him.

Disarm: with `_fills_the_card` returning False the first two tests go red; with the `action` dropped from the
`widget_data_turn` emit the source test goes red.
"""
from __future__ import annotations


from nucleo.acts import visibility as cv
from widgets import effects as fx

SAID = "I don't see any photo — you just said here they are. Send the actual pic."


def test_the_viewer_declares_that_its_show_fills_it():
    assert fx.PRESENT_MOUNT in fx.of("imagenes", "show")
    assert fx.PRESENT_MOUNT not in fx.of("imagenes", "select"), "a lens over an open app mounts nothing"
    assert not fx._fills_the_card("youtube", {"widget": "youtube", "field": "videoId", "expect": "changed"}), \
        "`changed` is a different video, not content arriving (the player's mount rides its production instead)"
    assert fx._fills_the_card("x", {"all": [{"widget": "x", "field": "a", "expect": "present"}]})
    assert not fx._fills_the_card("x", {"widget": "y", "field": "a", "expect": "present"})


def test_the_door_lets_the_filling_show_through_and_names_its_action(monkeypatch):
    got = []
    assert cv.present("imagenes", reason="producer-mount", action="show", src="turn:e_1", known=[],
                      emit=lambda k, l, extra: got.append((k, l, extra))) is True
    assert got and got[-1][:2] == ("widget", "show") and got[-1][2]["action"] == "show"
    got.clear()
    assert cv.present("imagenes", reason="producer-mount", action="show", src="turn:e_1", known=["imagenes"],
                      emit=lambda k, l, extra: got.append((k, l, extra))) is False, "an open viewer is not raised again"


def test_a_view_that_paints_its_own_card_mounts_it():
    """The manager brings a card only for an act that carries `present.mount` (`acts_widget._mount`). In the sandbox
    demo of 2026-11-22 «show me some videos of the spacex starship tests» ran `youtube:search` and said «up on
    screen» with no player there, and «show me what i've got tomorrow» ran `agenda:show_day` with no agenda; «write me a one page summary… in a document» ran `documento:show` with no
    document there: views
    whose whole output is what the card now shows, declared as such in their manifests."""
    for wid, action in (("youtube", "search"), ("agenda", "show_day"), ("agenda", "show_tasks"), ("musica", "search"),
                        ("documento", "show")):
        assert fx.PRESENT_MOUNT in fx.of(wid, action), f"{wid}:{action} would paint a card that is not on screen"
