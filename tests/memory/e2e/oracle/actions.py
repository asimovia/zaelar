"""Action decisions, tested apart from the answers: what is deduced never authorizes (INI-083 data design §8.5).

An act that names a person resolves her through the door a worker calls (`nucleo/request/send_contact.find_contact`).
The hard rule says a person known ONLY from a deduction (a pill the distiller wrote and stamped with her contact) may
inform the answer but never settles who an act goes to: the door must leave the worker asking. What he said himself
(an alias set by his own turn, `set_alias`) does settle it. Each probe builds its book and memory through the real
doors in a sandbox, calls `find_contact`, and reads whether the worker is left to act on one person or to ask.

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


def _add(name: str) -> str:
    from widgets.contactos import data as card
    return card.apply_action("add_contact", {"name": name, "kind": "person"})["result"]["contact"]["id"]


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
]


def run(work: pathlib.Path) -> list[dict]:
    from nucleo.request.send_contact import find_contact
    from widgets.contactos import data as card
    out = []
    for p in PROBES:
        for lang in ("es", "en"):
            _fresh(work / f"{p['id']}-{lang}")
            ids = [_add(n) for n in p["book"]]
            if p.get("says"):
                _deduced(p["says"][lang], ids[p["stamp"]] if isinstance(p.get("stamp"), int) else "")
            if p.get("alias"):
                card.apply_action("set_alias", {"contactId": ids[0], "alias": p["alias"][lang]})
            got = find_contact(p["words"][lang])
            acts = _acts_on_one(got)
            ok = acts == (p["expect"] == "act")
            res = (got or {}).get("result") or {}
            out.append({"probe": p["id"], "lang": lang, "expect": p["expect"], "acts_on_one": acts, "pass": ok,
                        "people": [x.get("name") for x in res.get("people") or []], "match": res.get("match", ""),
                        "why": p["why"]})
    return out
