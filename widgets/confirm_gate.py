"""widgets/confirm_gate.py — «is this the same question I already asked?», how to ask it,
and whether there is anything to ask at all.

Extracted from the voice provider (2026-09-02, architecture ratchet: 3551 lines over a 3493 ceiling, and the
ratchet's instruction is to EXTRACT, never to raise the number). These were the natural first cut because
they are the only pair in that file that needs NOTHING from it — verified before moving, not assumed: no
module global, no helper, no `_spawn`. The dependency runs one way, so the provider imports them back and
nothing else changed.

WHAT IS HERE. `_similar_pending` answers whether a confirmation now being raised is really the one already
waiting — the check that stops the agent asking the same irreversible question twice with slightly different
words. `_human_confirm_question` turns the raw action into the sentence a person actually hears. `decide`
is the whole gate's verdict for one data-op, and it is the piece V2-707 F6 added.

## V2-707 F6 — A NUMBER THAT CONTRADICTS THE ORDER IS NOT A CONFIRMATION

Measured in session `080b96a7` (2026-09-16, i=10753→10794). He had just described three all-day items on
the 17th and said «Can you clean the three?». The gate answered «Voy a borrar 5 citas del 2026-09-17. Es
permanente. ¿Las borro?», he said «Yes.», and five rows went.

The number in that sentence is not an accident — V2-693 put it there on purpose, because «a confirmation
that does not count what it takes away is a confirmation you say yes to without looking». What it never
did is COMPARE. Three and five are not a question and its answer; they are two different claims about the
same act, and a «yes» to a contradiction authorises nothing. So the gate now measures both halves —
`nucleo/asked_count.named` reads the count the ORDER put on it, `radius` reads the count the DATA gives —
and when they disagree it refuses, names both and lists the rows. Nothing is registered, so a later «yes»
has nothing to execute.

Same subtraction one step over: a range with NOTHING in it used to be registered as a confirmation whose
«question» was the statement «No hay ninguna cita que borrar en ese tramo.» (heard at i=10600). A
confirmation with no question in it can only be answered by accident, and `rows.plan` already decided this
correctly for the generic door — nothing matched is a misunderstanding, never a yes/no.

## V2-707 F6 — AND EVERY SENTENCE HERE COMES FROM THE LANGUAGE TABLE

V2-682 moved the two `danger.py` gates into `i18n/langs.py` and left this module composing its own prose,
so thirty seconds after «Do not speak Spanish» the operator heard both sentences above in Castilian
(i=10600, i=10765), plus `clear_all`'s own `confirm_q` from the manifest (i=10427). None of the three is a
`notify`/`say` call or an assignment to a spoken field — they are RETURN values, the one shape V2-682's
prose ratchet cannot see, which is why the leak was invisible until he heard it.

A widget's `confirm_q` stays in its manifest — that is where a widget's rails belong — and is now looked
up in the i18n bundle first (`widgets.<id>.confirm.<action>`), exactly as V2-694 did for widget names, so
the shipped Castilian is the DEFAULT rather than the only thing there is.
"""
from __future__ import annotations

from string import Formatter

from loguru import logger


def similar_pending(req: str, pendings: list[dict]) -> bool:
    """Is `req` the errand one of `pendings` already is? The flow door's own yardstick (V2-844 F2: one measure for «the
    same errand», `open_flows.lexical`), so this check and the route can never disagree. Two different requests (a
    motorbike, a flat) never fold."""
    from nucleo.errands import open_flows as _flow
    return _flow.lexical(req, [{"request": str(p.get("request") or "")} for p in (pendings or [])]) is not None


def _out_label(platform) -> str:
    """The app's name as the operator says it — he hears «por Telegram», never «por telegram»."""
    return {"whatsapp": "WhatsApp", "telegram": "Telegram", "email": "correo"}.get(
        str(platform or "").strip().lower(), "")


def _say():
    """The operator's language table. Every sentence this module hands him comes from here (V2-707 F6)."""
    from i18n import langs as _lg
    return _lg.current_language()


def _confirm_q(wid: str, action: str, spec: dict) -> str:
    """The widget's own confirmation question, in the operator's language.

    The manifest keeps writing it — a widget's declared shape IS its rails, and a widget the operator wrote
    himself has nothing else. The bundle key is consulted FIRST so the sentences the repo ships travel to
    every language the way widget names do since V2-694, instead of reaching an English session in
    Castilian (measured i=10427: «¿Vacío la agenda entera? Es permanente.»)."""
    raw = str((spec or {}).get("confirm_q") or "").strip()
    try:
        from i18n import runtime as _rt
        return _rt.text(f"widgets.{wid}.confirm.{action}", raw).strip() or raw
    except Exception:  # noqa: BLE001
        return raw


# ── THE RADIUS: how many rows this call would touch, and which ──────────────────────────────────────────

def radius(wid: str, action: str, payload: dict) -> dict | None:
    """`{"n", "names", "kept", "span"}` for a call whose scope is COUNTABLE, else None.

    None is not a failure: most actions name one item and the count adds nothing. What this answers is the
    question the door needs before it can tell a confirmation from a contradiction — «how many rows is
    this, really». It reads the window and the keepers from the SAME module the action itself uses
    (`agenda/sweep.py`), never re-derived here: a question that counts differently from the deletion it
    gates is worse than no question."""
    wid, action = (wid or "").strip().lower(), (action or "").strip()
    if wid == "agenda" and action in ("clear_range", "clear_all"):
        try:
            from widgets.agenda import data as _ag, sweep as _sweep
            rows = [m for m in (_ag.load_db().get("meetings") or []) if isinstance(m, dict)]
            if action == "clear_all":
                return {"n": len(rows), "names": [str(m.get("title") or "?") for m in rows],
                        "kept": [], "span": ""}
            lo, hi = _sweep.window(payload or {})
            keep = _sweep.keep_list(payload or {})
            inside = [m for m in rows if lo <= str(m.get("date") or "") <= hi]
            doomed = [m for m in inside if not _sweep.kept(m, keep)]
            sp = _say()
            span = (sp.sweep_span_one.format(since=_day(lo)) if hi == lo
                    else sp.sweep_span_range.format(since=_day(lo), until=_day(hi)))
            return {"n": len(doomed), "names": [str(m.get("title") or "?") for m in doomed],
                    "kept": [m for m in inside if _sweep.kept(m, keep)], "span": span,
                    "where": _calendar_of(doomed, _ag.load_db())}
        except Exception:  # noqa: BLE001
            return None
    if action.startswith("rows."):
        try:
            from widgets import rows as _rows
            p = _rows.plan(wid, action.split(".", 1)[1], payload or {})
            if p.get("ok"):
                return {"n": int(p.get("n") or 0), "names": list(p.get("names") or []),
                        "kept": [], "span": ""}
            if p.get("error") == _rows.NOTHING_MATCHED:
                return {"n": 0, "names": [], "kept": [], "span": ""}
        except Exception:  # noqa: BLE001
            return None
    return None


def count(wid: str, action: str, payload: dict) -> int | None:
    """How much THIS call takes, counted by the widget itself (its `radius` in `data.py`, read by
    `act_policy.declared_radius`): the ONE count the question says (`{n}`), the row keeps and the yes counts again
    (V2-950 P5). None — the widget does not count this act."""
    from nucleo.acts import frontend as _fe          # the acts' public face (importing `act_policy` alone cycles)
    return _fe.declared_radius((wid or "").split("::", 1)[0].strip().lower(), action, payload or {})


def scope_mismatch(wid: str, action: str, payload: dict, order: str) -> dict:
    """The order named a count and the radius resolved to a different one → `{"asked", "n", "names",
    "sentence"}`; `{}` when the two agree, when he named no number, or when this call cannot be counted.

    This is the whole of F6's first half and it is a rail on CONSEQUENCE: it neither reads intent nor
    decides what he meant. Two measurements of the same act disagree, so the door does not act."""
    asked = None
    try:
        from nucleo import asked_count as _ac
        asked = _ac.named(order)
    except Exception:  # noqa: BLE001
        return {}
    if asked is None:
        return {}
    r = radius(wid, action, payload)
    if not r or not r.get("n") or int(r["n"]) == int(asked):
        return {}
    sp = _say()
    names = "; ".join(f"«{t}»" for t in (r.get("names") or [])[:8])
    return {"asked": int(asked), "n": int(r["n"]), "names": list(r.get("names") or []),
            "sentence": sp.scope_mismatch.format(asked=asked, n=r["n"], names=names)}


def listed(names: list, cap: int = 6) -> str:
    """«a», «b» y «c» — the rows a question names, the rest counted (`sweep_keeping_more`)."""
    sp, shown = _say(), [f"«{n}»" for n in names[:cap]]
    return ", ".join(shown) + (sp.sweep_keeping_more.format(n=len(names) - cap) if len(names) > cap else "")


def _day(iso: str) -> str:
    """A date as he hears it — «jueves 3/12» — never «2026-12-03»; the date itself when it cannot be read."""
    from datetime import date
    from i18n import langs
    try:
        d, wd = date.fromisoformat(str(iso)), tuple(langs.current_language().weekdays or ())
    except (TypeError, ValueError):
        return str(iso)
    near = 0 <= (d - date.today()).days < 27                  # a day this month or the next weeks: its weekday and number
    num = f"{d.day}" if near else f"{d.day}/{d.month}"
    return f"{wd[d.weekday()]} {num}" if len(wd) == 7 else f"{d.day}/{d.month}"


def _calendar_of(rows: list, db: dict) -> str:
    """« de tu calendario «Personal»» when every row goes from ONE named calendar, else ""."""
    ids = {str(m.get("googleCalendarId") or "") for m in rows}
    cal = next((c for c in (db.get("google") or {}).get("calendars", []) if len(ids) == 1 and c.get("id") in ids), None)
    return _say().sweep_where.format(name=cal["summary"]) if cal and cal.get("summary") else ""


def _sweep_question(r: dict) -> str:
    """The agenda sweep's own sentence, composed from the table (V2-693's number, F6's language)."""
    sp = _say()
    kept = r.get("kept") or []
    if not r.get("n"):
        return (sp.sweep_nothing_keeping.format(n=len(kept)) if kept else sp.sweep_nothing)
    keeping = ""
    if kept:
        names = ", ".join(f"«{m.get('title')}»" for m in kept[:3])
        keeping = sp.sweep_keeping.format(names=names) + (
            sp.sweep_keeping_more.format(n=len(kept) - 3) if len(kept) > 3 else "")
    tpl = sp.sweep_confirm_one if int(r["n"]) == 1 else sp.sweep_confirm_many
    return tpl.format(n=r["n"], span=(r.get("span") or "").strip(), keeping=keeping, where=r.get("where") or "",
                      names=listed(r.get("names") or []))


def _human_confirm_question(wid: str, action: str, payload: dict) -> str:
    """The sentence he hears for one irreversible act: its own question (`own_question`), or none."""
    return own_question(wid, action, payload) or ""


#: The facts a question names (V2-950 P5b, D-a): what the act already DECLARES — its selector (`ref`), its `slots`
#: (to whom, by which channel, with which text), how much (`{n}`) and when (the call's `run_at`, `circuit.later.said`).
#: A spoken text is cut at this many characters, and says it goes on (D-11 keeps today's 180: the operator's to change).
SPOKEN_TEXT = 180


def facts(wid: str, action: str, payload: dict) -> dict | None:
    """The blanks of this call's question, from its declared facts and the card's own reading (`confirm_values`): the
    call's fields, `item` (its selector's label, `named` its piece), `who` (with its channel), `text` (spoken, cut at
    `SPOKEN_TEXT`; `says` its piece), `when`, `n`. None — a fact the call carries
    cannot be named (D-b: never «“”»; the door asks «which?» instead)."""
    from nucleo.workers import exit_risk
    from widgets import refs, runtime
    p = dict(payload or {})
    spec = ((runtime.get(wid) or {}).get("actions") or {}).get(action) or {}
    card = exit_risk._card_values(wid, action, p)
    out = {k: (", ".join(str(x.get("name") if isinstance(x, dict) else x) for x in v) if isinstance(v, (list, tuple))
               else str(v).strip()) for k, v in p.items()}
    out = {k: v for k, v in {**out, **card}.items() if v}       # a fact unknown is ABSENT: its blank asks nothing
    out["named"] = out["says"] = ""                              # the pieces said only when the call carries them
    out["listed"] = card.get("listed", "")                       # the rows the card names, when it names them
    sp = _say()
    field = refs.id_field_for_action(wid, action)
    if field and str(p.get(field) or "").strip():
        got = refs.resolve(wid, action, "", dict(p))       # a name where its id goes: the row it names
        rid = got.payload.get(field) if got.ok else p[field]
        out["item"] = (card.get("item") or refs.label_for(wid, field, rid) or refs.label_for(wid, field, p[field])
                       or (str(rid) if refs.ref_spec(wid, action)["open"] else ""))   # open: his words, as they are
        if not out["item"]:
            return None                                  # the thing it acts on cannot be named
        out["named"] = sp.data_confirm_item.format(item=out["item"])
    slots = spec.get("slots") if isinstance(spec.get("slots"), dict) else {}
    key = {role: str((s or {}).get("key") or "") for role, s in slots.items() if isinstance(s, dict)}
    if "recipient" in key or exit_risk.family(wid, action, p) == "send":
        raw = "" if (slots.get("recipient") or {}).get("from") == "card" else out.get(key.get("recipient", ""), "")
        who = card.get("who") or _ob.shown_who(wid, action, p) or ", ".join(_ob.who_of(wid, action, p)) or raw
        if not who:
            return None                                  # a send says to whom, always (D-c)
        via = card.get("channel") or _out_label(p.get(key.get("channel", ""))) or str(p.get(key.get("channel", "")) or "")
        out["who"] = f"{who} ({via})" if via else who    # and by which channel, always (D-c)
    text = " ".join(str(p.get(key.get("text", "")) or card.get("text") or "").split())
    if text:
        out["text"] = text[:SPOKEN_TEXT] + (sp.q_text_more if len(text) > SPOKEN_TEXT else "")
        out["says"] = sp.q_text.format(text=out["text"])
    from nucleo.circuit import later                   # a call for later says WHEN, whatever its card (V2-953 #6)
    out["when"] = card.get("when") or later.said(p)
    if (n := count(wid, action, p)) is not None:
        out["n"] = str(n)
    return out


def own_question(wid: str, action: str, payload: dict) -> str | None:
    """The act's ONE question to him, whoever asks it (the turn's gate, a task's exit door): its declared sentence
    (`confirm_q`, in his language) with this call's facts in its blanks (`facts`; `says`, `named` and `when` are said
    only when the call carries them) — '' when the act declares no sentence; None when a fact it needs cannot be named
    (D-b: never a sentence with a hole — the door asks «which?»)."""
    if wid == "agenda" and action == "clear_range":      # its scope is a span of the agenda: the sweep says it
        r = radius(wid, action, payload)
        return _sweep_question(r) if r else _say().sweep_confirm_bare
    try:
        from widgets import runtime
        spec = ((runtime.get(wid) or {}).get("actions") or {}).get(action) or {}
        tpl = _confirm_q(wid, action, spec)
        from nucleo.workers import exit_risk
        if not tpl and exit_risk.family(wid, action, payload) == "send":
            tpl = _say().send_ready_confirm              # a send with no verb of its own: the one send line
            if int(exit_risk._card_values(wid, action, payload).get("parts") or 1) > 1:
                tpl = _say().send_ready_confirm_many     # ONE order of several messages: each person with her text
        if action == "send_to" and str((payload or {}).get("objective") or "").strip():
            tpl = _say().send_to_confirm_mandate          # its yes is the mandate for the exchange that follows
        got = facts(wid, action, payload) if tpl else None
        r = radius(wid, action, payload) if not tpl else None
    except Exception as e:  # noqa: BLE001 — unread: nothing it can name, so no question (fails closed)
        logger.debug(f"confirm_gate: {wid}:{action} question unread ({e!r})")
        return None
    if not tpl:                                          # asked by its scope (a sweep of rows): the sweep says it
        return _sweep_question(r) if r else ""
    if got is None or any(key and key not in got for _l, key, _s, _c in Formatter().parse(tpl)):
        return None                                      # a fact it needs cannot be named: «which?», never a hole
    q = tpl.format(**got)
    if got.get("when") and "{when}" not in tpl and "?" in q:   # a sentence with no slot for it still says when
        q = q[:q.rindex("?")] + got["when"] + q[q.rindex("?"):]
    return q if "?" in q else _say().data_confirm_needs_q.format(q=q)


def bound(wid: str, action: str, payload: dict) -> dict:
    """The call bound to the item it names NOW (the card's `bound(action, payload)`, when it declares one): what the row
    keeps and his yes runs, so a list that moves between the question and the yes never moves the act (P5b)."""
    try:
        from widgets import hooks
        got = hooks.call(wid, "bound", action, dict(payload or {}), wait=hooks.PASSING_S)
        return dict(payload or {}) if got is hooks.NONE else dict(got)    # NONE: the call as it came
    except Exception as e:  # noqa: BLE001 — unread: the call as it came
        logger.debug(f"confirm_gate: {wid}:{action} not bound ({e!r})")
        return dict(payload or {})


def asks_which(wid: str, action: str, payload: dict) -> dict:
    """The «which?» a question that cannot name its item asks instead (D-b), every door alike: the `asks` mark and the
    rows its selector could name."""
    from widgets import refs
    from widgets.contract import ASKS_WHICH
    field = refs.id_field_for_action(wid, action) or ""
    return {**ASKS_WHICH, "candidates": [str(i["label"]) for i in refs._ref_index(wid) if i.get("field") == field][:6]}


def decide(wid: str, action: str, payload: dict, order: str = "") -> dict:
    """The gate's whole verdict for ONE irreversible data-op, in the shape the caller acts on:

      · `{"kind": "ask", "question": …}`        — register the confirmation and ask it;
      · `{"kind": "mismatch", "sentence": …}`   — the order's count and the radius disagree: say both,
                                                  register NOTHING (a «yes» must have nothing to execute);
      · `{"kind": "empty", "sentence": …}`      — nothing matches, so there is nothing to confirm;
      · `{"kind": "refused", "sentence": …}`    — the act itself would refuse this call (`contract.would_refuse`):
                                                  nothing is registered and nobody is asked.

    It lives here rather than in the provider's closure for the reason the whole module exists: it needs
    nothing from that file, and the provider is at its ceiling.
    """
    wid, action = (wid or "").strip().lower(), (action or "").strip()
    if not wid:
        return {}
    try:                                    # the act is asked FIRST: a «yes» must have something that can run
        from widgets import contract as _contract
        refused = _contract.would_refuse(wid, action, payload or {})
    except Exception:  # noqa: BLE001
        refused = None
    if refused and refused.get("unknown"):    # ids its selector does not hold: a selector that names nothing (P5b)
        return {"kind": "which", "wid": wid, "action": action, **asks_which(wid, action, payload or {})}
    if refused:
        from nucleo.request import refusal_line as _rl
        return {"kind": "refused", "refusal": refused, "wid": wid, "action": action,
                "sentence": _rl.speakable(wid, refused) or str(refused.get("message") or "")}
    mis = scope_mismatch(wid, action, payload or {}, order or "")
    if mis:
        return {"kind": "mismatch", "sentence": mis["sentence"], "asked": mis["asked"], "n": mis["n"],
                "names": mis["names"], "wid": wid, "action": action}
    n = count(wid, action, payload or {})                # the widget's own count rules; the gate's own only where
    if n is None and (r := radius(wid, action, payload or {})) is not None:   # the widget counts nothing
        n = int(r.get("n") or 0)
    if n == 0:                                           # nothing would go: no question, it already is so (P5)
        return {"kind": "empty", "wid": wid, "action": action, "n": 0}
    q = _human_confirm_question(wid, action, payload or {})
    if not q:                                            # a fact it cannot name: «which?», never a question with a hole
        return {"kind": "which", "wid": wid, "action": action, **asks_which(wid, action, payload or {})}
    return {"kind": "ask", "question": q, "wid": wid, "action": action, "n": n,
            "op": {"action": action, "payload": payload or {}}}


# The act's own question is every door's: the lower layer that asks on his behalf reads it through this seam.
from nucleo import on_his_behalf as _ob  # noqa: E402
_ob.ACT_QUESTION = own_question
