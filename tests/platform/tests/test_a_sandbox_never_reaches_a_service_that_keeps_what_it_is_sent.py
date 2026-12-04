"""A sandbox never reaches a service that keeps what it is sent.

A sandbox engine is a real engine on an empty workspace: its notes for support, its usage and its accounts are a
test's. The feedback inbox has a DEFAULT address in the code, so a sandbox that only inherited the host's environment
sent its test notes to the real inbox. The shared harness now shuts every such address (`OWNER_SERVICES`), after the
caller's own `extra_env`, and keeps only a loopback one (a test's local double).

And nobody adds a door out without deciding: every address the product reads from its environment is in
`OWNER_SERVICES` or in `REACHED_ON_PURPOSE` (with its reason), or the last test fails.

Disarm: `shut_owner_services` returning `env` untouched → the first three tests are red.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.platform import sandbox_engine as sb

ENGINE = Path(__file__).resolve().parents[3]
REAL = "https://inbox.example.com"


def test_the_feedback_inbox_is_pointed_nowhere_whatever_the_host_says(monkeypatch):
    for host_env in ({}, {"ZAELAR_FEEDBACK_URL": REAL}, {"ZAELAR_FEEDBACK_URL": ""}):
        env = sb.shut_owner_services(dict(host_env))
        assert env["ZAELAR_FEEDBACK_URL"] == sb.NOWHERE and sb._local(env["ZAELAR_FEEDBACK_URL"])
        monkeypatch.setenv("ZAELAR_FEEDBACK_URL", env["ZAELAR_FEEDBACK_URL"])
        from server import feedback_api
        assert sb._local(feedback_api._feedback_url()), "the code's own default is never what a sandbox posts to"


def test_every_owner_service_of_the_host_is_shut_and_stays_present():
    host = {name: (REAL if "TOKEN" not in name else "w1") for name in sb.OWNER_SERVICES}
    env = sb.shut_owner_services(dict(host))
    for name in sb.OWNER_SERVICES:
        assert name in env, f"{name} is present and empty: a .env loaded later cannot fill it"
        assert env[name] in ("", sb.NOWHERE), f"{name} still reaches {env[name]!r}"


@pytest.mark.parametrize("local", ["http://127.0.0.1:8123", "http://localhost:9000/x", "http://cp.localhost:7000"])
def test_a_local_double_named_by_the_test_is_kept_with_its_token(local):
    env = sb.shut_owner_services({"CONTROL_PLANE_URL": local, "CONTROL_PLANE_SERVICE_TOKEN": "w1",
                                  "ZAELAR_FEEDBACK_URL": local, "ZAELAR_SUMMARY_TOKEN": "w2"})
    assert env["CONTROL_PLANE_URL"] == local and env["CONTROL_PLANE_SERVICE_TOKEN"] == "w1"
    assert env["ZAELAR_FEEDBACK_URL"] == local
    assert env["ZAELAR_SUMMARY_TOKEN"] == "", "a token whose service is not local goes with it"


def test_the_harness_shuts_them_after_the_callers_own_environment():
    src = (ENGINE / "tests/platform/sandbox_engine.py").read_text(encoding="utf-8")
    body = src[src.index("def spawn_engine("):]
    assert body.index("env.update({k: str(v) for k, v in extra_env.items()})") < body.index("shut_owner_services(env)") \
        < body.index("subprocess.Popen("), "shut after extra_env and before the engine starts"


_READ = re.compile(r"(?:getenv|environ\.get)\(\s*[\"']([A-Z0-9_]*(?:URL|ENDPOINT|WEBHOOK|_BASE)[A-Z0-9_]*)[\"']")
_NOT_AN_ADDRESS = {"RATE_RETRY_BASE_S", "TURN_HOLD_BASE"}      # a number of seconds, not a place
_SKIP = {"tests", ".venv", "node_modules", ".meshkore", ".git", "TMP"}


def test_every_address_the_product_reads_is_shut_or_reached_on_purpose():
    read: dict[str, str] = {}
    for path in ENGINE.rglob("*.py"):
        if _SKIP & set(path.relative_to(ENGINE).parts):
            continue
        for name in _READ.findall(path.read_text(encoding="utf-8", errors="replace")):
            read.setdefault(name, str(path.relative_to(ENGINE)))
    assert "ZAELAR_FEEDBACK_URL" in read and "CONTROL_PLANE_URL" in read, "the scan reads the product"
    known = set(sb.OWNER_SERVICES) | set(sb.REACHED_ON_PURPOSE) | _NOT_AN_ADDRESS
    undecided = {n: f for n, f in read.items() if n not in known}
    assert not undecided, ("an address the product reads that the sandbox harness has not decided about — add it to "
                           f"`OWNER_SERVICES` (shut) or `REACHED_ON_PURPOSE` (with why): {undecided}")
    assert not set(sb.OWNER_SERVICES) & set(sb.REACHED_ON_PURPOSE)
