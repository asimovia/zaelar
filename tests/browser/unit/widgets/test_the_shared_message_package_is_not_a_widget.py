"""`widgets/messages/` is a library both message cards share, never a widget of its own (V2-955 M2).

It is the first folder under `widgets/` with no manifest that is not `_data`/`_user`, so every reader that walks the
widgets folder must keep it out: the catalogue the brain and the canvas read, and the shape ratchet's own list. And
the shared piece decides nothing by a platform's NAME — the cards hand it their platforms and their declared
abilities — so the quoted platform names left in it only go down, to zero by the end of the split (M2c).
"""
from __future__ import annotations

import re
from pathlib import Path

_ENGINE = Path(__file__).resolve().parents[4]
_PKG = _ENGINE / "widgets" / "messages"

#: Quoted platform names still deciding behaviour inside the shared package. Only shrinks (target 0 at M2c).
PLATFORM_LITERALS_MAX = 1
_PLATFORM = re.compile(r"""["'](email|mail|whatsapp|telegram)["']""")


def test_the_catalogue_never_lists_the_library():
    from widgets import runtime
    ids = {str(w.get("id") or "") for w in runtime.catalog()}
    assert "mensajeria" in ids, "the walk itself is broken: the messaging card is missing from the catalogue"
    assert "messages" not in ids


#: The shared package's size, the row the shape ratchet cannot hold for a folder with no manifest. Only shrinks
#: unless a later M2 step MOVES code here (and the card it left drops by as much).
PY_MAX = 2376   # +42 2026-12-19 (ba1535103, 4f96165d3): the approved delivery and the source it answers keep their identity through connector reads and the reply; +19 2026-12-11 V2-965 (4.840): «send it to me» is the account the channel is signed into (`outbound/targets.to_self`, read from the connector's `own`); +12 2026-12-11 V2-965 P1 live test (4.827): contacts that share an address or a number with the resolved person are that one recipient (`outbound/several.places`); +176 2026-12-10 V2-965 P1 (4.816): one reader of a message or chat by its stable id (`rowid.py`), an order of N parts on one outbox row (`sent.outbox_parts`), a reply by id that keeps its Message-ID; +8 2026-12-07 (INI-084 step 1, 2.1926): a receipt from somebody else's chat settles the order `other`, her id and name kept on the row (`sent.outbox_settle(reached=)`); +12 2026-12-01 (V2-955 M5c-2c-2, 4.730): the declared address of a platform is read in one place with its rule (`abilities.address`: the shape, and whether it is his hand's only), which the send door now reads instead of the bare pattern; +9 2026-12-01 (V2-955 M5c-2c-1, 4.729): the send's resolver has a READ half for an act that only looks someone up (`outbound/targets._ReadOnly`: no message required, no ask of a send left); +28 2026-12-01 (V2-955 M5b, 4.725): a send refused for rights says since when and asks the platform once to read that chat's rights again (`outbound/queue.rights_refused`, `rights_reread_s`; `Held.fact`). Before: 2070, +11 INI-042 H5 step 2 (#437): who may stop what sounds is a key of the messaging policy (`interrupt_min`, 0 = nobody). Before: 2059, +5 INI-042 H4 (#427), one name per chat. Before: 2026-11-28 (V2-955 «Programar» on V2-953 #6): −21, the card's own time reading went (`held.when`); +16 earlier the same day (V2-955 M5a, 4.718): the exit door refuses a send to a chat he may not write in (`outbound/queue.cannot_write`)


def test_the_shape_ratchet_walks_widgets_only_and_the_library_has_its_own_ceiling():
    from tests.browser.unit.widgets import test_every_widget_keeps_its_shape as shape
    assert "messages" not in shape._widgets()
    assert not (_PKG / "manifest.json").exists() and not (_PKG / "widget.js").exists()
    lines = sum(p.read_text(encoding="utf-8").count("\n") + 1 for p in _PKG.rglob("*.py"))
    assert lines <= PY_MAX, f"widgets/messages grew to {lines} lines (ceiling {PY_MAX})"


def test_the_shared_package_names_no_platform_for_behaviour():
    hits = [f"{p.relative_to(_ENGINE)}:{n}" for p in sorted(_PKG.rglob("*.py"))
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if _PLATFORM.search(line.split("#", 1)[0])]
    assert len(hits) <= PLATFORM_LITERALS_MAX, f"a platform decided by its name in the shared package: {hits}"


def test_every_word_the_shared_package_says_is_in_both_packs():
    import ast
    import json
    keys = set()
    for py in _PKG.rglob("*.py"):
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("_say", "say") and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                keys.add(node.args[0].value)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("widgets.messages."):
                keys.add(node.value.removeprefix("widgets.messages."))
    keys.discard("messages")
    assert len(keys) > 10, keys
    for lang in ("es", "en"):
        pack = json.loads((_ENGINE / f"i18n/genesis/{lang}/ui.json").read_text(encoding="utf-8"))
        missing = sorted(k for k in keys if f"widgets.messages.{k}" not in pack)
        assert not missing, f"{lang}: {missing}"
