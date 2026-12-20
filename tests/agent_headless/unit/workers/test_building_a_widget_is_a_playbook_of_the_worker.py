"""Building or changing a widget is a worker task with the playbook `widget`: named from the task's birth (`kind: code`
and the widget it names), its end state declared by the playbook (the widget's acceptance criteria, all met), its
method and its catalog family in both languages — and a pen that writes only in the row's folder."""
from __future__ import annotations

import os

import pytest

from nucleo import dev_worker_guard
from nucleo.circuit import spec
from nucleo.dispatch.model import _tools_for
from nucleo.workers import workdir
from nucleo.workers.prompts import catalog, playbook
from widgets import acceptance, install

BUILD = {"widget": "weather"}


def test_the_playbook_is_named_by_the_tasks_birth_never_by_its_words():
    assert playbook.which(kind="code", context=BUILD) == playbook.WIDGET
    assert playbook.which(kind="code", context={}, request="make me a weather widget") == playbook.ERRAND
    assert playbook.which(kind="generic", context=BUILD) == playbook.ERRAND      # an action of a widget is an errand
    assert playbook.which(kind="code", context=BUILD, declared="message") == playbook.MESSAGE


def test_its_end_state_is_the_widgets_criteria_and_the_worker_cannot_replace_it(monkeypatch):
    end = playbook.declared_end("code", BUILD)
    assert end == acceptance.done_when("weather") and playbook.declared_end("generic", BUILD) == {}
    assert spec._sanitize(end) == end                 # readable before the widget exists: it reads as not met
    monkeypatch.setattr(spec, "of_task", lambda uid: {"replaceable": False})
    assert spec.held_by_its_act("u1") is True


@pytest.mark.parametrize("lang", ["en", "es"])
def test_the_method_and_the_family_are_said_in_both_languages(monkeypatch, lang):
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    method = playbook.block(playbook.WIDGET, playbook.done_when(playbook.WIDGET))
    for said in ("cli.widget draft <id>", "cli.widget check widget/<id>", "cli.widget install widget/<id>",
                 "catalog widget", "acceptance.json", playbook.done_when(playbook.WIDGET)):
        assert said in method, said
    assert "report playbook" not in method and "  · errand — " not in method     # nothing to pick: the engine named it
    assert "  · widget — " not in playbook.block(playbook.ERRAND, playbook.done_when(playbook.ERRAND))
    family = catalog.full("widget")
    contract = os.path.join(os.path.dirname(install.templates()[0]), "AGENTS.md")
    with open(contract, encoding="utf-8") as file:
        rules = file.read()
    start = rules.index("## Data contract ")
    data = rules[start:rules.index("## Visual style", start)]
    assert '"from": "composed"' in data and "on every edit" in data
    assert family.endswith(data) and "i18n.quantities" in data
    assert "## Visual style" not in family and "## Memory" not in family
    header = family.removesuffix(data)
    assert "{" not in header.replace('{"', "").replace("{…", "") and "widget" not in catalog.FAMILIES
    assert contract in header
    assert all(t in family and os.path.isfile(os.path.join(t, "manifest.json")) for t in install.templates())
    from widgets import paths
    monkeypatch.setattr(paths, "BUILTIN_ROOT", os.devnull)
    assert "widget —" not in catalog.headlines()
    for other in (catalog.headlines(), catalog.full("method"), playbook.block(playbook.ERRAND, "")):
        assert "## Data contract " not in other and contract not in other


def test_a_code_worker_building_a_widget_writes_only_in_its_rows_folder(tmp_path, monkeypatch):
    assert workdir.builds_widget("code", BUILD) is True and not workdir.builds_widget("web", BUILD)
    row = str(tmp_path / "row")
    os.makedirs(os.path.join(row, "widget", "weather"))
    env: dict = {}
    tools, args = dev_worker_guard.jail_writes(_tools_for("code", True, True), row, env, key="t1",
                                               settings_dir=str(tmp_path))
    assert {"Write", "Edit"} <= set(tools) and args[0] == "--settings" and env
    for k, v in env.items():
        monkeypatch.setenv(k, v)

    def may(tool: str, path: str) -> bool:
        return dev_worker_guard.check({"tool_name": tool, "tool_input": {"file_path": path}, "cwd": row})
    template = os.path.join(install.templates()[0], "widget.js")
    assert may("Write", "widget/weather/widget.js") and may("Edit", os.path.join(row, "requirements.json"))
    assert not may("Write", template) and not may("Edit", os.path.join(os.path.dirname(template), "manifest.json"))
    assert not may("Write", str(tmp_path / "elsewhere.py")) and not may("Write", "../outside.py")
    assert may("Read", template)                       # the contract and the templates: read where they are
    assert set(install.templates()) <= set(workdir.extra_dirs(templates=True))
    assert not set(install.templates()) & set(workdir.extra_dirs())


@pytest.mark.parametrize("request_", ["make me a widget for my expenses", "hazme un widget para mis gastos"])
def test_a_new_widget_is_born_with_no_id_cut_from_his_words(request_):
    """A build the call names no widget for is born with none — never an id cut from his words (any language) —
    and still IS a build: its playbook, its folder and its end (the install receipt owed) follow its birth."""
    from nucleo.conversation_host import acts_life
    from nucleo.request import kind as _kind
    ctx = acts_life.born_with({_kind.KEY: {"choice": _kind.BUILD}}, {"kind": _kind.BUILD, "request": request_})
    assert ctx["kind"] == "code" and ctx["widget"] == "" and ctx["surface"] == "widget"
    assert playbook.which(kind="code", context=ctx) == playbook.WIDGET and playbook.builds_widget("code", ctx)
    end = playbook.declared_end("code", ctx)
    assert end.get(spec.RECEIPT) and spec.receipt_owed("", end)
