"""The client's stacking layers above every surface, read from where they are declared once.

`frontend/app/core/shared-surfaces.css` (loaded first by both shells) declares them in order on `:root` as `--z-<name>`.
A test that measures a z-index reads them here instead of keeping its own list of numbers or exceptions.
"""
from __future__ import annotations

import re
from pathlib import Path

LAYERS_CSS = Path(__file__).resolve().parents[1] / "frontend/app/core/shared-surfaces.css"
_DECL = re.compile(r"--z-([a-z-]+):\s*(\d+)")
_Z = re.compile(r"z-index:\s*(?:(\d+)|var\(--z-([a-z-]+)\))")


def declared() -> dict[str, int]:
    """The declared layers, in their declared order (name without `--z-` → z-index)."""
    return {name: int(z) for name, z in _DECL.findall(LAYERS_CSS.read_text(encoding="utf-8"))}


def z_indexes(text: str) -> list[tuple[int, str | None]]:
    """Every z-index in `text` as (value, layer name or None for a literal); an undeclared layer is an error."""
    layers, out = declared(), []
    for literal, name in _Z.findall(text):
        if name:
            assert name in layers, f"z-index uses --z-{name}, which core/shared-surfaces.css does not declare"
            out.append((layers[name], name))
        else:
            out.append((int(literal), None))
    return out
