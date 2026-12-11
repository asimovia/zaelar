"""The pulse is the one waker (operator rule 2026-12-11, T-pulse-one-waker §4): no module outside the pulse keeps a
cadence of its own. A proactive sync is a row of the pulse's table; what LISTENS (a socket, a queue, one job it
waits for) stays where it is.

The scan: every `while` loop whose test is `True` or a stop flag and whose own body sleeps or waits with a timeout
(`asyncio.sleep`, `time.sleep`, `ingest.nap`, `.wait(timeout)`) and goes round again, outside `nucleo/pulse/`,
`daemon/` (the separate desktop process), `tests/` and the browser code. Each hit is ALLOWED (with why it is not a
cadence: a bounded wait for one thing, a retry, a listener's reconnect, the voice process) or a DEBT, a cadence
still to move — and DEBTS only go down: a mover lowers its line in the same PR. A loop whose test is a deadline is a
bounded wait and is not scanned; one-shot `Timer` / `call_later` delays are not cadences either.
Disarm: add a module with `while True: await asyncio.sleep(N)` → red; move one debt and leave its line → red.
"""
from __future__ import annotations

import ast
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKIP = ("nucleo/pulse/", "daemon/", "tests/", ".venv/", "frontend/", "node_modules/", "native/", "scripts/")
_SLEEPS = {"sleep", "nap"}

#: Cadences still to move to the pulse (T-pulse-one-waker §1). Only go down: a mover lowers or drops its line.
DEBTS = {
    "connectors/email/service/__init__.py": 1,       # IMAP poll → IMAP IDLE, a listener (operator 2026-12-11)
    "connectors/meshkore/bridge/__init__.py": 1,     # presence keepalive to the network → a pulse row
    "connectors/messaging/supervisor.py": 1,         # polls its control queue → await the queue
    "connectors/telegram/service/__init__.py": 1,    # batch tick: outbound inboxes awaited, history/contacts → rows
    "connectors/whatsapp/service/__init__.py": 1,    # polls its bridge: arrivals → events, contacts/groups → rows
    "nucleo/daemon_egress/link.py": 1,               # does the desktop daemon answer → a pulse row
    "nucleo/llm/titular_watch.py": 1,                # idle housekeeping → a pulse row
    "observability/identity.py": 1,                  # session heartbeat → a pulse row
    "widgets/background.py": 1,                      # the widgets' own scheduler → manifest `syncs`, rows
    "widgets/mensajeria/owner/lifecycle.py": 1,      # polls its bus subscriptions per batch → awaited queues
}

#: Loops that are not cadences: why each stays.
ALLOWED = {
    "bus/log.py": (1, "retries one write with a growing delay, bounded"),
    "connectors/meshkore/client.py": (1, "a socket listener's reconnect backoff"),
    "connectors/telegram/service/__init__.py": (1, "waits for one QR scan, renewed when it expires"),
    "nucleo/circuit/__init__.py": (1, "waits for one screen order"),
    "nucleo/daemon_egress/mux.py": (1, "a live socket's own ping"),
    "nucleo/errands/first_rows_notice.py": (1, "waits for one sheet's first rows, bounded"),
    "nucleo/jev/__init__.py": (1, "waits on its pending futures"),
    "nucleo/llm/fast_client.py": (4, "retries one call with backoff"),
    "nucleo/request/send_receipt.py": (1, "follows one send until its receipt"),
    "nucleo/workers/envelope.py": (1, "holds one worker until the host has room"),
    "nucleo/workers/room.py": (1, "holds one launch until there is room"),
    "nucleo/workers/stall.py": (1, "slices the wait on one task"),
    "voice/attention_lines.py": (1, "waits for one verdict, bounded"),
    "voice/engine/pipeline/body_link.py": (1, "waits for one batch in flight, bounded"),
    "voice/engine/pipeline/child.py": (2, "the voice process: watches its parent, notes its id"),
    "voice/engine/speech/relay_bound.py": (1, "waits for the next sentence"),
    "voice/lag.py": (1, "the voice process's own lag metric"),
    "widgets/navegador/owner_login/daemon_link.py": (1, "watches one sign-in window, bounded"),
    "widgets/navegador/owner_login/relay_link.py": (1, "watches one sign-in window, bounded"),
    "widgets/navegador/owner_login/watch.py": (1, "watches one sign-in window, bounded"),
    "widgets/screen_orders.py": (1, "waits on a condition for one order"),
    "widgets/supervisor.py": (1, "restarts the widget host with backoff (a listener)"),
}


def _flag(t: ast.expr) -> bool:
    if isinstance(t, ast.Constant):
        return bool(t.value)
    if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
        t = t.operand
    return isinstance(t, (ast.Name, ast.Attribute))


def _own(loop: ast.While):
    stack = list(loop.body)
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        yield n
        stack.extend(ast.iter_child_nodes(n))


def _sleeps(n: ast.AST) -> bool:
    if not isinstance(n, ast.Call):
        return False
    f = n.func
    name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
    return name in _SLEEPS or (name == "wait" and bool(n.args or n.keywords))


def cadence_loops(root: Path = ROOT) -> Counter:
    out: Counter = Counter()
    for p in root.rglob("*.py"):
        rel = p.relative_to(root).as_posix()
        if rel.startswith(SKIP) or "/_user/" in rel:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        out[rel] += sum(1 for n in ast.walk(tree)
                        if isinstance(n, ast.While) and _flag(n.test) and any(_sleeps(m) for m in _own(n)))
    return +out


def _declared() -> Counter:
    c = Counter(DEBTS)
    for path, (n, _why) in ALLOWED.items():
        c[path] += n
    return c


def test_no_module_keeps_a_cadence_the_tables_do_not_name():
    found, declared = cadence_loops(), _declared()
    new = sorted(f"{p}: {n} (declared {declared.get(p, 0)})" for p, n in found.items() if n > declared.get(p, 0))
    assert not new, ("a loop outside the pulse sleeps and goes round again: the pulse is the one waker. Make it a row "
                     "of the pulse's table, or, if it waits for ONE thing or listens, add it to ALLOWED with why:\n  "
                     + "\n  ".join(new))


def test_the_debts_only_go_down():
    found, declared = cadence_loops(), _declared()
    stale = sorted(f"{p}: {found.get(p, 0)} (declared {n})" for p, n in declared.items() if found.get(p, 0) < n)
    assert not stale, "a cadence moved or a wait went: lower its line in DEBTS / ALLOWED in the same PR:\n  " + \
        "\n  ".join(stale)


def test_every_allowed_loop_says_why():
    assert all(why.strip() for _n, why in ALLOWED.values())


def test_the_scan_sees_a_cadence_and_not_a_bounded_wait(tmp_path):
    (tmp_path / "x.py").write_text("import asyncio, time\n"
                                   "async def tick():\n    while True:\n        await asyncio.sleep(30)\n"
                                   "async def until(end):\n    while time.time() < end:\n        await asyncio.sleep(1)\n"
                                   "def once():\n    while True:\n        def later():\n            time.sleep(1)\n"
                                   "        return later\n", encoding="utf-8")
    assert cadence_loops(tmp_path) == Counter({"x.py": 1})
