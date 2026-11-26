"""A contact the platform refuses is not marked as sent: only what it confirmed, row by row, is (V2-950 L3).

`gcontacts._sync` stamped EVERY pushed row `pushedAt` and emptied `pendingDeletes` as soon as the push answered
`ok`, although a partial push is the normal case (`service.push` counts `failed` and keeps going). A row Google
refused then looked sent and was never offered again; a deletion it did not do was forgotten and the next full read
brought the person back. The push now says which rows landed (`landed`, positions in the rows it was given) and which
deletions are left (`left`), and the sync marks only those. The people here are invented; the network is faked at
the Google People boundary and the store is a temp dir.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import connectors.contacts.service as svc


@pytest.fixture()
def google(monkeypatch):
    """A two-way connection whose Google refuses the row named «Refused» and the deletion of people/8."""
    monkeypatch.setattr(svc, "can_write", lambda provider_id="google-contacts", **kw: True)
    monkeypatch.setattr(svc._pv, "get", lambda pid: SimpleNamespace(id=pid))
    monkeypatch.setattr(svc, "_api", lambda p: "https://people.invalid")
    monkeypatch.setattr(svc._oauth, "access_token", lambda pid: "tok")
    monkeypatch.setattr(svc._gp, "update_person", lambda client, api, tok, gid, c: (
        {"ok": False, "status": 400} if c.get("name") == "Refused" else {"ok": True}))
    monkeypatch.setattr(svc._gp, "create_person", lambda client, api, tok, c: {
        "ok": True, "person": {"resourceName": "people/new"}})
    monkeypatch.setattr(svc._gp, "delete_person", lambda client, api, tok, gid: {"ok": gid != "people/8"})
    monkeypatch.setattr(svc, "fetch", lambda provider_id="google-contacts", **kw: {"ok": True, "contacts": []})


def _rows():
    return [{"id": "c1", "name": "Taken Person", "googleId": "people/1", "touchedAt": 10.0},
            {"id": "c2", "name": "Refused", "googleId": "people/2", "touchedAt": 10.0},
            {"id": "c3", "name": "New Person", "touchedAt": 10.0}]


def test_the_push_says_which_rows_and_deletions_landed(google):
    res = svc.push(_rows(), "google-contacts", gone=["people/9", "people/8"])
    assert res["ok"] is True and res["failed"] == 2
    assert res["landed"] == [0, 2] and res["left"] == ["people/8"], res


def test_a_refused_row_is_offered_again_and_a_refused_deletion_stays_queued(google):
    from widgets.contactos import gcontacts
    db = {"contacts": _rows(), "sync": {"pendingDeletes": ["people/9", "people/8"]}}
    out = gcontacts.sync(db, merge=lambda db, rows: {}, since=0.0)
    assert out["ok"] is True and out["failed"] == 2
    by = {c["id"]: c for c in db["contacts"]}
    assert by["c1"].get("pushedAt") and by["c3"].get("pushedAt"), "what Google took is marked"
    assert not by["c2"].get("pushedAt"), "the row Google refused was marked as sent"
    assert db["sync"]["pendingDeletes"] == ["people/8"], "the deletion Google did not do was forgotten"
    again = [c["id"] for c in db["contacts"] if gcontacts._is_ours(c, 0.0)]
    assert again == ["c2"], f"the next pass must offer the refused row, and only it: {again}"
