"""Restore: discard the fork / unhide, come back to the NEWEST shipped version (V2-515, phase 4).

The shipped folder is never touched while shadowed — engine updates keep landing on it — so restore
always returns the latest system version, not the one the fork was cut from. The verb resolves against
what is RESTORABLE (forks + hidden shipped widgets): a deleted widget is out of the catalog, which is
exactly why `runtime.identify` cannot be the resolver here.

Every confirmation class must also execute from the card's Yes/No BUTTON: resolve() consumes the
pending before the dispatch branches, so a class the endpoint does not know destroys the confirmation
and executes nothing (the measured 2026-08-15 `data` incident). `restore` gets that test on day one.
"""
from __future__ import annotations

import asyncio
import json
import os

import pytest

from nucleo.request import consent_ask
from widgets import hidden, lifecycle, paths, runtime


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path))
    monkeypatch.setattr(lifecycle, "_mem_write", lambda text, importance, wid="": None)
    monkeypatch.setattr(lifecycle, "_emit_widget", lambda action, w, src="system": None)
    runtime.invalidate()
    yield tmp_path
    hidden.unhide("clock")
    paths.forget_modules("clock")
    runtime.invalidate()


def _fork_clock(tmp_path) -> str:
    folder = tmp_path / "widgets" / "clock"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps(
        {"id": "clock", "title": "Mi reloj", "keywords": ["reloj"], "origin": "user",
         "forked_from": {"origin": "builtin"}}), encoding="utf-8")
    (folder / "widget.js").write_text("export function render(){} // customized", encoding="utf-8")
    runtime.invalidate()
    return str(folder)


def test_restoring_a_forked_widget_discards_the_fork(lab):
    fork = _fork_clock(lab)
    assert paths.dir_for("clock") == fork                       # the fork is what the catalog serves…
    res = asyncio.run(lifecycle.restore_widget("clock"))
    assert res["ok"] is True and res["discarded_fork"] is True
    assert not os.path.isdir(fork)
    assert paths.dir_for("clock") == os.path.join(paths.BUILTIN_ROOT, "clock")   # …and now the shipped one is back


def test_restoring_a_hidden_widget_unhides_it(lab):
    hidden.hide("clock")
    runtime.invalidate()
    assert "clock" not in {w.get("id") for w in runtime.catalog()}
    res = asyncio.run(lifecycle.restore_widget("clock"))
    assert res["ok"] is True and res["discarded_fork"] is False
    assert "clock" not in hidden.ids()
    assert "clock" in {w.get("id") for w in runtime.catalog()}


def test_a_purely_user_widget_has_nothing_to_restore_to(lab):
    folder = lab / "widgets" / "tmptest-solo-mio"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"id": "tmptest-solo-mio"}), encoding="utf-8")
    (folder / "widget.js").write_text("export function render(){}", encoding="utf-8")
    runtime.invalidate()
    res = asyncio.run(lifecycle.restore_widget("tmptest-solo-mio"))
    assert res["ok"] is False
    assert os.path.isdir(folder)                                # and it did NOT delete the user's widget


def test_restore_candidates_see_what_identify_cannot(lab):
    assert lifecycle.restore_candidates("restaura el clock") == []   # nothing forked, nothing hidden → nothing restorable
    hidden.hide("clock")
    runtime.invalidate()
    assert lifecycle.restore_candidates("clock") == ["clock"]          # exact id
    man = json.load(open(os.path.join(paths.BUILTIN_ROOT, "clock", "manifest.json"), encoding="utf-8"))
    alias = next((str(k) for k in (man.get("aliases") or man.get("keywords") or []) if str(k).strip()), "")
    if alias:
        assert lifecycle.restore_candidates(f"quiero recuperar {alias}") == ["clock"]   # by the SHIPPED manifest's words


def test_the_registry_flags_a_fork_so_the_ui_can_offer_restore(lab):
    from widgets import registry
    _fork_clock(lab)
    row = next(r for r in registry.registry() if r["id"] == "clock")
    assert row["forked"] is True and row["origin"] == "user"


def test_the_gear_buttons_ask_endpoint_opens_the_confirmation(lab):
    """V2-518: the gear panel's Restore button never executes directly — POST /widgets/{id}/restore/ask
    only OPENS the confirmation (the question then lands in the chat and on the card). Nothing restorable
    → 404, and no pending is registered."""
    from widgets import server_api
    resp = asyncio.run(server_api.widget_restore_ask("clock"))
    assert resp.status_code == 404 and consent_ask.open_for_widget("clock") is None
    _fork_clock(lab)
    resp = asyncio.run(server_api.widget_restore_ask("clock"))
    body = json.loads(bytes(resp.body))
    assert resp.status_code == 200 and body["wid"] == "clock"
    assert consent_ask.open_for_widget("clock", "restore") is not None


def test_the_yes_button_executes_a_restore_confirmation(lab):
    """The 2026-08-15 class-gap rule: a confirmation class the button endpoint does not dispatch consumes
    the pending and executes NOTHING. The restore class must execute from the card's Yes button."""
    from widgets import server_api
    fork = _fork_clock(lab)
    _, ask_id = consent_ask.ask_consent("clock", "restore", {}, "¿Vuelvo el widget a la versión de sistema?", kind="restore")
    unnamed = asyncio.run(server_api.confirm_widget("clock", {"ok": True}))     # 264372e80: a yes names its question
    assert unnamed.status_code == 409 and os.path.isdir(fork), "a yes that names no question restored the fork"
    resp = asyncio.run(server_api.confirm_widget("clock", {"ok": True, "ask_id": ask_id}))
    body = json.loads(bytes(resp.body))
    assert body["ok"] is True
    assert not os.path.isdir(fork)                              # the Yes actually restored


@pytest.mark.parametrize("stage", ["remove", "partial", "unhide", "catalog"])
def test_restore_needs_the_original_back_before_it_reports_success(lab, monkeypatch, stage):
    effects = []
    monkeypatch.setattr(lifecycle, "_mem_write", lambda *a, **k: effects.append("memory"))
    monkeypatch.setattr(lifecycle, "_emit_widget", lambda action, *a: effects.append(action))
    if stage != "partial":
        hidden.hide("clock")

    def denied(*args, **kwargs):
        raise PermissionError("private path")

    with monkeypatch.context() as broken:
        if stage == "remove":
            fork = _fork_clock(lab)
            broken.setattr(lifecycle.shutil, "rmtree", lambda *a, **k: None)
        elif stage == "partial":
            _fork_clock(lab)

            def partial(folder):
                os.remove(os.path.join(folder, "manifest.json"))
                raise PermissionError("remaining file")

            broken.setattr(lifecycle.shutil, "rmtree", partial)
        elif stage == "unhide":
            broken.setattr(hidden, "unhide", denied)
        else:
            broken.setattr(runtime, "get", lambda wid: None)
        reply = asyncio.run(lifecycle.restore_widget("clock"))
        assert reply["ok"] is False and reply["error"] and "private path" not in reply["error"]
        assert effects == []
        if stage == "remove":
            assert os.path.isdir(fork)
    assert lifecycle.restore_candidates("clock") == ["clock"]
    assert asyncio.run(lifecycle.restore_widget("clock"))["ok"]
    assert effects == ["restore", "delete", "memory"]
    assert "clock" not in hidden.ids()


def test_accepting_the_question_does_not_certify_the_restore(lab, monkeypatch):
    from nucleo import circuit
    from nucleo.circuit import ledger
    from widgets import server_api
    fork = _fork_clock(lab)
    uid, ask = consent_ask.ask_consent("clock", "restore", {}, "Restore?", kind="restore")

    def denied(*a, **k):
        raise PermissionError("private path")

    with monkeypatch.context() as broken:
        broken.setattr(lifecycle.shutil, "rmtree", denied)
        asyncio.run(server_api.confirm_widget("clock", {"ok": True, "ask_id": ask}))
    assert os.path.isdir(fork)
    assert ledger.store().task_get(uid)["state"] == "failed"
    assert circuit.ending_of(uid)["why"] == "failed_on_yes"


def test_the_restore_button_never_resolves_a_different_id(lab):
    from widgets import server_api
    hidden.hide("clock")
    response = asyncio.run(server_api.widget_restore_ask("alarmclock"))
    assert response.status_code == 404
    assert consent_ask.open_for_widget("clock", "restore") is None
