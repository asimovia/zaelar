"""The pulse is the one waker (operator rule 2026-12-11, T-pulse-one-waker §4): no module outside the pulse keeps a
cadence of its own. A proactive sync is a row of the pulse's table; what LISTENS (a socket, a queue, one job it
waits for) stays where it is.

The class is «a cadence outside the pulse», whatever its shape. The scan sees three forms, outside `nucleo/pulse/`,
`daemon/` (the desktop process), the voice process (`voice/engine/`, `voice/lag.py`: its own supervision and metric,
another process), `tests/` and the browser code:
  · a `while` whose test is `True` or a stop flag and whose own body sleeps or waits with a timeout
    (`asyncio.sleep`, `time.sleep`, `ingest.nap`, `.wait(timeout)`) and goes round again;
  · a `while` whose test IS a timed wait (`while not ev.wait(T)`: a thread poller);
  · a function that hands ITSELF to `call_later` / `call_at` / `Timer` (a one-shot delay that re-arms is a cadence).
A loop whose test is a deadline is a bounded wait and is not a hit. Each hit is named `path::function` and is
ALLOWED (with why it is not a cadence: one wait, a retry, a listener's reconnect) or a DEBT still to move. A cadence
the scan cannot see (a timestamp gate inside another cadence) is named in UNSCANNED_DEBTS with its symbol.
DEBTS is frozen: `_DEBT_CEILING` equals its size and only a `_raise_debt(id, cause)` at the bottom adds one; a mover
drops its line and lowers the ceiling in the same PR.
Disarm: a module with `while True: await asyncio.sleep(N)`, one with `while not ev.wait(5)`, a function that
`call_later`s itself → red; a debt added without `_raise_debt` → red; a debt left after its move → red.
"""
from __future__ import annotations

import ast
import importlib
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKIP = ("nucleo/pulse/", "daemon/", "tests/", ".venv/", "frontend/", "node_modules/", "native/", "scripts/",
        "voice/engine/", "voice/lag.py")
_SLEEPS = {"sleep", "nap"}
_DELAYS = {"call_later", "call_at", "Timer"}

#: Cadences still to move to the pulse (T-pulse-one-waker §1). Frozen: see `_DEBT_CEILING` and `_raise_debt`.
DEBTS = {
    "connectors/meshkore/bridge/__init__.py::_heartbeat": "presence keepalive to the network → a pulse row",
    "connectors/messaging/supervisor.py::_loop": "polls its control queue → await the queue",
    "nucleo/daemon_egress/link.py::_loop": "does the desktop daemon answer → a pulse row",
    "nucleo/llm/titular_watch.py::run": "idle housekeeping → a pulse row",
    "observability/identity.py::_heartbeat_loop": "session heartbeat → a pulse row",
    "widgets/mensajeria/owner/lifecycle.py::_consume": "polls its bus subscriptions per batch → awaited queues",
    "server/a2a_api.py::run": "the A2A network's jobs, a thread poller → pulse rows",
    "nucleo/conversation_host/runtime.py::_prune_tick": "hourly prune that re-arms itself → a pulse row",
}
#: Cadences the scan cannot see, by symbol: they move like any debt.
UNSCANNED_DEBTS = {
    "widgets/messages/media.py::due": "the media sweep: an hourly gate inside the widgets' tick → a pulse row",
}

#: Loops that are not cadences: why each stays.
ALLOWED = {
    "bus/log.py::_write_batch": "retries one write with a growing delay, bounded",
    "connectors/meshkore/client.py::_run": "a socket listener's reconnect backoff",
    "connectors/email/service/__init__.py::_listen": "the IMAP IDLE listener's reconnect backoff",
    "connectors/email/service/__init__.py::_serve_demands": "awaits his orders (a listener); it sleeps only as a failed wait's backoff",
    "connectors/whatsapp/service/__init__.py::_listen": "the bridge's push stream: a listener's reconnect backoff",
    "connectors/whatsapp/service/__init__.py::_serve_demands": "awaits his orders (a listener); it sleeps only as a failed wait's backoff",
    "connectors/telegram/service/__init__.py::_keep_connected": "awaits the connection's end; a listener's reconnect backoff",
    "connectors/telegram/service/__init__.py::_serve": "awaits Telethon's arrivals and his orders (a listener); it sleeps only as a failed wait's backoff",
    "connectors/telegram/service/__init__.py::_login_qr": "waits for one QR scan, renewed when it expires",
    "nucleo/circuit/__init__.py::confirm": "waits for one screen order",
    "nucleo/daemon_egress/mux.py::_ping": "a live socket's own ping",
    "nucleo/errands/first_rows_notice.py::_check": "waits for one sheet's first rows, bounded",
    "nucleo/jev/__init__.py::_post_many_hedged": "waits on its pending futures",
    "nucleo/llm/fast_client.py::_complete_zai": "retries one call with backoff",
    "nucleo/llm/fast_client.py::_stream_inner": "retries one call with backoff",
    "nucleo/llm/fast_client.py::_stream_zai": "retries one call with backoff",
    "nucleo/llm/fast_client.py::complete": "retries one call with backoff",
    "nucleo/request/send_receipt.py::follow": "follows one send until its receipt",
    "nucleo/workers/envelope.py::wait_for_room": "holds one worker until the host has room",
    "nucleo/workers/room.py::_make_room": "holds one launch until there is room",
    "nucleo/workers/stall.py::bounded_next": "slices the wait on one task",
    "voice/attention_lines.py::wait_licence": "waits for one verdict, bounded",
    "widgets/navegador/owner_login/daemon_link.py::_watch": "watches one sign-in window, bounded",
    "widgets/navegador/owner_login/relay_link.py::_watch": "watches one sign-in window, bounded",
    "widgets/navegador/owner_login/watch.py::_login_watch": "watches one sign-in window, bounded",
    "widgets/screen_orders.py::outcome": "waits on a condition for one order",
    "widgets/supervisor.py::_run": "restarts the widget host with backoff (a listener)",
}

_DEBT_CEILING = 8
#: The debts as they were frozen: a mover drops its id here too; only `_raise_debt` adds one.
_FROZEN = frozenset({
    "connectors/meshkore/bridge/__init__.py::_heartbeat",
    "connectors/messaging/supervisor.py::_loop",
    "nucleo/daemon_egress/link.py::_loop",
    "nucleo/llm/titular_watch.py::run",
    "observability/identity.py::_heartbeat_loop",
    "widgets/mensajeria/owner/lifecycle.py::_consume",
    "server/a2a_api.py::run",
    "nucleo/conversation_host/runtime.py::_prune_tick",
})


def _raise_debt(debt_id: str, cause: str) -> None:
    """The ONE way a debt is added: deliberate, with its cause, visible in the diff."""
    global _DEBT_CEILING, _FROZEN
    assert cause.strip(), "a debt is raised with its cause"
    _DEBT_CEILING += 1
    _FROZEN = _FROZEN | {debt_id}


def _call_name(n: ast.Call) -> str:
    f = n.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def _timed_wait(n: ast.AST) -> bool:
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
        n = n.operand
    return isinstance(n, ast.Call) and _call_name(n) == "wait" and bool(n.args or n.keywords)


def _flag(t: ast.expr) -> bool:
    if isinstance(t, ast.Constant):
        return bool(t.value)
    if isinstance(t, ast.UnaryOp) and isinstance(t.op, ast.Not):
        t = t.operand
    return isinstance(t, (ast.Name, ast.Attribute))


def _own(node: ast.AST):
    stack = list(ast.iter_child_nodes(node))
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        yield n
        stack.extend(ast.iter_child_nodes(n))


def _sleeps(n: ast.AST) -> bool:
    return isinstance(n, ast.Call) and (_call_name(n) in _SLEEPS or (_call_name(n) == "wait" and bool(n.args or n.keywords)))


def _names_itself(fn: ast.AST, call: ast.Call) -> bool:
    return any((isinstance(a, ast.Name) and a.id == fn.name) or (isinstance(a, ast.Attribute) and a.attr == fn.name)
               for arg in [*call.args, *(k.value for k in call.keywords)] for a in ast.walk(arg))


def _hits(tree: ast.AST):
    """(function, form) for every cadence the module keeps."""
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for n in _own(fn):
            if isinstance(n, ast.While):
                if _timed_wait(n.test):
                    yield fn.name, "wait-loop"
                elif _flag(n.test) and any(_sleeps(m) for m in _own(n)):
                    yield fn.name, "sleep-loop"
            elif isinstance(n, ast.Call) and _call_name(n) in _DELAYS and _names_itself(fn, n):
                yield fn.name, "re-arms"


def cadences(root: Path = ROOT) -> Counter:
    out: Counter = Counter()
    for p in root.rglob("*.py"):
        rel = p.relative_to(root).as_posix()
        if rel.startswith(SKIP) or "/_user/" in rel:
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for fn, _form in _hits(tree):
            out[f"{rel}::{fn}"] += 1
    return out


def _named(hit: str, table: dict) -> bool:
    return hit in table


def test_no_module_keeps_a_cadence_the_tables_do_not_name():
    new = sorted(h for h in cadences() if not (_named(h, DEBTS) or _named(h, ALLOWED)))
    assert not new, ("a cadence outside the pulse (a loop that sleeps and goes round, a timed wait in a loop, a "
                     "function that re-arms itself): the pulse is the one waker. Make it a row of the pulse's table, "
                     "or, if it waits for ONE thing or listens, add it to ALLOWED with why:\n  " + "\n  ".join(new))


def test_a_debt_or_an_allowance_that_went_is_dropped():
    found = cadences()
    gone = sorted(k for k in [*DEBTS, *ALLOWED] if k not in found)
    assert not gone, "a cadence moved or a wait went: drop its line (and lower `_DEBT_CEILING`):\n  " + "\n  ".join(gone)


def test_the_debts_are_frozen():
    assert len(DEBTS) == _DEBT_CEILING, (
        f"DEBTS holds {len(DEBTS)}, its ceiling is {_DEBT_CEILING}: a mover lowers the ceiling with its line")
    loose = sorted(set(DEBTS) ^ _FROZEN)
    assert not loose, ("DEBTS and its frozen ids differ: a debt is added only by `_raise_debt(id, cause)`, and a mover "
                       "drops its id from both:\n  " + "\n  ".join(loose))
    assert not set(DEBTS) & set(ALLOWED), "a cadence is a debt or allowed, never both"


def test_an_unscanned_debt_still_names_a_real_symbol():
    for key in UNSCANNED_DEBTS:
        path, sym = key.split("::")
        mod = importlib.import_module(path.removesuffix(".py").replace("/", "."))
        assert hasattr(mod, sym), f"{key}: the symbol went — drop its line if the cadence moved"


def test_every_line_says_why():
    assert all(str(v).strip() for v in [*DEBTS.values(), *ALLOWED.values(), *UNSCANNED_DEBTS.values()])


def test_the_scan_sees_each_form_and_not_a_bounded_wait(tmp_path):
    (tmp_path / "x.py").write_text(
        "import asyncio, time, threading\n"
        "async def tick():\n    while True:\n        await asyncio.sleep(30)\n"
        "async def until(end):\n    while time.time() < end:\n        await asyncio.sleep(1)\n"
        "def poller(ev):\n    while not ev.wait(5):\n        pass\n"
        "class R:\n    def _prune(self):\n        self.loop.call_later(60, self._prune)\n"
        "    def once(self):\n        self.loop.call_later(60, self._prune)\n"
        "def nested():\n    while True:\n        def later():\n            time.sleep(1)\n        return later\n",
        encoding="utf-8")
    assert cadences(tmp_path) == Counter({"x.py::tick": 1, "x.py::poller": 1, "x.py::_prune": 1})
