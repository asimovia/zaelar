"""A connector's name on screen follows the UI language (the YouTube source picker, 2026-12-02).

The video widget's source shelf printed each catalog manifest's `label` raw, and four of them were written in
Castilian («YouTube (cuenta)», «Torrent (descargas)»…), so an English screen showed them beside English status
lines. Two properties keep it from coming back:
  1. a manifest `label` is the ENGLISH base: no Castilian letter, and equal to the EN bundle's
     `connectors.<id>.label` when that key exists;
  2. a label with words beyond the brand (a «(qualifier)») has its key in BOTH bundles, so it is translated
     rather than shown in one language.
And the shelf itself is measured through its real door, in both languages.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[4]
_CASTILIAN = re.compile(r"[áéíóúüñÁÉÍÓÚÜÑ¿¡]")


def _bundle(code: str) -> dict:
    return json.loads((ENGINE / "i18n" / "genesis" / code / "ui.json").read_text(encoding="utf-8"))


def _manifests() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ENGINE / "connectors" / "catalog").glob("*.json"))]


def test_a_manifest_label_is_the_english_base_and_a_qualified_one_is_keyed():
    en, es = _bundle("en"), _bundle("es")
    bad = []
    for m in _manifests():
        key, lab = f"connectors.{m['id']}.label", str(m.get("label") or "")
        if _CASTILIAN.search(lab):
            bad.append(f"{m['id']}: Castilian label {lab!r}")
        if key in en and en[key] != lab:
            bad.append(f"{m['id']}: label {lab!r} is not the EN base {en[key]!r}")
        if "(" in lab and not (key in en and key in es):
            bad.append(f"{m['id']}: qualified label {lab!r} has no {key} in both bundles")
    assert not bad, bad


@pytest.mark.parametrize("code, want", [("en", "YouTube (account)"), ("es", "YouTube (cuenta)")])
def test_the_video_source_shelf_names_youtube_in_the_ui_language(monkeypatch, code, want):
    from i18n import runtime as _rt
    monkeypatch.setenv("ZAELAR_LANGUAGE", code)
    _rt.invalidate()
    try:
        from widgets.youtube import sources
        shelf = {r["id"]: r for r in sources.connector_shelf({})}
    finally:
        _rt.invalidate()
    assert shelf["youtube"]["label"] == want
    assert "torrent" not in shelf or shelf["torrent"]["label"] == {"en": "Torrent (downloads)", "es": "Torrent (descargas)"}[code]
