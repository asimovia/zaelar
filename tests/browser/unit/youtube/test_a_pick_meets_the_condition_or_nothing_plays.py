"""A pick acts on a row that meets the request's condition, or on none (INI-090 S5).

The class: an act picked from a list before the fields the request was conditioned on reached the one who picks, and
the pick was then checked only for having RUN. Measured on a ride: «today's market-close video, and if there isn't one,
put nothing» played one from four days ago — the search receipt carried titles only, the date first arrived in the PLAY
receipt, and the turn played, paused and said it had played nothing.

The mechanism, three pieces that already existed, made general:
  · the list act's receipt carries each row's declared fields (`published_on` an ISO day the provider door computes
    from its own stamp, `duration_s` a number), so the condition can be written before the pick;
  · a pick that declares it (`picks` in the manifest) takes the condition as `where` (the rows grammar) and the funnel
    resolves it BEFORE acting: the first row that meets it, or a `nothing_matched` refusal with what there was;
  · the pick's end state gains the condition on the row the card REPORTS it acts on (`acted`).

Cases, ES and EN, varied: no row from today (nothing plays) · today's at row 4 (row 4 plays) · this week's from a
channel (never the wrong channel) · under ten minutes (a number, not a string) · the plain pick (unchanged) · music:
the live version (nothing) and the 2020 album · a new list widget gets the door by declaring it.
"""
from __future__ import annotations

import asyncio
import datetime as dt

import pytest

from search import video as _video
from widgets import rows, server_api, store
from widgets.youtube import data as yt
from widgets.youtube import embed_check as _ec

TODAY = dt.date.today()

#: (videoId, title, channel, stamp ES, stamp EN, length)
_OLD_CLOSE = [
    ("AAAAAAAAAA1", "Cierre de mercados — resumen", "Bolsa Hoy", "hace 4 días", "4 days ago", "12:10"),
    ("BBBBBBBBBB2", "Market close recap", "Wall Desk", "hace 6 días", "6 days ago", "9:58"),
    ("CCCCCCCCCC3", "Cierre semanal", "Bolsa Hoy", "hace 2 semanas", "2 weeks ago", "25:00"),
    ("DDDDDDDDDD4", "Cierre del lunes", "Otro Canal", "hace 1 semana", "1 week ago", "1:30"),
]
_TODAY_AT_4 = _OLD_CLOSE[:3] + [("EEEEEEEEEE5", "Cierre de mercados de hoy", "Bolsa Hoy", "hace 3 horas",
                                 "3 hours ago", "14:02")]


def _rows_for(spec: list, lang: str) -> list[dict]:
    return [{"videoId": v, "title": t, "channel": c, "published": es if lang == "es" else en, "duration": d}
            for v, t, c, es, en, d in spec]


@pytest.fixture(params=["es", "en"])
def lang(request):
    return request.param


@pytest.fixture
def offer(monkeypatch, tmp_path, lang):
    """The video door answers the rows a case puts on offer, in the provider's stamp of the case's language."""
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    box: dict = {"rows": _OLD_CLOSE}
    monkeypatch.setattr(_video, "_page", lambda q, n, latest, al: _rows_for(box["rows"], lang)[:n])
    # the door dates its rows against one fixed afternoon, so a run past midnight reads the same days
    fields, now = _video.with_fields, dt.datetime.combine(TODAY, dt.time(18, 0)).timestamp()
    monkeypatch.setattr(_video, "with_fields", lambda hit, lang_, _now=None: fields(hit, lang_, now))
    monkeypatch.setattr(yt, "_accept_language", lambda: "es-ES,es;q=0.9" if lang == "es" else "en-US,en;q=0.9")
    monkeypatch.setattr(_ec, "keep_playable", lambda db, hits: hits)
    monkeypatch.setattr(_ec, "refused", lambda ids: set())
    return box


def _act(action: str, payload: dict) -> dict:
    return asyncio.run(server_api._dispatch("youtube", action, payload))


def _playing() -> str:
    return str(yt.view_data().get("videoId") or "")


# ── the provider door: a date and a length a condition can compare ───────────────────────────────────────────────

@pytest.mark.parametrize("stamp, lang_, days", [
    ("hace 4 días", "es", 4), ("4 days ago", "en", 4), ("Emitido hace 2 semanas", "es", 14),
    ("Streamed 2 weeks ago", "en", 14), ("hace 1 día", "es", 1), ("1 day ago", "en", 1),
    ("hace 3 horas", "es", 0), ("3 hours ago", "en", 0)])
def test_the_provider_stamp_becomes_an_iso_day(stamp, lang_, days):
    now = dt.datetime.combine(TODAY, dt.time(18, 0)).timestamp()
    assert _video.published_on(stamp, lang_, now) == (TODAY - dt.timedelta(days=days)).isoformat()


def test_a_stamp_it_cannot_read_leaves_no_date():
    assert _video.published_on("", "es") == "" and _video.published_on("recently", "en") == ""
    assert _video.duration_s("1:02:03") == 3723 and _video.duration_s("") is None


def test_the_search_receipt_carries_every_rows_fields(offer, lang):
    offer["rows"] = _TODAY_AT_4 + _OLD_CLOSE[3:]
    r = yt.apply_action("search", {"query": "cierre de mercados"})
    assert r["ok"] and len(r["results"]) == 5
    first = r["results"][0]
    assert {"title", "channel", "published_on", "duration_s"} <= set(first)
    assert first["published_on"] == (TODAY - dt.timedelta(days=4)).isoformat() and first["duration_s"] == 730
    # the act's receipt carries all of them, cut per field, never by dropping rows (RECEIPT_MAX)
    from nucleo.conversation_host import acts_widget
    six = {**r, "results": r["results"] + [dict(r["results"][0], title="x" * 80, channel="y" * 40)]}
    got = acts_widget.receipt("youtube", six, True)
    assert len(got["results"]) == 6 and acts_widget.CUT not in got, got


# ── case 1 · nothing from today → nothing plays, and the refusal names what there is ─────────────────────────────

def test_no_row_from_today_nothing_plays(offer):
    yt.apply_action("search", {"query": "cierre de mercados"})
    r = _act("play_result", {"where": {"published_on>=": TODAY.isoformat()}})
    assert r.get("ok") is False and r["error"] == rows.NOTHING_MATCHED, r
    assert _playing() == "", "a condition no row meets must leave the player as it was"
    assert any((TODAY - dt.timedelta(days=4)).isoformat() in o for o in r["options"]), r["options"]


def test_load_with_a_condition_no_hit_meets_plays_nothing(offer):
    r = _act("load", {"query": "cierre de mercados", "where": {"published_on>=": TODAY.isoformat()}})
    assert r.get("ok") is False and r["error"] == rows.NOTHING_MATCHED, r
    assert _playing() == ""


# ── case 2 · today's at row 4 → row 4 plays ─────────────────────────────────────────────────────────────────────

def test_todays_row_plays_wherever_it_sits(offer):
    offer["rows"] = _TODAY_AT_4
    yt.apply_action("search", {"query": "cierre de mercados"})
    r = _act("play_result", {"where": {"published_on>=": TODAY.isoformat()}})
    assert r.get("ok") is not False and r["position"] == 4, r
    assert _playing() == "EEEEEEEEEE5"


def test_load_with_a_condition_plays_the_hit_that_meets_it(offer):
    offer["rows"] = _TODAY_AT_4
    r = _act("load", {"query": "cierre de mercados", "where": {"published_on>=": TODAY.isoformat()}})
    assert r.get("ok") is not False, r
    assert _playing() == "EEEEEEEEEE5"


def test_an_item_that_fails_the_condition_is_refused(offer):
    offer["rows"] = _TODAY_AT_4
    yt.apply_action("search", {"query": "cierre de mercados"})
    r = _act("play_result", {"videoId": "AAAAAAAAAA1", "where": {"published_on>=": TODAY.isoformat()}})
    assert r.get("ok") is False and r["error"] == rows.NOTHING_MATCHED
    assert _playing() == ""


# ── case 3 · this week's from a channel → never the wrong channel ──────────────────────────────────────────────

@pytest.mark.parametrize("channel, expect", [("Otro Canal", "DDDDDDDDDD4"), ("Wall Desk", "BBBBBBBBBB2"),
                                             ("Bolsa Hoy", "AAAAAAAAAA1")])
def test_this_weeks_from_a_channel(offer, channel, expect):
    yt.apply_action("search", {"query": "cierre"})
    week = (TODAY - dt.timedelta(days=7)).isoformat()
    r = _act("play_result", {"where": {"channel~": channel, "published_on>=": week}})
    assert r.get("ok") is not False, r
    assert _playing() == expect


def test_the_right_channel_only_old_is_nothing(offer):
    offer["rows"] = [_OLD_CLOSE[2], _OLD_CLOSE[1]]          # Bolsa Hoy two weeks old · another channel this week
    yt.apply_action("search", {"query": "cierre"})
    r = _act("play_result", {"where": {"channel~": "bolsa hoy", "published_on>=": (TODAY - dt.timedelta(days=7)).isoformat()}})
    assert r.get("ok") is False and r["error"] == rows.NOTHING_MATCHED
    assert _playing() == ""


# ── case 4 · under ten minutes → a number compared as a number ────────────────────────────────────────────────

def test_under_ten_minutes_is_a_number(offer):
    yt.apply_action("search", {"query": "cierre"})
    r = _act("play_result", {"where": {"duration_s<": 600}})
    assert r.get("ok") is not False, r
    assert _playing() == "BBBBBBBBBB2", "9:58 is the first under 600 s («730» < «600» as strings would pick row 1)"


# ── case 5 · the plain pick is unchanged ───────────────────────────────────────────────────────────────────────

def test_the_plain_pick_is_unchanged(offer):
    yt.apply_action("search", {"query": "cierre"})
    r = _act("play_result", {"videoId": "CCCCCCCCCC3"})
    assert r.get("ok") is not False and _playing() == "CCCCCCCCCC3"
    _act("load", {"query": "cierre"})
    assert _playing() == "AAAAAAAAAA1", "load by name still plays the first hit"


def test_add_with_a_condition_queues_only_what_meets_it(offer):
    r = _act("add", {"query": "cierre", "where": {"published_on>=": TODAY.isoformat()}})
    assert r.get("ok") is False and r["error"] == rows.NOTHING_MATCHED
    assert yt.view_data()["list"] == []


def test_queue_search_with_a_condition_queues_only_rows_that_meet_it(offer):
    r = _act("queue_search", {"query": "cierre", "where": {"channel~": "bolsa"}})
    assert r.get("ok") is not False, r
    assert [it["videoId"] for it in yt.view_data()["list"]] == ["AAAAAAAAAA1", "CCCCCCCCCC3"]


# ── the verdict: the condition is checked on the row the card reports it plays ────────────────────────────────

def test_the_picks_end_state_carries_the_condition_on_the_acted_row(offer, monkeypatch):
    from nucleo.circuit import spec, verify
    offer["rows"] = _TODAY_AT_4
    yt.apply_action("search", {"query": "cierre"})
    where = {"published_on>=": TODAY.isoformat()}
    dw = spec.render("youtube", "play_result", {"where": where})
    acted = [c for c in verify._clauses(dw)[1] if c.get("acted")]
    assert acted == [{"widget": "youtube", "collection": "search_results", "where": where,
                      "acted": "report.playing_id"}]
    reported = {"v": "AAAAAAAAAA1"}                       # the card reports it plays a 4-day-old row
    real = verify.current_value
    monkeypatch.setattr(verify, "current_value",
                        lambda c: reported["v"] if c.get("field") == "report.playing_id" else real(c))
    assert verify.check_clause(acted[0]) is False
    reported["v"] = "EEEEEEEEEE5"                         # …and today's
    assert verify.check_clause(acted[0]) is True
    reported["v"] = None                                  # unread is never a failure
    assert verify.check_clause(acted[0]) is None
    assert not [c for c in verify._clauses(spec.render("youtube", "play_result", {"videoId": "BBBBBBBBBB2"}))[1] if c.get("acted")]


# ── music · the live version (nothing) and the 2020 album ─────────────────────────────────────────────────────

_CANDS = [
    {"kind": "album", "name": "Motomami", "owner": "Rosalía", "uri": "spotify:album:m", "year": "2022"},
    {"kind": "album", "name": "El Mal Querer", "owner": "Rosalía", "uri": "spotify:album:e", "year": "2018"},
    {"kind": "album", "name": "Los Ángeles", "owner": "Rosalía", "uri": "spotify:album:l", "year": "2017"},
    {"kind": "album", "name": "TKN EP", "owner": "Rosalía", "uri": "spotify:album:t", "year": "2020"},
    {"kind": "track", "name": "Despechá", "owner": "Rosalía", "uri": "spotify:track:d", "year": "2022",
     "album": "Motomami +"},
]


@pytest.fixture
def music(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    store.save("musica", {"browse": {"search": {"query": "rosalía", "candidates": _CANDS}}})
    played: list = []
    from connectors import music as _music

    class _R:
        ok, message, reason, extra = True, "", "", {}
    monkeypatch.setattr(_music, "play_whole", lambda uri, name, kind: played.append(uri) or _R())
    monkeypatch.setattr(_music, "play_list", lambda items: played.append(items[0][1]) or _R())
    from widgets.musica import browse
    monkeypatch.setattr(browse, "after_play", lambda q, r: None)
    return played


@pytest.mark.parametrize("where, uri", [({"year": 2020}, "spotify:album:t"), ({"year": "2018", "kind": "album"},
                                                                               "spotify:album:e")])
def test_the_album_of_a_year_plays(music, where, uri):
    r = asyncio.run(server_api._dispatch("musica", "play_result", {"where": where}))
    assert r.get("ok") is not False, r
    assert music == [uri]


@pytest.mark.parametrize("word", ["live", "en directo"])
def test_the_live_version_or_nothing(music, word):
    r = asyncio.run(server_api._dispatch("musica", "play_result", {"where": {"name~": word}}))
    assert r.get("ok") is False and r["error"] == rows.NOTHING_MATCHED
    assert music == []


# ── a new list widget gets the door by declaring it ───────────────────────────────────────────────────────────

def test_a_new_list_widget_gets_the_door_by_declaring_it(monkeypatch, tmp_path):
    from widgets import runtime
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    man = {"id": "w_shelf", "collections": {"items": {"id": "id", "label": "name"}},
           "actions": {"take": {"direct": True, "picks": {"collection": "items"}, "payload": {"item": "", "where": ""}}}}
    real = runtime.get
    monkeypatch.setattr(runtime, "get", lambda w: man if w == "w_shelf" else real(w))
    store.save("w_shelf", {"items": [{"id": "a", "name": "Old", "year": "2019"}, {"id": "b", "name": "New",
                                                                                  "year": "2024"}]})
    assert server_api._picked("w_shelf", "take", {"where": {"year>=": 2020}}) == {"item": 2}
    assert server_api._picked("w_shelf", "take", {"where": {"year>=": 2030}})["error"] == rows.NOTHING_MATCHED
    assert server_api._picked("w_shelf", "take", {"item": 1}) is None, "no condition: the act runs as it was"
