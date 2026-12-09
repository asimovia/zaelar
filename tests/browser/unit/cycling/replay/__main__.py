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
    store.DATA_DIR = tempfile.mkdtemp()
    from widgets.cycling import data as cyc, net
    net.get_json = lambda *a, **k: (_ for _ in ()).throw(OSError("offline in the replay"))
    from . import GOLDEN, T0, play
    clock = [T0]
    _time.time = lambda: clock[0] / 1000.0
    out = play(cyc, clock)
    with open(GOLDEN, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    print(json.dumps(out)[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
