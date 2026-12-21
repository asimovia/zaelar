"""The document card says which document each screen shows and the passage he is reading (V2-884 C8 step 5).

The sheet scrolls under his hand: «what does this part say?» means the passage on HIS screen, which the store cannot
know — it holds only the last `goto` (and a `goto` whose text the page does not carry marks nothing). The card says
`title` ("" = blank) and `at` (the marked passage after a `goto`, else the last heading above the top when he scrolls)
after every paint and on his scroll; a `show` or a `goto` is `?ordered` on each screen until it acks. Two screen
pairs; the rendered card through the real reporter into the real door. Disarms (named in the test): the card that
never reports → a line nothing confirms; no report on his scroll → the line keeps the passage he left; `at` following only
the document → a `goto` reads as confirmed.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from voice import screens
from widgets import state, state_decl, state_render, store
from tests.browser.unit.widgets.state_card import card_page, deliver, mount, posts, push, settle  # noqa: F401
from tests.on_screen import show, unconfirmed

ENGINE = pathlib.Path(__file__).resolve().parents[4]
PAIRS = [("desktop:aaa", "mobile:bbb"), ("desktop:aaa", "desktop:bbb")]
HEADS = ["Ingredientes", "Masa madre", "Amasado", "Horneado", "Reposo", "Emplatado"]
BODY = "\n\n".join(["# Receta de prueba"] + [f"## {h}\n\n" + ("Texto de esta parte. " * 40) for h in HEADS])


@pytest.fixture
def doc(tmp_path, monkeypatch):
    from server import canvas_api
    from widgets.documento import data
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    state._reset_for_tests()
    screens._reset_for_tests()
    assert data.apply_action("show", {"title": "Receta de prueba", "body": BODY}).get("ok") is not False

    def on(a, b):
        for d in (a, b):
            screens.attach(d)
        show({a: ["documento"], b: ["documento"]})
    yield data, on
    state._reset_for_tests()
    screens._reset_for_tests()


def _say(dev, n, full=False, **fields):
    return state.report("documento", {"dev": dev, "mount": "m1", "n": n, "full": full or n == 1, "patch": fields,
                                      "ack": state.stamp("documento")})[0]


def test_the_document_declares_its_state_and_it_is_shared():
    man = json.loads((ENGINE / "widgets/documento/manifest.json").read_text())
    assert man["screens"] == "shared" and state_decl.problem(man) is None and "adopt" not in json.dumps(man["state"])


@pytest.mark.parametrize("a,b", PAIRS)
def test_two_screens_each_its_passage_and_a_goto_waits_for_each_ack(doc, a, b):
    data, on = doc
    on(a, b)
    assert unconfirmed(state_render.clause("documento"))
    assert _say(a, 1, title="Receta de prueba", at="Masa madre") == 200 and _say(b, 1, title="Receta de prueba", at="") == 200
    assert state_render.clause("documento", dev=a).endswith(': title="Receta de prueba", at="Masa madre"')
    assert state_render.clause("documento", dev=b).endswith(': title="Receta de prueba"')
    assert data.apply_action("goto", {"text": "Reposo"}).get("ok") is not False
    for d in (a, b):
        assert "at=?ordered" in state_render.clause("documento", dev=d) and "title=?ordered" not in \
            state_render.clause("documento", dev=d), f"goto read wrong on {d}"
    assert _say(a, 2, full=True, title="Receta de prueba", at="Reposo") == 200
    assert "?ordered" not in state_render.clause("documento", dev=a)
    assert "at=?ordered" in state_render.clause("documento", dev=b), "one screen's ack confirmed the other"


def test_the_rendered_sheet_says_the_passage_marked_and_the_one_he_scrolls_to(doc, card_page):
    data, on = doc
    a, b = PAIRS[0]
    on(a, b)
    data.apply_action("goto", {"text": "Masa madre"})
    mount(card_page, "documento", {**data.view_data(), "_rev": state.stamp("documento")}, a)
    sent = posts(card_page)
    assert sent and sent[0]["full"] and sent[0]["patch"] == {"title": "Receta de prueba", "anchor": str(data.view_data()["focus"]["line"]), "at": "Masa madre"}, sent
    deliver("documento", sent)
    card_page.evaluate("""() => { const s = document.querySelector('.hbd-scroll');
        const h = [...s.querySelectorAll('h2')].find(x => x.textContent.includes('Amasado'));
        s.scrollTop = h.offsetTop + 2; }""")                                          # his hand on the page
    card_page.wait_for_timeout(600)
    sent = posts(card_page)
    deliver("documento", sent)
    assert state_render.clause("documento", dev=a).endswith(': title="Receta de prueba", at="Amasado"'), \
        f"his scroll was not said: {sent}"


def test_a_new_document_right_after_a_scroll_reads_the_new_one_after_the_dust_settles(doc, card_page):
    """Step-5 audit P2-1: a scroll armed a 300 ms report closed over the OLD document; a `show` within that window was
    then overwritten by the old title, acked at the new revision. The paint clears it, and a report said for data the
    screen no longer shows is dropped."""
    data, on = doc
    a, b = PAIRS[0]
    on(a, b)
    mount(card_page, "documento", {**data.view_data(), "_rev": state.stamp("documento")}, a)
    settle(card_page, "documento")
    card_page.evaluate("() => { const s = document.querySelector('.hbd-scroll'); s.scrollTop = 400; }")   # his hand
    card_page.wait_for_timeout(50)
    data.apply_action("show", {"title": "Informe Beta", "body": "# Informe Beta\n\nTexto."})
    push(card_page, {**data.view_data(), "_rev": state.stamp("documento")})
    settle(card_page, "documento")
    line = state_render.clause("documento", dev=a)
    assert line.endswith(': title="Informe Beta", at="Informe Beta"'), line


def test_the_marked_passage_is_on_screen_and_the_heading_is_measured_from_the_page(doc, card_page):
    """Step-5 audit P3: `.hbd-scroll` was not positioned, so `offsetTop` carried the header's height — a `goto` scrolled
    the mark ~67 px ABOVE the view while the line said it was there, and a heading 2 px from the top read as the one
    before. Measured from the page itself, the mark is in view and the heading is the right one."""
    data, on = doc
    a, b = PAIRS[0]
    on(a, b)
    data.apply_action("goto", {"text": "Horneado"})
    mount(card_page, "documento", {**data.view_data(), "_rev": state.stamp("documento")}, a)
    settle(card_page, "documento")
    inside = card_page.evaluate("""() => { const s = document.querySelector('.hbd-scroll').getBoundingClientRect();
        const m = document.querySelector('.hbd-focus').getBoundingClientRect(); return m.top >= s.top - 1 && m.top < s.bottom; }""")
    assert inside, "the marked passage was scrolled out of view"
    card_page.evaluate("""() => { const s = document.querySelector('.hbd-scroll');
        const h = [...s.querySelectorAll('h2')].find(x => x.textContent.includes('Amasado'));
        s.scrollTop = h.offsetTop - 8; }""")                                          # «Amasado» just below the top
    settle(card_page, "documento")
    assert state_render.clause("documento", dev=a).endswith(', at="Amasado"'), state_render.clause("documento", dev=a)


@pytest.mark.parametrize("a,b", [PAIRS[0], PAIRS[0][::-1]])
def test_a_wrapped_list_item_is_confirmed_only_in_view(doc, card_page, a, b):
    from nucleo.circuit import spec, verify
    data, on = doc
    on(a, b)
    screens.begin_turn(a)
    body = BODY + "\n\n- First choice\n- Second choice\n  with evidence\n- Last choice"
    data.apply_action("show", {"body": body, "title": "Choices"})
    payload = {"text": "with evidence"}
    goal = spec.render("documento", "goto", payload)
    assert data.apply_action("goto", payload)["ok"]
    assert verify.check(goal) is not True
    assert _say(b, 1, title="Choices", anchor=str(data.view_data()["focus"]["line"]), at="Second choice with evidence") == 200
    assert verify.check(goal) is not True
    mount(card_page, "documento", {**data.view_data(), "_rev": state.stamp("documento")}, a)
    settle(card_page, "documento")
    assert card_page.locator(".hbd-focus").all_text_contents() == ["Second choice with evidence"]
    assert verify.check(goal) is True, goal
    data.apply_action("show", {"body": "# Other", "title": "Other"})
    assert verify.check(goal) is not True


@pytest.mark.parametrize("body,query,tag", [
    ("See Circuit breakers below.\n\n- **3. Circuit breakers** — Purpose.\n- More", "Circuit breakers", "LI"),
    ("## Circuit design\n\nCircuit\nbreakers", "Circuit breakers", "P"),
    ("First\fpart\n\n|Field|\n|---|\n|Specific evidence|", "Specific evidence", "TR"),
    ("See Circuit breakers below.\n\n1. **Circuit breakers** — Purpose.", "Circuit breakers", "LI"),
    ("~~~\nFirst example\nLast example\n~~~", "First example", "PRE"),
    ("~~~\nFirst example\nLast example\n~~~", "Last example", "PRE"),
    ("See **Circuit breakers** below.\n\n* **Circuit breakers** — Purpose.", "Circuit breakers", "LI"),
    ("## Navigation\n\nNavigation appears here too.", "Navigation", "H2"),
    ("> - First item\n> - Second target", "Second target", "LI"),
])
def test_source_identity_survives_repeated_words_and_nested_nodes(doc, card_page, body, query, tag):
    from nucleo.circuit import spec, verify
    data, on = doc
    a, b = PAIRS[0]
    on(a, b)
    screens.begin_turn(a)
    data.apply_action("show", {"body": BODY + "\n\n" + body, "title": "Sections"})
    goal = spec.render("documento", "goto", {"text": query})
    assert data.apply_action("goto", {"text": query})["ok"]
    mount(card_page, "documento", {**data.view_data(), "_rev": state.stamp("documento")}, a)
    settle(card_page, "documento")
    assert card_page.locator(".hbd-focus").evaluate_all("nodes => nodes.map(n => n.tagName)") == [tag]
    assert verify.check(goal) is True


def test_delivery_is_independent_of_the_readers_position(doc, card_page):
    from nucleo.circuit import verify
    from nucleo.workers.widget_card import card
    guide = card("documento")["result"]["worker_guide"]
    assert all(field in guide for field in ("report.title", "report.at", "report.anchor"))
    data, on = doc
    a, b = PAIRS[0]
    on(a, b)
    screens.begin_turn(a)
    title = "A" * 60
    data.apply_action("show", {"body": BODY, "title": title + " additional detail"})
    goal = {"widget": "documento", "field": "report.title", "is": title, "exact": True}
    assert verify.check(goal) is not True
    mount(card_page, "documento", {**data.view_data(), "_rev": state.stamp("documento")}, a)
    settle(card_page, "documento")
    assert verify.check(goal) is True
    assert verify.check({**goal, "is": "Previous title"}) is False


@pytest.mark.parametrize("body,line", [("Circuit\nbreakers intro.\n\n## Other\n\n- **Circuit\n  breakers** — Purpose.", 6), ("Circuit\n\nNotes.\n\nCircuit\nbreakers", 5), ("- Intro\n- Circuit\n  breakers", 2)])
def test_phrase_start_is_the_actual_source_line(doc, body, line):
    data, _ = doc
    data.apply_action("show", {"body": body})
    assert data.apply_action("goto", {"text": "Circuit breakers"})["ok"]
    assert data.view_data()["focus"]["line"] == line


@pytest.mark.parametrize("body,query", [("Footnotes here.\n\nNotes on wiring.", "notes"),
                                        ("Network planning.\n\nWork plan here.", "work plan"),
                                        ("前言。\n\n关于电路保护的说明。", "电路保护"),
                                        ("Intro.\n\n__Notes__", "notes"),
                                        ("Intro.\n\nsee step 2\nof the plan", "step 2 of the plan"),
                                        ("Intro.\n\nAPI\n\nMore.", "API")])
def test_a_short_name_is_not_the_tail_of_another_word(doc, body, query):
    data, _ = doc
    data.apply_action("show", {"body": body})
    assert data.apply_action("goto", {"text": query})["ok"]
    assert data.view_data()["focus"]["line"] == 3


@pytest.mark.parametrize("query", ["Paso 2", "el segundo paso", "Paso 12"])
def test_a_number_belongs_to_the_target_row(doc, query):
    data, _ = doc
    data.apply_action("show", {"body": "- Paso 20\n- Paso 2\n- Paso 120\n- Paso 12"})
    assert data.apply_action("goto", {"text": query})["ok"]
    assert data.view_data()["focus"]["line"] == (4 if query == "Paso 12" else 2)


def test_fuzzy_match_uses_the_row_with_the_words(doc):
    data, _ = doc
    data.apply_action("show", {"body": "- Intro\n- Circuit breakers"})
    assert data.apply_action("goto", {"text": "the part about circuit breakers"})["ok"]
    assert data.view_data()["focus"]["line"] == 2
