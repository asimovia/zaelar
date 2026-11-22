"""V2-547 — the line that routes a turn to a widget must carry the clause that routes it.

Measured live on the operator's own engine (2026-09-01 23:25:19):

    «Enséñame mis restaurantes favoritos.»
    → escalada a un Brain Worker (claude_code)
    → «Sigo con ello; te aviso en cuanto lo tenga.»

`contactos` names that phrase in its own manifest — «o por sus favoritos ("mi restaurante favorito en
Barcelona", "los fontaneros que tenemos en Soria")» — and has `show_view`, a declared view action that answers
it instantly. The model never saw either: the catalog cut `whenToUse` at 80 characters, MID-WORD, and the
clause starts at character 100.

All eleven widgets were truncated, and several lost precisely the sentence that tells them apart:

    clock       «…un reloj. NO para el‹CUT› tiempo meteorológico (eso es 'tiempo/clima' → widget de search)»
    search      «…FRONTERA con `result‹CUT›s`: esto es el CARTEL DE PROGRESO mientras se busca…»
    mensajeria  «…qué debe responder‹CUT›, su WhatsApp/Telegram/correo…»

That last one is the same widget V2-545 spent a whole initiative on: «ábreme el Telegram» reaching a model
whose catalog never mentions Telegram.

This text is written BY US, FOR routing. Cutting it mid-word cuts the only thing the block is for — and a
fragment left inside a word does not merely lose meaning, it invents one («result‹CUT›» for `results`).
"""
from __future__ import annotations

import json
import pathlib

import pytest

ENGINE = pathlib.Path(__file__).resolve().parents[4]


@pytest.fixture(scope="module")
def catalog_lines():
    import sys
    sys.path.insert(0, str(ENGINE))
    from widgets import brief
    return [l for l in brief.for_prompt().splitlines() if l.startswith("- ") and "· datos:" in l]


def _purpose_of(line):
    return line.split("  · datos:")[0].split(" — ", 1)[-1].split("  ◀")[0].split("  ·")[0].strip()


def test_every_routing_line_reaches_the_model_WHOLE():
    """V2-549's rule, turned into a guard over the whole catalog instead of one widget.

    The mid-word guard above cannot see this: a line trimmed on a SENTENCE boundary reads perfectly and is
    missing exactly the half that routes, because a manifest states what the widget IS first and what it is
    NOT after. Measured on 2026-09-02, four widgets were losing precisely that tail:

        navegador  «FRONTERA: los hallazgos van a `results` … si quiere LEER el texto, a `documento`»
        results    «FRONTERA con `navegador`: … se concentran AQUÍ, en una sola hoja»
        search     «Si el operador pide VER resultados … la superficie es `results`, no esta»
        musica     «Cuando el widget está ABIERTO … se resuelven CONTRA él con data-ops»

    The navegador one had been written HOURS earlier, in the same session that documented the rule — appended
    to a description already over budget, so it was born unreachable.

    The cap is NOT the thing to raise: the catalog is a shared budget paid on every turn (V2-526). A routing
    line is written to FIT, and this asks the real budget instead of trusting a number typed here.
    """
    import sys
    sys.path.insert(0, str(ENGINE))
    from widgets import brief

    lost = []
    for mf in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        when = str(json.loads(mf.read_text(encoding="utf-8")).get("whenToUse") or "").strip()
        if when and brief._purpose(when.replace("\n", " ")).strip() != when:
            lost.append(f"{mf.parent.name}: {len(when)} chars > {brief._PURPOSE_CAP}, "
                        f"the model never reads «…{when[-70:]}»")
    assert not lost, (
        "routing prose is being trimmed before the model sees it — SHORTEN the manifest, never raise the cap:\n"
        + "\n".join(lost))


def test_every_widget_manifest_still_declares_a_whenToUse():
    """The catalog can only route on what the manifests write. A widget with none would be invisible to it."""
    missing = []
    for mf in sorted((ENGINE / "widgets").glob("*/manifest.json")):
        m = json.loads(mf.read_text(encoding="utf-8"))
        if not str(m.get("whenToUse") or "").strip():
            missing.append(mf.parent.name)
    assert not missing, f"widgets with no routing description: {missing}"
