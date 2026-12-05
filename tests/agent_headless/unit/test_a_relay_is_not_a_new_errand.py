from __future__ import annotations



import pytest

import nucleo.dispatch as D
from nucleo import surfaces
from nucleo.workers.session import SessionRecord
from widgets import store
from widgets.results import data as sheet


@pytest.fixture(autouse=True)
def _aislado(tmp_path, monkeypatch):
    """Separate disk. A unit test does not touch the operator's real sheet, and this one writes for real: what is
    measured is whether the findings SURVIVE, not whether a function was called."""
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(D, "_SESSIONS", {})
    store._last_hash.clear()
    yield
    store._last_hash.clear()


def _encargo(tid: str, goal: str, sheet_id: str = "") -> SessionRecord:
    rec = SessionRecord(task_id=tid, goal=goal, kind="web")
    surfaces.set_once(rec, "lista")
    if sheet_id:
        rec.sheet = sheet_id          # how a HANDOFF arrives: with its predecessor's sheet already set
    rec.status = "running"
    D._SESSIONS[tid] = rec
    return rec


# ── inheritance ────────────────────────────────────────────────────────────────────────────────────────────

def test_un_encargo_nuevo_estrena_su_hoja():
    """The usual case, intact: without an inherited sheet, its own is sealed and starts empty. Without this case,
    "always inherit" would pass, and then two searches would share a box again—which is what V2-259 fixed."""
    D._sheet_open(_encargo("t1", "Busca fontaneros"))
    sheet.apply_action("present", {"sheet": D.sheet_id_for("t1"), "title": "Fontaneros",
                                   "items": [{"title": "Relatores"}]})

    rec2 = _encargo("t2", "Busca un monitor")
    D._sheet_open(rec2)
    assert rec2.sheet == D.sheet_id_for("t2"), "un encargo nuevo tiene que sellar la SUYA"
    assert sheet.view_data(rec2.sheet)["items"] == [], "un encargo nuevo nace con la hoja vacía"
    assert [i["title"] for i in sheet.view_data(D.sheet_id_for("t1"))["items"]] == ["Relatores"]


def test_un_relevo_hereda_la_hoja_y_NO_la_borra():
    """Both halves at once, because one without the other is WORSE than the bug: it inherits the key (one box, not
    two) and does not start a new one—in other words, the thirteen findings its predecessor delivered before
    running out of quota are still there. Inheriting and starting a new one would turn "two boxes, one full" into
    "one empty box."""
    D._sheet_open(_encargo("t1", "Busca un monitor"))
    heredada = D.sheet_id_for("t1")
    sheet.apply_action("present", {"sheet": heredada, "title": "Monitores",
                                   "items": [{"title": "MSI PRO MP273U", "price": "164,00 €"}]})

    relevo = _encargo("t2", "Busca un monitor", sheet_id=heredada)
    D._sheet_open(relevo)
    assert relevo.sheet == heredada, "el relevo abrió una caja al lado en vez de continuar la del encargo"
    assert [i["title"] for i in sheet.view_data(heredada)["items"]] == ["MSI PRO MP273U"], \
        "estrenar la hoja heredada borra lo que la predecesora ya había entregado"


def test_la_hoja_sellada_no_se_reescribe_nunca():
    """Same principle as `surfaces.set_once`: changing it halfway through moves what the operator is already viewing."""
    rec = _encargo("t9", "Busca un monitor", sheet_id="una-hoja-cualquiera")
    D._sheet_open(rec)
    D._sheet_open(rec)
    assert rec.sheet == "una-hoja-cualquiera"


# ── transport: the sheet must TRAVEL with the handoff ──────────────────────────────────────────────────────

def _baton() -> dict:
    """What a relaunch carries. There is ONE relauncher (`workers/relay.relaunch`) and every cause calls it — the
    provider out, the context blown, a rate limit, silence, the end state unmet — so the guard reads the context it
    builds, not each cause's source (which cause calls it: `test_a_confirmed_errand_is_never_asked_twice`)."""
    from nucleo.workers import relay
    rec = SessionRecord(task_id="1", goal="x", kind="web", sheet="una-hoja", surface="voz")
    rec.done_when = {"all": [{"path": "results.empty", "op": "eq", "value": False}]}
    return relay.baton(rec, "provider_failover")


def test_todos_los_relanzamientos_mandan_la_hoja():
    """`_sheet_open` can inherit perfectly and be useless if the relaunch does not pass it the sheet — which is
    exactly what happened: the context carried `kind`, `trace`, `depth` and `relay_gen`, but not the sheet."""
    assert _baton()["sheet"] == "una-hoja", "el relanzamiento no manda la hoja del encargo"


def test_todos_los_relanzamientos_mandan_tambien_la_superficie():
    """V2-698 — the hole beside the hole above. The sheet travelled; the SURFACE did not, so a «voz» errand
    relayed twice (z.ai → deepseek → licencia) was reborn with the default surface and opened a results sheet
    the operator never asked for (measured 2026-09-15, `results::40aa52-2` by `worker:2`)."""
    assert _baton()["surface"] == "voz", "the relaunch does not carry the errand's surface"


def test_el_relanzamiento_del_ARNES_manda_ademas_la_condicion():
    """V2-707 F2 — a retry that forgot HOW SUCCESS IS MEASURED would be the last one nobody checks, which is the
    half-done delivery the harness exists to stop."""
    assert _baton()["done_when"]["all"], "the relaunch does not carry how success is measured"


def test_una_escalada_normal_sigue_naciendo_sin_hoja():
    """The symmetric bug: if `sheet` slipped in with any default value, EVERY new errand would inherit a box and we
    would return to the single sheet that V2-259 split."""
    assert SessionRecord(task_id="1", goal="x", kind="web").sheet == ""


@pytest.mark.parametrize("playbook", ["message", "errand", "web"])
def test_every_relaunch_carries_the_rows_playbook_whichever_it_is(playbook):
    """A relaunch keeps the playbook its row chose — any one, read by ONE reader (`relay.playbook_kept`) that the
    baton and the circuit's parked retry both use; a check on one playbook's NAME carried only sends."""
    from nucleo.workers import relay
    rec = SessionRecord(task_id="1", goal="x", kind="web")
    rec.playbook_chosen = playbook
    assert relay.baton(rec, "context_handoff")["playbook"] == playbook
    assert "playbook" not in relay.baton(SessionRecord(task_id="1", goal="x", kind="web"), "context_handoff")


def test_the_parked_retry_reads_the_playbook_through_the_same_reader():
    import inspect
    from nucleo import circuit
    assert "playbook_kept" in inspect.getsource(circuit._park_retry)
