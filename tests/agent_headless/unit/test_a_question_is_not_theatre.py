"""V2-655 — una pregunta del agente no es teatro.

Medido 2026-09-10, sesión 85eec898, 16:32:07. El modelo dijo «Tienes razón, Ricardo… ¿Me pongo a revisar y
dejar eso cableado?» y **en el mismo segundo** el encargo ya existía, con un worker en camino:

    16:32:07  brain  ⚡ Nucleo(flash): reply       …¿Me pongo a revisar y dejar eso cableado?
    16:32:07  brain  🧭 Flash → Brain Worker (escalada registrada)

La pregunta era decoración sobre una decisión ya tomada. El operador la leyó literalmente —contestó, y
esperaba que su respuesta decidiera algo—, y lo único que separó aquello de un worker de código corriendo
fue la puerta del gasto.

La dirección del fallo manda en el diseño: un falso positivo APARCA algo que él sí quería, y eso se
convierte en «te lo pregunté y luego no hiciste nada», que es la misma familia de silencio que esta tanda
existe para quitar. Por eso la gramática es estrecha y ante la duda deja pasar.
"""
import pytest

from nucleo.dispatch import confirm as dc
from nucleo.acts import clarifying as clar
from nucleo.acts import errand as esc


# ── the parked question is read and answered on its ROW (C6): the asker's one answer door ────────────────────
def _parked_of(tid: str):
    from nucleo.dispatch import confirm as _c
    return next((p for p in _c.parked() if tid in (p["task_id"], p["uid"])), None)


def _only():
    from nucleo.dispatch import confirm as _c
    waiting = _c.parked()
    return waiting[0] if len(waiting) == 1 else None


def _answer(yes: bool, tid: str = ""):
    """His yes (`#0`) or no (`#1`), bound by the brief to the row; None when nothing waits there."""
    import asyncio
    from nucleo.cli import worker_api
    p = _parked_of(tid) if tid else _only()
    if p is None:
        return None
    return {"ok": yes} if asyncio.run(worker_api.answer(p["ask_id"], "", choice=0 if yes else 1)) else None


@pytest.mark.parametrize("reply", [
    "Tienes razón, Ricardo, lo que toca es el widget de torrent. ¿Me pongo a revisar y dejar eso cableado?",
    "¿Quieres que te busque vuelos a Roma?",
    "¿Sigo?",
    "¿Lo hago ahora?",
    "¿Procedo con la reserva?",
    "¿Te parece bien si lo miro?",
    "Shall I go ahead?",
    "Do you want me to book it?",
])
def test_asking_for_a_GO_AHEAD_is_recognised(reply):
    assert clar.asks_permission(reply) is True


@pytest.mark.parametrize("reply", [
    "Voy a mirarlo. ¿Te aviso cuando lo tenga?",      # cortesía: es sobre CONTARLO luego, no sobre empezar
    "Te lo busco y te lo enseño luego.",
    "Estoy en ello, te lo cuento en cuanto lo sepa.",
    "¿A qué ciudad quieres ir?",                       # eso es pedir un DATO — su propio guarda, no éste
    "¿Cuál de las dos prefieres?",
    "Perfecto, lo dejo hecho.",
    "Lo busco ahora mismo.",
    "Ya lo tengo: son 4,99 €.",
    "Hecho.",
])
def test_a_courtesy_question_or_a_plain_promise_is_NOT_held(reply):
    """Retener una cortesía produce el fallo CONTRARIO: pregunta, él dice que sí, y nunca se encoló nada.

    Queda fuera porque NO ESTÁ EN LA LISTA. La primera versión le puso encima un veto explícito para la
    cortesía; desarmarlo no cambió ni un caso —«te aviso» nunca fue una frase de permiso— y encima habría
    vetado la frase de abajo, que sí pide permiso. Un guarda que no guarda nada es peor que ninguno."""
    assert clar.asks_permission(reply) is False


def test_a_question_that_asks_AND_promises_to_report_still_asks():
    """La trampa del veto que se quitó: «¿te lo busco…?» es pedir permiso aunque la misma frase prometa
    avisar después."""
    assert clar.asks_permission("¿Te lo busco y te aviso cuando lo tenga?") is True


# ── el efecto: el encargo NO existe, y el «sí» lo encuentra ──────────────────────────────────────────────

def test_an_errand_offered_with_a_question_is_PARKED_not_launched(monkeypatch):
    published = []
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: published.append((topic, payload)))
    tid = esc.escalate_to_slowbrain(
        "buscar vuelos a Roma",
        context={"src": "voice", "asked": "¿Quieres que te busque vuelos a Roma?"})
    assert tid == 0, "no se acuña id: el encargo no llega a existir"
    assert [t for t, _ in published] == ["escalate.offered"], (
        "no se publica `escalate.requested` — y el ofrecimiento SÍ deja rastro, porque «no pasó nada» no puede "
        "ser la única evidencia")
    p = _only()
    assert p and p["request"] == "buscar vuelos a Roma" and p.get("offered") is True


def test_the_operators_YES_launches_exactly_that_errand(monkeypatch):
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: None)
    esc.escalate_to_slowbrain("buscar vuelos a Roma",
                              context={"src": "voice", "asked": "¿Quieres que te busque vuelos a Roma?"})
    launched = []
    monkeypatch.setattr(esc, "_emit_bus",
                        lambda topic, payload: launched.append((topic, payload.get("request"))))
    out = _answer(True)
    assert out and out["ok"] is True
    assert ("escalate.requested", "buscar vuelos a Roma") in launched, (
        "el «sí» tiene que lanzar ESE encargo, no otro parecido")


def test_a_NO_drops_it_and_nothing_runs(monkeypatch):
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: None)
    esc.escalate_to_slowbrain("buscar vuelos a Roma",
                              context={"src": "voice", "asked": "¿Sigo?"})
    launched = []
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: launched.append(topic))
    assert _answer(False)["ok"] is False
    assert launched == []
    assert _only() is None


def test_a_plain_escalation_is_untouched(monkeypatch):
    """El contrapeso que decide si esto sirve o estorba."""
    published = []
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: published.append(topic))
    tid = esc.escalate_to_slowbrain("buscar vuelos a Roma",
                                    context={"src": "voice", "asked": "Voy a mirarlo, te aviso."})
    assert tid > 0 and published == ["escalate.requested"]
    assert _only() is None


def test_a_channel_that_sends_no_reply_at_all_behaves_exactly_as_before(monkeypatch):
    """Toda otra puerta (cron, chispa, cluster, rehidratación, relevo) no tiene turno hablado: sin `asked`
    esto es un no-op, y no puede convertirse en un silencio nuevo."""
    published = []
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: published.append(topic))
    assert esc.escalate_to_slowbrain("buscar vuelos a Roma", context={"src": "cron"}) > 0
    assert published == ["escalate.requested"]


def test_a_parking_that_CANNOT_be_recorded_never_launches_by_default(monkeypatch):
    """Falla CERRADO: si no se puede aparcar, tampoco se lanza. Lanzar «por si acaso» es el defecto original."""
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: None)
    monkeypatch.setattr(dc, "remember_offer",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert esc.escalate_to_slowbrain("buscar vuelos a Roma",
                                     context={"src": "voice", "asked": "¿Sigo?"}) == 0


# ── implementación PARALELA: los dos canales pasan lo hablado ────────────────────────────────────────────
