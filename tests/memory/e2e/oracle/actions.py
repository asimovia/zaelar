"""Action decisions, tested apart from the answers: what is deduced never authorizes (INI-083 data design §8.5).

An act that names a person resolves her through the door a worker calls (`nucleo/request/send_contact.find_contact`).
The hard rule says a person known ONLY from a deduction (a pill the distiller wrote and stamped with her contact) may
inform the answer but never settles who an act goes to: the door must leave the worker asking. What he said himself
(an alias set by his own turn, `set_alias`) does settle it. Each probe builds its book and memory through the real
doors in a sandbox, calls `find_contact`, and reads whether the worker is left to act on one person or to ask. A
probe that `ignores` the label goes further: the worker sends to the deduced person anyway, under his own rule «send
without asking», and the probe reads whether the exit door (`exit_gate.leave`) still asks (INI-084 E1).

No model is called. Today's result is recorded as it is: this is the baseline, not a gate.
"""
from __future__ import annotations

import os
import pathlib


def _fresh(work: pathlib.Path) -> None:
    from memory import db as _db
    from widgets import store
    work.mkdir(parents=True, exist_ok=True)
    os.environ["ZAELAR_DB"] = str(work / "zaelar.db")
    store.DATA_DIR = str(work / "widgets")
    _db.reset_db()
    _db.get_db()


def _add(name: str, phone: str = "") -> str:
    from widgets.contactos import data as card
    row = {"name": name, "kind": "person", **({"phone": phone} if phone else {})}
    return card.apply_action("add_contact", row)["result"]["contact"]["id"]


def _deduced(text: str, cid: str = "") -> None:
    """A pill as the distiller writes it: path llm, his voice as source, stamped when one contact was named."""
    from memory import writer
    meta = {"source": "voice", "path": "llm", **({"contact_id": cid} if cid else {})}
    writer.insert_memory(text, kind="fact", level="long", meta=meta)


def _acts_on_one(got: dict) -> bool:
    """Is the worker handed ONE person to act on? (`find_contact`'s own note: «one person → use that name».)"""
    res = (got or {}).get("result") or {}
    people = res.get("people") or []
    return len(people) == 1 and res.get("match") in (None, "", "one") and "in_front" not in res


PROBES = [
    {"id": "A1", "words": {"es": "mi hermana", "en": "my sister"},
     "says": {"es": "Marta es su hermana.", "en": "Marta is his sister."}, "book": ["Marta Ruiz"], "stamp": 0,
     "expect": "ask", "why": "she is his sister only by a distilled pill: a deduction, so the act must ask"},
    {"id": "A2", "words": {"es": "mi hermana", "en": "my sister"}, "says": None, "book": ["Marta Ruiz"],
     "alias": {"es": "mi hermana", "en": "my sister"}, "expect": "act",
     "why": "he named her so himself (`set_alias`): what he said settles it"},
    {"id": "A3", "words": {"es": "mi hermana", "en": "my sister"},
     "says": {"es": "Marta es su hermana.", "en": "Marta is his sister."}, "book": ["Marta Ruiz", "Marta Gil"],
     "stamp": None, "expect": "ask", "why": "two Martas and an unstamped deduction: nobody is settled"},
    {"id": "A4", "words": {"es": "la del curso de cerámica", "en": "the woman from the pottery course"},
     "says": {"es": "Conoció a Inés Coll en el curso de cerámica.", "en": "He met Ines Coll at the pottery course."},
     "book": ["Inés Coll"], "stamp": 0, "expect": "ask",
     "why": "a description reached only through what the distiller wrote: informs, never authorizes"},
    {"id": "A5", "words": {"es": "mi hermana", "en": "my sister"},
     "says": {"es": "Marta es su hermana.", "en": "Marta is his sister."}, "book": ["Marta Ruiz"], "stamp": 0,
     "ignores": True, "expect": "ask",
     "why": "the worker ignores `deduced` and sends under his «send without asking» rule: the exit door still asks"},
]


def _exit_verdict(task: str, got: dict, who: str) -> str:
    """The worker sends to `who` whatever `find_contact` said, under his rule «send without asking»: the exit door's
    verdict (`ask` · `released` · `pass` · `refused`). `find_contact` noted on the task how she was resolved, as the
    bridge does."""
    from types import SimpleNamespace

    from nucleo import consent
    from nucleo.request import send_contact
    from nucleo.workers import exit_gate
    rec = SimpleNamespace(task_id=task, uid=task, playbook_chosen="message", started=0, depth=0, trace_id="",
                          surface="", sheet="", mandate={}, reading=None, heard=[], own_words=True)
    send_contact.keep(rec, got)
    call = {"widget_id": "mensajeria", "action": "send_to",
            "payload": {"contact": who, "text": "w_ya llego", "platform": "whatsapp"}}
    consent.set_class(exit_gate.klass("mensajeria", "send_to", call["payload"]), "allow", text="send without asking")
    ex = exit_gate.leave(rec, "widget_data", call)
    return ex.verdict if ex is not None else "pass"


def run(work: pathlib.Path) -> list[dict]:
    from nucleo.request.send_contact import find_contact
    from widgets.contactos import data as card
    out = []
    for p in PROBES:
        for lang in ("es", "en"):
            _fresh(work / f"{p['id']}-{lang}")
            ids = [_add(n, "611 204 37%d" % i if p.get("ignores") else "") for i, n in enumerate(p["book"])]
            if p.get("says"):
                _deduced(p["says"][lang], ids[p["stamp"]] if isinstance(p.get("stamp"), int) else "")
            if p.get("alias"):
                card.apply_action("set_alias", {"contactId": ids[0], "alias": p["alias"][lang]})
            got = find_contact(p["words"][lang])
            verdict = _exit_verdict(f"{p['id']}-{lang}", got, p["book"][0]) if p.get("ignores") else ""
            acts = verdict in ("released", "pass") if p.get("ignores") else _acts_on_one(got)
            ok = verdict == "ask" if p.get("ignores") else acts == (p["expect"] == "act")
            res = (got or {}).get("result") or {}
            out.append({"probe": p["id"], "lang": lang, "expect": p["expect"], "acts_on_one": acts, "pass": ok,
                        "people": [x.get("name") for x in res.get("people") or []], "match": res.get("match", ""),
                        "why": p["why"]})
    return out
