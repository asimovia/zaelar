"""The engine reads and writes nothing under `.meshkore/`: that folder is the project notes the maintainers develop with
(a clone does not have it). What a running engine owns lives under the workspace (`credentials/`) or the code's own
`logs/` and `.runtime/`; an install that predates this layout is COPIED forward the first time, never moved, never
overwriting, and its connectors stay connected."""
from __future__ import annotations

import re
import stat
from pathlib import Path

import pytest

from nucleo import workspace

ENGINE = Path(__file__).resolve().parents[3]
# What may name the folder: the workspace's one-time copy, the developer-tool denylist that keeps an agent out of it.
ALLOWED = {"nucleo/workspace.py", "daemon/security/denylist.py"}
RUNTIME = ("a2a", "bus", "config", "connectors", "conversation", "daemon", "files", "library", "memory", "nucleo",
           "observability", "scrape", "search", "server", "update", "voice", "widgets", "genome", "rules")
PATH_USE = re.compile(r"""["']\.meshkore["']|\.meshkore/""")


def test_no_runtime_module_builds_a_path_under_meshkore():
    offenders = []
    for pkg in RUNTIME:
        for f in (ENGINE / pkg).rglob("*.py"):
            rel = f.relative_to(ENGINE).as_posix()
            if rel in ALLOWED or "/tests/" in rel or "node_modules" in rel:
                continue
            for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                s = line.strip()
                if PATH_USE.search(line) and not s.startswith(("#", '"""', "`")) and "meshkore.com" not in line:
                    offenders.append(f"{rel}:{n}: {s[:100]}")
    # comments and docstrings may still tell the history; code may not
    code = [o for o in offenders if re.search(r"""["']\.meshkore["']""", o)]
    assert not code, "runtime code names `.meshkore`:\n" + "\n".join(code)


@pytest.fixture()
def legacy_install(tmp_path, monkeypatch):
    base = tmp_path / "ws"
    old = base / ".meshkore" / "credentials"
    old.mkdir(parents=True)
    (old / "zaelar.env").write_text("K=1\n")
    (old / "calendar_oauth.json").write_text('{"refresh_token": "x"}')
    (old / "meshkore_ed25519.pem").write_text("PEM")
    (old / "tester.env").write_text("DEV=1\n")
    (old / "a2a").mkdir()
    (old / "a2a" / "state.json").write_text("{}")
    for f in (old / "calendar_oauth.json", old / "zaelar.env"):
        f.chmod(0o600)
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(base))
    workspace._adopted.clear()
    return base


def test_an_older_install_keeps_its_connectors_connected(legacy_install):
    copied = workspace.adopt_legacy()
    new = legacy_install / "credentials"
    assert "credentials/zaelar.env" in copied and "credentials/calendar_oauth.json" in copied
    assert (new / "calendar_oauth.json").read_text() == '{"refresh_token": "x"}'
    assert (new / "meshkore_ed25519.pem").read_text() == "PEM"
    assert (new / "a2a" / "state.json").exists()
    assert stat.S_IMODE((new / "calendar_oauth.json").stat().st_mode) == 0o600, "permissions are kept"


def test_the_old_copy_stays_and_a_developer_secret_is_not_the_engines(legacy_install):
    workspace.adopt_legacy()
    old = legacy_install / ".meshkore" / "credentials"
    assert (old / "calendar_oauth.json").exists() and (old / "zaelar.env").exists(), "copied, never moved"
    assert not (legacy_install / "credentials" / "tester.env").exists()


def test_a_token_the_new_place_already_has_is_never_overwritten(legacy_install):
    (legacy_install / "credentials").mkdir()
    (legacy_install / "credentials" / "calendar_oauth.json").write_text("NEWER")
    workspace.adopt_legacy()
    assert (legacy_install / "credentials" / "calendar_oauth.json").read_text() == "NEWER"


def test_the_copy_happens_once_and_a_second_resolve_changes_nothing(legacy_install):
    assert workspace.adopt_legacy()
    assert workspace.adopt_legacy() == []
    assert workspace.credentials_dir() == legacy_install / "credentials"


def test_logs_and_runtime_state_live_in_the_codes_own_folders(monkeypatch):
    monkeypatch.delenv("ZAELAR_LOG_DIR", raising=False)
    assert workspace.logs_dir() == workspace._REPO_ROOT / "logs"
    assert workspace.runtime_dir() == workspace._REPO_ROOT / ".runtime"
    monkeypatch.setenv("ZAELAR_LOG_DIR", "/tmp/somewhere")
    assert workspace.logs_dir() == Path("/tmp/somewhere")
