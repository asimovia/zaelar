"""Every media row comes back with the date and the length a condition compares (INI-090 S5, step 2).

Measured 2026-12-10: the results page's Spanish rows say «hace 12 h», «hace 1 d», «Emitido hace 10 h», and the pack
knew only «hora/horas» and «día/días», so `published_on` came back EMPTY on exactly the fresh rows «today» asks for.
The YouTube Data API answers with exact instants and filters by upload time at the source; iTunes gives a release
date and a length for songs, albums and podcast episodes. Here each source's rows are read from recorded payloads.

Disarm: `api_rows` dropping `published_at`, or the short units out of the packs → red.
"""
from __future__ import annotations

import time
import urllib.parse

import pytest

from search import video as V

#: A `search.list` answer and its `videos.list` lengths, as the API gave them (2026-12-10, trimmed).
FOUND = {"items": [
    {"id": {"kind": "youtube#video", "videoId": "k1l63nXQNfE"},
     "snippet": {"publishedAt": "2026-12-10T09:14:10Z", "title": "Noticias &amp; mercados", "channelTitle": "Canal A"}},
    {"id": {"kind": "youtube#video", "videoId": "NxEbFOPEsLk"},
     "snippet": {"publishedAt": "2026-12-10T08:17:12Z", "title": "Cierre", "channelTitle": "Canal B"}},
    {"id": {"kind": "youtube#channel", "channelId": "UCx"}, "snippet": {"title": "a channel, not a video"}},
]}
LENGTHS = {"items": [{"id": "k1l63nXQNfE", "contentDetails": {"duration": "PT1H6M17S"}},
                     {"id": "NxEbFOPEsLk", "contentDetails": {"duration": "P0D"}}]}


def test_the_api_rows_carry_the_exact_instant_and_the_length():
    rows = V.api_rows(FOUND, LENGTHS)
    assert [r["videoId"] for r in rows] == ["k1l63nXQNfE", "NxEbFOPEsLk"], "a channel is not a video"
    assert rows[0]["title"] == "Noticias & mercados" and rows[0]["channel"] == "Canal A"
    import datetime as dt
    assert rows[0]["published_at"] == dt.datetime(2026, 12, 10, 9, 14, 10, tzinfo=dt.timezone.utc).timestamp()
    assert rows[0]["published_on"] and rows[0]["duration_s"] == 3977
    assert rows[1]["duration_s"] is None, "a live stream has no length"


@pytest.mark.parametrize("text, secs", [("PT45S", 45), ("PT4M", 240), ("PT1H6M17S", 3977), ("P0D", None), ("", None),
                                        ("PT1X", None)])
def test_an_iso_length_reads_as_seconds(text, secs):
    assert V.iso_duration_s(text) == secs


def test_a_window_is_asked_at_the_api_and_music_in_its_category(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "k")
    asked = []

    def fake(path, params):
        asked.append((path, dict(params)))
        return FOUND if path == "search" else LENGTHS
    monkeypatch.setattr(V, "_api_get", fake)
    after = time.time() - 86400
    seen: dict = {}
    rows = V.find_videos("noticias", 5, accept_language="es-ES,es;q=0.9", after=after, outcome=seen, category="10")
    assert rows and rows[0]["published_at"] and seen["reason"] == "found"
    search = asked[0][1]
    assert search["publishedAfter"].endswith("Z") and search["order"] == "date" and search["relevanceLanguage"] == "es"
    assert search["videoCategoryId"] == "10"
    assert asked[1][0] == "videos" and asked[1][1]["id"] == "k1l63nXQNfE,NxEbFOPEsLk"


def test_without_a_key_the_page_is_the_provider_with_its_upload_bucket(monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.setattr(V, "_api_get", lambda *a: pytest.fail("no key: the API is never asked"))
    urls = []

    def page(query, n, latest, accept_language, sp=""):
        urls.append(V.results_url(query, latest=latest, sp=sp))
        return [{"videoId": "a" * 11, "title": "x", "channel": "c", "published": "hace 12 h", "duration": "4:05"}]
    monkeypatch.setattr(V, "_page", page)
    seen: dict = {}
    rows = V.find_videos("noticias", 3, accept_language="es-ES", after=time.time() - 3 * 86400, outcome=seen)
    assert "sp=EgIIAw%253D%253D" in urls[0], "three days back: this week's bucket"
    assert rows[0]["published_on"] and rows[0]["duration_s"] == 245 and seen["reason"] == "found"


@pytest.mark.parametrize("back, sp", [(1800, "EgIIAQ"), (20 * 3600, "EgIIAg"), (6 * 86400, "EgIIAw"),
                                      (20 * 86400, "EgIIBA"), (300 * 86400, "EgIIBQ"), (800 * 86400, "")])
def test_the_page_bucket_is_the_narrowest_that_holds_the_window(back, sp):
    now = 1_800_000_000.0
    got = V.bucket_for(now - back, now)
    assert got.startswith(sp) and (sp or got == "")
    assert V.bucket_for(None, now) == ""


@pytest.mark.parametrize("lang, stamp", [("es", "hace 12 h"), ("es", "Emitido hace 10 h"), ("es", "hace 1 d"),
                                         ("es", "hace 2 sem"), ("es", "hace 5 min"), ("en", "3 hr ago"),
                                         ("en", "2 wks ago"), ("en", "Streamed 1 yr ago")])
def test_the_short_stamps_of_the_page_read_as_a_day(lang, stamp):
    assert V.published_on(stamp, lang), f"{stamp!r} must give a day: a fresh row without one meets no «today»"


def test_the_music_resolver_has_no_private_api_call():
    from pathlib import Path
    src = Path(__file__).resolve().parents[3].joinpath("connectors/music/youtube_resolve.py").read_text(encoding="utf-8")
    assert "googleapis.com" not in src and "YOUTUBE_API_KEY" not in src, "one video door: search/video.py"


def test_itunes_rows_carry_the_release_day_and_episodes_their_instant_and_length():
    from connectors.music import itunes
    track = itunes._track({"trackName": "T", "artistName": "A", "releaseDate": "2025-11-06T12:00:00Z",
                           "trackTimeMillis": 194813})
    assert track["published_on"] == "2025-11-06" and track["duration_ms"] == 194813
    album = itunes._album({"collectionName": "C", "artistName": "A", "releaseDate": "2020-11-27T08:00:00Z"})
    assert album["published_on"] == "2020-11-27"
    ep = itunes._episode({"trackId": 9, "trackName": "338. Episode", "collectionName": "The Show",
                          "releaseDate": "2026-12-09T17:00:00Z", "trackTimeMillis": 4427000,
                          "episodeUrl": "https://example.com/a.mp3", "feedUrl": "https://example.com/rss"})
    assert ep["published_at"] and ep["published_on"] and ep["duration_s"] == 4427
    assert ep["owner"] == "The Show" and ep["url"].endswith(".mp3")
    assert itunes._episode({"trackName": "x", "releaseDate": "not a date"})["published_on"] == ""


def test_the_api_key_travels_in_its_header_and_a_mediated_call_goes_to_egress(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "secret-k")
    sent = []

    class _R:
        def read(self):
            return b'{"items": []}'
    monkeypatch.setattr(V.urllib.request, "urlopen", lambda req, timeout=0: sent.append(req) or _R())
    V._api_get("search", {"q": "x"})
    assert sent[0].full_url.startswith("https://www.googleapis.com/youtube/v3/search?")
    assert "key" not in urllib.parse.parse_qs(urllib.parse.urlparse(sent[0].full_url).query), "never in the url"
    assert sent[0].get_header("X-goog-api-key") == "secret-k"
    from nucleo.energy import egress
    monkeypatch.setattr(egress, "mediated", lambda: True)
    monkeypatch.setenv("ZAELAR_GATEWAY_URL", "https://gateway.example/v1")
    monkeypatch.setenv("CONTROL_PLANE_SERVICE_TOKEN", "account-token")
    V._api_get("videos", {"id": "a"})
    assert sent[1].full_url.startswith("https://gateway.example/p/youtube/videos?")
    assert sent[1].get_header("X-goog-api-key") == "account-token"


def test_egress_without_a_key_for_the_family_reads_as_not_keyed(monkeypatch):
    import io
    import urllib.error
    monkeypatch.setenv("YOUTUBE_API_KEY", "k")

    def refuse(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 503, "provider_unavailable", {}, io.BytesIO(b"{}"))
    monkeypatch.setattr(V.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(V, "_page", lambda q, n, latest, al, **kw: [
        {"videoId": "a" * 11, "title": "x", "channel": "c", "published": "", "duration": ""}])
    seen: dict = {}
    assert V.find_videos("x", 1, outcome=seen) and seen["reason"] == "found", "the page answers next"
