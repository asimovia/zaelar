"""A use-case sandbox calls the models with the operator's keys, and gives them back when it stops (2026-10-27).

Since 2026-10-26 the server reads the credential store the writer uses (`config.credentials.STORE`), which follows
`ZAELAR_WORKSPACE`. A sandbox has its own workspace, so it read an EMPTY store: every provider key resolved to its
«local» sentinel, DeepSeek answered 401 («your api key ****ocal is invalid») and every use-case round of that day
measured the relay model instead of the product — green or red for the wrong reason. The sandbox's contract was
always «a clean DATABASE, not a crippled engine»; it now lends its store the operator's keys and takes them back.

No engine is started: `Popen` is faked, and the store path the child would read is asked of a real interpreter.
"""
from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.platform import sandbox_engine as SE


class _FakeProc:
    returncode = None

    def poll(self):
        return None

    def terminate(self):
        pass

    def wait(self, *a, **k):
        pass

    def kill(self):
        pass


def _store(tmp_path) -> Path:
    p = tmp_path / "operator" / "zaelar.env"
    p.parent.mkdir(parents=True)
    p.write_text("DEEPSEEK_API_KEY=sk-test-not-a-real-key\n", encoding="utf-8")
    return p


def test_the_store_the_sandbox_reads_holds_his_keys_and_is_private(monkeypatch, tmp_path):
    ws = tmp_path / "ws"
    # The path the engine inside the sandbox reads its keys from — asked of a real interpreter BEFORE Popen is faked.
    child_store = subprocess.run(
        [sys.executable, "-c", "from config.credentials import STORE; print(STORE)"], cwd=str(SE.ENGINE),
        env={**os.environ, "ZAELAR_WORKSPACE": str(ws)}, capture_output=True, text=True).stdout.strip()
    assert child_store, "could not ask the child which store it reads"
    monkeypatch.setattr(SE, "OPERATOR_STORE", _store(tmp_path))
    monkeypatch.setattr(SE.subprocess, "Popen", lambda argv, **kw: _FakeProc())
    monkeypatch.setattr(SE, "_wait_ready", lambda eng, timeout: None)
    with SE.sandbox_engine(keep_workspace=ws):
        assert Path(child_store).is_file(), f"the sandbox's engine would read an empty store: {child_store}"
        assert Path(child_store).read_text(encoding="utf-8").startswith(SE._LOAN_MARK + "DEEPSEEK_API_KEY=sk-test-"), child_store
        assert stat.S_IMODE(Path(child_store).stat().st_mode) == 0o600
    assert not (ws / "credentials" / "zaelar.env").exists(), "a kept workspace must not keep his keys"


def test_without_a_store_the_sandbox_boots_on_dotenv_alone(monkeypatch, tmp_path):
    monkeypatch.setattr(SE, "OPERATOR_STORE", tmp_path / "missing.env")
    assert SE.lend_credentials(tmp_path / "ws") is None


def test_a_sandbox_from_a_worktree_runs_with_the_decision_layer_on(monkeypatch, tmp_path):
    """The decision layer's key (Jev) is read from the engine's code root, which a worktree never holds: a sandbox
    started from one ran with every verdict `off`, and a use case passed without the layer that repairs a promised
    act (V2-833 F4a). The child is handed the main checkout's key; an exported key wins."""
    main = tmp_path / "main"
    (main / ".meshkore" / "credentials").mkdir(parents=True)
    (main / ".meshkore" / "credentials" / "jev.md").write_text("# jev\napikey_test_not_real\n", encoding="utf-8")
    monkeypatch.setattr(SE, "DECISION_KEY_FILE", main / ".meshkore" / "credentials" / "jev.md")
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    seen = {}
    monkeypatch.setattr(SE.subprocess, "Popen", lambda argv, **kw: seen.update(kw["env"]) or _FakeProc())
    monkeypatch.setattr(SE, "_wait_ready", lambda eng, timeout: None)
    with SE.sandbox_engine(keep_workspace=tmp_path / "ws"):
        assert seen.get("TYPESAFE_API_KEY") == "apikey_test_not_real", "the sandbox's engine would run with Jev off"
    env = {"TYPESAFE_API_KEY": "exported"}
    SE.lend_decision_key(env)
    assert env["TYPESAFE_API_KEY"] == "exported"


def test_the_source_matches_the_engine_store_in_the_main_checkout(tmp_path):
    root = SE._main_checkout()
    path = subprocess.check_output(
        [sys.executable, "-c", "from config.credentials import STORE; print(STORE)"],
        cwd=str(SE.ENGINE), env={**os.environ, "ZAELAR_WORKSPACE": str(tmp_path)}, text=True)
    assert SE.OPERATOR_STORE == root / Path(path.strip()).relative_to(tmp_path)
    assert SE.DECISION_KEY_FILE == root / ".meshkore" / "credentials" / "jev.md"


def test_only_declared_model_keys_are_lent(monkeypatch, tmp_path):
    from config import models
    store = _store(tmp_path)
    monkeypatch.setattr(SE, "OPERATOR_STORE", store)
    monkeypatch.setattr(models, "services", lambda: {"brain": {}})
    monkeypatch.setattr(models, "lead", lambda _: {"key_env": "FIRST_KEY"})
    monkeypatch.setattr(models, "rungs", lambda _: [{"key_env": "PRIMARY_KEY"}, {"key_env": "BACKUP_KEY"}])
    store.write_text('FIRST_KEY=a\nPRIMARY_KEY="b=c"\nBACKUP_KEY=d\nOTHER_TOKEN=private\n', encoding="utf-8")
    lent = SE.lend_credentials(tmp_path / "ws")
    assert lent.read_text(encoding="utf-8") == SE._LOAN_MARK + 'FIRST_KEY=a\nPRIMARY_KEY="b=c"\nBACKUP_KEY=d\n'


def test_a_failed_boot_returns_the_loan_and_leaves_existing_stores_alone(monkeypatch, tmp_path):
    monkeypatch.setattr(SE, "OPERATOR_STORE", _store(tmp_path))
    monkeypatch.setattr(SE.subprocess, "Popen", lambda argv, **kw: _FakeProc())
    def fail_boot(eng, timeout):
        raise TimeoutError("boot")
    monkeypatch.setattr(SE, "_wait_ready", fail_boot)
    ws = tmp_path / "ws"
    dest = ws / "credentials" / "zaelar.env"
    with pytest.raises(TimeoutError):
        SE.spawn_engine(workspace=ws, port=12345)
    assert not dest.exists()
    dest.write_text("unrelated", encoding="utf-8")
    with pytest.raises(FileExistsError):
        SE.spawn_engine(workspace=ws, port=12345)
    assert dest.read_text(encoding="utf-8") == "unrelated"


def test_standalone_readers_lend_only_model_keys_for_the_run(monkeypatch, tmp_path):
    from tests.conversation.benchmarks.complete_bench import load_credentials
    store = _store(tmp_path)
    store.write_text('DEEPSEEK_API_KEY="test=only"\nOPENAI_API_KEY=unused\nOTHER_TOKEN=private\n')
    monkeypatch.setattr(SE, "OPERATOR_STORE", store)
    monkeypatch.delenv("OTHER_TOKEN", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "exported")
    with pytest.raises(TimeoutError), load_credentials():
        assert os.environ["DEEPSEEK_API_KEY"] == "test=only"
        assert os.environ["OPENAI_API_KEY"] == "exported"
        assert "OTHER_TOKEN" not in os.environ
        raise TimeoutError
    assert "DEEPSEEK_API_KEY" not in os.environ
    assert os.environ["OPENAI_API_KEY"] == "exported"


def test_a_dead_lab_returns_only_its_own_loan_before_restart(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from tests.use_cases.lab import stage
    monkeypatch.setattr(SE, "OPERATOR_STORE", _store(tmp_path))
    monkeypatch.setattr(stage, "LAB_ROOT", tmp_path)
    profile = SimpleNamespace(key="test")
    ws = stage.workspace_of(profile)
    dest = SE.lend_credentials(ws)
    monkeypatch.setattr(stage, "status", lambda _: stage.LabState(profile, False, pid=123))
    # Reboot directly, without calling down(). Stop at the launch boundary.
    monkeypatch.setattr(stage, "seed_profile", lambda _: None)
    monkeypatch.setattr(stage, "_restore_kv", lambda *args: None)
    monkeypatch.setattr(stage, "seed_provider_chain", lambda _: None)
    monkeypatch.setattr(stage, "env_for", lambda *a, **k: {})
    profile.port = 12345

    def restart(**kwargs):
        assert SE.lend_credentials(kwargs["workspace"]) == dest
        raise TimeoutError

    monkeypatch.setattr(stage, "spawn_engine", restart)
    with pytest.raises(TimeoutError):
        stage.up(profile)
    assert not stage.down(profile)
    assert not dest.exists()
    assert SE.lend_credentials(ws) == dest
    dest.write_text("OTHER_TOKEN=keep\n")
    assert not stage.down(profile)
    assert dest.read_text() == "OTHER_TOKEN=keep\n"


@pytest.mark.parametrize("failure", ["clean", "metadata"])
def test_failed_lab_setup_stops_only_its_child_and_allows_retry(monkeypatch, tmp_path, failure):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from tests.use_cases.lab import stage

    profile = SimpleNamespace(key="test", port=12345)
    monkeypatch.setattr(SE, "OPERATOR_STORE", _store(tmp_path))
    monkeypatch.setattr(stage, "LAB_ROOT", tmp_path)
    monkeypatch.setattr(stage, "status", lambda _: stage.LabState(profile, False))
    monkeypatch.setattr(stage, "seed_profile", lambda _: None)
    monkeypatch.setattr(stage, "_restore_kv", lambda *args: None)
    monkeypatch.setattr(stage, "seed_provider_chain", lambda _: None)
    monkeypatch.setattr(stage, "env_for", lambda *a, **k: {})
    monkeypatch.setattr(stage, "clean_session", lambda _: {})
    children = []

    def launch(**kwargs):
        SE.lend_credentials(kwargs["workspace"])
        proc = Mock(pid=123)
        children.append(proc)
        return SimpleNamespace(workspace=kwargs["workspace"], process=proc, relay=())

    monkeypatch.setattr(stage, "spawn_engine", launch)
    dest = stage.workspace_of(profile) / "credentials" / "zaelar.env"
    with monkeypatch.context() as patch:
        if failure == "clean":
            patch.setattr(stage, "clean_session", Mock(side_effect=OSError("clean")))
        else:
            patch.setattr(stage, "_meta_path", lambda _: Mock(write_text=Mock(side_effect=OSError("metadata"))))
        with pytest.raises(OSError, match=failure):
            stage.up(profile)
    children[0].terminate.assert_called_once()
    assert not dest.exists()
    eng, _ = stage.up(profile)
    children[1].terminate.assert_not_called()
    assert dest.exists()
    children[1].terminate.side_effect = OSError("terminate")
    with pytest.raises(OSError, match="terminate"):
        SE.stop_engine(eng, clean_widgets=False)
    assert not dest.exists()


def test_a_foreign_listener_keeps_lab_metadata_until_the_port_is_free(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from tests.use_cases.lab import stage

    profile = SimpleNamespace(key="test")
    monkeypatch.setattr(stage, "LAB_ROOT", tmp_path)
    monkeypatch.setattr(SE, "OPERATOR_STORE", _store(tmp_path))
    dest = SE.lend_credentials(stage.workspace_of(profile))
    meta = stage._meta_path(profile)
    meta.write_text('{"pid": 123}')
    monkeypatch.setattr(stage, "_alive", lambda _: False)
    monkeypatch.setattr(stage, "_get", lambda _: {})
    profile.port = 12345
    assert not stage.down(profile)
    assert meta.exists() and dest.exists()
    monkeypatch.setattr(stage, "_get", lambda _: None)
    assert not stage.down(profile)
    assert not meta.exists() and not dest.exists()
