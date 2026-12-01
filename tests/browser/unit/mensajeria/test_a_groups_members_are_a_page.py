"""A group's members are a PAGE, searched on the server, with honest counts and a bounded store (V2-955 M5b).

The members face handed the whole list to the card and the first forty names to every prompt; a group of a thousand
was a thousand rows on screen, in the one JSON the card saves on every act, and forty strangers in the prompt. Now:
  · `open {tab: members, search?, more?}` answers ONE page of the rows held (the platform's declared `members.page`),
    searched by name, phone and handle, with how many the group has, how many match and how many are on screen;
  · the search and the pages asked are the screen's state: the box and the voice are the same act; an act that changes
    nothing writes nothing, and a search answers with the members face alone, never the whole card;
  · what is kept is bounded per chat and over all chats (the group answered longest ago goes first);
  · a member list is never written to the directory, the memory or the archive;
  · the brain reads the count, the admins and at most ten names of the page on screen.
Invented people only. Disarms (each seen red): `members_view` returning every row; `turn` always true; `_members.bound`
a no-op; `describe` joining every row.
"""
from __future__ import annotations

import time

import pytest

from connectors.messaging import store as msgstore
from connectors.messaging.store import members as kept
from widgets import store as wstore
from widgets.mensajeria import data, groups, inbox_read

FIRST = "Quinn Rowan Sasha Tavi Uma Vero Wren Xavi Yara Zoe Abel Bruna Caio Dara Enzo Fia Gael Hana Ivo Jana".split()
LAST = "Ferrer Vidal Soler Roca Pons Mora Serra Costa Font Riba".split()
WA, CID = "whatsapp", "1203@g.us"


@pytest.fixture(autouse=True)
def _isolated_store(tmp_path, monkeypatch):
    from nucleo import consent
    monkeypatch.setattr(wstore, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ZAELAR_WORKSPACE", str(tmp_path / "ws"))
    monkeypatch.setattr(kept, "_value", lambda key, default: {"members_kept_per_chat": 1500,
                                                              "members_kept_total": 3000}.get(key, default))
    consent._reset_for_tests()
    db = data.load_db()
    db.setdefault("platforms", {}).update(telegram={"status": "connected"}, whatsapp={"status": "connected"})
    wstore.save("mensajeria", db)
    yield
    consent._reset_for_tests()


def people(n: int, start: int = 0) -> list:
    rows = [{"id": f"{i}@lid", "phone": f"346{i:08d}", "name": f"{FIRST[i % 20]} {LAST[i % 10]} {i}",
             "admin": "owner" if i == 3 else ("admin" if i in (40, 700) else "")} for i in range(start, start + n)]
    return rows


def group(platform: str, cid: str, members: list, name: str = "Lighthouse trip", **info) -> None:
    msgstore.add_chats(platform, {"chats": [{"chatId": cid, "name": name, "kind": "group", "ts": time.time()}], "before": None})
    msgstore.add_chats(platform, {"chats": [{"chatId": cid, "kind": "group", "members": members}], "chatId": cid,
                                  **({"members": info} if info else {})})


def face(**payload) -> dict:
    return data.apply_action("open", {"tab": "members", **payload})


def test_a_thousand_members_are_one_page_with_its_count():
    group(WA, CID, people(1000))
    data.apply_action("open", {"platform": WA, "chatId": CID})
    face()
    g = data.view_data()["group"]
    assert len(g["members"]) == groups.page_size(WA) == 50 and g["members_total"] == 1000 and g["members_more"]
    assert [m["admin"] for m in g["members"][:3]] == ["owner", "admin", "admin"], "the owner, the admins, then by name"
    more = face(more=True)["group_members"]
    assert len(more["members"]) == 100 and more["members_total"] == 1000, "«Cargar más» adds a page, on the server"


def test_a_search_is_run_on_the_server_and_answers_with_the_members_face_alone():
    group(WA, CID, people(1000))
    data.apply_action("open", {"platform": WA, "chatId": CID})
    face()
    got = face(search="tavi roca")                   # accents and case aside; name, phone or handle
    assert set(got) == {"ok", "group_members"}, f"a keystroke's answer is the members slice, not the card: {sorted(got)}"
    hits = got["group_members"]
    assert hits["members_matched"] == len(hits["members"]) and hits["members"] and all(
        "Tavi Roca" in m["name"] for m in hits["members"]), hits["members"][:3]
    assert hits["members_total"] == 1000, "the group's size is still said beside what matches"
    assert face(search=people(1, 777)[0]["phone"])["group_members"]["members"][0]["name"].endswith(" 777")
    none = face(search="zzz nobody")["group_members"]
    assert none["members"] == [] and none["members_matched"] == 0 and none["members_state"] == "ready"
    assert len(face(search="")["group_members"]["members"]) == 50, "an empty search is the first page again"


def test_an_act_that_changes_nothing_writes_nothing_and_emits_nothing(monkeypatch):
    group(WA, CID, people(120))
    data.apply_action("open", {"platform": WA, "chatId": CID})
    face(search="vero")
    saves = []
    monkeypatch.setattr(wstore, "save", lambda *a, **k: saves.append(a) or a[1])
    again = face(search="vero")
    assert not saves and again["group_members"]["members_q"] == "vero", "the same search again: no write, no event"
    face(search="vera")
    assert len(saves) == 1, "a changed search is one write"


def test_what_the_store_keeps_is_bounded_per_chat_and_in_total(monkeypatch):
    monkeypatch.setattr(kept, "_value", lambda key, default: {"members_kept_per_chat": 300,
                                                              "members_kept_total": 700}.get(key, default))
    for i in range(4):
        group(WA, f"99{i}@g.us", people(1000), name=f"Group {i}")
    rows = data.load_db()["chat_index"][WA]["rows"]
    held = {cid: len(r.get("members") or []) for cid, r in rows.items()}
    assert max(held.values()) == 300, f"one group never keeps more than its bound: {held}"
    assert sum(held.values()) <= 700 and held["993@g.us"] == 300, f"over all groups too, the oldest going first: {held}"
    assert "membersAt" not in rows["990@g.us"], "a group that lost its rows is asked again when it is opened"


def test_five_large_groups_do_not_slow_an_unrelated_act():
    def timed() -> float:
        t0 = time.perf_counter()
        for _ in range(5):
            data.apply_action("open", {"tab": "chat"})
            data.view_data()
        return (time.perf_counter() - t0) / 5
    group(WA, CID, people(5))
    data.apply_action("open", {"platform": WA, "chatId": CID})
    before = timed()
    for i in range(5):
        group(WA, f"88{i}@g.us", people(1000), name=f"Large {i}")
    after = timed()
    assert after < max(0.05, before * 4), f"an unrelated act went from {before * 1000:.1f} ms to {after * 1000:.1f} ms"


def test_a_member_list_is_never_written_to_the_directory_the_memory_or_the_archive(tmp_path):
    from widgets.contactos import data as contacts
    before_contacts = len(contacts.load_db().get("contacts") or [])
    files_before = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()}
    group(WA, CID, people(1000))
    data.apply_action("open", {"platform": WA, "chatId": CID})
    face()
    face(search="quinn")
    inbox_read.read_query("¿quién está en el grupo?")
    assert len(contacts.load_db().get("contacts") or []) == before_contacts, "the directory learnt nobody"
    new = {p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()} - files_before
    leaked = [f for f in new if "mensajeria" not in f and "Quinn Ferrer" in (tmp_path / f).read_text(errors="ignore")]
    assert not leaked, f"a member's name was written outside the card's own store: {leaked}"


def test_the_brain_reads_the_count_the_admins_and_ten_names():
    group(WA, CID, people(1000))
    data.apply_action("open", {"platform": WA, "chatId": CID})
    face()
    said = groups.describe(data.view_data()["group"])
    assert "1000 miembros" in said and "en pantalla 50 de 1000" in said and "(admin)" in said
    assert sum(said.count(f" {n} ") + said.count(f" {n},") for n in LAST) <= groups.SAID + 1, said
    assert "search" in said, "and that a member can be searched"
    face(search="zzz nobody")
    assert "ninguno coincide" in groups.describe(data.view_data()["group"])


def test_a_group_whose_members_the_platform_hides_says_so_with_its_date():
    group("telegram", "-1009", [], hidden=True)
    data.apply_action("open", {"platform": "telegram", "chatId": "-1009"})
    g = face() and data.view_data()["group"]
    assert g["members_state"] == "hidden" and g["members_hidden_at"] and g["members"] == []
    assert "no deja ver" in groups.describe(g)


def test_a_platform_cap_is_said_with_its_number():
    group("telegram", "-1010", people(50), total=12400, cap=200)
    data.apply_action("open", {"platform": "telegram", "chatId": "-1010"})
    g = face() and data.view_data()["group"]
    assert g["members_total"] == 12400 and g["members_cap"] == 200 and "solo deja listar 200" in groups.describe(g)


# ── a platform that pages and searches on its side (its declared abilities, never its name) ────────────────────────

TG, TCID = "telegram", "-1009"


def _orders() -> list:
    return [o for o in data.load_db().get("pending_chats") or [] if o.get("members")]


def test_the_next_page_and_a_search_past_the_rows_held_are_asked_of_the_platform_once():
    group(TG, TCID, people(50), total=1240)
    data.apply_action("open", {"platform": TG, "chatId": TCID})
    first = face()["group_members"] if data.view_data()["group"]["tab"] == "members" else data.view_data()["group"]
    g = data.view_data()["group"]
    assert len(g["members"]) == 50 and g["members_total"] == 1240 and g["members_more"], first
    face(more=True)
    face(more=True)
    assert _orders() == [{"platform": TG, "chatId": TCID, "members": {"offset": 50}}], "the next page, asked once"
    assert data.view_data()["group"]["members_state"] == "loading"
    msgstore.add_chats(TG, {"chats": [{"chatId": TCID, "kind": "group", "members": people(50, 50)}], "chatId": TCID,
                            "members": {"offset": 50, "total": 1240}})
    assert len(data.view_data()["group"]["members"]) == 100, "the page it answered continues the rows held"
    face(search="Jana Riba 999")
    face(search="Jana Riba 999")
    assert _orders()[-1] == {"platform": TG, "chatId": TCID, "members": {"q": "Jana Riba 999"}} and len(_orders()) == 2
    msgstore.add_chats(TG, {"chats": [{"chatId": TCID, "kind": "group", "members": people(1, 999)}], "chatId": TCID,
                            "members": {"q": "Jana Riba 999"}})
    found = data.view_data()["group"]
    assert [m["name"] for m in found["members"]] == ["Jana Riba 999"] and found["members_total"] == 1240
    assert len(data.load_db()["chat_index"][TG]["rows"][TCID]["members"]) == 100, "what a search found is never mixed with the pages"


def test_a_platform_that_answers_its_whole_list_is_never_asked_for_more():
    group(WA, CID, people(1000))
    data.apply_action("open", {"platform": WA, "chatId": CID})
    face(more=True)
    face(search="yara")
    assert not _orders(), "the list is held whole: its pages and its search are cut here"


def test_the_code_names_no_platform():
    import inspect
    src = inspect.getsource(groups)
    code = "\n".join(ln.split("#")[0] for ln in src.splitlines())
    assert "telegram" not in code.lower() and "whatsapp" not in code.lower(), "what a platform does is its declared ability"


def test_his_try_again_asks_at_once():
    group(WA, CID, [])
    msgstore.add_chats(WA, {"chats": [], "chatId": CID, "error": "the bridge did not answer"})
    data.apply_action("open", {"platform": WA, "chatId": CID})
    face()
    assert data.view_data()["group"]["members_state"] == "failed"
    before = len([o for o in data.load_db().get("pending_chats") or [] if o.get("chatId")])
    face(retry=True)
    assert len([o for o in data.load_db().get("pending_chats") or [] if o.get("chatId")]) == before + 1
