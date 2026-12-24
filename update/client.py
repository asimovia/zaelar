"""The interface a client REALLY runs (INI-102-T21), said by the client itself — never inferred from this process.

The shell is stamped when it is SERVED (`stamped`: a `<meta name="zaelar-ui">` with the `ui_rev` and build of the
bytes this process serves at that instant), so a tab reads its own revision from its own document, whatever the
engine serves later. The tab says it at open and reconnect (`/events`) and on returning to the foreground
(`/api/update?at=foreground`), with its shell and how it is installed; `declared` records it once, beside what is
served now. A client that says nothing (one older than this) is recorded `unknown` — never the served revision.
No personal data: the device and tab ids are the client's own random ones.
"""
from __future__ import annotations

import re

from fastapi.responses import HTMLResponse

META = "zaelar-ui"
#: the moments a client says what it runs, its shells and how it is installed (closed: anything else is "")
AT, SHELLS, MODES = ("open", "foreground", "reconnect"), ("desktop", "mobile"), ("browser", "installed", "app")
_TOKEN = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


def stamped(path: str) -> HTMLResponse:
    """The shell as served, carrying the revision it is: the client's own record of what it loaded."""
    from update import build, ui_rev
    with open(path, encoding="utf-8") as f:
        html = f.read()
    tag = f'<meta name="{META}" content="{ui_rev()}" data-build="{build()}">'
    return HTMLResponse(html.replace("<head>", f"<head>\n{tag}", 1), headers={"Cache-Control": "no-store, max-age=0"})


def _one(value, allowed=None) -> str:
    v = str(value or "").strip()
    return (v if v in allowed else "") if allowed else (v if _TOKEN.match(v) else "")


def declared(*, at: str, dev: str = "", tab: str = "", ui: str = "", b: str = "", shell: str = "", mode: str = "") -> dict:
    """One record of what a client says it runs, against what is served now. `behind` is None when it said nothing."""
    from update import build, ui_rev
    served = ui_rev()
    said = _one(ui)
    row = {"at": _one(at, AT) or "open", "dev": _one(dev), "tab": _one(tab), "ui": said or "unknown",
           "build": int(b) if str(b or "").isdigit() else None, "shell": _one(shell, SHELLS), "mode": _one(mode, MODES),
           "served_ui": served, "served_build": build(),
           "behind": None if not said or served == "unknown" else said != served}
    try:
        from voice.observer import emit
        state = "unknown" if row["behind"] is None else ("behind" if row["behind"] else "current")
        emit("client", f"ui {row['at']} · {state}", role="system", extra={"cat": "update", **row})
    except Exception as e:  # noqa: BLE001 — a record that cannot be written never costs the client its page
        from loguru import logger
        logger.debug(f"update: the client's record was not written ({type(e).__name__})")
    return row
