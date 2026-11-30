"""A language Inworld speaks gets its own voices in the picker — Russian used to come back EMPTY.

The Inworld table only knew Spanish and English, so any other language Inworld does speak got no rows and the
picker had nothing to offer. The table now carries every built-in voice of the catalog; a language Inworld
has voices for must never come back empty, and none of its rows may belong to another language.
"""
from voice.engine.speech import voices as V
from voice.engine.speech.inworld_voices import _SHIPPED


def test_russian_gets_native_voices_and_a_default():
    rows = V.voices_for("inworld", "ru")
    assert rows, "the Russian voice picker must not be empty"
    assert all(r["lang"] == "ru" and r["native"] for r in rows)
    assert V.default_voice_for("inworld", "ru", "") in {r["voice"] for r in rows}


def test_every_catalog_language_has_its_own_voices_only():
    assert {"ru", "uk", "pt", "de", "fr", "it"} <= set(_SHIPPED)
    for lang in _SHIPPED:
        rows = V.voices_for("inworld", lang)
        assert rows and all(r["lang"] == lang for r in rows), lang
        assert all(r["gender"] in ("m", "f", "") for r in rows), lang


def test_a_spanish_voice_is_not_aligned_with_russian():
    assert V.voice_is_aligned("inworld", "Timofey", "ru", "")
    assert not V.voice_is_aligned("inworld", "Alvaro", "ru", "")
