"""V2-965 P2 — the document's row acts name a section by its stable id, never by its place.

Class: `collections.sections.id = "n"` — a section named by its number on the page, which shifts the moment a
heading is added above it; a worker has no page to count. A section is named by its `sectionId` (a slug of its
heading, deduplicated); «the third section» or the heading's words are the alias `ref_index` publishes, in page
order, and `refs.resolve` turns into that id. A passage he describes stays `text`, the document's own matcher.

Varied: goto by id; a spoken number and a heading, each resolved to the id; an id no heading has, refused.
Disarm: `_section_at` reading a digit as a position → the refusal test goes red.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from widgets import refs, store
from widgets.documento import data as doc

MANIFEST = Path(__file__).resolve().parents[4] / "widgets" / "documento" / "manifest.json"
BODY = "# Intro\n\nFirst words.\n\n# Steps\n\nDo this.\n\n# Steps\n\nDo that."


@pytest.fixture
def sheet(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    doc.apply_action("show", {"title": "Guide", "body": BODY})


def test_the_sections_are_keyed_by_an_anchor_not_a_place():
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert m["collections"]["sections"]["id"] == "sectionId"
    for name in ("goto", "read"):
        assert refs.spec_of(m["actions"][name])["key"] == "sectionId", name


def test_goto_by_id_lands_on_that_heading(sheet):
    assert [r["id"] for r in doc.ref_index()] == ["intro", "steps", "steps-2"]
    res = doc.apply_action("goto", {"sectionId": "steps-2"})
    assert res["ok"] and doc._load()["focus"]["text"] == "Steps"


def test_a_spoken_number_or_heading_resolves_to_the_sections_id(sheet):
    assert refs.resolve("documento", "goto", "3", {}).payload == {"sectionId": "steps-2"}
    assert refs.resolve("documento", "goto", "Intro", {}).payload == {"sectionId": "intro"}


def test_an_id_no_heading_has_is_refused(sheet):
    for sid in ("2", "Steps", "nowhere"):
        res = doc.apply_action("goto", {"sectionId": sid})
        assert res["ok"] is False and res.get("headings"), sid
