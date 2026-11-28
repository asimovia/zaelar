"""Every built-in widget wears its own icon; anything else keeps its letter tile.

The widget lists (the phone's Apps page, the side panel's Apps tab, the apps window) draw the registry row's `icon`
URL when it has one, and their letter / generic glyph otherwise. The URL exists only when the manifest declares
`"icon": "icon.svg"` and the file is in the widget's folder (`widgets/registry.py::icon_url`), served by
`widgets/client_files.py::widget_icon`. The set's palette and grid are written in `widgets/ICONS.md`.

The palette exists ONCE: the dark theme's categorical range (`--hb-c-*` in `frontend/app/core/palette.css`). An icon or
the shared letter tile (`frontend/app/lib/widget-tile.js`) that paints any other colour is a second palette, and fails here.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WIDGETS = ROOT / "widgets"
INK = {"#0B0B0F", "#F5F5F7", "#FFFFFF"}          # the tile, the silhouette, the hairline


def _range() -> set[str]:
    css = (ROOT / "frontend/app/core/palette.css").read_text(encoding="utf-8")
    dark = css[:css.index("--hb-c-red", css.index("--hb-c-red") + 1)]     # the first (dark) declaration of the range
    return {v.upper() for v in re.findall(r"--hb-c-[a-z]+:(#[0-9A-Fa-f]{6})", dark)}


def test_icons_and_letter_tiles_paint_only_the_categorical_range():
    allowed = _range() | INK
    assert len(allowed) > len(INK)
    stray = {}
    for svg in sorted(WIDGETS.glob("*/icon.svg")):
        extra = {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}", svg.read_text(encoding="utf-8"))} - allowed
        if extra:
            stray[svg.parent.name] = sorted(extra)
    tile = (ROOT / "frontend/app/lib/widget-tile.js").read_text(encoding="utf-8")
    hues = re.search(r"TILE_HUES = \[([^\]]*)\]", tile).group(1)
    extra = {c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}", hues)} - _range()
    if extra:
        stray["widget-tile.js TILE_HUES"] = sorted(extra)
    assert not stray, f"colours outside palette.css --hb-c-*: {stray}"


def test_every_builtin_declares_an_icon_file_that_is_a_clean_svg():
    from widgets import registry

    bad = []
    for wid in sorted(registry._BUILTINS):
        man = json.loads((WIDGETS / wid / "manifest.json").read_text(encoding="utf-8"))
        svg = WIDGETS / wid / "icon.svg"
        if man.get("icon") != "icon.svg" or not svg.is_file():
            bad.append(f"{wid}: no icon")
            continue
        src = svg.read_text(encoding="utf-8")
        if 'viewBox="0 0 48 48"' not in src:
            bad.append(f"{wid}: not on the 48 grid")
        if re.search(r"<script|\son\w+=|href=|url\(", src, re.I):
            bad.append(f"{wid}: script or external reference")
    assert not bad, bad


def test_the_registry_carries_the_url_only_for_a_declared_file():
    from widgets import registry

    assert registry.widget_identity({"id": "agenda", "icon": "icon.svg"})["icon"] == "/widgets/agenda/icon.svg"
    # the field's older use (a glyph) and a missing file both leave the row without `icon`: the letter tile draws
    assert "icon" not in registry.widget_identity({"id": "agenda", "icon": "📅"})
    assert "icon" not in registry.widget_identity({"id": "no-such-widget-xyz", "icon": "icon.svg"})
    assert "icon" not in registry.widget_identity({"id": "agenda"})


def test_the_icon_route_serves_an_inert_svg():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from widgets.client_files import router

    app = FastAPI()
    app.include_router(router)
    c = TestClient(app)
    r = c.get("/widgets/agenda/icon.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert c.get("/widgets/no-such-widget-xyz/icon.svg").status_code == 404


def test_every_list_draws_the_one_letter_tile():
    """The three lists draw a widget without an icon through the ONE letter tile, never a tile of their own."""
    for f in ("frontend/mobile/app/shell/AppsPane.js", "frontend/app/components/apps-catalog.js",
              "frontend/app/services/apps-bridge.js"):
        assert "letterTile" in (ROOT / f).read_text(encoding="utf-8"), f
    assert "b.letterTile" in (ROOT / "frontend/side/apps/apps.js").read_text(encoding="utf-8")
