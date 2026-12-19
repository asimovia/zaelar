"""V2-538 — figures are made SPEAKABLE at the TTS node, and only there.

The operator, listening to a catamaran search: every price came out wrong. «151.008 €» is read by a TTS as
*one hundred fifty-one point zero zero eight* — it sees a decimal point — and «€» is skipped or lands in
writing order. The text carrying those prices is scraped by the browser extractor and never passes through a
language model, so there is nobody upstream to ask nicely.

The two halves that make it SAFE are the ones under test here: what it rewrites, and what it must leave alone
(an IP, a date, a time, a version). A normaliser that eats an address is worse than one that mispronounces a
price, because the mispronounced price is still recoverable by asking again.
"""
from __future__ import annotations

import asyncio

import pytest

from voice.engine.speech import say_numbers as sn


# ── what it fixes ────────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("raw,said", [
    ("151.008 €", "151008 euros"),                    # the measured case, verbatim from the operator's sheet
    ("100.000", "100000"),                            # …and the one he named: three digits, a dot, three more
    ("1.500,50 €", "1500,50 euros"),                  # grouping goes, the decimal stays a decimal
    ("1 €", "1 euro"),                                # singular only for an exact 1
    ("el 15% de 40.000 $", "el 15 por ciento de 40000 dólares"),
    ("cuesta 8.2 puntos", "cuesta 8,2 puntos"),        # a decimal written the English way, said in Spanish
])
def test_spanish_figures_are_said_the_way_a_person_says_them(raw, said):
    assert sn.speakable(raw, "es") == said


@pytest.mark.parametrize("raw,said", [
    ("$400", "400 dollars"),                          # the symbol moves BEHIND: nobody says «dollars four hundred»
    ("It costs $151,008.50", "It costs 151008.50 dollars"),   # money's ordinary English shape
    ("$1", "1 dollar"),
    ("1,500 units", "1500 units"),
    ("15% off", "15 percent off"),
    ("€99", "99 euros"),
])
def test_english_figures_are_said_the_way_a_person_says_them(raw, said):
    assert sn.speakable(raw, "en") == said


# ── what it must NOT touch — the half that makes it safe ──────────────────────────────────────────────────
@pytest.mark.parametrize("lang,raw", [
    ("es", "La IP es 192.168.1.1"),        # a group followed by another group is an address, not a figure
    ("en", "192.168.1.1"),
    ("es", "cita el 2026-09-01 a las 15:30"),   # dashes and colons are not separators
    ("en", "v3.16"),                       # a version bound to a word
    ("es", "8,2 de 10"),                   # already correct for its language
])
def test_what_merely_looks_like_a_figure_is_left_alone(lang, raw):
    assert sn.speakable(raw, lang) == raw


def test_an_unknown_language_is_returned_untouched_on_purpose():
    """For a language whose convention we do not know, «1.500» could be fifteen hundred or one point five, and
    the wrong currency word is worse than a symbol the voice may still read acceptably. Adding a language is a
    row in the table, never a function."""
    assert sn.speakable("151.008 €", "fr") == "151.008 €"
    assert sn.speakable("151.008 €", "") == "151.008 €"


def test_a_broken_phrasing_never_costs_the_operator_the_reply():
    """Fail-open: whatever happens in here, something is spoken."""
    assert sn.speakable(None, "es") is None
    assert sn.speakable("", "es") == ""


# ── streaming: a figure split across chunks ───────────────────────────────────────────────────────────────
def _drain(chunks, lang):
    async def go():
        async def src():
            for c in chunks:
                yield c
        return "".join([c async for c in sn.stream(src(), lang)])
    return asyncio.run(go())


def test_a_figure_split_across_chunks_is_still_fixed():
    """THE reason this is not a plain `map`: the node is fed chunks, so «151.008 €» arrives as «151.» + «008 €»
    and no regex would ever see it whole. The tail is held back and flushed."""
    assert _drain(["El barco cuesta 151.", "008 € y me gusta"], "es") == "El barco cuesta 151008 euros y me gusta"
    assert _drain(["$", "400"], "en") == "400 dollars"


def test_only_the_trailing_figure_is_held_back_never_the_sentence():
    """Holding back more than the tail of a number would delay the first audio, which is the one thing this may
    not cost."""
    assert sn.safe_cut("Todo listo, cuesta 151.") == len("Todo listo, cuesta ")   # holds "151."
    assert sn.safe_cut("Todo listo.") == len("Todo listo.")       # a full stop is not part of a figure
    assert sn.safe_cut("Hecho. ") == len("Hecho. ")               # nothing numeric: nothing held
    # The trailing SPACE goes with the figure, so «400 » + «€» still meet in the same buffer.
    assert sn.safe_cut("cuesta 400 ") == len("cuesta ")
    # …and a symbol is never cut away from its number: «$» + «400» used to come out as «$400».
    assert sn.safe_cut("$400") == 0 and sn.safe_cut("$") == 0
    long = "hola " + "1" * 80
    assert len(long) - sn.safe_cut(long) <= sn._MAX_HOLD, "una cola patológica no puede crecer sin freno"


def test_nothing_is_lost_when_the_stream_ends_mid_figure():
    assert _drain(["quedan 100.000"], "es") == "quedan 100000"
    assert _drain(["nada que ver"], "es") == "nada que ver"


def test_exact_figures_cross_languages_without_changing_the_evidence():
    from decimal import Decimal
    from i18n import quantities as q

    for source, code in (("-1.234,500", "es"), ("-1,234.500", "en"),
                         ("-1 234,500", "es-ES"), ("-1 234.500", "en-US")):
        value = q.parse(source, code)
        assert isinstance(value, Decimal)
        assert q.canonical(value) == "-1234.500"
        for target, label in (("en", "-1234.500"), ("es", "-1234,500")):
            assert q.display(value, target) == label
            assert q.canonical(q.parse(label, target)) == "-1234.500"
            assert sn.speakable(label, target) == label
    assert q.spoken("1.234", "es", "EUR") == "1,234 euros"
    assert q.spoken("-1.00", "en", "$") == "-1.00 dollar"
    assert q.spoken("0.001", "en") == "0.001"
    assert q.canonical(Decimal("-0.000")) == "-0.000"
    assert q.canonical(10**32) == str(10**32)
    assert q.canonical(Decimal("1E-8")) == "0.00000001"
    for bad in (True, 1.5, Decimal("NaN"), Decimal("Infinity"), "1,25", "1e2", "7 kg", "01"):
        with pytest.raises(ValueError):
            q.canonical(bad)
    for bad in ("12.34,50", "1,2.3", "1.234 567", "1,", "1 23 456", "1.2.3", "v1", "1€"):
        with pytest.raises(ValueError):
            q.parse(bad, "es")
    with pytest.raises(ValueError):
        q.parse("1.500", "xx")


def test_a_split_figure_keeps_its_sign_precision_and_identifier_boundaries():
    for raw, code, said in (("1.234.567,890 €", "es", "1234567,890 euros"),
                            ("$1,234,567.890", "en", "1234567.890 dollars"),
                            ("−1 234,500 €", "es", "−1234,500 euros"),
                            ("-$1,234.500", "en", "-1234.500 dollars"),
                            ("$-1.000", "en", "-1.000 dollar"),
                            ("+1,234 %", "es", "+1,234 por ciento"),
                            ("1.234 €", "zz", "1.234 €")):
        assert _drain(list(raw), code) == said
    for raw in ("v1.234", "AB-1.234", "#1.234", "600.123.456", "600 123 456", "+34 600 123 456",
                "2026-09-01 15:30", "12.03.2026", "192.168.1.1", "01.234", "a/1.234"):
        assert sn.speakable(raw, "es") == raw
        assert _drain(list(raw), "es") == raw


def test_only_declared_fields_can_join_space_groups_or_use_a_pack_convention(monkeypatch):
    from i18n import langs, quantities

    # Generated languages may inherit English strings without sharing the decimal convention.
    monkeypatch.setitem(langs._GENERATED, "xx", langs.LANGUAGES["en"])
    assert sn.speakable("1,234 €", "xx") == "1,234 €"
    with pytest.raises(ValueError):
        quantities.parse("1,234", "xx")
    assert quantities.canonical(quantities.parse("1 234 567,890", "es")) == "1234567.890"
    assert quantities.canonical(quantities.parse("1 234 567.890", "en")) == "1234567.890"
    assert sn.speakable("600 123 456", "es") == "600 123 456"


def test_space_groups_need_a_unit_and_survive_any_split():
    for raw, lang, expected in (("€1 299,99", "es", "1299,99 euros"),
                                ("$1 299.99", "en", "1299.99 dollars"),
                                ("1 234 567,890 €", "es", "1234567,890 euros"),
                                ("600 123 456", "es", "600 123 456")):
        assert sn.speakable(raw, lang) == expected
        assert _drain(list(raw), lang) == expected
        for split in range(1, len(raw)):
            assert _drain([raw[:split], raw[split:]], lang) == expected


def test_a_long_figure_never_donates_a_prefix_or_suffix_to_the_voice():
    for raw in ("$1234567890123456789012345", "$" + "9" * 100 + ".01", "8" * 80 + " €",
                "$" + "2" * (sn._MAX_HOLD - 1), "$" + "3" * (sn._MAX_HOLD - 2)):
        assert len(raw) - sn.safe_cut(raw) <= sn._MAX_HOLD
        text = raw + " and $2"
        whole = sn.speakable(text, "en")
        assert whole.endswith(" and 2 dollars")
        assert "1 dollar" not in whole
        if len(raw) >= sn._MAX_HOLD:
            assert whole == raw + " and 2 dollars"
        assert _drain(list(text), "en") == whole
        for split in range(1, len(text)):
            assert _drain([text[:split], text[split:]], "en") == whole


def test_an_overflow_ends_before_punctuation_and_the_next_amount():
    for lang, rest, expected in (("en", ", $1 299.99", ", 1299.99 dollars"),
                                 ("es", ", 1.234 €", ", 1234 euros"),
                                 ("en", ".01, $2", ".01, 2 dollars"),
                                 ("es", ".123,45. 2 €", ".123,45. 2 euros")):
        digits = "9" * sn._MAX_HOLD
        text = digits + rest
        assert sn.speakable(text, lang) == digits + expected
        assert _drain([digits, rest], lang) == digits + expected
        assert _drain(list(text), lang) == digits + expected
        for split in range(len(text)):
            assert _drain([text[:split], text[split:]], lang) == digits + expected


def test_sentence_punctuation_does_not_count_towards_the_figure_limit():
    for size in (sn._MAX_HOLD - 1, sn._MAX_HOLD, sn._MAX_HOLD + 1):
        figure = "$" + "9" * (size - 1)
        text = figure + ", $2"
        expected = sn.speakable(figure, "en") + ", 2 dollars"
        assert _drain([figure + ",", " $2"], "en") == expected
        assert _drain(list(text), "en") == expected
