"""A correction never overwrites another person's memory (INI-084, the oracle's `ambiguity-es-01` q001).

The distiller may name, in `supersedes`, a recent pill the turn corrects (V2-565). It proposes the id; nothing
checked WHOSE the two facts are. Measured in the reduced baseline: «a la de la grapadora» (Nora Vega) superseded a fact
about Nora Lago — a real loss, read by nobody afterwards. Now the single write chokepoint
(`memory/writer/ops._apply_correction_supersedes`) reads the contact each pill is stamped with (`meta.contact_id`,
written by a door — `contacts.link_fact` → `directory.resolve`, one row or none) and refuses a correction across two
contacts: both stay valid. The same contact supersedes as before.

The refusal is not only a log line: it stays as data on the survivor (`meta.correction_refused`: which row wanted
to correct which, and whose each is) and is emitted, so the step that settles it later and the observability read it.

Open, said: a side the distiller left unstamped (a name that fits two rows, «Sam from work») is not read — the guard
sees only what a door stamped, so that correction behaves as before. And a legitimate REASSIGNMENT («no, the one who
owes me 20 € is the other Nora») is refused like any other crossing: both stay valid, contradictory, until the
distiller's proposal says whether a correction changes the person or the content (INI-084 step 3).

Varied: ES and EN, the three cases (same, different, unstamped), at the writer and through the real ingest path.
"""
import asyncio

import pytest

from memory import api as memapi
from memory import db as memdb
from memory import queue as memqueue
from memory import writer as memwriter
from memory.writer import ops

REASSIGN = {"es": ("Nora Vega le debe 20 €.", "No, la que le debe 20 € es Nora Lago."),
            "en": ("Nora Vega owes him 20 €.", "No, the one who owes him 20 € is Nora Lago.")}
TEXTS = {"es": ("Nora Vega le prestó una grapadora.", "Nora Lago le dejó un nivel de burbuja.",
                "El sobre con los recibos es para Nora Vega."),
         "en": ("Nora Vega lent him a stapler.", "Nora Lago left him a spirit level.",
                "The envelope with the receipts is for Nora Vega.")}


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setenv("ZAELAR_EMBED_BACKEND", "hash")
    monkeypatch.setenv("MEM_PROCESSOR", "0")
    monkeypatch.setenv("MEMORY_RERANK", "off")


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    from widgets import store
    monkeypatch.setenv("ZAELAR_DB", str(tmp_path / "zaelar.db"))
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path / "widgets"))
    memdb.reset_db()
    memdb.get_db()
    yield
    memdb.reset_db()


def _row(mid: int) -> dict:
    return memdb.get_db().query("SELECT id, valid, superseded_by FROM memories WHERE id=?", (mid,))[0]


def _refused(mid: int) -> list:
    import json
    meta = memdb.get_db().query("SELECT meta FROM memories WHERE id=?", (mid,))[0]["meta"]
    return json.loads(meta or "{}").get("correction_refused", [])


def _pill(text: str, cid: str = "", supersedes=None) -> int:
    meta = {"source": "voice", "path": "llm", **({"contact_id": cid} if cid else {})}
    return memwriter.insert_memory(text, level="long", kind="fact", meta=meta, supersedes=supersedes)


@pytest.mark.parametrize("lang", sorted(TEXTS))
def test_a_correction_of_the_same_person_supersedes_as_before(fresh_db, lang):
    vega, _lago, new = TEXTS[lang]
    old = _pill(vega, "c1")
    _pill(new, "c1", supersedes=[old])
    assert _row(old)["valid"] == 0


@pytest.mark.parametrize("lang", sorted(TEXTS))
def test_a_correction_across_two_people_is_refused_and_both_stay(fresh_db, lang):
    _vega, lago, new = TEXTS[lang]
    old = _pill(lago, "c2")
    mid = _pill(new, "c1", supersedes=[old])
    assert _row(old)["valid"] == 1 and _row(old)["superseded_by"] is None, "her fact is not his correction's"
    assert _row(mid)["valid"] == 1
    assert _refused(mid) == [{"target": old, "target_contact": "c2", "contact": "c1"}], "the refusal is data"


def test_the_refusal_is_emitted(fresh_db, monkeypatch):
    seen = []
    import voice.observer
    monkeypatch.setattr(voice.observer, "emit", lambda fam, text, **kw: seen.append((fam, kw.get("extra", {}))))
    _vega, lago, new = TEXTS["en"]
    old = _pill(lago, "c2")
    mid = _pill(new, "c1", supersedes=[old])
    assert ("memory", {"module": "memory.writer", "reason": "correction_crosses_people", "survivor": mid,
                       "target": old, "contact": "c1", "target_contact": "c2"}) in seen


@pytest.mark.parametrize("lang", sorted(REASSIGN))
def test_a_reassignment_is_refused_today_open(fresh_db, lang):
    """Open (said in the PR): «it was the other Nora» crosses people legitimately. Today's outcome, as it is: both
    stay valid and contradictory, and the refusal is on record for the step that will tell person from content."""
    before, after = REASSIGN[lang]
    old = _pill(before, "c1")
    mid = _pill(after, "c2", supersedes=[old])
    assert _row(old)["valid"] == 1 and _row(mid)["valid"] == 1
    assert _refused(mid)[0]["target"] == old


@pytest.mark.parametrize("lang", sorted(TEXTS))
@pytest.mark.parametrize("stamped", ["old", "new"])
def test_an_unstamped_side_behaves_as_before_open(fresh_db, lang, stamped):
    """Open (said in the PR): the guard reads only stamps; an unstamped side is not anybody's for it."""
    _vega, lago, new = TEXTS[lang]
    old = _pill(lago, "c2" if stamped == "old" else "")
    _pill(new, "c1" if stamped == "new" else "", supersedes=[old])
    assert _row(old)["valid"] == 0


def test_disarm_a_writer_that_does_not_read_whose_it_is_loses_her_fact(fresh_db, monkeypatch):
    monkeypatch.setattr(ops, "_contact_of", lambda db, mid: "")
    _vega, lago, new = TEXTS["es"]
    old = _pill(lago, "c2")
    _pill(new, "c1", supersedes=[old])
    assert _row(old)["valid"] == 0, "the class test cannot see the loss"


@pytest.mark.parametrize("lang", sorted(TEXTS))
def test_through_the_distiller_the_stamps_come_from_the_book_and_hold(fresh_db, monkeypatch, lang):
    """The real path: two Noras in his book; the distiller names the person and proposes the other Nora's pill as
    the one it corrects. `link_fact` stamps each by the directory (one row per full name); the writer refuses."""
    from nucleo import memory_agent
    from nucleo.memory_agent.processor import distill, distill_config
    from widgets.contactos import data as card
    vega_id = card.apply_action("add_contact", {"name": "Nora Vega", "kind": "person"})["result"]["contact"]["id"]
    lago_id = card.apply_action("add_contact", {"name": "Nora Lago", "kind": "person"})["result"]["contact"]["id"]
    _vega, lago, new = TEXTS[lang]
    old = _pill(lago, lago_id)
    atom = {"text": new, "dest": "long", "kind": "fact", "importance": 0.6, "ttl_days": None, "slot": None,
            "value": None, "change": "correction", "concepts": [], "state_patch": {}, "supersedes": [old],
            "person": {"name": "Nora Vega"}}

    async def _process(_t, state=None):
        return [dict(atom)]
    monkeypatch.setattr(distill, "process", _process)
    monkeypatch.setattr(distill_config, "enabled", lambda: True)

    async def scenario():
        await memapi.start()
        await memory_agent.ingest_utterance("x", role="operator")
        await memqueue.get_queue().join()
        await memapi.stop()
    asyncio.run(scenario())
    stamped = memdb.get_db().query("SELECT meta FROM memories WHERE id != ? AND valid=1", (old,))
    assert any(vega_id in (r["meta"] or "") for r in stamped), "the correction is stamped with Nora Vega"
    assert _row(old)["valid"] == 1, "Nora Lago's fact stays"
