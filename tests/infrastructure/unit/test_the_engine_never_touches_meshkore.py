"""The engine reads and writes nothing under `.meshkore/`: that folder is the project notes the maintainers develop with
(a clone does not have it). What a running engine owns lives under the workspace (`credentials/`) or the code's own
`logs/` and `.runtime/`; an install that predates this layout is COPIED forward the first time, never moved, never
overwriting, and its connectors stay connected."""
from __future__ import annotations

import re
import stat
from pathlib import Path

import pytest

import threading

from nucleo import legacy_adoption, workspace

ENGINE = Path(__file__).resolve().parents[3]
# What may name the folder: the workspace's one-time copy, the developer-tool denylist that keeps an agent out of it.
ALLOWED = {"nucleo/workspace.py", "nucleo/legacy_adoption.py", "daemon/security/denylist.py",
           "scripts/reset-memory.sh"}       # the reset script keeps both folders out of its sweep, the old one as legacy
RUNTIME = ("a2a", "bus", "config", "connectors", "conversation", "daemon", "files", "library", "memory", "nucleo",
           "observability", "scrape", "search", "server", "update", "voice", "widgets", "genome", "rules")
PATH_USE = re.compile(r"""["']\.meshkore["']|\.meshkore/""")


def test_no_runtime_file_builds_a_path_under_meshkore():
    """Python, shell, PowerShell and JS runtime files; comments may still tell the history, code and the texts a user
    reads may not."""
    offenders = []
    files = [f for pkg in RUNTIME for ext in ("*.py", "*.js", "*.mjs") for f in (ENGINE / pkg).rglob(ext)]
    files += list((ENGINE / "scripts").rglob("*.*")) + [ENGINE / "zaelar.ps1", ENGINE / "Makefile"]
    files += list((ENGINE / "i18n" / "genesis").rglob("*.json"))
    for f in files:
        rel = f.relative_to(ENGINE).as_posix()
        if rel in ALLOWED or "/tests/" in rel or "node_modules" in rel or not f.is_file():
            continue
        for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            s = line.strip()
            if s.startswith(("#", "//", '"""', "`", "*")) or "meshkore.com" in line:
                continue
            if PATH_USE.search(line) or ".meshkore\\" in line:
                offenders.append(f"{rel}:{n}: {s[:100]}")
    assert not offenders, "runtime files name `.meshkore`:\n" + "\n".join(offenders)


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
    legacy_adoption._done.clear()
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


def test_two_first_resolves_at_once_copy_each_file_whole_and_once(legacy_install):
    big = legacy_install / ".meshkore" / "credentials" / "contacts_oauth.json"
    big.write_text('{"refresh_token": "' + "x" * 2_000_000 + '"}')
    seen, errors = [], []

    def go():
        try:
            workspace.credentials_dir()
            p = legacy_install / "credentials" / "contacts_oauth.json"
            if p.exists():
                seen.append(len(p.read_text()))
        except Exception as e:      # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert set(seen) <= {len(big.read_text())}, "a reader saw a half-written file"
    assert not list((legacy_install / "credentials").glob(".*adopting*")), "no temp file is left behind"


def test_a_writer_that_created_the_target_first_is_kept_not_blocked(legacy_install, monkeypatch):
    (legacy_install / "credentials").mkdir()
    real = legacy_adoption.os.link

    def racing_link(src, dst, *a, **k):
        Path(dst).write_text("WRITER")      # the engine wrote its own file between our check and our link
        return real(src, dst, *a, **k)

    monkeypatch.setattr(legacy_adoption.os, "link", racing_link)
    workspace.adopt_legacy()
    assert (legacy_install / "credentials" / "zaelar.env").read_text() == "WRITER"


def test_a_failed_copy_is_tried_again_not_marked_done(legacy_install, monkeypatch):
    monkeypatch.setattr(legacy_adoption, "_copy", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    assert workspace.adopt_legacy() == []
    monkeypatch.undo()
    legacy_adoption._done.clear()
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(legacy_install))
    assert "credentials/zaelar.env" in workspace.adopt_legacy()


def test_the_cluster_diary_of_a_container_volume_is_adopted_and_stays_on_the_volume(legacy_install, monkeypatch):
    monkeypatch.delenv("ZAELAR_LOG_DIR", raising=False)
    old = legacy_install / ".meshkore" / "logs"
    old.mkdir(parents=True)
    (old / "meshkore.jsonl").write_text('{"t":1}\n')
    assert workspace.journal_dir() == legacy_install / "logs"
    assert (legacy_install / "logs" / "meshkore.jsonl").read_text() == '{"t":1}\n'
    assert workspace.logs_dir() == workspace._REPO_ROOT / "logs", "the other logs stay out of the volume"


def test_a_booted_engine_in_a_fresh_workspace_creates_no_meshkore_folder(tmp_path):
    """The proof, not the grep: boot the whole app (its lifespan, every router and poller) in an empty workspace and look
    at what it left. Nothing named `.meshkore` may exist in the workspace, in its log folder or in the code tree."""
    import os
    import subprocess
    import sys

    ws, logs = tmp_path / "ws", tmp_path / "logs"
    ws.mkdir()
    env = {**os.environ, "ZAELAR_WORKSPACE": str(ws), "ZAELAR_LOG_DIR": str(logs), "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("ZAELAR_USER_ID", None)
    code = ("from fastapi.testclient import TestClient\nfrom server import app\n"
            "with TestClient(app) as c:\n    assert c.get('/').status_code == 200\n")
    before = {p for p in ENGINE.rglob(".meshkore") if ".venv" not in p.parts and "node_modules" not in p.parts}
    subprocess.run([sys.executable, "-c", code], cwd=ENGINE, env=env, check=True, timeout=240,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert not list(tmp_path.rglob(".meshkore")), "the engine made a `.meshkore/` in its workspace or log folder"
    after = {p for p in ENGINE.rglob(".meshkore") if ".venv" not in p.parts and "node_modules" not in p.parts}
    assert after <= before, f"the engine made a `.meshkore/` in the code tree: {sorted(after - before)}"


def test_the_diary_of_a_volume_is_rotated_where_it_lives_not_in_the_log_folder(tmp_path, monkeypatch):
    """homeostasis rotated `meshkore.jsonl` in the log folder while the diary moved to the workspace's `logs/`: in a
    container (workspace ≠ repo) the diary on the volume would have grown without bound."""
    from nucleo.pulse import homeostasis

    ws, logs = tmp_path / "ws", tmp_path / "logs"
    (ws / "logs").mkdir(parents=True)
    logs.mkdir()
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(ws))
    monkeypatch.setenv("ZAELAR_LOG_DIR", str(logs))
    legacy_adoption._done.clear()
    assert homeostasis._dir_of("meshkore.jsonl") == str(ws / "logs")
    assert homeostasis._dir_of("timeline-latest.jsonl") == str(logs)


def test_the_small_state_is_adopted_into_the_folder_it_is_read_from(legacy_install, tmp_path, monkeypatch):
    old = legacy_install / ".meshkore" / "logs"
    old.mkdir(parents=True)
    (old / "desktop-epoch").write_text("1789")
    (old / "meshkore.jsonl").write_text("{}\n")
    logs = tmp_path / "logs"
    monkeypatch.setenv("ZAELAR_LOG_DIR", str(logs))
    workspace.adopt_legacy()
    assert (logs / "desktop-epoch").read_text() == "1789"
    assert (legacy_install / "logs" / "meshkore.jsonl").exists() and not (logs / "meshkore.jsonl").exists()


def test_a_volume_without_hard_links_still_adopts_by_atomic_rename(legacy_install, monkeypatch):
    def no_links(*a, **k):
        raise OSError(1, "Operation not permitted")

    monkeypatch.setattr(legacy_adoption.os, "link", no_links)
    assert "credentials/zaelar.env" in workspace.adopt_legacy()
    assert (legacy_install / "credentials" / "zaelar.env").read_text() == "K=1\n"
