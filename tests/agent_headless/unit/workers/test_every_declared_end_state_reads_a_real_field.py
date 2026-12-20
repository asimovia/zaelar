"""V2-776 · Every `done_when` a widget declares names a field its view actually has (node 3.109).

Audit 2026-09-30: 14 of 242 actions declared an end state, and the actions the v1 demo fires most (the
search, the picture set, the range, the append) declared none — their failures reached nobody. Coverage is
growing, and a clause over a field the view does not have reads `None` forever: an end state that can never
be judged, which is the silent version of the defect. This walks every declared template.
"""
import importlib
import json
import pathlib

import pytest

from nucleo.circuit import verify

ROOT = pathlib.Path(__file__).resolve().parents[4] / "widgets"


def _templates():
    out = []
    for m in sorted(ROOT.glob("*/manifest.json")):
        for action, spec in (json.loads(m.read_text(encoding="utf-8")).get("actions") or {}).items():
            if isinstance(spec, dict) and spec.get("done_when"):
                for c in verify._clauses(spec["done_when"])[1]:
                    out.append((m.parent.name, action, c))
    return out


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))


def test_the_scripted_actions_declare_their_end_state():
    have = {(w, a) for w, a, _ in _templates()}
    for pair in [("youtube", "search"), ("youtube", "play_result"), ("youtube", "pause"), ("imagenes", "show"),
                 ("imagenes", "wallpaper"), ("markets", "range"), ("documento", "append"),
                 ("mensajeria", "send_to"), ("agenda", "add_meeting")]:
        assert pair in have, pair


@pytest.mark.parametrize("wid,action,clause", _templates(), ids=lambda v: v if isinstance(v, str) else "")
def test_a_field_clause_names_a_field_of_the_view(seeded, wid, action, clause):
    if verify.kind_of(clause) != "field":
        return
    from nucleo.circuit import reported
    if reported.field_of(clause):   # V2-884: what the app REPORTS — a field its declared report names
        from widgets import state_decl
        assert reported.field_of(clause) in state_decl.report_fields(state_decl.of(wid)), f"{wid}:{action} → {clause}"
        return
    view = importlib.import_module(f"widgets.{wid}.data").view_data()
    head = str(clause["field"]).split(".", 1)[0]
    assert head in view or "absent_is" in clause, f"{wid}:{action} reads «{head}», which {wid}'s view does not have"


def test_a_key_the_view_omits_until_set_reads_as_its_declared_absence(seeded):
    """S3 (passes 63, 66, 67): «Done.» over a refused `detail`. `results.view` is written only once set, so the
    clause read None — unverifiable — and the failure reached nobody. Absent is «list», and «list» is not detail."""
    from nucleo.circuit import spec
    dw = spec.render("results", "detail", {"url": "https://shop.invalid/row"})
    assert verify.check(dw) is False


def test_an_op_on_an_instance_is_judged_on_that_instance(seeded):
    """Demo pass 70, S2/S3: the ops ran on `results::<errand>` and their end state read the bare `results` card."""
    from nucleo.circuit import spec
    dw = spec.render("results::abc-ls1", "layout", {"layout": "compare"})
    assert verify._clauses(dw)[1][0]["widget"] == "results::abc-ls1"


def test_an_add_that_found_nothing_new_is_not_declared_a_failure(seeded):
    """Demo pass 70, I2: the picture lane added the new photos, the model's own `add` then merged nothing new, and
    «items changed» read unmet — the circuit said «I couldn't pull those up» over photos on screen. Since D3
    (2026-11-25) every act declares an end state, so `add` has one: with nothing new merged it must not read unmet.
    V2-965 declared the viewer's `items` rows, so the clause is now READ: the pictures on screen are its end state."""
    from nucleo.circuit import spec
    from widgets.imagenes import data as imagenes
    assert imagenes.apply_action("add", {"items": [{"url": "https://pic.invalid/a.jpg", "title": "a"}]})["ok"]
    assert verify.check(spec.render("imagenes", "add", {"items": []})) is not False


@pytest.mark.parametrize("mixed", [False, True])
def test_picture_add_reads_the_requested_identity(seeded, mixed):
    from nucleo.circuit import spec
    from widgets.imagenes import data as images
    old = {"url": "https://pic.invalid/a.jpg", "title": "Sky"}
    assert images.apply_action("show", {"items": [old]})["ok"]
    wanted = {"image": " https://pic.invalid/A.jpg ", "title": "Sky"}
    payload = {"items": ([{}, old] if mixed else []) + [wanted]}
    goal = spec.render("imagenes", "add", payload)
    assert verify.check(goal) is False
    assert images.apply_action("add", {"items": [{"url": "/widgets/other.jpg"}]})["ok"]
    assert verify.check(goal) is False
    assert images.apply_action("add", payload)["ok"]
    assert verify.check(goal) is True
    assert not images.apply_action("add", payload)["ok"]
    assert spec.render("imagenes", "add", payload) is None


@pytest.mark.parametrize("items", [[], [{"url": "invalid"}]])
def test_picture_add_needs_a_readable_target(seeded, items):
    from nucleo.circuit import spec
    from widgets.imagenes import data as images
    assert images.apply_action("show", {"items": [{"url": "/widgets/old.jpg"}]})["ok"]
    assert verify.check(spec.render("imagenes", "add", {"items": items})) is None


def test_a_partial_batch_does_not_complete_the_goal(seeded):
    from nucleo.circuit import spec
    from widgets.imagenes import data as images
    rows = [{"url": f"/widgets/{i}.jpg"} for i in range(images._MAX + 1)]
    assert images.apply_action("show", {"items": rows[:-2]})["ok"]
    payload = {"items": rows[-2:]}
    goal = spec.render("imagenes", "add", payload)
    assert images.apply_action("add", payload)["added"] == 1
    assert verify.check(goal) is False
    assert images.apply_action("show", payload)["ok"]
    assert verify.check(goal) is True


def test_an_oversized_batch_cannot_claim_a_truncated_goal(seeded):
    from nucleo.circuit import spec
    from widgets.imagenes import data as images
    rows = [{"url": f"/widgets/{i}.jpg"} for i in range(images._MAX + 1)]
    assert spec.render("imagenes", "add", {"items": rows}) is None
    goal = spec.render("imagenes", "add", {"items": rows[:-1] + rows[:1]})
    assert images.apply_action("add", {"items": rows[:-1]})["added"] == images._MAX
    assert verify.check(goal) is True
