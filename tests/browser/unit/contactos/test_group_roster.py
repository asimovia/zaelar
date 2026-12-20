"""Only a complete enumeration of the stored roster supports a headcount."""
import pytest

from widgets import store
from widgets.contactos import data, digest, imports


@pytest.fixture
def directory(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    return data.load_db()


def _read(db, members, **extra):
    row = {"name": "Example", "externalIds": {"telegram": "group"}, "members": members, **extra}
    imports.merge_groups(db, [row], source="telegram")
    store.save("contactos", db)
    return next(c for c in db["contacts"] if c["kind"] == "group")


A = {"name": "One", "externalIds": {"telegram": "1"}}
B = {"name": "Two", "externalIds": {"telegram": "2"}}


@pytest.mark.parametrize("members", [[], [A]])
def test_incomplete_is_never_an_exact_count(directory, members):
    group = _read(directory, members, membersKnown=False)
    assert group["membersKnown"] is False
    result = data.apply_action("show_contact_members", {"contactId": group["id"]})["result"]
    assert result["membersKnown"] is False
    assert data.view_data()["circles"][0]["members"] is None
    assert "miembros" in digest.prompt_digest() and f"{len(members)} miembros" not in digest.prompt_digest()
    assert digest._build_ref_index()[0]["hint"] == "telegram"


def test_an_unmarked_refresh_cannot_promote_a_partial_roster(directory):
    imports.merge_contacts(directory, [A], source="telegram")
    group = _read(directory, [A], membersKnown=False)
    _read(directory, [A])
    result = data.apply_action("show_contact_members", {"contactId": group["id"]})["result"]
    assert [row["name"] for row in result["members"]] == ["One"]
    assert result["membersKnown"] is False
    _read(directory, [A], membersKnown=True)
    assert data.apply_action("show_contact_members", {"contactId": group["id"]})["result"]["membersKnown"] is True


def test_a_retained_union_is_not_a_snapshot(directory):
    group = _read(directory, [A], membersKnown=True)
    assert group["membersKnown"] is True
    _read(directory, [], membersKnown=False)
    assert group["membersKnown"] is False and len(group["members"]) == 1
    _read(directory, [B], membersKnown=True)
    assert len(group["members"]) == 2 and group["membersKnown"] is False
    _read(directory, [A, B], membersKnown=True)
    assert group["membersKnown"] is True and data.view_data()["circles"][0]["members"] == 2
    # A complete source may contain people hidden from this directory.
    result = data.apply_action("show_contact_members", {"contactId": group["id"]})["result"]
    assert result["members"] == [] and result["membersKnown"] is False


def test_only_confirmed_empty_means_zero(directory):
    group = _read(directory, [], membersKnown=True)
    assert data.view_data()["circles"][0]["members"] == 0
    assert "0 miembros" in digest.prompt_digest()
    _read(directory, [{}], membersKnown=True)
    assert group["membersKnown"] is False


def test_legacy_rows_and_channels(directory):
    group = _read(directory, [A])
    assert group["membersKnown"] is True
    group.pop("membersKnown")
    store.save("contactos", directory)
    assert data.view_data()["circles"][0]["members"] == 1
    group.update(subtype="channel", members=[])
    store.save("contactos", directory)
    assert data.view_data()["circles"][0]["members"] is None


def test_online_is_not_the_roster(monkeypatch):
    from types import SimpleNamespace
    from connectors import meshkore
    from widgets.contactos import sources

    cluster = {"name": "Example", "cluster_id": "cluster", "online": ["Agent"]}
    monkeypatch.setattr(meshkore, "get_manager", lambda: SimpleNamespace(clusters=lambda: [dict(cluster, cluster_id=""), cluster]))
    group, = sources._meshkore_payload()["groups"]
    assert group["members"] and group["membersKnown"] is False


def test_v5_imported_rosters_lose_only_their_unsupported_certainty(tmp_path, monkeypatch):
    from copy import deepcopy
    from widgets.contactos import groups, sources

    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sources, "import_in_background", lambda *a, **kw: pytest.fail("unexpected refresh"))
    prior = {"_v": 5, "next_id": 7, "contacts": [
        {"id": "c1", "kind": "person", "name": "One", "source": "telegram"},
        {"id": "c2", "kind": "group", "name": "Chat", "source": "telegram", "members": ["c1"], "membersKnown": True},
        {"id": "c3", "kind": "group", "name": "Empty", "source": "whatsapp", "members": [], "membersKnown": True},
        {"id": "c4", "kind": "group", "name": "Online", "source": "meshkore", "members": ["c1"]},
        {"id": "c5", "kind": "group", "name": "Local", "members": ["c1"], "membersKnown": True},
        {"id": "c6", "kind": "group", "name": "Partial", "source": "telegram", "members": [], "membersKnown": False},
    ]}
    groups.sync(prior)
    store.save("contactos", prior)
    expected = deepcopy(prior)
    expected["_v"] = 6
    for row in expected["contacts"][1:4]:
        row["membersKnown"] = False
    current = data.load_db()
    assert current == expected
    assert store.load("contactos") == prior
    current["contacts"][1]["membersKnown"] = True
    store.save("contactos", current)
    assert data.load_db() == current


@pytest.mark.parametrize("hide", [False, True])
def test_bounded_receipt_keeps_the_total_distinct_from_the_sample(directory, hide):
    from nucleo.conversation_host import acts_widget

    people = [{"name": f"Visitor {i}", "externalIds": {"telegram": str(i)}} for i in range(12)]
    imports.merge_contacts(directory, people, source="telegram")
    group = _read(directory, people, membersKnown=True)
    if hide:
        directory["contacts"][0].update(hidden=True, name="Withheld")
        store.save("contactos", directory)
    answer = data.apply_action("show_contact_members", {"contactId": group["id"]})
    receipt = acts_widget.receipt("contactos", answer, True)
    assert "Withheld" not in str(receipt)
    result = receipt["result"]
    assert result["membersKnown"] is (not hide)
    assert result["memberCount"] == (None if hide else 12)
    assert result["members"][-1] == acts_widget.CUT
    assert len(result["members"]) < len(people)


def test_a_short_receipt_does_not_expose_the_hidden_shelf(directory):
    from nucleo.conversation_host import acts_widget

    imports.merge_contacts(directory, [A], source="telegram")
    directory["contacts"][0].update(hidden=True, name="Withheld")
    group = _read(directory, [A], membersKnown=False)
    answer = data.apply_action("show_contact_members", {"contactId": group["id"]})
    receipt = acts_widget.receipt("contactos", answer, True)
    assert "Withheld" not in str(answer) and "Withheld" not in str(receipt)
    assert receipt["result"]["members"] == [] and receipt["result"]["memberCount"] is None


def test_removal_and_restore_cannot_certify_a_remote_roster(directory):
    imports.merge_contacts(directory, [A], source="telegram")
    group = _read(directory, [A], membersKnown=True)
    mid = group["members"][0]
    directory["contacts"].append({"id": "local", "name": "Local", "kind": "group", "members": [mid]})
    store.save("contactos", directory)
    assert data.apply_action("remove_contact", {"contactId": mid})["ok"]
    counts = {c["id"]: c["members"] for c in data.view_data()["circles"]}
    assert counts == {group["id"]: None, "local": 0}
    assert data.apply_action("restore_contact", {})["ok"]
    assert data._find(data.load_db(), group["id"])["membersKnown"] is False


def test_fold_and_split_each_require_a_fresh_roster(directory, monkeypatch):
    from widgets.contactos import fusion

    monkeypatch.setattr(fusion, "_move_rules", lambda *args: 0)
    imports.merge_contacts(directory, [A, B], source="telegram")
    group = _read(directory, [A, B], membersKnown=True)
    first, second = directory["contacts"][:2]
    fusion.fold(directory, first, second)
    assert group["members"] == [first["id"]] and group["membersKnown"] is False
    _read(directory, [A], membersKnown=True)
    assert group["membersKnown"] is True
    assert fusion.split(directory, second["id"])
    assert group["membersKnown"] is False


def test_a_restored_group_has_only_a_historical_roster(directory):
    group = _read(directory, [A], membersKnown=True)
    assert data.apply_action("remove_contact", {"contactId": group["id"]})["ok"]
    assert data.apply_action("restore_contact", {})["ok"]
    restored = data._find(data.load_db(), group["id"])
    assert restored["members"] == group["members"] and restored["membersKnown"] is False


@pytest.mark.parametrize("first_source", ["whatsapp", "telegram"])
def test_a_group_name_never_identifies_a_roster(directory, first_source):
    first = {"name": "Team", "externalIds": {first_source: "first"}, "members": [], "membersKnown": False}
    second = {"name": "Team", "externalIds": {"telegram": "second"}, "members": [A], "membersKnown": True}
    imports.merge_groups(directory, [first], source=first_source)
    imports.merge_groups(directory, [second, dict(second, name="Renamed")], source="telegram")
    groups = [c for c in directory["contacts"] if c.get("kind") == "group"]
    assert len(groups) == 2
    assert groups[0]["members"] == [] and groups[0]["membersKnown"] is False
    assert len(groups[1]["members"]) == 1 and groups[1]["membersKnown"] is True


def test_a_person_named_after_a_group_never_refreshes_that_group(directory):
    group = _read(directory, [], membersKnown=False)
    person = {"name": group["name"], "externalIds": {"telegram": "person"}}
    imports.merge_contacts(directory, [person], source="telegram")
    assert [c["kind"] for c in directory["contacts"]] == ["group", "person"]


def test_an_unidentified_group_cannot_claim_a_roster(directory):
    group = _read(directory, [], membersKnown=False)
    for extra in ({}, {"externalIds": {"telegram": ""}}, {"externalIds": {"whatsapp": "foreign"}}):
        imports.merge_groups(directory, [{"name": "Example", "members": [A], "membersKnown": True, **extra}],
                             source="telegram")
    assert directory["contacts"] == [group]
    assert group["members"] == [] and group["membersKnown"] is False


@pytest.mark.parametrize("conflict", [{"externalIds": {"telegram": "group", "whatsapp": "other"}},
                                     {"channels": [{"platform": "telegram", "chatId": "other"}]}])
def test_an_ambiguous_historical_row_keeps_its_data_without_certifying_it(directory, conflict):
    old = _read(directory, [], membersKnown=False)
    old.update(conflict)
    _read(directory, [A], membersKnown=True)
    _read(directory, [A], membersKnown=True)
    assert old["membersKnown"] is False and old["members"] == []
    groups = [c for c in directory["contacts"] if c.get("kind") == "group"]
    assert len(groups) == 2 and groups[1]["membersKnown"] is True


def test_duplicate_owners_cannot_confirm_either_roster(directory):
    group = _read(directory, [], membersKnown=True)
    twin = dict(group, id="c99", name="Another")
    directory["contacts"].append(twin)
    _read(directory, [A], membersKnown=True)
    assert directory["contacts"] == [group, twin]
    assert all(c["membersKnown"] is False and c["members"] == [] for c in (group, twin))


def test_a_chat_id_alone_supports_rename_without_using_the_name(directory):
    group = {"name": "First", "channels": [{"platform": "whatsapp", "chatId": "123@g.us"}],
             "membersKnown": False, "members": []}
    imports.merge_groups(directory, [group, dict(group, name="Second")], source="whatsapp")
    assert len(directory["contacts"]) == 1
    assert directory["contacts"][0]["channels"][0]["chatId"] == "123@g.us"
