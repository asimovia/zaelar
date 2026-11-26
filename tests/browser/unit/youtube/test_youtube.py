#
# test_youtube.py — V2-057: the widget returns a VERIFIABLE result (sort by date + channel/date).
# Run: .venv/bin/pytest tests/browser/unit/youtube/test_youtube.py
#
import io
import urllib.request

from widgets.youtube import data as yt

# Realistic fragment of the videoRenderer from a YouTube search (the field order that we parse).
_HTML = (
    '{"videoRenderer":{"videoId":"6V2lKeUE8YA",'
    '"title":{"runs":[{"text":"Las 4 claves de la semana"}]},'
    '"longBylineText":{"runs":[{"text":"Jos\\u00e9 Luis C\\u00e1rpatos"}]},'
    '"publishedTimeText":{"simpleText":"hace 2 d\\u00edas"}}}'
)


def _fake_urlopen(seen):
    def _u(req, timeout=6):
        seen.append(req.full_url)
        return io.BytesIO(_HTML.encode("utf-8"))
    return _u


def test_search_extracts_channel_and_published(monkeypatch):
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(seen))
    r = yt._search_id("el último vídeo de José Luis Cárpatos", latest=True)   # the call's `order: latest`
    assert r["videoId"] == "6V2lKeUE8YA"
    assert r["channel"] == "José Luis Cárpatos"
    assert r["published"] == "hace 2 días"      # ← the VERIFIABLE data (it is from 2 days ago, not a month ago)
    assert r["latest"] is True
    assert "sp=CAI%3D" in seen[0]               # order: latest → sort by upload date


def test_search_relevance_when_not_latest(monkeypatch):
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(seen))
    r = yt._search_id("Despacito")
    assert r["latest"] is False
    assert "sp=CAI%3D" not in seen[0]           # no order → normal sort by relevance


def test_no_word_of_the_query_asks_for_the_latest(monkeypatch):
    """V2-950 L1 (point 3): «el de hoy» was missing from a word list and played a six-day-old video. The order is
    the call's declared `order` field, filled by the model; the query's words decide nothing."""
    seen = []
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen(seen))
    assert yt._search_id("el último vídeo de José Luis Cárpatos")["latest"] is False
    assert "sp=CAI%3D" not in seen[0]
    assert yt._wants_latest({"order": "latest"}) and not yt._wants_latest({"query": "the latest one"})


def test_load_stores_verifiable_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen([]))
    from widgets import store
    # The global is called `DATA_DIR`; this used to say `_DATA_DIR` with `raising=False`, so monkeypatch CREATED a
    # new attribute and the isolation isolated nothing: this test had been writing to the operator's REAL store
    # (`widgets/_data/youtube/state.json`), overwriting the video loaded on each suite run. It was discovered on
    # 2026-08-13 because the global switch (V2-092) made the effect visible: the suite left the operator's widget
    # in «playing» with the agent stopped. Same approach as the rest of the suite (see test_rehydrate.py).
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    out = yt.apply_action("load", {"query": "el último de Cárpatos", "order": "latest"})
    assert out["ok"] is True
    db = yt._load()
    assert db["channel"] == "José Luis Cárpatos"
    assert db["published"] == "hace 2 días"
    assert db["latest"] is True


# ── V2-590: captions are a DECLARED capability, not a narrated refusal ───────────────────────────────────
# Measured live (session 0e3a42d6, 2026-09-05): «Quita los subtítulos» → «solo puedes quitarlos tú desde el
# reproductor, botón CC». The widget had no captions action, and an undeclared capability is one the model
# narrates (V2-540). The server stores the choice; the player applies it via the IFrame API modules.

def test_captions_on_off_store_the_choice_and_bump_the_command(monkeypatch, tmp_path):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    r = yt.apply_action("captions_on", {})
    assert r["ok"] and r["cmd"] == "captions_on"
    assert yt._load()["captions"] is True
    seq1 = yt._load()["cmd_seq"]
    r = yt.apply_action("captions_off", {})
    assert r["ok"] and yt._load()["captions"] is False
    assert yt._load()["cmd_seq"] == seq1 + 1, "cmd_seq must advance or the player never applies the toggle"



def test_the_order_field_reaches_the_turn_that_composes_the_call():
    """Measured in a sandbox (ES and EN): «put on the latest from X» went out as `search`/`load` with the words in
    `query` and never `order`. The conversation manager reads a card through the index line (its mission and its
    action names) and only reads hints and keys when it opens the card (`read_widget`): the field is named in the
    mission the index carries, and in the hint of every action that takes it."""
    from widgets import brief, runtime
    acts = runtime.get("youtube")["actions"]
    takes = sorted(n for n, s in acts.items() if "order" in ((s or {}).get("payload") or {}) and not s.get("internal"))
    assert takes == ["add", "load", "queue_search", "search"], takes
    line = next(l for l in brief.index() if l.startswith("youtube "))
    assert "order=latest" in line.split(" · actions:")[0], line[:120]
    for name in takes:
        assert "order" in acts[name]["hint"], f"{name}: its hint does not name `order`"
