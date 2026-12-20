"""A disposable, fully ISOLATED zaelar engine — own port, own database, own workspace, own logs.

Why this exists as shared infrastructure: `tests/journey/runner.py` had the only implementation of this in
the repo, inlined inside its `run()`, so every other suite that wanted a clean engine had to either
reimplement it or (much worse) run against the operator's live one on 43917 — which means testing against
their real memory, their real widgets, their real cluster tokens, and racing whatever they're doing at that
moment. `tests/platform/` is where cross-suite infrastructure already lives (`cli.py`, `events.py`), so the
context manager goes here and `journey`'s recipe becomes reusable.

Usage:
    from tests.platform.sandbox_engine import sandbox_engine
    with sandbox_engine() as eng:
        eng.base_url            # "http://127.0.0.1:<free port>"
        eng.post("/api/flash/say", {...})

What makes the isolation real (each of these was verified against the code that reads it, not assumed):
  · `ZAELAR_WORKSPACE` is the load-bearing one — `nucleo/workspace.py::root()` feeds it to `widgets/store.py`
    (widget data), `config/{settings,v2,connectors,credentials}.py`, `observability/identity.py`
    (config/identity.json, i.e. the install's user_id) and `connectors/meshkore/store.py` (cluster tokens).
    Several of those compute their paths AT IMPORT TIME, which is exactly why this spawns a SUBPROCESS
    instead of monkeypatching in-process — an env var set after import would already be too late.
  · `ZAELAR_DB` — memory AND the durable bus/`events` log (`memory/db.py`, `bus/log.py`).
  · `ZAELAR_LOG_DIR` — `voice/observer.py`'s LOG_DIR resolves from the REPO ROOT, *not* the workspace, so
    without this an isolated engine appends its events to the operator's real
    `.meshkore/logs/timeline-latest.jsonl`. That is the 2026-07-25 incident (test events mistaken for a live
    session) waiting to happen again; the root `conftest.py` sets this for pytest for precisely that reason,
    but a spawned subprocess bypasses conftest.
    This note used to end "`tests/journey/runner.py` does NOT set it today — a real, pre-existing leak in
    that runner, noted here rather than silently fixed in another suite's file". It stayed true for months,
    which is the lesson: documenting a leak in the module that does NOT have it does not fix it. On
    2026-08-20 journey was ported to this helper and the leak was measured first — 4 steps took the
    operator's timeline from 80 to 243 lines on the old boot, and left it at 80 on this one. Node 7.14
    (`tests/platform/tests/test_sandbox_isolation.py`) now holds the contract, including that journey boots
    through here and not on its own.
  · `ZAELAR_ENGINE=off` — skips the embedded LiveKit worker AND the `livekit_api` router
    (`server/__init__.py`, `!= "livekit"`). The probe channel does not need LiveKit at all: `/api/flash/say`
    mounts on `active_brain() == "nucleo"` alone, which is what makes a headless sandbox possible.

The sandbox borrows only the model keys declared in the model table from the main checkout's runtime store.
Its private workspace uses the engine's own store layout and precedence. The decision layer has a separate
test credential. Startup failure and shutdown both return the loan, even for a retained workspace.

⚠️ KNOWN LEAK (worked around, not fixed) — generated widget CODE. `widgets/store.py` honours the workspace (widget *data* is
isolated), but `widgets/generator.py` and `widgets/lifecycle.py` write the widget's code to
`HERE/<widget_id>/`, where `HERE` is the real `engine/widgets/` directory — so a sandbox run that generates a
widget leaves a new folder in the operator's repo. Leaving them was measured to CORRUPT later runs, not merely litter the repo:
`build-workout-tracker-widget` PASSED on the run that created its widget and then failed twice, because every
later sandbox found the folder already in the catalog and answered "ya lo tienes — es el widget que ves en
pantalla" about a widget present in no workspace and on no screen (a `MODIFY` where a `CREATE` was expected is
the signature). So teardown now removes the widgets THIS sandbox generated, identified from its own
`widget-agent: CREATE '<id>'` log lines (`own_generated_widgets()`) — never a sweep of everything new, since
the operator's live engine writes to the same directory in the same window and a sweep cannot tell whose widget
is whose. `new_widget_dirs()` still reports anything left over. The proper fix is still making
`widgets/generator.py` and `widgets/lifecycle.py` workspace-aware, which is a product change (a
workspace-relative catalog would also stop the sandbox from seeing the built-in widgets).

⚠️ Do NOT run `make run` (i.e. `scripts/run-livekit.sh`) while a sandbox is alive: that script reaps every
`python -m server` process by NAME, not by port, so it would kill the sandbox too. The reverse is safe —
starting a sandbox never touches an already-running engine.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import re
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[2]
_log = logging.getLogger(__name__)
_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


#: a sandbox's ports stay below this: the engine serves its voice worker at the app's port + 1000, never past 65535
PORT_CEILING = 60000


def free_port() -> int:
    """A free loopback port below `PORT_CEILING`, picked at random from 20000 up (the system's own pick runs in
    sequence through 49152–65535 and stays above the ceiling for long stretches)."""
    import random
    for _ in range(500):
        port = random.randrange(20000, PORT_CEILING)
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise RuntimeError(f"no free port below {PORT_CEILING}")


def _widget_dirs() -> set[str]:
    wroot = ENGINE / "widgets"
    try:
        return {p.name for p in wroot.iterdir()
                if p.is_dir() and not p.name.startswith(("_", "."))}
    except Exception:
        return set()


@dataclass
class SandboxEngine:
    base_url: str
    workspace: Path
    log_path: Path
    process: subprocess.Popen
    widgets_before: frozenset = frozenset()
    relay: tuple = ()          # the titulars it boots without a key for: `titular_keys_missing`

    def new_widget_dirs(self) -> list[str]:
        """Widget folders that appeared in the REAL `engine/widgets/` while the sandbox was up — see the
        module docstring's leak note."""
        return sorted(_widget_dirs() - set(self.widgets_before))

    def own_generated_widgets(self) -> list[str]:
        """Of those, the ones THIS sandbox generated — read from its own log, not guessed.

        The distinction is what makes cleanup safe. A blind sweep of "everything new" could delete a widget the
        operator's live engine created in the same window, since both write to the same directory (the leak this
        works around). The sandbox's own `widget-agent: CREATE '<id>'` lines name exactly what it made, so only
        those are ours to remove.
        """
        try:
            log = self.log_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return []
        mine = set(re.findall(r"widget-agent: CREATE '([^']+)'", log))
        return sorted(mine & set(self.new_widget_dirs()))

    def get(self, path: str, *, timeout: float = 15.0) -> tuple[int, object]:
        req = urllib.request.Request(self.base_url + path, headers={"User-Agent": _UA})
        return self._send(req, timeout)

    def post(self, path: str, body: dict, *, timeout: float = 90.0) -> tuple[int, object]:
        req = urllib.request.Request(
            self.base_url + path, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "User-Agent": _UA}, method="POST")
        return self._send(req, timeout)

    @staticmethod
    def _send(req, timeout: float) -> tuple[int, object]:
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                return r.status, json.loads(raw or b"{}")
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                return exc.code, json.loads(raw or b"{}")
            except json.JSONDecodeError:
                return exc.code, {"error": raw.decode("utf-8", "replace")}

    def log_tail(self, lines: int = 60) -> str:
        if not self.log_path.exists():
            return ""
        return "\n".join(self.log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])


def _wait_ready(eng: SandboxEngine, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        # Fail FAST and LOUD if the child died — a boot crash must not present as a generic timeout, which
        # is what sends you looking for a network problem that isn't there.
        if eng.process.poll() is not None:
            raise RuntimeError(f"sandbox engine exited during boot (code {eng.process.returncode})\n"
                               f"{eng.log_tail(80)}")
        try:
            status, _ = eng.get("/api/status", timeout=1.5)
            if status == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise TimeoutError(f"sandbox engine did not answer on {eng.base_url} in {timeout}s\n{eng.log_tail(80)}")


# `preferred_port(want)` USED TO LIVE HERE: `want` if free, an ephemeral one otherwise. It was removed on
# 2026-08-28 (V2-459) because the fallback was the bug. A sandbox the operator is meant to WATCH needs an
# address they can bookmark, and "usually 43918" is not an address — the round that slid was unfindable, and
# a leftover engine on the wanted port killed every later batch anyway, silently. Which port each of this
# machine's three agents owns is now a table (`tests/platform/ports.py`), and a busy one refuses out loud.


def spawn_engine(*, workspace: Path, port: int, log_path: Path | None = None,
                 extra_env: dict | None = None, boot_timeout: float = 90.0,
                 wait: bool = True, module: str = "server") -> SandboxEngine:
    """Boot an isolated engine and RETURN it, alive. The caller owns the teardown (`stop_engine`).

    Split out of `sandbox_engine()` (which is this plus a `finally`) so a caller can keep one running past
    the end of its own process — the `tests/use_cases/lab/` agents the operator watches in a browser are
    exactly that: an engine that must outlive the CLI that started it.

    `wait=False` returns as soon as the process exists, for a caller that wants to print something and poll
    readiness itself (a 60-90s boot with no output reads as a hang).

    `module`: what `python -m` runs — the server, or a bench's launcher that sets its doubles and then runs it.
    """
    workspace.mkdir(parents=True, exist_ok=True)
    logs = workspace / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if log_path is None:
        log_path = logs / "sandbox-engine.log"
    else:
        log_path.parent.mkdir(parents=True, exist_ok=True)

    # The operator's engine starts with the host Claude Code session's routing stripped (`make start` under
    # `env -u ANTHROPIC_…`); a sandbox launched FROM such a session must too, or its children authenticate with the
    # host's token and a round measures that instead of the product (V2-781 T532: «401 … ****2wAA is invalid»).
    from nucleo.workers.providers.claude import _without_host_routing
    env = _without_host_routing(os.environ.copy())
    env.update({
        "PORT": str(port), "HOST": "127.0.0.1",
        "BRAIN": "nucleo",                 # the probe channel + workers mount on this, not on LiveKit
        "ZAELAR_ENGINE": "off",            # no embedded LiveKit worker, no /api/token
        "ZAELAR_WORKSPACE": str(workspace),
        "ZAELAR_DB": str(workspace / "memory" / "_data" / "sandbox.db"),
        "ZAELAR_LOG_DIR": str(logs),       # keeps the operator's real timeline clean — see module docstring
        "ZAELAR_HOMEOSTASIS": "0",         # no engine-recycling/log-rotation watchdog in a throwaway
        "MESHKORE_AUTORECONNECT": "0",     # never dial the operator's real clusters
        "WA_ENABLED": "0", "TG_ENABLED": "0", "EMAIL_ENABLED": "0",
        # The messaging connectors' OWN state, which `ZAELAR_WORKSPACE` does not reach: the WhatsApp and Telegram
        # sessions default to the repo's `connectors/*/_session/` (the operator's paired accounts), and a bridge
        # already answering on WA_BRIDGE_PORT is REUSED (`bridge_proc._already_up`). A sandbox that ever turned
        # WhatsApp on would have sent from his real number through his live bridge (best-plumber-same-day ES).
        "WA_SESSION_DIR": str(workspace / "connectors" / "whatsapp-session"),
        "TG_SESSION_DIR": str(workspace / "connectors" / "telegram-session"),
        "WA_BRIDGE_PORT": str(free_port()),
        # ONE ENGINE PER MACHINE (`nucleo/one_engine.py`, 2026-10-21) guards what an engine OWNS — the voice worker
        # slot, the fixed ports, the connectors' pollers. A sandbox owns none of them (no LiveKit worker, its own
        # port, every connector off and its own sessions), so it takes its own lock inside its workspace. Without
        # this the operator's running engine refused every sandbox at boot and no use case could run at all.
        "ZAELAR_LOCK_DIR": str(workspace / ".engine-lock"),
    })
    lend_decision_key(env)
    if extra_env:
        env.update({k: str(v) for k, v in extra_env.items()})
    shut_owner_services(env)               # after the caller's own: a non-local address never survives

    (workspace / "memory" / "_data").mkdir(parents=True, exist_ok=True)
    lent = lend_credentials(workspace)
    eng = None
    try:
        relay = titular_keys_missing(env, lent)
        before = frozenset(_widget_dirs())
        with log_path.open("ab") as log:
            if relay:
                log.write(f"SANDBOX ON THE RELAY — no key for the titular of: {', '.join(relay)}\n".encode())
                log.flush()
            process = subprocess.Popen([sys.executable, "-m", module], cwd=str(ENGINE), env=env,
                                       stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            eng = SandboxEngine(base_url=f"http://127.0.0.1:{port}", workspace=workspace,
                                log_path=log_path, process=process, widgets_before=before, relay=tuple(relay))
        if wait:
            _wait_ready(eng, boot_timeout)
    except BaseException:
        if eng is not None:
            stop_engine(eng, clean_widgets=False)
        elif lent:
            take_back_credentials(workspace)
        raise
    return eng


#: The operator's credential store — where `config.credentials` keeps it when no workspace is set.
def _main_checkout() -> Path:
    """The repository's MAIN checkout — where the operator's gitignored credential store lives. From a worktree,
    `ENGINE` is the worktree, which never holds that store: a sandbox started there ran with no model key at all
    and every case read as INFRA (V2-831 T-20). The common git dir's parent is the main checkout."""
    try:
        common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=ENGINE,
                                capture_output=True, text=True, timeout=5).stdout.strip()
        return Path(common).parent if common else ENGINE
    except (OSError, subprocess.SubprocessError):
        return ENGINE


_MAIN = _main_checkout()
OPERATOR_STORE = _MAIN / "credentials" / "zaelar.env"
DECISION_KEY_FILE = _MAIN / ".meshkore" / "credentials" / "jev.md"


_LOAN_MARK = "# Temporary model credentials lent by the sandbox\n"


def model_credentials() -> list[str]:
    """Filter before parsing as dotenv so an unrelated secret cannot be interpolated."""
    from config import models
    if not OPERATOR_STORE.is_file():
        return []
    names = {rung["key_env"] for service in models.services()
             for rung in [models.lead(service), *models.rungs(service)] if rung and rung.get("key_env")}
    return [line for line in OPERATOR_STORE.read_text(encoding="utf-8").splitlines()
             if "=" in line and line.split("=", 1)[0].strip() in names]


def lend_credentials(workspace: Path) -> Path | None:
    """Keep deployment and connector secrets out of the model sandbox, including on worktrees."""
    dest = Path(workspace) / "credentials" / "zaelar.env"
    if dest.exists():
        raise FileExistsError(dest)
    lines = model_credentials()
    if not lines:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Private from the first byte. Never overwrite an existing store in a caller-supplied workspace.
    stream = open(dest, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600))
    try:
        with stream:
            stream.write(_LOAN_MARK)
            stream.writelines(line + "\n" for line in lines)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return dest


def _store_names(path) -> set[str]:
    """The variable names an env file sets with a value (`NAME=value`); never the values."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, TypeError):
        return set()
    return {ln.split("=", 1)[0].strip() for ln in lines if "=" in ln and ln.split("=", 1)[1].strip()
            and not ln.lstrip().startswith("#")}


def titular_keys_missing(env: dict, lent: Path | None) -> list[str]:
    """Each service of the model table whose TITULAR's key (`key_env`) the sandbox will not have — not in its env,
    not in the store it was lent, not in the engine's `.env` — as `service (KEY)`. A sandbox without the titular's
    key answers on the stand-in: a round measured there is not the product, and nothing else would say so."""
    try:
        from config import models as table
        services = list(table.services())
    except Exception as e:  # noqa: BLE001 — the table unread: nothing to compare, said in the log
        _log.warning(f"sandbox: the model table could not be read, titular keys unchecked: {e!r}")
        return []
    have = {k for k, v in env.items() if str(v).strip()} | _store_names(lent) | _store_names(ENGINE / ".env")
    out = []
    for name in services:
        key = str((table.titular(name) or {}).get("key_env") or "")
        if key and key not in have:
            out.append(f"{name} ({key})")
    return out


#: Where a shut address points: the discard port on this machine — refused at once, nothing leaves.
NOWHERE = "http://127.0.0.1:9"
#: The addresses of services that KEEP what an engine sends them — a feedback inbox, the service an account's engine
#: reports to and is woken, put to sleep and summarised by, a shared memory. A sandbox's notes, usage and test accounts
#: are not real ones: every one of these is shut, whatever the host's environment or the code's default says (the
#: feedback inbox has a default, so it is POINTED nowhere; the rest are emptied — present and empty, so a `.env`
#: loaded later cannot fill them). A test that stands up a local double names it in `extra_env`: a loopback address
#: is kept.
OWNER_SERVICES = {
    "ZAELAR_FEEDBACK_URL": NOWHERE,
    "CONTROL_PLANE_URL": "", "CONTROL_PLANE_SERVICE_TOKEN": "", "ZAELAR_OAUTH_BROKER_URL": "",
    "ZAELAR_SLEEP_URL": "", "ZAELAR_WAKE_URL": "", "ZAELAR_SUMMARY_URL": "", "ZAELAR_SUMMARY_TOKEN": "",
    "ZAELAR_INGRESS_ENTRY_URL": "", "MESHKORE_MEMORY_URL": "",
}
#: Every other address the product reads from its environment, and why a sandbox may keep it. A new address read by
#: the product is in one of the two tables, or `test_a_sandbox_never_reaches_a_service_that_keeps_what_it_is_sent`
#: fails: nobody adds a door out without deciding whether a sandbox may use it.
REACHED_ON_PURPOSE = {
    "LLM_BASE_URL": "a model provider: the sandbox runs the same model map as any engine",
    "ZAELAR_LOCAL_LLM_URL": "a local model server", "ZAELAR_EMBED_BASE_URL": "the embeddings provider",
    "ZAELAR_KOKORO_URL": "a local voice server", "MEM_PROCESSOR_URL": "the memory processor's model endpoint",
    "MSG_TRIAGE_URL": "the triage model endpoint", "WA_TRIAGE_URL": "the triage model endpoint",
    "ZAELAR_BASE": "the engine's own address, for its workers", "ZAELAR_ENGINE_URL": "the engine's own address",
    "ZAELAR_BODY_URL": "the engine's own body process", "ARCHITECT_URL": "a local daemon, loopback by default",
    "ZAELAR_DAEMON_BOOTSTRAP_BASE": "read-only downloads", "ZAELAR_DAEMON_DOWNLOAD_BASE": "read-only downloads",
    "ZAELAR_CONTACTS_API_BASE": "a provider's API, reached only with an account the sandbox does not hold",
    "MESHKORE_WS_BASE": "clusters: never dialled (`MESHKORE_AUTORECONNECT=0`)",
    "A2A_API_BASE": "the agents' network: needs an identity the sandbox does not hold",
}


_TOKEN_OF = {"CONTROL_PLANE_SERVICE_TOKEN": "CONTROL_PLANE_URL", "ZAELAR_SUMMARY_TOKEN": "ZAELAR_SUMMARY_URL"}


def _local(url: str) -> bool:
    import urllib.parse
    try:
        host = (urllib.parse.urlparse(str(url)).hostname or "").lower()
    except ValueError:
        return False
    return host in ("localhost", "127.0.0.1", "::1") or host.endswith(".localhost")


def shut_owner_services(env: dict) -> dict:
    """Close, in `env`, every address in `OWNER_SERVICES` that is not a loopback one. Returns `env`."""
    for name, shut in sorted(OWNER_SERVICES.items(), key=lambda kv: kv[0] not in _TOKEN_OF):   # tokens first
        if not _local(env.get(_TOKEN_OF.get(name, name), "")):     # a token goes with its service's address
            env[name] = shut
    return env


def lend_decision_key(env: dict) -> None:
    """Lend the decision layer's key (Jev) from the MAIN checkout. The engine reads it from its own code root's
    `credentials/jev.md`, which a worktree never holds: a sandbox started there ran with every verdict `off`, and a
    use case passed without the layer that repairs a promised act (V2-833 F4a). An exported key wins."""
    if (env.get("TYPESAFE_API_KEY") or "").strip():
        return
    from nucleo import jev
    key = jev.key_in(DECISION_KEY_FILE)
    if key:
        env["TYPESAFE_API_KEY"] = key




def take_back_credentials(workspace: Path) -> None:
    """Remove the lent store: a workspace kept for inspection must not keep his keys."""
    try:
        dest = Path(workspace) / "credentials" / "zaelar.env"
        if dest.is_symlink() or not dest.is_file():
            return
        with dest.open("r", encoding="utf-8", errors="replace") as stream:
            if stream.readline() != _LOAN_MARK:
                return
        dest.unlink(missing_ok=True)
    except OSError as exc:
        print(f"  ⚠️ no pude retirar las credenciales prestadas del sandbox: {exc}")


def stop_engine(eng: SandboxEngine, *, clean_widgets: bool = True) -> None:
    """Terminate the engine, take back the credentials it was lent and (by default) remove the widget CODE it
    generated — see the leak note above."""
    proc = eng.process
    try:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(5)
    finally:
        take_back_credentials(eng.workspace)
    if not clean_widgets:
        return
    # Remove the widget CODE this sandbox generated. Not doing so was measured to CORRUPT later runs, not just
    # litter the repo: `build-workout-tracker-widget` passed on the run that created its widget and then failed
    # twice, because every later sandbox found the folder already there and answered "ya lo tienes — es el
    # widget que ves en pantalla" about a widget that was in no workspace and on no screen. A `MODIFY` where a
    # `CREATE` was expected is the signature. Scoped to what THIS sandbox created (`own_generated_widgets`),
    # never a sweep of everything new: the operator's live engine writes to the same directory in the same
    # window and a sweep cannot tell whose widget is whose.
    for wid in eng.own_generated_widgets():
        try:
            shutil.rmtree(ENGINE / "widgets" / wid)
            print(f"  ✓ sandbox limpió el widget que generó: widgets/{wid}")
        except Exception as exc:
            print(f"  ⚠️ no pude limpiar widgets/{wid}: {exc}")


@contextmanager
def sandbox_engine(*, boot_timeout: float = 90.0, keep_workspace: Path | None = None,
                   port: int | None = None, extra_env: dict | None = None,
                   log_path: Path | None = None):
    """Boot an isolated engine, yield a `SandboxEngine`, and tear it down (process + workspace) on exit.

    `boot_timeout` defaults higher than journey's old 35s: this engine cold-starts a reranker and an embedding
    backend on a machine that may already be running the operator's engine, and a flaky timeout would look
    exactly like a real failure. `keep_workspace` writes into a caller-owned directory instead of a temp one
    (so a failed run's DB/logs survive for inspection); `extra_env` overrides any var for one-off needs.

    `log_path` puts the engine's stdout/stderr somewhere the CALLER owns. It matters when the workspace is a
    throwaway: the log is the evidence of a boot crash, and with the default path it dies with the workspace
    at exactly the moment it is most needed. `journey` passes its run's `artifacts/` so a failure survives
    the run (and so the terminal can print a path that still exists when the operator reads it).

    This is `spawn_engine` + a guaranteed `stop_engine`. A caller that needs the engine to OUTLIVE it (the
    `tests/use_cases/lab/` agents) uses those two directly.
    """
    tmp = None
    if keep_workspace is None:
        tmp = tempfile.TemporaryDirectory(prefix="zaelar-sandbox-")
        workspace = Path(tmp.name)
    else:
        workspace = keep_workspace

    eng = spawn_engine(workspace=workspace, port=port or free_port(), log_path=log_path,
                       extra_env=extra_env, boot_timeout=boot_timeout)
    try:
        yield eng
    finally:
        stop_engine(eng)
        if tmp is not None:
            tmp.cleanup()
