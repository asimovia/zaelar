"""The question names its facts (node 2.1888, V2-950 P5b; tests 27, 27b–27e).

What an act will do is what its question says: built in ONE place (`confirm_gate.own_question`, every door: the turn's
gate and a task's exit door) from the facts the act already DECLARES — its selector (`ref`), its `slots` (to whom, by
which channel, with which text), how much (`{n}`) and when — in its own sentence (`confirm_q`, ES and EN). A fact the
call carries that cannot be named is no question: «which?» with the candidates, and no row (D-b). No description is
read aloud in a question's place. The row keeps the item its question named, so his yes acts on THAT one.

  · 27  — for every `confirm` / `fans_out` / `slots` action, ES and EN: every declared fact the call carries is in it;
  · 27b — a selector that resolves to nothing: no row, the receipt is `asks: which` with candidates;
  · 27c — every `confirm` / `fans_out` action declares its sentence in both languages, and `_from_desc` is gone;
  · 27d — a trash named by its number: a mail that arrives before his yes does not move what his yes deletes;
  · 27e — the three selectors declared in this batch name their real item by its name.

Disarms: a slot or a `ref` without its blank → red (27); the question with «“”» → red (27b); a `confirm_q` taken out →
red (27c); the call kept by its raw number → red (27d).
"""
from __future__ import annotations

import json
import pathlib

import pytest

from nucleo.cli import worker_api  # noqa: F401 — the package first: its answer module imports it back
from nucleo.conversation_host import acts_widget
from nucleo.request import consent_ask
from widgets import confirm_gate, refs

ENGINE = pathlib.Path(__file__).resolve().parents[4]
SPECS = {(p.parent.name, name): spec for p in ENGINE.glob("widgets/*/manifest.json")
         for name, spec in (json.loads(p.read_text("utf-8")).get("actions") or {}).items() if isinstance(spec, dict)}
ASKED = sorted(k for k, s in SPECS.items() if s.get("confirm") is True or s.get("fans_out") is True)
FACTED = sorted(set(ASKED) | {k for k, s in SPECS.items() if s.get("slots")})
LANGS = ("es", "en")


@pytest.fixture(params=LANGS)
def lang(request, monkeypatch):
    from i18n import langs, runtime
    monkeypatch.setattr(langs, "current_language", lambda: langs.spec(request.param))
    monkeypatch.setattr(runtime, "active_code", lambda: request.param)     # the act's sentence in THAT language too
    return request.param


def _call(wid: str, action: str) -> tuple[dict, list[str]]:
    """A call carrying every fact its act declares, and the words each must leave in its question."""
    spec, p, want = SPECS[(wid, action)], {}, []
    field = refs.id_field_for_action(wid, action)
    if field and field != str(((spec.get("slots") or {}).get("recipient") or {}).get("key") or ""):
        p[field] = "w_item"           # a send whose ref IS its recipient (`reply` by messageId) names it by its person
        want.append("w_lbl_w_item")
    for role, slot in (spec.get("slots") or {}).items():
        key = str((slot or {}).get("key") or "")
        if role == "recipient" or (role == "channel" and "recipient" not in (spec.get("slots") or {})):
            want.append("w_Ana Lindqvist")
        if role == "recipient":
            p[key] = ["w_Ana Lindqvist"] if "members" in key else "w_Ana Lindqvist"
        elif role == "channel":
            p[key] = "whatsapp"
            want.append("WhatsApp")
        elif role == "text":
            p[key] = "w_see you at nine"
            want.append("w_see you at nine")
        elif role == "draft":
            p[key] = "w_draft"
            want.append("w_draft body")
    for k in (spec.get("payload") or {}):            # the act's other blanks, the call's own words
        p.setdefault(k, f"w_{k}") if "{" + k + "}" in str(spec.get("confirm_q") or "") else None
    return p, want


#: the blanks the gate fills itself; any other blank of a `confirm_q` the call does not carry is the card's own reading
GATE_BLANKS = {"item", "named", "says", "listed", "when", "n", "who", "channel", "text"}


def _own_blanks(wid: str, action: str, p: dict) -> dict:
    """The card's own facts (`confirm_values`: what a trim keeps, a ride's length…) as stand-ins, when its reading is
    controlled: the question is tested for the facts the CALL carries, the card's are tested beside the card."""
    from string import Formatter
    tpl = str(SPECS.get((wid, action), {}).get("confirm_q") or "")
    return {k: f"w_{k}" for _l, k, _s, _c in Formatter().parse(tpl) if k and k not in p and k not in GATE_BLANKS}


@pytest.fixture
def readers(monkeypatch):
    """The readers the facts come from, controlled: a label per item, a count, the card's reading of a draft."""
    from nucleo.workers import exit_risk
    monkeypatch.setattr(refs, "label_for", lambda wid, field, item: f"w_lbl_{item}" if str(item or "").strip() else "")
    monkeypatch.setattr(confirm_gate, "count", lambda *a: 4)
    monkeypatch.setattr(confirm_gate, "radius", lambda *a: {"n": 4, "names": ["w_a"], "kept": [], "span": ""})

    def _card(wid, action, p):
        slots = SPECS.get((wid, action), {}).get("slots") or {}
        own = (slots.get("recipient") or {}).get("from") == "card" or ("recipient" not in slots and
                                                                       exit_risk.family(wid, action, p) == "send")
        got = {"who": "w_Ana Lindqvist"} if own else {}             # whom the card reads it goes to
        return {**_own_blanks(wid, action, p), **got, **({"text": "w_draft body"} if "draft" in slots else {})}
    monkeypatch.setattr(exit_risk, "_card_values", _card)


@pytest.mark.parametrize("wid,action", FACTED, ids=[f"{w}.{a}" for w, a in FACTED])
def test_every_declared_fact_the_call_carries_is_in_its_question(lang, readers, wid, action):
    p, want = _call(wid, action)
    q = confirm_gate.own_question(wid, action, p)
    assert q, f"{wid}:{action} asks nothing for a call that names all its facts"
    missing = [w for w in want if w not in q]
    assert not missing, (wid, action, missing, q)
    assert q == confirm_gate._human_confirm_question(wid, action, p), "two doors, two questions"


@pytest.mark.parametrize("wid,action", [k for k in ASKED if refs.id_field_for_action(*k)],
                         ids=[f"{w}.{a}" for w, a in ASKED if refs.id_field_for_action(w, a)])
def test_a_selector_that_names_nothing_asks_which_and_opens_no_row(lang, wid, action):
    field = refs.id_field_for_action(wid, action)
    got = acts_widget._ask(wid, action, {field: "w_nothing_is_named_this"})
    assert got.status == "failed" and got.data.get("asks") == "which", got.data
    assert isinstance(got.data.get("candidates"), list) and "question" not in got.data, got.data
    assert not [a for a in worker_api.open_asks()
                if (consent_ask.open_for_widget(wid, action, {field: "w_nothing_is_named_this"}) or {})], "a row opened"


@pytest.mark.parametrize("wid,action", ASKED, ids=[f"{w}.{a}" for w, a in ASKED])
def test_every_asked_act_declares_its_sentence_in_both_languages(wid, action):
    assert str(SPECS[(wid, action)].get("confirm_q") or "").strip(), f"{wid}:{action} declares no question"
    for lg in LANGS:
        bundle = json.loads((ENGINE / f"i18n/genesis/{lg}/ui.json").read_text("utf-8"))
        assert str(bundle.get(f"widgets.{wid}.confirm.{action}") or "").strip(), (lg, wid, action)
    assert not hasattr(confirm_gate, "_from_desc"), "a tool's description read aloud as his question"


@pytest.fixture
def stores(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    return store


def _mail(i: int) -> dict:
    return {"platform": "email", "messageId": f"w_mid_{i}", "subject": f"w_subject {i}", "from": f"w{i}@example.org",
            "who": f"w_sender {i}", "ts": 1000 + i}


def test_his_yes_trashes_the_mail_its_question_named_whatever_arrives_meanwhile(lang, stores):
    from widgets.mensajeria import data as md
    from widgets.mensajeria.actions import fetch
    stores.save("mensajeria", {"items": [_mail(1), _mail(2)]})
    first = md._renumber(md.load_db()["items"])[0]
    got = acts_widget._ask("mensajeria", "trash", {"messageId": first["messageId"]})   # by its id (V2-965)
    assert got.status == "ok" and first["subject"] in str(got.data.get("asked")), got.data
    from nucleo.circuit import asker
    (row,) = [a for a in worker_api.open_asks() if (asker.artefact(a["task_id"]).get("retained") or {}).get("action") == "trash"]
    kept = dict((asker.artefact(row["task_id"]).get("retained") or {}).get("payload") or {})
    assert [i.rsplit("|", 1)[-1] for i in kept.get("messageIds") or []] == [first["messageId"]] and "n" not in kept, kept
    db = md.load_db()
    db["items"] = [_mail(9)] + db["items"]                          # a new mail arrives: the list renumbers
    stores.save("mensajeria", db)
    out = fetch._a_archive("trash", kept)                           # what his yes runs: the call the row kept
    left = [it["messageId"] for it in md.load_db()["items"]]
    assert out.get("ok") and first["messageId"] not in left and "w_mid_9" in left, (out, left)


def test_the_new_selectors_name_their_real_item(lang, stores):
    stores.save("musica", {"playlists": [{"id": "pl-1", "name": "w_Road trip", "tracks": [{"id": "t1"}, {"id": "t2"}]}]})
    q = confirm_gate.own_question("musica", "delete_playlist", {"playlist": "w_Road trip"})
    assert "w_Road trip" in q, q
    from widgets.youtube import data as yd
    db = yd._load()
    db["lists"] = [{"name": "w_Gym", "items": [{"videoId": "v1"}]}]
    stores.save("youtube", db)
    q = confirm_gate.own_question("youtube", "delete_list", {"name": "w_gym"})
    assert "w_Gym" in q, q
    stores.save("mensajeria", {"items": [_mail(1)]})
    q = confirm_gate.own_question("mensajeria", "trash", {"messageId": "w_mid_1"})
    assert "w_subject 1" in q, q


# ── the worker's door fails closed too: no on-behalf line with a hole, no row (Advisor, #391 blocker) ─────────────
def _worker():
    from types import SimpleNamespace
    return SimpleNamespace(task_id="t-p5b", uid="u-p5b", mandate={}, playbook_chosen="errand", heard=[], reading=None,
                           native_sid="", depth=0, kind="generic", goal="w_errand")


LEAVING = sorted(k for k in FACTED if __import__("widgets.effects", fromlist=["x"]).leaves(*k))


@pytest.mark.parametrize("wid,action", LEAVING, ids=[f"{w}.{a}" for w, a in LEAVING])
def test_a_leaving_act_that_names_nothing_is_refused_with_which_at_the_exit_door(lang, monkeypatch, wid, action):
    from i18n import langs
    from nucleo.workers import exit_gate, exit_risk
    from widgets import contract
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)          # it could run: only naming is missing
    monkeypatch.setattr(refs, "label_for", lambda *a: "")
    monkeypatch.setattr(exit_risk, "_card_values", lambda *a: {})
    monkeypatch.setattr(__import__("nucleo.on_his_behalf", fromlist=["x"]), "shown_who", lambda *a: "")
    monkeypatch.setattr(__import__("nucleo.on_his_behalf", fromlist=["x"]), "who_of", lambda *a: [])
    p, _want = _call(wid, action)
    p = {k: v for k, v in p.items() if k not in ((SPECS[(wid, action)].get("slots") or {}).get("recipient") or {}).get("key", "")}
    ex = exit_gate.leave(_worker(), "widget_data", {"widget_id": wid, "action": action, "payload": p})
    if ex is None or ex.released:
        pytest.skip("this call needs no question here")
    behalf = langs.spec(lang).worker_confirm_on_behalf.split("«")[0]
    assert not ex.question and ex.asks.get("asks") == "which" and ex.refused, (wid, action, ex)
    assert behalf not in (ex.question + ex.refused), "the on-behalf line with a hole"


@pytest.mark.parametrize("wid,action", [k for k in ASKED if refs.id_field_for_action(*k)],
                         ids=[f"{w}.{a}" for w, a in ASKED if refs.id_field_for_action(w, a)])
def test_a_workers_act_that_names_nothing_asks_which_and_opens_no_row(lang, monkeypatch, wid, action):
    import asyncio
    from nucleo.cli import worker_api as wa
    from widgets import contract
    monkeypatch.setattr(contract, "would_refuse", lambda *a, **k: None)
    asked = []
    monkeypatch.setattr(wa, "_register_ask", lambda rec, q, **kw: asked.append(q) or "c1")
    call = {"widget_id": wid, "action": action, "payload": {refs.id_field_for_action(wid, action): "w_nothing_is_named_this"}}
    got = asyncio.run(wa._one_act(_worker(), "widget_data", call))
    assert asked == [], ("a question with a hole, on a row", got, asked)      # refused, or it named nothing to ask
    if got.get("asks"):                                          # it reached its question: «which?», with candidates
        assert got["asks"] == "which" and isinstance(got.get("candidates"), list), got
