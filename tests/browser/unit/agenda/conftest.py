"""Agenda suite isolation — the SCHEDULER half (V2-652).

A unit test must never touch live artifacts. Every file here already isolates the widget STORE
(`store.DATA_DIR` → tmp_path), but `add_meeting`'s default reminder (V2-473) reaches
`nucleo.pulse.scheduler.create`, which persists into `memory.journal` — the operator's REAL `zaelar.db`,
because nothing in the test conftests overrides `ZAELAR_DB`.

This stayed invisible for a reason worth keeping: the older agenda tests use PAST dates, and
`_schedule_reminder` refuses an instant that already passed («el instante ya pasó») — so they never
wrote a job by ACCIDENT, not by design. The first test file with FUTURE dates
(`test_the_write_does_not_invent_an_hour.py`, 2026-09-10) left 18 orphan «aviso: Cita Agencia
Tributaria» jobs in the operator's live cron across its runs and disarms; they were cured by hand the
same day.

The fake keeps the reminder LOGIC measurable (a scheduled add still gets a `reminder_id`) while the
write lands in this in-memory ledger instead of anybody's database.
"""
import pytest


@pytest.fixture(autouse=True)
def _scheduler_never_touches_the_live_journal(monkeypatch):
    from nucleo.pulse import scheduler

    jobs: dict[str, dict] = {}
    seq = {"n": 0}

    # The signature is FIXED on purpose — a `**kwargs` double accepts anything and stops being able to
    # notice that the real function changed shape. It earned that keep on 2026-09-20 (V2-728): `origin` was
    # added to `scheduler.create` and this double raised TypeError, which `_schedule_reminder` swallows in
    # its own `except Exception` — so NINE tests went red on «no reminder was created», with nothing
    # anywhere naming the cause. `origin` is recorded rather than ignored, so the distinction it carries
    # (an appointment's own notice vs a standing cron) is assertable here.
    def _create(prompt, schedule, name="", repeat="", now=None, origin="cron"):
        seq["n"] += 1
        jid = 900000 + seq["n"]                  # a whole number, as the journal's: a timed row stores it as its clock
        jobs[str(jid)] = {"prompt": prompt, "schedule": schedule, "name": name, "origin": origin}
        return {"ok": True, "id": jid, "schedule": schedule, "error": None, "display": schedule}

    # `once` is the keyed door every writer uses (an appointment's notice, a timed row's clock): the same key at the
    # same instant of the same writer IS that job. A timed row's clock carries no text (INI-090 S1 F4: the row says
    # it), so `prompt` records what the ROW says — what each test asserts he will be told.
    def _once(prompt, schedule, name="", *, key, origin="cron", repeat=""):
        for jid, j in jobs.items():
            if j.get("key") == key and j["schedule"] == schedule and j["origin"] == origin:
                return {"ok": True, "id": int(jid), "display": schedule, "existed": True, "error": None}
        r = scheduler.create(prompt, schedule, name=name, **({"repeat": repeat} if repeat else {}),   # as the real
                             **({"origin": origin} if origin != "cron" else {}))   # `once` calls it: a test's spy sees it
        if str(r.get("id")) not in jobs:
            return r
        jobs[str(r["id"])]["key"] = key
        if key.startswith("task:"):
            from nucleo.circuit import later, ledger
            art = ledger.store().artifact_get(key.split(":", 1)[1], later.SLOT) or {}
            jobs[str(r["id"])]["prompt"] = str(art.get("say") or art.get("goal") or "")
        return r

    def _pending(jid, key):
        job = jobs.get(str(jid))
        return scheduler.parse_schedule(job["schedule"]) if job and job.get("key") == key else {}

    def _cancel(ref, *, key=None):
        if key is not None and jobs.get(str(ref), {}).get("key") != key:
            return False
        return jobs.pop(str(ref), None) is not None

    monkeypatch.setattr(scheduler, "create", _create)
    monkeypatch.setattr(scheduler, "once", _once)
    monkeypatch.setattr(scheduler, "pending_schedule", _pending)
    monkeypatch.setattr(scheduler, "is_pending", lambda jid: str(jid) in jobs)
    monkeypatch.setattr(scheduler, "cancel", _cancel)
    return jobs


@pytest.fixture(autouse=True)
def _the_suite_never_touches_the_operators_real_google_account(tmp_path, monkeypatch):
    """The CONNECTOR half of the same rule, and it cost the operator his first real connection (V2-689).

    `test_the_agenda_owns_its_google_connector.py` calls `apply_action("disconnect")` as a counterweight —
    a perfectly good test of the rule that disconnecting must not open a connect screen. What nobody noticed
    is that it reached `connectors/calendar/oauth.forget()` against the REAL
    `.meshkore/credentials/calendar_oauth.json`. The connector's OWN suite isolates that store on its first
    line; these tests never did.

    It was invisible for exactly one reason: until 2026-09-14 there was no Google account to delete, so
    `forget()` removed nothing every single time. The hour he finally linked one, a routine run of this
    directory unlinked it — and the failure looked like the connector dropping his token, which is the worst
    possible place to go looking. The 233 orphan `pending` records his store had collected are from the same
    source: every `connect` case here minted one in his real file.

    ⚠️ **An unisolated test does not fail — it leaves something behind**, and what it leaves behind may be
    the thing the operator spent an afternoon getting. Third payment of this class after V2-673 (`v2.json`)
    and V2-684 (`zaelar.db`); the shape never changes, only which live store had not been reached yet.
    """
    for mod in ("connectors.calendar.oauth", "connectors.video.oauth", "connectors.photos.oauth",
                "connectors.files.oauth", "connectors.email.oauth"):
        try:
            m = __import__(mod, fromlist=["oauth"])
        except Exception:                              # noqa: BLE001 — a connector absent from this build
            continue
        monkeypatch.setattr(m, "STORE", tmp_path / f"{mod.split('.')[1]}_oauth.json", raising=False)


@pytest.fixture(autouse=True)
def _the_suites_fixed_dates_are_still_to_come(monkeypatch):
    """The agenda's own clock for «has this instant passed?» (`past._clock`, INI-083 H7) frozen before every fixed date
    this suite writes (2026-…): its tests were written with dates that were then to come, and are about something
    else than the past. A test of the past rule passes its own `now` or sets the clock itself."""
    import datetime as _dt

    from widgets.agenda import past
    monkeypatch.setattr(past, "_clock", lambda: _dt.datetime(2020, 1, 1, 0, 0))
