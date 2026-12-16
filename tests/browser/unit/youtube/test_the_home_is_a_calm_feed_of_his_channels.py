# V2-952 — the video widget's home is a calm feed: the uploads of the channels he follows, newest first, cut into days;
# «Para ti» the same from the channels his channels feature; what he WATCHED is ours (95 % played, or his word) and
# every list wears it; one preference hides the watched. The data cases run the store with the channel caches written
# by hand (no network); the rendered cases mount the real widget.js in the phone shell (test_the_phone_player_fits_the_hand).
from __future__ import annotations

import time

import pytest

from widgets.youtube import channels as _ch
from widgets.youtube import data as yt
from widgets.youtube import home_feed as hf

_NOW = int(time.time())
_A, _B, _R = "UCaaaaaaaaaaaaaaaaaaaaaa", "UCbbbbbbbbbbbbbbbbbbbbbb", "UCrrrrrrrrrrrrrrrrrrrrrr"


def _cache(cid, rows, featured=()):
    _ch._save_cache(cid, {"sections": {"videos": {"items": [
        {"id": v, "title": "T " + v, "ts": _NOW - age, "duration": "10:00", "views": 5, "live": False} for v, age in rows]}},
        "featured": [{"id": f, "name": "Rel " + f[-1], "avatar": "", "subscribers": 9} for f in featured],
        "feed_at": _NOW, "meta": {"title": cid}})


@pytest.fixture()
def db():
    d = yt._load()
    d["channels"] = [{"name": "Alba Ciencia", "id": _A}, {"name": "Bruno Mapas", "id": _B}]
    _cache(_A, [("A1", 3600), ("A2", 3 * 86400)], featured=[_R, _B])
    _cache(_B, [("B1", 600), ("B2", 2 * 86400)], featured=[_R])
    _cache(_R, [("R1", 7200), ("R0", 90 * 86400)])
    return d


def test_the_feed_is_every_followed_upload_newest_first_and_related_ranked_by_who_features_them(db):
    hf.rebuild(db)
    assert [r["videoId"] for r in db["feed"]] == ["B1", "A1", "B2", "A2"], "strict upload order, no algorithm"
    assert {r["channel_id"] for r in db["feed"]} == {_A, _B}
    rel = db["related_channels"]
    assert [c["id"] for c in rel] == [_R], "a channel he follows is never «related»"
    assert rel[0]["by"] == ["Alba Ciencia", "Bruno Mapas"], "ranked by how many of his channels feature it"
    assert [r["videoId"] for r in db["related_feed"]] == ["R1"], "older than the window stays out"
    db["related_dismissed"] = [_R]
    hf.rebuild(db)
    assert db["related_channels"] == [] and db["related_feed"] == [], "«not interested» removes it"
    db["blocked_channels"] = ["Bruno Mapas"]
    hf.rebuild(db)
    assert [r["videoId"] for r in db["feed"]] == ["A1", "A2"], "a blocked channel feeds nothing"


def test_watched_is_ninety_five_percent_or_his_word_and_never_undone_by_a_replay(db):
    assert hf.progress(db, {"videoId": "A1", "pos": 300, "dur": 600}) == {"ok": True, "watched": False}
    assert db["watch"]["A1"]["p"] == 300, "half-watched keeps its position (the resume point)"
    assert hf.progress(db, {"videoId": "A1", "pos": 570, "dur": 600})["watched"] is True, "95 % played is watched"
    assert hf.progress(db, {"videoId": "A1", "pos": 10, "dur": 600})["watched"] is True, "a replay does not unwatch"
    assert hf.mark(db, {"videoId": "B1"}, True)["watched"] is True
    assert hf.mark(db, {"videoId": "B1"}, False)["watched"] is False and db["watch"]["B1"]["p"] == 0
    hf.rebuild(db)
    served = hf.watch_for(db, {**db, "videoId": ""})
    assert set(served) == {"A1", "B1"}, "the card is served the watched rows it shows, not the whole table"


def test_hide_watched_is_a_preference_of_the_one_preference_door():
    r = yt.apply_action("set_preference", {"key": "ocultar vistos", "value": "sí"})
    assert r.get("ok") and r.get("key") == "hide_watched" and r.get("value") is True, r
    assert yt.view_data()["prefs"].get("hide_watched") is True
    yt.apply_action("set_preference", {"key": "hide_watched", "value": "off"})
    assert yt.view_data()["prefs"].get("hide_watched") is False


def test_for_you_keeps_out_the_creators_own_channels_and_another_alphabet(db):
    # live 2026-11-28 (V2-953 #4): «Para ti» was Kurzgesagt's German dub and Veritasium's Russian partner channel
    _ch._save_cache(_A, {**_ch._load_cache(_A), "featured": [
        {"id": "UCsib", "name": "Dinge Erklärt – Alba Ciencia", "avatar": "", "subscribers": 99},
        {"id": "UCcyr", "name": "Vert Dider", "avatar": "", "subscribers": 98},
        {"id": _R, "name": "Rel R", "avatar": "", "subscribers": 1}]})
    _ch._save_cache("UCcyr", {"sections": {"videos": {"items": [
        {"id": "C1", "title": "Чёрные дыры: вопросы и ответы", "ts": _NOW - 60, "live": False}]}}, "feed_at": _NOW})
    hf.rebuild(db)
    assert [c["id"] for c in db["related_channels"]] == [_R], db["related_channels"]


def test_a_quiet_channel_he_follows_keeps_its_newest_uploads_at_the_foot(db):
    _cache(_B, [("B9", 200 * 86400), ("B8", 100 * 86400), ("B7", 300 * 86400)])
    hf.rebuild(db)
    assert [r["videoId"] for r in db["feed"]] == ["A1", "A2", "B8", "B9"], "two newest of a quiet channel, after the rest"


def test_a_channel_not_yet_found_keeps_the_refresh_pending_and_a_phrase_is_no_video_id(db, monkeypatch):
    # live 2026-11-28: two names are looked up per step, and `pending` counted only the cached channels — the card
    # stopped asking with three of nine followed channels still unknown
    db["channels"] += [{"name": "Sin Resolver %d" % i} for i in range(3)]
    monkeypatch.setattr(_ch, "_resolve", lambda c: c.update(resolved_at=int(time.time())) or False)
    monkeypatch.setattr(hf, "_stale", lambda *a: [])
    assert hf.refresh(db)["pending"] == 1, "the third name is still to look up: the card asks again"
    assert hf.mark(db, {"videoId": "AAA BBB CCC"}, True)["ok"] is False, "a phrase is not a video id"


def test_a_short_spanish_month_is_a_month_not_a_minute():
    from widgets.youtube import channel_fetch as f
    assert f.age_seconds("hace 1 m") == 30 * 86400 and f.age_seconds("hace 5 min") == 300


# ── rendered ───────────────────────────────────────────────────────────────────────────────────────────────────────

pytest.importorskip("playwright.sync_api")
from tests.browser.unit.youtube.test_the_phone_player_fits_the_hand import _browser, _mount, _open, phone  # noqa: E402,F401
from tests.browser.unit.youtube.test_the_player_wears_tabs_and_a_dashboard import _data  # noqa: E402


def _feed_data(**over):
    import datetime
    midnight = int(datetime.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    stamps = [int(time.time()) - 1, midnight - 3600, midnight - 3 * 86400]      # today · yesterday 23:00 · three days back
    rows = [{"videoId": "VIDEOAAAAA%d" % i, "title": "Clip %d" % i, "channel": "Alba Ciencia", "channel_id": _A,
             "ts": ts, "duration": "12:0%d" % i, "views": 1200} for i, ts in enumerate(stamps)]
    d = _data(feed=rows, feed_channels=[{"id": _A, "name": "Alba Ciencia", "avatar": ""}], channels=[{"name": "Alba Ciencia", "id": _A}],
              feed_at=_NOW - 120, feed_stale=False,
              watch={"VIDEOAAAAA0": {"p": 300, "d": 720, "w": 0}, "VIDEOAAAAA1": {"p": 720, "d": 720, "w": _NOW}},
              related_channels=[{"id": _R, "name": "Rel R", "avatar": "", "by": ["Alba Ciencia"]}],
              related_feed=[{"videoId": "RELATEDAAA1", "title": "Rel clip", "channel": "Rel R", "channel_id": _R, "ts": _NOW - 500}])
    d.update(over)
    return d


def test_home_is_days_of_his_uploads_with_what_he_watched_on_each_picture(phone):
    _mount(phone, _feed_data())
    got = phone.evaluate("""() => ({heads: [...document.querySelectorAll('.hb-yt-home .hb-yt-dayh')].map(h => h.textContent),
        items: [...document.querySelectorAll('.hb-yt-home .hb-yt-item')].map(it => ({
            bar: (it.querySelector('.hb-yt-wfill') || {style: {}}).style.width || '', seen: it.classList.contains('hb-yt-watched'),
            badge: !!it.querySelector('.hb-yt-wbadge')})),
        sw: document.querySelector('.hb-yt-switch').getAttribute('aria-checked'), tabs: [...document.querySelectorAll('.hb-yt-tab')].map(t => t.dataset.tab),
        chips: [...document.querySelectorAll('.hb-yt-home .hb-yt-hchip')].map(c => [c.dataset.tab, c.classList.contains('on')])})""")
    assert got["heads"][:2] == ["Hoy", "Ayer"] and len(got["heads"]) == 3, got
    assert got["items"][0] == {"bar": "41.7%", "seen": False, "badge": False}, "half-watched: its bar, no badge"
    assert got["items"][1]["seen"] and got["items"][1]["badge"] and got["items"][1]["bar"] == "100%"
    assert not got["items"][2]["bar"], "never played: no bar"
    assert got["sw"] == "false" and got["tabs"] == ["inicio", "subs", "listas", "cola"]
    assert got["chips"] == [["inicio", True], ["parati", False]], "Home's two feeds are chips at its top (V2-952)"
    phone.tap(".hb-yt-switch")
    assert phone.evaluate("window.__calls") == [["set_preference", {"key": "hide_watched", "value": "on"}]]


def test_the_hide_watched_preference_keeps_the_pending_and_the_half_watched(phone):
    _mount(phone, _feed_data(prefs={"hide_watched": True}))
    ids = phone.eval_on_selector_all(".hb-yt-home .hb-yt-item .hb-yt-ititle", "els => els.map(e => e.textContent)")
    assert ids == ["Clip 0", "Clip 2"], "the watched one is hidden, the half-watched stays"


def test_for_you_offers_the_related_channel_and_its_uploads(phone):
    _mount(phone, _feed_data())
    phone.tap(".hb-yt-hchip[data-tab=parati]")              # Para ti is a chip inside Home (V2-952)
    phone.tap(".hb-yt-suggestions summary")
    txt = phone.inner_text(".hb-yt-home")
    assert "Rel R" in txt and "Rel clip" in txt and "Clip 0" not in txt, txt
    phone.tap(".hb-yt-relfollow")
    assert phone.evaluate("window.__calls")[-1] == ["follow_channel", {"channel": "Rel R", "channel_id": _R}]


def test_history_clears_only_on_a_second_tap(phone):
    _mount(phone, _feed_data(history=[{"videoId": "VIDEOAAAAA0", "title": "Clip 0", "channel": "Alba Ciencia", "played_at": _NOW - 60}]))
    phone.evaluate("() => document.getElementById('w')._hbYtSelectTab('historial')")   # its face, under the Cola icon
    phone.tap(".hb-yt-hclear")
    assert ["clear_history", {}] not in phone.evaluate("window.__calls"), "one tap only asks"
    assert phone.inner_text(".hb-yt-hclear") == "Toca otra vez para borrarlo"
    phone.tap(".hb-yt-hclear")
    assert phone.evaluate("window.__calls")[-1] == ["clear_history", {}]


def test_a_stale_feed_asks_for_its_own_refresh(phone):
    _mount(phone, _feed_data(feed_stale=True))
    assert ["refresh_feed", {}] in phone.evaluate("window.__calls"), "he never has to ask for the feed"


def test_a_half_watched_video_resumes_where_he_left_it_and_a_watched_one_starts_over(phone):
    _mount(phone, _feed_data(videoId="VIDEOAAAAA0", title="Clip 0", paused=False))
    assert "&start=300" in phone.get_attribute(".hb-yt-frame iframe", "src")
    _mount(phone, _feed_data(videoId="VIDEOAAAAA1", title="Clip 1", paused=False))
    assert "start=" not in phone.get_attribute(".hb-yt-frame iframe", "src")


def test_a_late_upload_reads_its_own_day_and_its_meta_never_contradicts_the_head(phone):
    """Yesterday at 23:30 under «Ayer» says its clock time, never «1 hour ago» (the Advisor's round-1 finding: the head
    and the age came from the same instant but were cut differently); the time comes before the views."""
    import datetime
    midnight = datetime.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    late = int((midnight - datetime.timedelta(minutes=30)).timestamp())
    rows = [{"videoId": "LATEAAAAAA1", "title": "Late", "channel": "Alba Ciencia", "channel_id": _A, "ts": late, "views": 1200}]
    _mount(phone, _feed_data(feed=rows))
    got = phone.evaluate("""() => ({head: document.querySelector('.hb-yt-dayh').textContent,
        meta: document.querySelector('.hb-yt-imeta').textContent})""")
    assert got["head"] == "Ayer" and got["meta"].split(" · ")[:2] == ["Alba Ciencia", "11:30 PM"], got   # the ctx speaks English


def test_a_wide_card_counts_calendar_days_under_its_week_head(_browser):
    """Thirty hours ago but two calendar days back is «2 days ago» under «This week», never «yesterday»."""
    import datetime
    midnight = datetime.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    ts = int((midnight - datetime.timedelta(days=1, hours=1)).timestamp())          # the day before yesterday, 23:00
    page = _open(_browser, phone=False)
    _mount(page, _feed_data(feed=[{"videoId": "WIDEAAAAAA1", "title": "W", "channel": "Alba Ciencia", "channel_id": _A, "ts": ts}]), desk=True)
    got = page.evaluate("() => [document.querySelector('.hb-yt-dayh').textContent, document.querySelector('.hb-yt-imeta').textContent]")
    page.context.close()
    assert got[0] == "Esta semana" and "2 days ago" in got[1], got


def test_the_voice_filter_is_clearable_without_a_channel_wall(phone, db):
    hf.rebuild(db)
    assert hf.apply("filter_feed", {"channel_id": _B}, db)["feed_channel"] == _B
    assert hf.apply("filter_feed", {"channel_id": "UCnotfollowed000000000000"}, db)["feed_channel"] == "", "only his own"
    _mount(phone, _feed_data())
    assert phone.locator(".hb-yt-chpick").count() == 0
    _mount(phone, _feed_data(feed_channel=_A, feed=[dict(r, channel_id=_B) if r["title"] == "Clip 2" else r
                                                    for r in _feed_data()["feed"]]))
    titles = phone.eval_on_selector_all(".hb-yt-home .hb-yt-ititle", "els => els.map(e => e.textContent)")
    assert titles == ["Clip 0", "Clip 1"], titles


def test_account_rows_merge_by_id_and_unfollow_survives_refresh(db, monkeypatch):
    from widgets import store
    db["account_channels"] = [{"id": _A, "name": "Alias"}, {"id": _R, "name": "Remote"}]
    hf.rebuild(db)
    store.save(yt.WID, db)
    monkeypatch.setattr(_ch, "find", lambda _: pytest.fail("known channel"))
    assert [c["id"] for c in yt.view_data()["channel_cards"]] == [_A, _B, _R]
    assert yt.apply_action("open_channel", {"channel": "Remote", "channel_id": _R})["id"] == _R
    for cid, name in [(_R, "Remote"), (_A, "Alba Ciencia")]:
        assert yt.apply_action("unfollow_channel", {"channel": name, "channel_id": cid})["ok"]
        saved = yt._load()
        assert saved["account_channels"] == db["account_channels"]
        assert cid not in [c["id"] for c in hf._subs(saved)]
        assert yt.apply_action("follow_channel", {"channel": name, "channel_id": cid})["ok"]
        assert [c["id"] for c in yt.view_data()["channel_cards"]].count(cid) == 1


def test_playing_a_feed_row_keeps_details_across_queue_and_history(db, monkeypatch):
    from widgets import store
    item = _feed_data()["feed"][0]
    db["feed"] = [item]
    store.save(yt.WID, db)
    monkeypatch.setattr(yt, "_oembed_title", lambda _: pytest.fail("known video"))
    for action in ("load", "add"):
        assert yt.apply_action(action, {"videoId": item["videoId"]})["ok"]
    d = yt.view_data()
    for row in (d, d["history"][0], d["list"][0]):
        for key in ("channel_id", "views", "ts", "duration", "title", "channel"):
            assert row[key] == item[key]


def test_progress_reuses_rows_and_insertions_keep_the_visible_video(phone):
    rows = [dict(_feed_data()["feed"][0], videoId="VID%08d" % i) for i in range(14)]
    _mount(phone, _feed_data(feed=rows))
    result = phone.evaluate("""async () => {
        const {render} = await import('/widgets/youtube/widget.js');
        const root = document.querySelector('#w'), body = root.querySelector('.hb-yt-body');
        const d = root._hbYtData, item = () => root.querySelector('.hb-yt-home [data-video="VID00000005"]');
        const row = item(), pic = row.querySelector('.hb-yt-ithumb');
        body.scrollTop = row.offsetTop - body.offsetTop + 40;
        const top = row.getBoundingClientRect().top;
        render(root, {...d, watch: {VID00000005: {p: 40, d: 60}}}, window.__ctx);
        const same = row === item(), width = pic.offsetWidth / row.offsetWidth;
        render(root, {...d, feed: [{...d.feed[0], videoId: 'NEW00000000'}, ...d.feed]}, window.__ctx);
        const after = item().getBoundingClientRect().top;
        root._hbYtSelectTab('cola'); root._hbYtSelectTab('inicio');
        return {same, width, top, after, back: item().getBoundingClientRect().top,
                overflow: body.scrollWidth - body.clientWidth};
    }""")
    assert result["same"] and result["width"] > 0.99 and result["overflow"] == 0, result
    assert abs(result["top"] - result["after"]) < 2 and abs(result["top"] - result["back"]) < 2, result


@pytest.mark.parametrize("width", [320, 393, 430])
def test_each_phone_destination_fits_and_the_player_names_the_channel(phone, width):
    phone.set_viewport_size({"width": width, "height": 780})
    d = _feed_data()
    first = d["feed"][0]
    d.update(first, author="Author", title="A complete title " * 7, list=d["feed"],
             channel_cards=[{"id": _A, "name": "Alba Ciencia", "account": True, "tried": True}])
    _mount(phone, d)
    for tab in ("player", "inicio", "parati", "subs", "listas", "cola", "historial"):
        phone.evaluate("t => document.querySelector('#w')._hbYtSelectTab(t)", tab)
        if tab == "parati":
            phone.tap(".hb-yt-suggestions summary")
        overflow = phone.evaluate("""() => [...document.querySelectorAll('#w,.hb-yt-body,.hb-yt-nav,.hb-yt-mini,.hb-yt-relstrip,.hb-yt-tabs')]
            .filter(n => n.clientWidth && n.scrollWidth > n.clientWidth + 1).map(n => [n.className,n.scrollWidth,n.clientWidth])""")
        assert not overflow, (tab, overflow)
        if tab == "player":
            assert "Author" in phone.inner_text(".hb-yt-msub")
            assert "1200" in phone.inner_text(".hb-yt-msub")
            assert phone.locator(".hb-yt-follow.on").count() >= 1
    phone.evaluate("document.querySelector('#w')._hbYtSelectTab('player')")
    phone.tap(".hb-yt-meta")
    assert ["open_channel", {"channel": "Alba Ciencia", "channel_id": _A, "hl": "en"}] in phone.evaluate("window.__calls")


def test_voice_reads_the_same_subscription_count_and_visible_video_order(db):
    from widgets.youtube import tab_answer
    db["account_channels"] = [{"id": _A, "name": "Alias"}, {"id": _R, "name": "Remote"}]
    assert tab_answer.result(db, "subs")["total"] == 3
    d = _feed_data(prefs={"hide_watched": True}, search_results=[{"videoId": "SEARCH00001", "title": "Result"}])
    refs = tab_answer.on_screen(d, "feed")
    assert [r["label"] for r in refs if r.get("no")] == ["Clip 0", "Clip 2"]
    assert tab_answer.on_screen(d, "parati")[0]["label"] == d["related_feed"][0]["title"]


def test_manual_sync_reads_the_account_and_keeps_hidden_subscriptions_local(db, monkeypatch):
    from types import SimpleNamespace
    from widgets import store
    from widgets.youtube import account
    db.update(platforms=[{"id": "youtube", "connected": True}], channels=[], account_channels_at=_NOW)
    store.save(yt.WID, db)
    remote = {"ok": True, "channels": [{"channel_id": _A, "channel": "Alba Ciencia"}]}
    monkeypatch.setattr(account, "_svc", lambda: SimpleNamespace(subscriptions=lambda provider: remote))
    assert yt.apply_action("sync_channels", {"force": True})["ok"]
    assert yt.view_data()["channel_cards"][0]["id"] == _A
    assert yt.apply_action("unfollow_channel", {"channel": "Alba Ciencia"})["ok"]
    assert yt.apply_action("sync_channels", {"force": True})["ok"]
    view = yt.view_data()
    assert not view["channel_cards"] and not view["feed"]
    assert "hidden_subscriptions" not in view and "account_channels" not in view
