"""A process of his is answered by the model, never by a router before it (node 13.143, E7d-7, R-3).

With a process in course or waiting on his answer, his words are no longer routed before the model: the host's
`Route` only lets an open message draft read them first. The model sees the processes in TASKS and answers one with
`task_answer`, naming it by its row (INI-083 N10: one task, one number — a session's or a question's id names nothing
on its own): his words go by the one delivery door, a plain yes or no deciding what it held; an id nobody holds fails
naming the open ones.
"""
from __future__ import annotations


from nucleo.conversation_host import acts_tasks, routing


def test_the_model_answers_the_process_it_names_by_the_one_delivery_door(monkeypatch):
    from nucleo.switchboard import act, board
    procs = [{"key": "u1", "dispatch": "d7", "title": "w_flat", "state": "waiting", "ask_id": "a1"},
             {"key": "u2", "dispatch": "", "title": "w_car", "state": "running", "ask_id": ""}]
    delivered = []
    monkeypatch.setattr(board, "open_processes", lambda: procs)
    monkeypatch.setattr(act, "deliver", lambda p, text, pick="", **_k: delivered.append((p["key"], text)) or True)
    monkeypatch.setitem(routing._last, "said", "w_yes book it")
    assert acts_tasks.run("say", {"task": "d7"}).status == "failed" and not delivered   # its session's id: nothing
    assert acts_tasks.run("say", {"task": "u1"}).data["task"] == "u1"
    monkeypatch.setitem(routing._last, "said", "w_cheaper")
    assert acts_tasks.run("say", {"task": "u2", "text": "w_the_model_s_own_word"}).status == "ok"
    assert delivered == [("u1", "w_yes book it"), ("u2", "w_cheaper")]   # his words, never its text, never read
    other = acts_tasks.run("say", {"task": "w_invented"})
    assert other.status == "failed" and other.data["reason"] == "not_open" and len(delivered) == 2
