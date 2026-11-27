"""widgets/mensajeria/outbound/several.py — a send whose words name several people goes to none of them (V2-950 S0).

The resolver peels decoration off his words (`textmatch.spans`) and the first span that resolves wins, so «Quinn y
Rowan», «Quinn Ferrer Soler, Rowan Pike» or a list became Quinn alone and Rowan was dropped in silence. Here each word
the resolved person does not explain (by the directory's own measure, `_word`; the filler `textmatch` ignores is
skipped) is read by the same resolver: another person there and the send is refused naming them all, before any
question. `send_to` is one person per call: one call per person sends each.
"""
from __future__ import annotations


def others_named(said: str, hits: list[dict], d) -> list[dict]:
    """Other people his words name beside the ones they resolved to, read by the directory `d`."""
    from widgets import textmatch
    toks = [d._tokens_of(n) for h in hits for n in d.names(h)]
    ids, out = {str(h.get("id") or "") for h in hits}, []
    for w in d._tokens(said):
        if len(w) > 2 and w not in textmatch._GENERIC and not any(d._word(w, t, False) for t in toks):
            out += [c for c in d.resolve(w, tolerant=False) if str(c.get("id") or "") not in ids and c not in out]
    return out


def refusal(who: str, hits: list[dict], d) -> dict | None:
    """The refusal of a send whose words name several people — all of them named, nothing sent — or None."""
    if not (also := others_named(who, hits, d)):
        return None
    people = [str(x.get("name") or "") for x in [hits[0], *also]]
    return {"ok": False, "say": "widgets.mensajeria.refusal_several_people", "say_args": {"names": ", ".join(people)},
            "people": people, "error": f"several_people — «{who}» nombra a varias personas ({', '.join(people)}): "
                                       f"send_to lleva UNA; llama a send_to una vez por cada una, con el mismo texto."}
