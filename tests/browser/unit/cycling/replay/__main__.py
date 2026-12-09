"""`python -m tests.browser.unit.cycling.replay golden` — write `golden.json` from `ride.json` with the recorder
as it is on this checkout (done ONCE on main; see the package docstring)."""
from __future__ import annotations

import json
import sys
import tempfile
import time as _time


def main(argv: list[str]) -> int:
    if argv[:1] != ["golden"]:
        print(__doc__)
        return 2
    from widgets import store
    from widgets.cycling import data as cyc, net
    from widgets.cycling import ghost as G
    net.get_json = lambda *a, **k: (_ for _ in ()).throw(OSError("offline in the replay"))
    from . import GOLDEN, OPTIONS, T0, play
    clock = [T0]
    _time.time = lambda: clock[0] / 1000.0
    out = {}
    for opt in OPTIONS:                                  # each played on an empty store of its own
        store.DATA_DIR = tempfile.mkdtemp()
        G._GHOST_CACHE.clear()
        out[opt] = play(cyc, clock, options=opt)
    with open(GOLDEN, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps(out)[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
