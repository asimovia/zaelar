"""The same notice asked again is ONE notice (V2-950 §3).

`add_reminder` for the same thing at the same instant, called a second time (the model repeating its act, a retry), put
a second job on the scheduler: two alarms for one ask. Now the agenda's notice door finds the live job with the same
name at the same instant and answers with it (`existed`), and the card's line says it is already set, ES and EN.
Another instant, or another thing at the same instant, is another notice.
"""
from __future__ import annotations

import pytest

from nucleo.pulse import scheduler
from widgets.agenda import notice

AT = "2099-03-14 17:00"


def _ask(what: str, at: str = AT) -> dict:
    return notice._a_add_reminder("add_reminder", {"notice_at": at, "commitment": what}, {}, None)


@pytest.fixture(autouse=True)
def _live_jobs(_scheduler_never_touches_the_live_journal, monkeypatch):
    """The suite's fake scheduler (its conftest), read back the way the real `list_jobs` shows a job."""
    jobs = _scheduler_never_touches_the_live_journal
    monkeypatch.setattr(scheduler, "list_jobs", lambda active_only=True: [
        {"id": k, "name": v["name"], "prompt": v["prompt"],
         "schedule": (scheduler.parse_schedule(v["schedule"]) or {}).get("display") or ""} for k, v in jobs.items()])
    return jobs


def _live() -> list[dict]:
    return scheduler.list_jobs(active_only=True)


@pytest.mark.parametrize("lang, what", [("es", "renovar el seguro"), ("en", "renew the insurance")])
def test_the_same_thing_at_the_same_instant_is_one_job(monkeypatch, lang, what):
    from i18n import runtime
    monkeypatch.setattr(runtime, "active_code", lambda: lang, raising=False)
    first = _ask(what)
    again = _ask(what.upper())
    assert first["ok"] and again["ok"] and again["id"] == first["id"], (first, again)
    assert again.get("existed") is True and again.get("say") == "widgets.agenda.notice_already"
    assert len(_live()) == 1, _live()


def test_another_instant_or_another_thing_is_another_notice():
    _ask("renew the insurance")
    _ask("renew the insurance", "2099-03-14 18:00")
    _ask("call the plumber")
    assert len(_live()) == 3


@pytest.mark.parametrize("lang", ["es", "en"])
def test_the_line_it_says_is_in_both_languages(lang):
    import json
    import pathlib
    ui = json.loads((pathlib.Path(__file__).resolve().parents[4] / "i18n" / "genesis" / lang / "ui.json")
                    .read_text("utf-8"))
    assert str(ui.get("widgets.agenda.notice_already") or "").strip()
