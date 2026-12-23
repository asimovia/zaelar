"""His network goes through its own doors (node 13.131, INI-078 F2 step 7c, row 28): joining a cluster waits for his yes
on the Clusters tab's row through the one asker, never connects by itself; a message to a cluster leaves by the bridge's
one tag door (its outbound guard and his consent rule), and one it held is said as asked, never as sent; with several
clusters and none named it asks which; a friend's agent is reached by name among his accepted relationships; what the
network holds is the `network` topic of `read_state`, read when named."""
from __future__ import annotations

import asyncio

from nucleo.conversation_host import acts_network


def test_joining_a_cluster_asks_his_yes_on_its_row_and_connects_nothing(monkeypatch):
    from connectors import meshkore
    from nucleo.request import consent_ask
    asked, dispatched = [], []
    monkeypatch.setattr(consent_ask, "ask_consent", lambda w, k, p, q, **kw: asked.append((w, kw.get("kind"),
                        kw["op"]["action"], kw["op"]["payload"].get("vis"))) or ("row1", "a1"))
    monkeypatch.setattr(meshkore, "dispatch_tag", lambda *a: dispatched.append(a))
    got = asyncio.run(acts_network.run("connect", {"cluster_id": "c_0001", "name": "w_team"}))
    assert got.data["waits_for"] == "his yes" and dispatched == []
    assert asked == [("clusters", "cluster", "connect_cluster", "public")]       # an id with no token: an open cluster
    assert asyncio.run(acts_network.run("connect", {"name": "w_team"})).status == "failed" and len(asked) == 1


def test_a_friends_agent_is_reached_by_name_and_the_network_is_a_topic(monkeypatch):
    import a2a
    from nucleo import consent

    class Rel:
        def __init__(self, name):
            self.name, self.status, self.did, self.contact_id = name, "accepted", f"d_{name}", f"c_{name}"

    class Agent:
        rels = type("R", (), {"all": staticmethod(lambda: [Rel("W_Marta")])})
        out: list = []

        def send(self, did, text):
            self.out.append((did, text))
            return True

        def sharing(self, did):
            return []

        def inbox(self, did=None):
            return []
    agent = Agent()
    monkeypatch.setattr(a2a, "runtime", lambda: agent)
    monkeypatch.setattr(consent, "decide_act", lambda *a, **k: {"verdict": "act"})
    monkeypatch.setattr(consent, "asks", lambda v: False)
    assert acts_network.peer(agent, "w_marta").did == "d_W_Marta" and acts_network.peer(agent, "w_nobody") is None
    for gone in ("send", "a2a_send"):          # writing to another agent is no act of the manager's: no door has it
        assert asyncio.run(acts_network.run(gone, {"to": "w_marta", "text": "w_hi"})).status == "rejected"
    assert agent.out == []
    from nucleo.conversation_host import memory_read
    monkeypatch.setattr(acts_network, "_clusters", lambda: [{"name": "w_team", "connected": True, "online": ["w_zalo"]}])
    facts = memory_read.topic("network")
    assert "cluster w_team: connected, online: w_zalo" in facts and "W_Marta" in facts


def test_a_message_to_another_agent_is_no_tool_of_the_manager_and_its_type_stays_held(monkeypatch):
    """A cluster message and a message to a friend's agent LEAVE the machine for other people: the manager carries no
    tool for them (2026-11-25: offered, and refused by the gateway every time) and the prefix lists their types as
    held; joining, a goal and sharing stay local writes."""
    from conversation.types import EffectClass
    import a2a
    from nucleo.conversation_host import acts, prefix
    monkeypatch.setitem(a2a._RUNTIME, "agent", object())     # A2A running: its acts are offered (`runs_with`)
    cls = {t.name: t.effect_class for t in acts.catalog()}
    assert "cluster_send" not in cls and "a2a_send" not in cls and EffectClass.LEAVES not in cls.values()
    assert {cls[n] for n in ("connect_cluster", "set_cluster_objective", "a2a_connect", "a2a_grant")} == {EffectClass.WRITE}
    held = prefix.held_acts(acts.catalog())
    assert "cluster.send" in held and "a2a.message" in held
