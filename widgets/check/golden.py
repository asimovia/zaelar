"""widgets/check/golden.py — the SHAPE of `view_data()` (top-level keys → types) against the folder's
`golden.json`. Live data changes every call, so the golden pins structure, not values: a key that disappears
or changes type is exactly the regression a careless change introduces."""
from __future__ import annotations

import json
import os


def shape(view: dict) -> dict:
    return {k: type(v).__name__ for k, v in sorted(view.items())}


def read(folder: str) -> dict | None:
    """The recorded shape, or None when the folder has no golden yet. Raises when it cannot be read."""
    gp = os.path.join(folder, "golden.json")
    if not os.path.isfile(gp):
        return None
    return json.load(open(gp, encoding="utf-8")).get("view_data_shape", {})


def drift(golden: dict, now: dict) -> str:
    """What changed against the recorded shape, or "". A live field may legitimately be null sometimes."""
    missing = [k for k in golden if k not in now]
    retyped = [f"{k}:{golden[k]}→{now[k]}" for k in golden if k in now and now[k] != golden[k]
               and "NoneType" not in (golden[k], now[k])]
    parts = ([f"missing keys {missing}"] if missing else []) + (["retyped " + ", ".join(retyped)] if retyped else [])
    return "shape drift — " + "; ".join(parts) if parts else ""
