"""ONE entry builds every consent question (V2-950 P1) — node 2.1880 (tests 9 and 13).

A question that waits for his yes used to be built in four places, one by hand: the card gate's own module (with the
opposite rule — a new question replaced the old one), the manager's three copies of «ask and hand back the receipt»,
the dispatcher's start question and the worker's held act. Now `consent_ask.ask_consent` is the only one: it opens the
row with its two DECLARED answers and the retained act, or returns the question that already waits for that act.

Test 9 — over every action a manifest declares `confirm` or `fans_out`, plus the three questions that are not a card's
data-op (delete a card, restore it, join a cluster), in Spanish and English: the same act twice is one row; the same
act with another name for a field (a declared synonym, or a loose key and other case) is the same row; another
destination is another row. Disarm: no reuse → two rows.

Test 13 — no product module outside `consent_ask` builds a consent question: statically (a `consent: ask_consent`
entry, or the declared yes/no handed to a row writer; `widgets/confirm.py` gone) and at run time — every consent
question the row writer receives, from every caller and from a widget door that refuses with «ask his yes» (the
data-op door, `inline_ask.held`), was built inside `ask_consent`, the door's twice-asked act being one question.
Disarms: the dispatcher's question built by hand again → seen; a door that builds its own consent row → seen.
"""
from __future__ import annotations

import ast
import json
import pathlib
import subprocess

import pytest

from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.request import consent_ask
from widgets import contract

ENGINE = pathlib.Path(__file__).resolve().parents[4]
ASKED = sorted((p.parent.name, name, sorted(spec.get("payload") or {}))
               for p in ENGINE.glob("widgets/*/manifest.json")
               for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items()
               if isinstance(spec, dict) and (spec.get("confirm") is True or spec.get("fans_out") is True))
#: The questions that are not a card's data-op: (wid, kind, op of the act and op of another act).
OTHERS = [("meteo", "delete", None, None), ("meteo", "restore", None, None),
          ("clusters", "cluster", {"action": "connect_cluster", "payload": {"name": "arena"}},
           {"action": "connect_cluster", "payload": {"name": "commons"}})]
ANSWERS = {"es": ["Sí", "No"], "en": ["Yes", "No"]}


@pytest.fixture(params=sorted(ANSWERS))
def lang(request, monkeypatch):
    monkeypatch.setattr(consent_ask, "yes_no", lambda: list(ANSWERS[request.param]))
    return request.param


def _rows(wid: str) -> set[str]:
    from nucleo.circuit import asker
    return {a["task_id"] for a in worker_api.open_asks()
            if consent_ask.base((asker.artefact(a["task_id"]).get("retained") or {}).get("widget")) == wid}


def _synonym(wid: str, action: str, fields: list[str], pay: dict) -> dict:
    """The same act with another name for a field: a declared synonym the door folds, else a loose key and other case."""
    for k in fields:
        alt = next((a for a in contract._ALIASES.get(k, ()) if a not in fields and a != k), None)
        if alt and contract.fold_aliases(wid, action, {alt: pay[k]}).get(k) == pay[k]:
            return {**{f: v for f, v in pay.items() if f != k}, alt: pay[k]}
    return {**{f: v.upper() for f, v in pay.items()}, "confirmar": True}


def _ask(wid, action, payload, **kw) -> str:
    row, ask_id = consent_ask.ask_consent(wid, action, payload, f"¿{action}? / {action}?", **kw)
    assert row and ask_id, "the question found no row"
    return row


def test_there_are_acts_to_ask_about():
    assert len(ASKED) >= 10, ASKED


@pytest.mark.parametrize("wid, action, fields", ASKED, ids=[f"{w}.{a}" for w, a, _f in ASKED])
def test_a_cards_act_asked_again_is_one_row_and_another_destination_another(lang, wid, action, fields):
    pay = {k: "W_Uno" for k in fields[:1]}
    row = _ask(wid, action, dict(pay))
    assert _ask(wid, action, dict(pay)) == row, "the same act twice opened a second row"
    assert _ask(wid, action, _synonym(wid, action, fields, pay)) == row, "another name for a field is the same act"
    from nucleo.circuit import asker
    assert asker.artefact(row).get("options") == ANSWERS[lang], "its two answers are the declared ones"
    if fields:
        assert _ask(wid, action, {fields[0]: "W_Dos"}) != row, "another destination is another question"
    assert len(_rows(wid)) == (2 if fields else 1)


@pytest.mark.parametrize("wid, kind, op, other", OTHERS, ids=[k for _w, k, _o, _x in OTHERS])
def test_a_card_gesture_or_a_cluster_asked_again_is_one_row(lang, wid, kind, op, other):
    row = _ask(wid, kind, {}, kind=kind, op=op)
    assert _ask(wid, kind, {}, kind=kind, op=op) == row, "the same gesture twice opened a second row"
    if other is not None:
        assert _ask(wid, kind, {}, kind=kind, op=other) != row, "another cluster act is another question"
    else:
        assert _ask("reloj", kind, {}, kind=kind) != row, "another card is another question"


def test_disarm_without_the_reuse_the_same_act_opens_two_rows(monkeypatch):
    monkeypatch.setattr(consent_ask, "open_for_widget", lambda *a, **k: None)
    assert consent_ask.open_for_widget("agenda", "clear_all") is None, "the disarm did not land"
    assert _ask("agenda", "clear_all", {}) != _ask("agenda", "clear_all", {}), "test 9 cannot see a lost reuse"


def test_a_workers_held_act_is_asked_through_the_entry_with_its_declared_answers(lang, monkeypatch):
    got = {}
    monkeypatch.setattr(worker_api, "_register_ask", lambda rec, q, **kw: got.update(q=q, **kw) or "c1")
    rec = type("Rec", (), {"uid": "row-w"})()
    assert consent_ask.ask_consent("", "widget_data", {"a": 1}, "¿Lo hago?", rec=rec) == ("row-w", "c1")
    assert got["options"] == ANSWERS[lang] and got["retained"] == {"action": "widget_data", "payload": {"a": 1}}


# ── test 13 · one entry ─────────────────────────────────────────────────────────────────────────────────────────
ENTRY = "nucleo/request/consent_ask.py"
#: The asker is the row writer every question crosses: it fills a consent entry's missing answers, never builds one.
WRITER = "nucleo/circuit/asker.py"


def _yes_no(node) -> bool:
    f = node.func if isinstance(node, ast.Call) else None
    return isinstance(f, (ast.Name, ast.Attribute)) and (getattr(f, "id", "") or getattr(f, "attr", "")) == "yes_no"


def builders(rel: str, src: str) -> list[str]:
    """Where `src` builds a consent question: a dict with `consent: ask_consent`, or the declared yes/no handed to a
    row writer (a call's `options=`, an entry's `["options"] =`)."""
    out = []
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values):
                if isinstance(k, ast.Constant) and k.value == "consent" and (
                        (isinstance(v, ast.Constant) and v.value == "ask_consent")
                        or (isinstance(v, ast.Attribute) and v.attr == "ASK_CONSENT")):
                    out.append(f"{rel}:{n.lineno}")
        elif isinstance(n, ast.Call) and any(kw.arg == "options" and _yes_no(kw.value) for kw in n.keywords):
            out.append(f"{rel}:{n.lineno}")
        elif isinstance(n, ast.Assign) and _yes_no(n.value) and any(
                isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and t.slice.value == "options"
                for t in n.targets):
            out.append(f"{rel}:{n.lineno}")
    return out


def _product() -> dict[str, str]:
    files = subprocess.run(["git", "ls-files", "*.py"], cwd=ENGINE, capture_output=True, text=True).stdout.split()
    return {f: (ENGINE / f).read_text("utf-8") for f in files
            if not f.startswith(("tests/", "widgets/_user/")) and (ENGINE / f).exists()}


def _outside(tree: dict[str, str]) -> list[str]:
    return [b for rel, src in tree.items() if rel not in (ENTRY, WRITER) for b in builders(rel, src)]


def test_no_module_outside_the_entry_builds_a_consent_question():
    assert not (ENGINE / "widgets" / "confirm.py").exists(), "the second entry is back"
    assert builders(ENTRY, (ENGINE / ENTRY).read_text("utf-8")), "the probe cannot see the entry it guards"
    assert not _outside(_product()), f"a consent question built outside `consent_ask.ask_consent`: {_outside(_product())}"


def test_disarm_the_dispatchers_question_built_by_hand_again_is_seen():
    tree = _product()
    rel = "nucleo/dispatch/confirm.py"
    tree[rel] += ('\n\ndef _by_hand(uid, q):\n    from nucleo.request.consent_ask import yes_no\n'
                  '    entry = {"ask_id": uid, "consent": "ask_consent", "question": q}\n'
                  '    entry["candidates"] = entry["options"] = yes_no()\n    return entry\n')
    assert len([b for b in _outside(tree) if b.startswith(rel)]) == 2, "test 13 cannot see a second entry"


# ── test 13, at run time: ANY consent question that reaches the row writer was built inside the entry ───────────────
def _inside_the_entry() -> bool:
    import sys
    f = sys._getframe(1)
    while f is not None and f.f_code is not consent_ask.ask_consent.__code__:
        f = f.f_back
    return f is not None


@pytest.fixture
def built_outside(monkeypatch):
    """Every consent question the asker writes: (built inside `ask_consent`, its question)."""
    from nucleo.circuit import asker
    from nucleo.request import model
    token = model._TURN.set(None)  # A previous language may have opened a row that left with its test.
    real, seen = asker.ask, []

    def _ask(uid, entry, **kw):
        if asker.kind_of(entry) == asker.KIND_CONSENT:
            seen.append((_inside_the_entry(), str(entry.get("question") or entry.get("ask_id"))))
        return real(uid, entry, **kw)
    monkeypatch.setattr(asker, "ask", _ask)
    yield seen
    model._TURN.reset(token)


def _door_asks_his_yes(monkeypatch, lang: str) -> list[str]:
    """A widget door that refuses with «ask his yes» (`consent: ask_consent`), through the data-op door, twice — the
    second time with a synonym for its field: the ids of the questions his rows wait on."""
    import asyncio
    import widgets
    from nucleo.acts import data_ops
    from nucleo.request import model as rq

    async def _tag(tag, data):
        return {"ok": False, "consent": "ask_consent", "message": {"es": "¿Vacío la lista?", "en": "Empty the list?"}[lang]}
    monkeypatch.setattr(widgets, "dispatch_tag", _tag)
    rq.begin("vacía la lista de la compra", trace="t-door")
    try:
        for pay in ({"list": "compra"}, {"name": "compra"}):
            asyncio.run(data_ops.dispatch_and_report("agenda", "clear_list", pay, text="vacía la lista de la compra"))
    finally:
        rq._TURN.set(None)
    return sorted({a["ask_id"] for a in worker_api.open_asks()})


def test_a_doors_consent_refusal_is_asked_through_the_entry_once(built_outside, lang, monkeypatch):
    asks = _door_asks_his_yes(monkeypatch, lang)
    assert len(asks) == 1, f"the door's consent question asked twice: {asks}"
    assert built_outside and all(inside for inside, _q in built_outside), f"built outside the entry: {built_outside}"


def test_every_caller_asks_through_the_entry(built_outside, lang, monkeypatch):
    import asyncio
    from connectors.meshkore import send_gate
    from nucleo import consent
    from nucleo.conversation_host import acts_life, acts_network, acts_widget
    from nucleo.dispatch import confirm as dc
    from widgets import confirm_gate, lifecycle, server_api
    monkeypatch.setattr(confirm_gate, "decide", lambda c, a, p: {"kind": "ask", "question": f"¿{a}?"})
    monkeypatch.setattr(send_gate, "verdict", lambda: {"verdict": consent.ASK_CONSENT})
    monkeypatch.setattr(lifecycle, "restorable_ids", lambda: ["clock"])
    monkeypatch.setattr(acts_life, "_named", lambda args: "meteo")
    assert acts_widget._ask("agenda", "clear_all", {}).status == "ok"
    assert acts_life.DOORS["delete"]({"widget": "meteo"}).status == "ok"
    assert acts_life.DOORS["restore"]({"widget": "clock"}).status == "ok"
    assert acts_network._connect({"cluster_id": "c-arena", "vis": "public", "name": "arena"}).status == "ok"
    assert send_gate.gate("arena", None, "hello") == "held"
    assert asyncio.run(server_api.widget_restore_ask("clock")).status_code == 200
    assert dc.require_consent("find flights to Rome", context={"kind": "web"}, question="¿Busco vuelos?")
    from nucleo import dispatch
    rewrite = dispatch.Task(id="t-cc", request="make the timer nicer", kind="code", trusted=True,
                            context={"widget": "timer"})
    assert dc.remember_code_change("t-cc", "make the timer nicer", rewrite, question="¿Cambio el temporizador?")
    assert len(built_outside) >= 8, f"a caller asked nothing: {built_outside}"
    assert all(inside for inside, _q in built_outside), f"built outside the entry: {built_outside}"


def test_disarm_a_door_that_builds_its_own_consent_row_is_seen(built_outside, monkeypatch):
    from nucleo.request import inline_ask
    real = inline_ask.held
    monkeypatch.setattr(inline_ask, "held", lambda *a, **k: real(*a, **{**k, "entry": True}))
    _door_asks_his_yes(monkeypatch, "es")
    assert [q for inside, q in built_outside if not inside], "test 13 cannot see a consent row the door builds itself"


def test_only_the_worker_and_declared_gates_write_questions():
    owners = {"nucleo/cli/worker_api_asks.py", "nucleo/circuit/waits.py", "nucleo/request/inline_ask.py",
              "nucleo/events/task_event.py", "nucleo/pulse/notice_ask.py"}
    writers = set()
    for path, source in _product().items():
        if "asker" not in source:
            continue
        tree = ast.parse(source)
        aliases = {"asker"}
        direct = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                aliases.update(a.asname or a.name for a in n.names if a.name == "asker")
                if n.module == "nucleo.circuit.asker":
                    direct.update(a.asname or a.name for a in n.names if a.name == "ask")
        for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)):
            func = call.func
            if ((isinstance(func, ast.Name) and func.id in direct) or
                    (isinstance(func, ast.Attribute) and func.attr == "ask" and
                     isinstance(func.value, ast.Name) and func.value.id in aliases)):
                writers.add(path)
    assert writers <= owners, writers - owners
    assert "nucleo/cli/worker_api_asks.py" in writers
