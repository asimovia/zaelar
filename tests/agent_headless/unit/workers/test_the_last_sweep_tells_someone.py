"""What the browser's FINAL sweep leaves in the sheet has to reach the conversation.

Measured by the harness on 2026-08-24 in three cases (guitar 49 s, hotel 42 s, flights 113 s): the rows entered the
sheet TENS OF SECONDS before the last turn and the agent kept saying «I still don't have anything».

The cause is structural and is not a one-off omission. `results.intake.push` is the rows' ONLY entry point
(V2-257) but does NOT carry a note: the caller pushes the note. Of the three callers, two push it
(`act_api._hand_over`, `owner.py`) and the third —`dispatch._finalize_web`, which performs its own final extraction
when the worker finishes or dies— wrote the rows and said nothing.

The other half, and why the test enforces it just as strongly: it must NOT report it twice. If the extraction from that
tab has already gone out in `_hand_over`'s note, the final sweep is almost the same page again, and a second note is
read as «it found more» when it found the same thing.
"""
from __future__ import annotations

from nucleo.events import task_event  # noqa: E402 — the matters a task was told (V2-851 F4)

import pytest

from nucleo.workers import findings
from widgets.navegador import act_api


@pytest.fixture(autouse=True)
def _limpio(monkeypatch):
    empujadas = []
    monkeypatch.setattr("nucleo.events.task_event.told", lambda t, **_k: empujadas.append(t), raising=False)
    monkeypatch.setattr(act_api, "_HANDED", {})
    monkeypatch.setattr(findings, "_HANDED", {})
    yield empujadas


FILAS = [{"title": "Fender Stratocaster", "price": "450 €", "url": "https://x/1"},
         {"title": "Gibson Les Paul", "price": "900 €", "url": "https://x/2"}]


def test_la_barrida_final_lo_cuenta(_limpio):
    assert findings.hand_sheet_finding("nav1", FILAS, "una guitarra de segunda mano") is True
    assert len(_limpio) == 1
    nota = _limpio[0]
    assert "Fender Stratocaster" in nota and "450 €" in nota, "la nota no nombra lo que encontró"
    assert "guitarra" in nota, "la nota no dice de qué encargo habla"


def test_no_lo_cuenta_DOS_veces_si_ya_salio_por_la_otra_puerta(_limpio):
    """`act_api._HANDED` marks the tabs whose extraction has already gone out as a note. The condition is on the
    TAB and deliberately not on these rows: the final sweep is almost the same page again."""
    act_api._HANDED["nav1"] = "una-firma-cualquiera"
    assert findings.hand_sheet_finding("nav1", FILAS, "una guitarra") is False
    assert _limpio == []


def test_una_pestana_DISTINTA_no_queda_callada_por_la_de_al_lado(_limpio):
    """The symmetric defect: looking at the entire dictionary instead of THIS tab would leave a request silent because
    another one, in parallel, has already spoken."""
    act_api._HANDED["otra"] = "firma"
    assert findings.hand_sheet_finding("nav1", FILAS, "una guitarra") is True


def test_sin_filas_no_se_dice_nada(_limpio):
    """A note saying «I'm done and I have nothing» is already provided by the worker's shutdown. Here, stay silent."""
    assert findings.hand_sheet_finding("nav1", [], "una guitarra") is False
    assert findings.hand_sheet_finding("nav1", [{"nada": "util"}], "una guitarra") is False
    assert _limpio == []


def test_dice_cuantas_MAS_hay_sin_soltarlas_todas(_limpio):
    """The note enters the turn's prompt: there are three, and it says how many remain. Silently losing the
    information that there were more is the doctrine of `observability/evidence.py`."""
    muchas = FILAS + [{"title": f"Guitarra {i}", "price": "100 €"} for i in range(5)]
    findings.hand_sheet_finding("nav1", muchas, "una guitarra")
    assert "y 4 más" in _limpio[0], _limpio[0]


def test_si_no_puede_saber_si_ya_se_contó_lo_cuenta(monkeypatch, _limpio):
    """Fail-soft with good judgment: being unable to check the marker cannot mean staying silent. A repeated note is
    noise; a missing note is the operator waiting in front of a full sheet."""
    import builtins
    real = builtins.__import__

    def _boom(name, *a, **k):
        if name == "widgets.navegador.act_api":
            raise RuntimeError("no disponible")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _boom)
    assert findings.hand_sheet_finding("nav1", FILAS, "una guitarra") is True


# ── the WIRING: ensure `_finalize_web` calls it ────────────────────────────────────────────────────────────────


def test_the_errand_behind_a_tab_is_found_by_its_tab_or_by_its_task():
    """Demo pass 75: a research errand's tab is named after its TASK (nav_cli falls back to ZAELAR_TASK_ID); its goal
    is found by the same rule `sheet_for_nav_task` uses to deliver its rows."""
    from types import SimpleNamespace as NS
    from nucleo import sheets
    sessions = [NS(nav_task="n-1", task_id="5", title="", goal="a hotel in Seville"),
                NS(nav_task="", task_id="7", title="Monitors under $400", goal="find three 27-inch 4K monitors")]
    assert sheets.errand_goal_for_nav_task("n-1", sessions) == "a hotel in Seville"
    assert sheets.errand_goal_for_nav_task("7", sessions) == "Monitors under $400"
    assert sheets.errand_goal_for_nav_task("9", sessions) == ""


# ── a sweep is a notice of what the page shows, never the errand's result ─────────────────────────────────────

SHIRT = [{"title": "Camiseta azul", "price": "19,90 €", "url": "https://shop/1"}]


def test_a_purchase_order_with_no_receipt_is_not_told_as_the_act(monkeypatch):
    """The tab of «buy me the blue shirt» ended with the shirt on the page and nothing bought: the matter names what
    the page shows, carries no errand for a composer of endings to finish, and says it is not something it did."""
    told = []
    monkeypatch.setattr("nucleo.events.task_event.told", lambda t, **k: told.append((t, k)))
    assert findings.hand_sheet_finding("nav1", SHIRT, "Cómprame la camiseta azul") is True
    matter, kw = told[0]
    assert "goal" not in kw and "not something it did" in matter and "19,90" in matter
    assert not any(w in matter.lower() for w in ("bought", "compré", "purchased", "done"))


def test_a_session_that_waits_or_was_relieved_is_not_swept_aloud(_limpio, monkeypatch):
    """One reader of «did the task end»: its ROW, through `reopen.finished` — a row that waits for his answer (asked,
    parked) or is still running (relayed, a live session) is not over; a row that settled is."""
    from types import SimpleNamespace as NS
    from nucleo.circuit import ledger, reopen
    rows = {"t1": {"id": "t1", "state": "waiting"}}
    monkeypatch.setattr(ledger, "store", lambda: NS(task_get=rows.get, LIVE_STATES=("pending", "running", "waiting")))
    monkeypatch.setattr(reopen, "_live", lambda uid, sheet: False)
    over = NS(uid="t1", task_id="1")
    assert findings.ended(over) is False, "its row waits for his answer"
    rows["t1"] = {"id": "t1", "state": "running"}
    assert findings.ended(over) is False, "relayed: its row still runs"
    rows["t1"] = {"id": "t1", "state": "done"}
    assert findings.ended(over) is True
    monkeypatch.setattr(reopen, "_live", lambda uid, sheet: True)
    assert findings.ended(over) is False, "a live session of the row: not over"
    assert findings.ended(NS(uid="gone", task_id="9")) is False, "no row: no ending read, nothing said"
    assert findings.hand_sheet_finding("nav1", SHIRT, "Cómprame la camiseta azul", ended=False) is False
    assert _limpio == []
