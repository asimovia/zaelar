"""The launch path must not infer permission from a reply in any language."""
import pytest
from nucleo.acts import errand as esc
from nucleo.dispatch import confirm


@pytest.mark.parametrize("reply", ["Do you want me to continue?", "¿Sigo?", "Voy a mirarlo.", ""])
def test_a_reply_cannot_park_or_duplicate_work(monkeypatch, reply):
    published = []
    before = confirm.parked()
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: published.append(topic))
    tid = esc.escalate_to_slowbrain("find flights", context={"src": "voice", "asked": reply})
    assert tid and published == ["escalate.requested"]
    assert confirm.parked() == before


def test_a_channel_that_sends_no_reply_at_all_behaves_exactly_as_before(monkeypatch):
    """Toda otra puerta (cron, chispa, cluster, rehidratación, relevo) no tiene turno hablado: sin `asked`
    esto es un no-op, y no puede convertirse en un silencio nuevo."""
    published = []
    monkeypatch.setattr(esc, "_emit_bus", lambda topic, payload: published.append(topic))
    assert esc.escalate_to_slowbrain("buscar vuelos a Roma", context={"src": "cron"}) > 0
    assert published == ["escalate.requested"]
