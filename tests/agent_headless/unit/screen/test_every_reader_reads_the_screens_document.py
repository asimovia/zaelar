"""What a screen shows has ONE source and ONE reader: its document, read by `screen_doc.canvas` (plan estado-UI N2).

The canvas lived in four copies — the legacy report written into `memory.state` (`open_widgets`, `maximized_widget`,
`minimized_widgets`, `front_reported`), the process copy of its card ids (`canvas_state._last_inst`), each screen's last
legacy report (`canvas_api._BY_DEV`) and the screen's document — and six readers each read a different one. Now every
reader reads the document of the screen of the turn; a screen with no document is UNKNOWN for all of them, never an
empty screen nor the copy a previous screen left. The legacy report is kept only for the geometry and the audit of
what his hand changed. Disarm: a product file reads one of the old copies again → red.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from tests.on_screen import show

ROOT = Path(__file__).resolve().parents[4]
DESK, PHONE = "desktop:r-ava", "mobile:r-ava"


def _readers() -> dict:
    from nucleo import canvas_focus, surfaces, truth
    from nucleo.acts import show_target, visibility
    from server import canvas_api, voice_api
    from widgets import state_render
    return {"open": sorted(surfaces.open_widget_ids()), "visible_ids": sorted(visibility.open_ids()),
            "instances": voice_api.open_instances(), "minimized": visibility.is_minimized("agenda"),
            "full": show_target.at_full_screen(), "phone_front": canvas_focus.phone_front(),
            "agenda": truth.canvas_state("agenda"), "app_on_desk": state_render._open_on("results", DESK),
            "elsewhere": canvas_api._open_elsewhere(PHONE)}


def test_every_reader_reads_the_document_of_the_screen_of_the_turn(monkeypatch):
    from voice import screens
    monkeypatch.setattr(screens, "current", lambda: DESK)
    unknown = _readers()
    assert unknown == {"open": [], "visible_ids": [], "instances": [], "minimized": False, "full": "",
                       "phone_front": None, "agenda": None, "app_on_desk": False, "elsewhere": []}, unknown
    show(DESK, ["results::t1", "agenda"], minimized=["agenda"], full="results::t1")
    show(PHONE, ["musica"], layout="deck")
    got = _readers()
    assert got == {"open": ["agenda", "results"], "visible_ids": ["agenda", "results"],
                   "instances": ["results::t1", "agenda"], "minimized": True, "full": "results",
                   "phone_front": None, "agenda": "minimized", "app_on_desk": True,
                   "elsewhere": [{"id": "results::t1", "dev": DESK}, {"id": "agenda", "dev": DESK}]}, got
    monkeypatch.setattr(screens, "current", lambda: PHONE)            # his next turn starts on the phone
    assert _readers()["phone_front"] == "musica" and _readers()["agenda"] == "closed"


_OLD = re.compile(r"""["'](?:open_widgets|maximized_widget|minimized_widgets|front_reported)["']\s*\)?\s*(?:or|\]|\))"""
                  r"""|_last_inst|\.get\(\s*["'](?:open_widgets|maximized_widget|minimized_widgets|front_reported)""")
#: the old names may still be NAMED: kept out of the prompt (an old database still holds the rows), and the shadow
#: measure of the legacy report (`drift`, `_legacy_of`)
_NAMES_ONLY = {"memory/_prompt/compose.py", "nucleo/memory_agent/dossier.py", "widgets/screen_doc.py",
               "server/canvas_api.py"}


def test_no_product_file_reads_an_old_copy_of_the_canvas():
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard", "*.py"],
                           capture_output=True, text=True).stdout.split()
    readers = [f for f in files if not f.startswith("tests/") and "/tests/" not in f and f != "conftest.py"
               and f not in _NAMES_ONLY and (ROOT / f).exists()
               and _OLD.search((ROOT / f).read_text(encoding="utf-8", errors="ignore"))]
    assert not readers, f"these read a copy of the canvas, not the screen's document: {readers}"
