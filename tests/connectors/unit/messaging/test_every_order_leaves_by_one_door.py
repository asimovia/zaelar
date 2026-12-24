"""The exit door (`connectors/exit.py`): an order leaves with the lane that asked for it, is counted, and is held —
answered as «not sent», never published — when the lane is unknown. No variable holds a declared lane."""
import bus
import pytest

from connectors import exit as door
from connectors.messaging import group_leave, ingest

OUT_TOPICS = {door.SEND: ingest.TOPIC_SEND, door.REPLY: ingest.TOPIC_REPLY, door.GROUP: ingest.TOPIC_GROUP,
              door.GROUP_LEAVE: group_leave.TOPIC_GROUP_LEAVE}


@pytest.fixture
def world(monkeypatch):
    """Every outbound topic and the failure topic, listened to; a clean count."""
    door._reset_counters()
    subs = {t: bus.subscribe(t) for t in [*OUT_TOPICS.values(), ingest.TOPIC_SEND_FAILED]}

    def seen(topic):
        got = []
        while True:
            try:
                got.append(subs[topic].queue.get_nowait())
            except Exception:  # noqa: BLE001 — empty
                return got
    yield seen
    for s in subs.values():
        s.close()


def _order(lane="hand", **over):
    return {"ref": "r-1", "platform": "telegram", "to": "1000000017", "text": "hello", "lane": lane, **over}


@pytest.mark.parametrize("kind", door.KINDS)
def test_a_labelled_order_goes_out_on_its_own_topic_and_is_counted(world, kind):
    assert door.leave(kind, _order()) is True
    assert [o["ref"] for o in world(OUT_TOPICS[kind])] == ["r-1"]
    assert world(ingest.TOPIC_SEND_FAILED) == []
    assert door.counters() == {f"{kind}/hand/out": 1}


@pytest.mark.parametrize("lane", ["", "somebody", None])
def test_an_order_with_no_declared_lane_is_held_and_answered_as_not_sent(world, lane):
    assert door.leave(door.SEND, _order(lane=lane)) is False
    assert world(ingest.TOPIC_SEND) == []
    failed = world(ingest.TOPIC_SEND_FAILED)
    assert [f["ref"] for f in failed] == ["r-1"] and failed[0]["reason"] == "held:unlabelled"
    assert door.counters() == {"send/unlabelled/held": 1}


@pytest.mark.parametrize("value", [None, "", "all", "errand,mandate", "erand"])
def test_no_variable_holds_a_declared_lane(world, monkeypatch, value):
    """The retired `ZAELAR_HOLD_OUTBOUND`, whatever it says, holds nothing: every cloud account was mute with it."""
    if value is None:
        monkeypatch.delenv("ZAELAR_HOLD_OUTBOUND", raising=False)
    else:
        monkeypatch.setenv("ZAELAR_HOLD_OUTBOUND", value)
    assert all(door.held(lane) == "" for lane in door.LANES)
    for kind in door.KINDS:
        assert door.leave(kind, _order(lane="hand")) is True
        assert len(world(OUT_TOPICS[kind])) == 1


def test_the_early_question_answers_with_the_reason_and_counts_once(world, monkeypatch):
    assert door.check("invite", "invite") == ""
    assert door.counters() == {}                    # an act that may go on is counted when it LEAVES
    why = door.check("form", "nobody")
    assert why == "held:unlabelled" and door.is_held(why)
    assert door.counters() == {"form/unlabelled/held": 1}
    assert world(ingest.TOPIC_SEND_FAILED) == []    # nothing was queued: there is no order to answer


def test_the_record_never_carries_the_text_nor_who_it_is_for(world, monkeypatch):
    seen = []
    import voice.observer as observer
    monkeypatch.setattr(observer, "emit", lambda kind, label, **kw: seen.append((kind, label, kw)))
    door.leave(door.SEND, _order(text="the secret plan", to="quinn@example.com", name="Quinn"))
    door.leave(door.SEND, _order(text="the secret plan", to="quinn@example.com", name="Quinn", lane=""))
    assert {k for k, _l, _kw in seen} == {"consequence", "flow"}, "what the door did, and the handoff to the connector"
    blob = repr(seen)
    assert "secret plan" not in blob and "quinn" not in blob.lower()
    seen = [e for e in seen if e[0] == "consequence"]
    assert len(seen) == 2
    assert seen[0][2]["extra"] == {"door": "exit", "exit": "send", "lane": "hand", "outcome": "out",
                                   "ref": "r-1", "platform": "telegram"}
    assert seen[1][2]["extra"]["outcome"] == "held" and seen[1][2]["extra"]["why"] == "unlabelled"


def test_an_unknown_kind_is_a_programming_error_never_a_silent_send(world):
    with pytest.raises(ValueError):
        door.leave("carrier-pigeon", _order())
