"""widgets/messages/outbound/several.py — a send whose words name several people goes to none of them (V2-950 S0).

The resolver peels decoration off his words (`textmatch.spans`) and the first span that resolves wins, so «Quinn y
Rowan», «Quinn Ferrer Soler, Rowan Pike» or a list became Quinn alone and Rowan was dropped in silence. Here each word
the resolved person does not explain (by the directory's own measure, `_word`; the filler `textmatch` ignores is
skipped) is read by the same resolver: another person there and the send is refused naming them all, before any
question. `contact` is one person: several go as one `send_to` with one `sends` entry each (V2-965).

An address is an identity (V2-965): contacts that share an address or a number with the resolved person reach the
same place, so they are ONE recipient, never another person his words name (`places`).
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


def places(c: dict, d) -> set[str]:
    """Where this contact is reached — its addresses, numbers (their last nine digits) and channel handles."""
    out = {str(a).strip().lower() for a in d._emails(c)} | {str(ch.get(k) or "").strip().lower()
                                                           for ch in d.channels(c) for k in ("handle", "chatId")}
    out |= {d._digits(t)[-9:] for t in d._phones(c) if len(d._digits(t)) >= d._PHONE_MIN_DIGITS}
    return out - {""}


def refusal(who: str, hits: list[dict], d) -> dict | None:
    """The refusal of a send whose words name several people — all of them named, nothing sent — or None."""
    here = places(hits[0], d)
    if not (also := [c for c in others_named(who, hits, d) if not places(c, d) & here]):
        return None
    people = [str(x.get("name") or "") for x in [hits[0], *also]]
    return {"ok": False, "say": "widgets.messages.refusal_several_people", "say_args": {"names": ", ".join(people)},
            "people": people, "error": f"several_people — «{who}» nombra a varias personas ({', '.join(people)}): "
                                       f"`contact` lleva UNA; a varias, una entrada de `sends` por persona (una sola llamada)."}
