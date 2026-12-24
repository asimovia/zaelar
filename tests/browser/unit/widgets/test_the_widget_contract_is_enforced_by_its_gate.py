"""The gate of the widget contract (V2-981-T2): what passes, and one refusal for each rule.

The two pilot folders (`contract_pilots/`) are the sentence «1.0 holds the timer and email» made checkable: whatever the
schema loses, one of them stops passing. Each negative changes ONE thing in a folder that passes, so the rule that answers is
the one under test.
"""
from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest

from widgets._host import page, schema as S
from widgets._host.check import check, main
from widgets._host.rules import RULES

ENGINE = Path(__file__).resolve().parents[4]
TEMPLATE = ENGINE / "widgets/_host/template"
PILOTS = Path(__file__).parent / "contract_pilots"
FOLDERS = {"template": TEMPLATE, "timer": ENGINE / "widgets/timer", "email": PILOTS / "email"}


@pytest.mark.parametrize("name", FOLDERS)
def test_the_template_and_the_pilots_pass(name):
    assert [str(f) for f in check(FOLDERS[name])] == []


def test_the_creators_page_is_what_the_modules_say():
    assert page.PAGE.read_text(encoding="utf-8") == page.text(), "run `python -m widgets._host.page`"


def _swap(name, old, new):
    def change(root: Path):
        text = (root / name).read_text(encoding="utf-8")
        assert old in text, f"{old!r} is not in {name}: this negative tests nothing"
        (root / name).write_text(text.replace(old, new, 1), encoding="utf-8")
    return change


def _put(*path, value):
    def change(root: Path):
        file = root / path[0]
        data = json.loads(file.read_text(encoding="utf-8"))
        at = data
        for k in path[1:-1]:
            at = at[k]
        at[path[-1]] = value
        file.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return change


def _write(name, text):
    return lambda root: (root / name).write_text(text, encoding="utf-8")


M, L, V, EN = "widget.json", "logic.py", "view.js", "i18n/en.json"
NEGATIVES = [
    ("W101", "timer", _write("helper.sh", "echo")),
    ("W101", "timer", lambda r: (r / "icon.svg").unlink()),
    ("W101", "timer", lambda r: (r / "i18n/es.json").unlink()),
    ("W102", "timer", _write("notes.md", "x" * 130_000)),
    ("W103", "timer", _swap(M, '"contract"', '"id": "a.b",\n "contract"')),
    ("W201", "timer", _put(M, "actions", value={})),
    ("W201", "timer", _put(M, "acts", "pause", "confirm", value=True)),
    ("W201", "timer", _put(M, "acts", "open", "effect", value="output")),
    ("W201", "timer", _put(M, "screen", "mode", value="single")),
    ("W201", "timer", _put(M, "time", value={"every": "5s"})),
    ("W201", "timer", _put(M, "uses", "device.location", value={})),
    ("W201", "email", _put(M, "uses", "connector:email", value={"key": "k"})),
    ("W202", "timer", _swap(M, '"version": "1.0.0",', "")),
    ("W203", "timer", _put(M, "contract", value="1.7")),
    ("W204", "timer", _put(M, "state", "running", value="json:20")),
    ("W205", "timer", _put(M, "id", value="timer")),
    ("W205", "email", _put(M, "acts", "search", "in", "from", value="text:20?")),
    ("W206", "timer", _put(M, "acts", "timer", value={"effect": "view"})),
    ("W206", "timer", _put(M, "acts", "move_conversation_to_folder", value={"effect": "view"})),
    ("W207", "timer", _swap(M, '"done": {\n        "rows.timers": "added"\n      }' if '"done": {\n' in (ENGINE / "widgets/timer/widget.json").read_text()
                            else '"done": {"rows.timers": "added"}', '"errors": []')),
    ("W207", "email", _put(M, "acts", "search", "to", value={"connector": "email", "op": "send"})),
    ("W208", "timer", _put(M, "acts", "stop", "done", value={"rows.alarms": "removed"})),
    ("W208", "email", _put(M, "acts", "send_email", "to", "op", value="broadcast")),
    ("W208", "email", _put(M, "uses", value={"widget:zaelar.contacts/rows/people": {}})),
    ("W209", "timer", _swap(M, '"active": "bool"', '"busy": "bool"')),
    ("W210", "template", _put(M, "data", "settings", "hide_bought", "default", value="no")),
    ("W301", "timer", _swap(L, "def running(ctx):", "import os\n\n\ndef running(ctx):")),
    ("W301", "timer", _swap(L, "def running(ctx):", "class Timer:\n    pass\n\n\ndef running(ctx):")),
    ("W301", "timer", _swap(L, "ctx.now + seconds", "eval('1') + seconds")),
    ("W301", "timer", _swap(L, "ctx.now + seconds", "().__class__ and seconds")),
    ("W301", "timer", _swap(L, "def running(ctx):", "import datetime\nT = datetime.datetime.now()\n\n\ndef running(ctx):")),
    # a door the gate cannot follow: kept in a name, handed on, or reached by a `ctx` that is called something else
    *(("W301", "email", _swap(L, "def send_email(ctx, to, cc, subject, body, files):\n", "def send_email(ctx, to, cc, subject, body, files):\n    " + line + "\n"))
      for line in ('r = ctx.rows("drafts")\n    r.put({"to": to})', 'say = ctx.emit\n    say("arrived", {})', "c = ctx\n    c.emit('arrived', {})",
                   "(lambda c: c.emit('arrived', {}))(ctx)", "[d('arrived', {}) for d in [ctx.emit]]", "body_of(files, ctx)", "f = body_of\n    f(ctx, {})")),
    ("W302", "timer", _swap(L, "def pause(ctx, id):", "def hold(ctx, id):")),
    ("W302", "timer", _swap(L, "def set_timer(ctx, seconds, label):", "def set_timer(ctx, seconds):")),
    ("W303", "timer", _swap(L, "ctx.cancel(id)", "ctx.sql(id)")),
    ("W303", "timer", _put(M, "uses", value={})),
    ("W304", "timer", _swap(L, 'def view(ctx, q):\n', 'def view(ctx, q):\n    ctx.rows("timers").put({})\n')),
    ("W304", "timer", _swap(L, '    n = len(running(ctx))\n', '    arm(ctx, "x", 1, "")\n    n = len(running(ctx))\n')),      # through a helper
    ("W304", "email", _swap(L, 'ctx.rows("drafts").delete(id)', 'ctx.rows("messages").delete(id)')),
    ("W304", "email", _swap(L, 'def view(ctx, q):\n', 'def view(ctx, q):\n    ctx.connector("email", "folders")\n')),
    ("W304", "email", _swap(L, 'def send_email(ctx, to, cc, subject, body, files):\n',       # a send only prepares: no row…
                            'def send_email(ctx, to, cc, subject, body, files):\n    ctx.rows("drafts").put({"to": to})\n')),
    ("W304", "email", _swap(L, 'def archive_messages(ctx, ids):\n', 'def archive_messages(ctx, ids):\n    ctx.emit("arrived", {"message": "x"})\n')),   # …no intent
    ("W305", "timer", _swap(L, '"error": "not_running"', '"error": "asleep"')),
    ("W305", "timer", _swap(L, 'return {"ok": True}', 'return {"done": True}')),
    ("W306", "timer", _swap(L, "def on(ctx, event):", "def heard(ctx, event):")),
    ("W307", "timer", _put(M, "data", "shape", value=2)),
    ("W401", "timer", _swap(EN, '"no_timer"', '"none_here"')),
    ("W401", "template", _put(EN, "text", "old_sentence", value="Nobody says this.")),
    ("W402", "timer", _swap("i18n/es.json", "{label}", "")),
    ("W403", "timer", _put(EN, "acts", "pause", "hint", value="x" * 121)),
    ("W501", "timer", _swap(V, "export function render", "export function paint")),
    ("W501", "timer", _swap(V, 'from "kit"', 'from "https://example.com/kit.js"')),
    ("W503", "timer", _swap(V, "function left(t, now) {", 'function left(t, now) {\n  t.textContent = "Time is up"')),
    ("W503", "timer", _swap(V, "function left(t, now) {", 'function left(t, now) {\n  button({ label: "Pause it" })')),
    ("W503", "timer", _swap(V, "function left(t, now) {", 'function left(t, now) {\n  t.title = `${now} left`')),
    ("W504", "timer", _swap(V, "host.act(", "host.store(")),
    ("W504", "timer", _swap(V, "import { ", "import { map, ")),
    ("W208", "timer", _swap(V, "function left(t, now) {", 'function left(t, now) {\n  host.act("explode")')),
    ("W601", "timer", _put("phrases.json", "cases", 0, value={"id": "x", "say": {"en": "a", "es": "b"}})),
    ("W602", "timer", _swap("phrases.json", '"id": "a_reminder"', '"asks": "seconds", "id": "a_reminder"')),
]


@pytest.mark.parametrize("code,base,change", NEGATIVES, ids=[f"{c}-{i}" for i, (c, _, _) in enumerate(NEGATIVES)])
def test_each_rule_refuses_what_breaks_it(code, base, change, tmp_path):
    root = tmp_path / "w"
    shutil.copytree(FOLDERS[base], root, ignore=shutil.ignore_patterns("__pycache__"))
    change(root)
    found = check(root)
    assert code in {f.code for f in found}, [str(f) for f in found]
    assert all(f.what and f.fix and f.line >= 1 for f in found)


def test_what_looks_like_code_in_a_view_and_is_not(tmp_path):
    """Comments, strings, templates and regular expressions hold no code; a division is not the start of one."""
    root = tmp_path / "w"
    shutil.copytree(FOLDERS["timer"], root)
    _swap(V, "function left(t, now) {", """function left(t, now) {
  // host.nothing( and import x from "y"
  /* t.title = "Not a sentence" */
  const a = "host.nothing()", b = /["'`]host.nothing/g, c = now / 2 / 3, d = `host.nothing ${`in ${a}`} "`;
  const same = t.title == "Not set here";""")(root)
    assert [str(f) for f in check(root)] == []


def test_every_rule_has_its_negative():
    assert set(RULES) == {c for c, _, _ in NEGATIVES}


def test_a_finding_points_at_its_line(tmp_path, capsys):
    root = tmp_path / "w"
    shutil.copytree(FOLDERS["timer"], root)
    _swap(M, '"zaelar.timer"', '"Timer"')(root)
    line = next(i for i, t in enumerate((root / M).read_text().splitlines(), 1) if '"Timer"' in t)
    assert main([str(root)]) == 1
    assert f"{M}:{line}  W205  " in capsys.readouterr().out


def _places(value, path=()):
    yield path
    for k, v in (value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()):
        yield from _places(v, path + (k,))


@pytest.mark.parametrize("file", [M, EN, "phrases.json"])
def test_a_broken_file_is_reported_never_a_crash(file, tmp_path):
    """Any value, anywhere, of any kind: the gate answers with findings. What a stranger writes is what it is for."""
    root = tmp_path / "w"
    shutil.copytree(FOLDERS["email"], root)
    whole = json.loads((root / file).read_text(encoding="utf-8"))
    crashed = []
    for path in list(_places(whole)):
        for junk in (None, 7, "zz", [], [[]], {}, {"zz": [1]}, True):
            broken = junk
            if path:
                broken = copy.deepcopy(whole)
                at = broken
                for k in path[:-1]:
                    at = at[k]
                at[path[-1]] = junk
            (root / file).write_text(json.dumps(broken), encoding="utf-8")
            try:
                check(root)
            except Exception as e:  # noqa: BLE001 — every crash is listed, not the first
                crashed.append(f"{file} {path} = {junk!r}: {e!r}")
    assert not crashed, "\n".join(crashed[:40])


@pytest.mark.parametrize("kind,good,bad", [
    ("text:3", ["", "abc"], ["abcd", 1, None]), ("text:3?", [None], [4]), ("int:-1..2", [-1, 2], [3, 1.0, True]),
    ("number", [1, 1.5], [float("nan"), "1", True]), ("bool", [True], [1]), ("enum:on|off", ["on"], ["up"]),
    ("time", [0], [-1, 1.5]), ("date", ["2026-02-28"], ["2026-02-30", "28/02/2026"]), ("id:rows", ["a"], ["", 1]),
    ("list:text:2:2", [[], ["ab"]], [["abc"], ["a", "b", "c"], "ab"]), ("list:id:rows:1", [["x"]], [[""]]),
])
def test_a_value_fits_its_type_or_does_not(kind, good, bad):
    t = S.parse_type(kind)
    assert all(S.fits(t, v) for v in good) and not any(S.fits(t, v) for v in bad)


@pytest.mark.parametrize("kind", ["", "text", "text:0", "int:3..1", "enum:one", "list:list:text:3:2:2", "list:text:3", "json:4", 7, "id:A", "bool:1"])
def test_a_type_outside_the_grammar_is_refused(kind):
    with pytest.raises(S.BadType):
        S.parse_type(kind)


def test_any_act_that_went_well_may_say_what_to_show(tmp_path):
    root = tmp_path / "w"
    shutil.copytree(FOLDERS["timer"], root)
    _swap(L, 'return {"ok": True}', 'return {"ok": True, "show": {"id": id}}')(root)
    assert [str(f) for f in check(root)] == []
