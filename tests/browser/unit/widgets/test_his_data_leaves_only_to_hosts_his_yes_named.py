"""What of his a widget reaches may leave only to the hosts his one yes named (INI-083 N8) — node 4.755.

· Every sensor of his device is his (`access.his`: `device.<sensor>`, whichever sensor), with his records and memory.
· Installing asks when the draft reaches something of his the installed widget did not, AND when a widget that
  reaches something of his calls a host his earlier yes did not name; the one question names both, and nothing is
  asked while it runs. A widget that reaches nothing of his is never asked about its hosts.
· A manifest with no `uses` reaches the network only when the widget came with the engine, by its FOLDER
  (`paths.is_repo_source`): a widget made for him with no `uses` — a new id or one that shadows a shipped id — has none.
Not covered here, and said: what `widget.js` itself sends from the screen (it runs in the app's page).
"""
from __future__ import annotations

import json
import os

import pytest

from i18n import langs
from widgets import access, paths

WID = "zzleave"


def _folder(root, uses: list[str] | None, wid: str = WID) -> str:
    folder = os.path.join(str(root), wid)
    os.makedirs(folder, exist_ok=True)
    man = {"id": wid, "title": "Leave zz", **({"uses": uses} if uses is not None else {})}
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(man, fh)
    return folder


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """The widget installed now, as a manifest to set; `None` for a new widget."""
    now = {"folder": None}
    monkeypatch.setattr(paths, "dir_for", lambda wid: now["folder"] if wid == WID else None)

    def put(uses):
        now["folder"] = _folder(tmp_path / "now", uses) if uses is not None else None
    return put


@pytest.mark.parametrize("sensor", ["device.location", "device.motion", "device.heart_rate"])
def test_any_sensor_of_his_device_is_his_and_leaving_with_it_asks(tmp_path, installed, sensor):
    installed(None)
    got = access.asks(_folder(tmp_path / "d", [sensor, "net:tiles.example.org"]))
    assert got["reads"] == [sensor] and got["hosts"] == ["tiles.example.org"], got


def test_a_host_his_yes_did_not_name_asks_again_and_one_it_named_does_not(tmp_path, installed):
    installed(["contacts.read", "net:a.example.org"])
    grew = access.asks(_folder(tmp_path / "grew", ["contacts.read", "net:a.example.org", "net:b.example.org"]))
    assert grew["reads"] == ["contacts.read"] and grew["hosts"] == ["a.example.org", "b.example.org"], grew
    assert access.asks(_folder(tmp_path / "same", ["contacts.read", "net:a.example.org"])) == {}
    newer = access.asks(_folder(tmp_path / "more", ["contacts.read", "agenda.read", "net:a.example.org"]))
    assert newer["reads"] == ["agenda.read"], newer                        # today's ask is never narrowed


def test_hosts_of_a_widget_that_reached_nothing_of_his_were_never_named(tmp_path, installed):
    installed(["net:a.example.org"])
    got = access.asks(_folder(tmp_path / "d", ["device.location", "net:a.example.org"]))
    assert got["reads"] == ["device.location"] and got["hosts"] == ["a.example.org"], got


def test_a_widget_that_reaches_nothing_of_his_is_not_asked_about_its_hosts(tmp_path, installed):
    installed(["net:a.example.org"])
    assert access.asks(_folder(tmp_path / "d", ["net:a.example.org", "net:b.example.org"])) == {}


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_question_names_what_his_device_senses_in_his_language(tmp_path, installed, monkeypatch, lang):
    from nucleo.cli import worker_policy
    monkeypatch.setenv("ZAELAR_LANGUAGE", lang)
    installed(None)
    folder = _folder(tmp_path / "d", ["device.location", "net:tiles.example.org"])
    monkeypatch.setattr("nucleo.cli.worker_api_widget.checked_green", lambda rec, f: True)
    asked = worker_policy._confirm_question("widget_build", {"verb": "install", "folder": folder}, rec={})
    assert langs.words("widget_uses.device") in asked and "tiles.example.org" in asked, asked


def _shipped_without_uses() -> str:
    return next(w for w, man in paths.shipped().items() if "uses" not in man)


def test_no_uses_reaches_the_network_only_for_a_widget_that_came_with_the_engine(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    shipped = _shipped_without_uses()
    assert paths.is_repo_source(paths.dir_for(shipped)) and access.host_allowed(shipped, "x:any.example.org")
    _folder(paths.generated_root(), None)                                              # made for him, no uses
    assert not access.host_allowed(WID, "x:any.example.org")
    _folder(paths.generated_root(), None, wid=shipped)                                 # shadows the shipped id
    assert not paths.is_repo_source(paths.dir_for(shipped)) and not access.host_allowed(shipped, "any.example.org")
    _folder(paths.generated_root(), ["net:a.example.org"])                             # made for him, with uses
    assert access.host_allowed(WID, "x:a.example.org") and not access.host_allowed(WID, "x:b.example.org")


def test_a_shipped_widget_that_declares_uses_reaches_only_those(tmp_path, monkeypatch):
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    wid, man = next((w, m) for w, m in paths.shipped().items() if access.hosts(m))
    assert access.host_allowed(wid, access.hosts(man)[0]) and not access.host_allowed(wid, "zz-never.example.org")
