"""A tab says the interface it really runs, per device and tab (INI-102-T21) — never inferred from the server.

The shell is stamped when served (`update/client.stamped`: the `ui_rev` and build of the bytes served at that
instant); the tab reads its own revision from its own document (`update/watch.js`), so a tab served «A» while the
engine now serves «B» knows it runs A — the first answer of the engine used to be taken as its baseline, and a tab
loaded across a restart never knew. At open and reconnect (`/events`) and on coming back (`/api/update?at=foreground`)
it says what it runs with its shell and how it is installed; `update/client.declared` records it beside what is served
(`behind`). A client that says nothing — one older than this — is recorded `unknown`, never the served revision.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[4]
SCRIPT = Path(__file__).with_suffix(".mjs")
WATCH = ENGINE / "frontend" / "app" / "update" / "watch.js"


@pytest.fixture
def records(monkeypatch):
    from voice import observer
    got: list = []
    monkeypatch.setattr(observer, "emit", lambda kind, label, **kw: got.append((kind, label, kw.get("extra") or {})))
    return got


@pytest.mark.parametrize("shell", [("index.html",), ("mobile", "index.html")])
def test_each_shell_is_served_stamped_with_the_revision_it_is(shell):
    import update
    from server.pages import front
    from update import client
    html = client.stamped(front(*shell)).body.decode()
    assert f'<meta name="zaelar-ui" content="{update.ui_rev()}" data-build="{update.build()}">' in html
    assert html.index("zaelar-ui") < html.index("</head>")


@pytest.mark.parametrize("said, behind, state", [("SERVED", False, "current"), ("w_old", True, "behind"),
                                                 ("", None, "unknown")])
def test_what_a_tab_says_it_runs_is_recorded_beside_what_is_served(records, monkeypatch, said, behind, state):
    import update
    from update import client
    monkeypatch.setattr(update, "ui_rev", lambda: "SERVED")
    row = client.declared(at="reconnect", dev="desktop:w1", tab="t1", ui=said, b="41", shell="mobile", mode="app")
    assert (row["behind"], row["ui"], row["served_ui"]) == (behind, said or "unknown", "SERVED")
    assert records[-1][1] == f"ui reconnect · {state}" and records[-1][2]["cat"] == "update"


def test_an_old_client_that_says_nothing_is_unknown_and_junk_is_dropped(records):
    from update import client
    row = client.declared(at="", dev="", ui="")                       # a client older than the stamp opens its stream
    assert (row["at"], row["ui"], row["behind"]) == ("open", "unknown", None)
    junk = client.declared(at="sideways", dev="a b<script>", ui="x" * 200, shell="tv", mode="kiosk", b="v9")
    assert (junk["at"], junk["dev"], junk["ui"], junk["shell"], junk["mode"], junk["build"]) == ("open", "", "unknown", "", "", None)


def test_a_plain_poll_records_nothing_and_coming_back_records_once(records):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from update.api import router
    app = FastAPI(); app.include_router(router)
    c = TestClient(app)
    c.get("/api/update")
    assert not [r for r in records if r[0] == "client"]
    c.get("/api/update", params={"at": "foreground", "ui": "w_A", "b": "41", "shell": "desktop", "mode": "browser"})
    assert [r[1].split(" · ")[0] for r in records if r[0] == "client"] == ["ui foreground"]


def test_every_stream_says_what_its_screen_runs_or_that_it_said_nothing():
    """The stream's door reads the declaration: open and reconnect are said there, by every client."""
    src = (ENGINE / "server" / "voice_api.py").read_text(encoding="utf-8")
    assert "_ui.declared(at=at, dev=dev, tab=tab, ui=ui, b=b, shell=shell, mode=mode)" in src
    sse = (ENGINE / "frontend" / "app" / "services" / "sse.js").read_text(encoding="utf-8")
    assert 'declare(_opens ? "reconnect" : "open")' in sse


_DECLARE = """globalThis.document = { querySelector: () => ({ content: "w_A", dataset: { build: "41" } }) };
globalThis.location = { pathname: "/" };
const W = await import(process.argv[1]); console.log(W.declare(process.argv[2]));"""


class _Opened(Exception):
    pass


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_two_screens_open_their_streams_with_the_declaration_and_each_keeps_its_own_id(records, monkeypatch):
    """The stream's URL is the screen's own (`?dev=<DEVICE>…`) plus what the tab declares, as `sse.js` builds it:
    the declaration never carries a `dev` of its own there — the last value of a repeated key wins, and an empty one
    registered every screen as '' (the second screen, who holds the voice and the owed notices all read that id)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from server import voice_api
    from voice import screens
    said = subprocess.run(["node", "--input-type=module", "-e", _DECLARE, WATCH.as_uri(), "open"],
                          capture_output=True, text=True, timeout=60, cwd=ENGINE)
    assert said.returncode == 0, said.stderr
    attached: list = []

    def attach(dev):
        attached.append(dev)
        raise _Opened

    monkeypatch.setattr(screens, "attach", attach)
    app = FastAPI(); app.include_router(voice_api.router)
    c = TestClient(app)
    for dev in ("desktop:aaaa1111", "mobile:bbbb2222"):
        with pytest.raises(_Opened):
            c.get("/events?dev=" + dev + "&tz=Europe%2FMadrid&" + said.stdout.strip())
    assert attached == ["desktop:aaaa1111", "mobile:bbbb2222"], attached
    rows = [r[2] for r in records if r[1].startswith("ui open")]
    assert [r["dev"] for r in rows] == attached and {r["ui"] for r in rows} == {"w_A"}


def _run(watch: Path, stamp: str = "A") -> subprocess.CompletedProcess:
    return subprocess.run(["node", str(SCRIPT), watch.as_uri(), stamp], capture_output=True, text=True, timeout=60, cwd=ENGINE)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("stamp", ["A", ""])
def test_the_tab_runs_its_own_stamp_and_says_it_on_coming_back(stamp):
    r = _run(WATCH, stamp)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_disarm_a_baseline_taken_from_the_first_answer_turns_it_red(tmp_path):
    src = WATCH.read_text(encoding="utf-8")
    bad = src.replace("let _baseline = OWN.ui || null;", "let _baseline = null;")
    assert bad != src
    (tmp_path / "update").mkdir()
    for rel in ("services/presence.js", "core/native.js", "core/reactive.js", "services/api.js"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ENGINE / "frontend" / "app" / rel, tmp_path / rel)
    (tmp_path / "update" / "watch.js").write_text(bad, encoding="utf-8")
    r = _run(tmp_path / "update" / "watch.js")
    assert r.returncode != 0 and "THE BUG" in (r.stdout + r.stderr), r.stdout + r.stderr
