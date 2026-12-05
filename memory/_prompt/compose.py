"""`compose_state` — the SHARED STATE both brains read: small, ordered, in the operator's language (V2-027).

  A. **QUIÉN ERES** — the mission (state.mission, seeded at init from `langs`; `mission_fallback` until then).
  B. **QUIÉN TIENES DELANTE** — the operator, the critical facts and tastes, the durable state fields, the open
     widgets, the live processes and rails, and the salient durable profile — errands apart from facts.
  C. **HOY, EN ESQUEMA** — the day's episodes (V2-865): when, what he opened with, how it ended. Rendered by
     `day_block()` into the prompt's live TAIL, not into this cached block; the stats are counted here.
  D. **DE QUÉ ÍBAIS HABLANDO** — the last few lines of the short term (a cut, never a model summary).

A DIRECT read (µs, no LLM, no retriever), cached off the hot path (`memory/state_cache`). The readers it
calls are looked up on the package (`_p()`), so a patch on `memory._prompt` governs them.
"""
from __future__ import annotations

from .. import state as _state

_STATE_RENDERED = {"assistant_name", "operator_name", "language", "treatment", "location", "recent", "topics",
                   "open_widgets", "activity", "sessions", "mission", "rails", "rules",
                   "maximized_widget", "front_reported", "assistant_name_epoch"}   # V2-903 screen · V2-929 bookkeeping

_RAIL_STATUS = {"searching": "buscando", "playing": "sonando", "paused": "en pausa",
                "sin_resolver": "SIN RESOLVER"}

#: Pills about an ERRAND, not about him: what he asked for (`request`) and what an errand delivered (`result`).
_ERRAND_KINDS = frozenset({"request", "result"})


def _p():
    from memory import _prompt
    return _prompt


def compose_state(*, mission_fallback: str = "") -> tuple[str, str, dict]:
    """`(block, operator_name, stats)`. Best-effort: `('', '', {...})` when memory is unavailable."""
    stats = {"has_state": False, "state_fields": 0, "short_count": 0, "short_chars": 0,
             "salient_count": 0, "has_mission": False, "op": "", "day_count": 0, "day_chars": 0}
    try:
        st = _state.read()
    except Exception:
        return "", "", stats
    op = (st.get("operator_name") or "").strip()
    stats["op"] = op
    mission = (st.get("mission") or "").strip() or (mission_fallback or "").strip()
    stats["has_mission"] = bool(mission)

    sit, crit = _situation(st, op)
    stats["state_fields"] = len(sit)
    stats["has_state"] = bool(sit)

    # AN ERRAND IS NOT A FACT ABOUT THE PERSON (V2-337): under one «dalo por sabido» list the agent opened a monitor
    # search talking about CARS, and 3 of 5 live slots were errands. The distiller writes a delegated task as
    # `request`, the circuit writes what an errand delivered as `result`; both stay VISIBLE (hiding them makes an
    # agent forget what it was asked) but are not presented as things known about him.
    salient: list[str] = []
    errands: list[str] = []
    try:
        for m in _p().salient_long(limit=5, max_chars=440):
            t = (m.get("text") or "").strip().replace("\n", " ")
            if not t:
                continue
            # An ASK is never an outcome, and a delivery nobody checked is never «done» (its verdict says which).
            # A neutral marker the model reads, never a label in one language: the kind, and a result's verdict
            # when it is not `met` (its code, from the one verdict vocabulary).
            if m.get("kind") == "request":
                errands.append(f"· [request] {t[:140]}")
            elif m.get("kind") == "result" and (m.get("verdict") or "met") != "met":
                errands.append(f"· [result {m.get('verdict')}] {t[:140]}")
            else:
                (errands if m.get("kind") in _ERRAND_KINDS else salient).append(f"· {t[:140]}")
    except Exception:
        pass
    stats["salient_count"] = len(salient)
    stats["errand_count"] = len(errands)

    day = _day_lines()
    stats["day_count"] = len(day)
    stats["day_chars"] = sum(len(x) for x in day)

    convo: list[str] = []
    short_chars = 0
    try:
        for m in _p().recent_short(limit=5, max_chars=550):
            t = (m.get("text") or "").strip().replace("\n", " ")
            if t:
                # A fact pill carries no sentence in his language; what it MEANS for the model is the one line its
                # owner declared (`meta.means`), read here beside it (INI-083).
                convo.append(f"· {t[:180]}" + (f" ({m['means']})" if m.get("means") else ""))
                short_chars += len(t)
    except Exception:
        pass
    stats["short_count"] = len(convo)
    stats["short_chars"] = short_chars

    if not (mission or sit or salient or errands or convo):
        return "", op, stats
    return _render(mission, sit, salient, errands, convo, crit), op, stats


#: The day's schema in the prompt is read at the TAIL (`live_state`), not in this cached block: in the state, thirty
#: thousand characters before his words, the model answered «I need the name» three times with the name
#: in front of it (measured 2026-11-09); the tail is where the facts of the turn are read.
def day_block() -> str:
    """HOY, EN ESQUEMA — the day's episodes as lines for the live tail of the prompt, fresh on every call (µs read),
    or "" when the day holds nothing beyond the live window."""
    day = _day_lines()
    if not day:
        return ""
    return ("HOY, EN ESQUEMA (lo de las últimas horas, de más antiguo a más reciente; lo que sigue en la ventana no "
            "se repite). Si te pide algo de esto, el dato ESTÁ aquí o en `recall` con SUS palabras — nunca digas que "
            "no tienes acceso a lo de antes:\n" + "\n".join(day))


#: The day's schema in the prompt: at most this many characters — ~550 tokens on every turn (V2-865). 1400 held four
#: episodes; a morning after a busy evening has seven, and the one dropped first was the one he meant (2026-11-09).
_DAY_MAX_CHARS = 2200


def _hhmm(ts: float) -> str:
    from datetime import datetime as _dt
    try:
        return _dt.fromtimestamp(float(ts)).strftime("%H:%M")
    except (TypeError, ValueError, OSError, OverflowError):
        return "?"


def _day_lines() -> list[str]:
    """C · one line per episode of the day, oldest first, the most recent kept when the budget bites."""
    try:
        episodes = _p().day_ledger()
    except Exception as e:  # noqa: BLE001 — the state is best-effort; the day is left out and said so
        import logging as _logging
        _logging.getLogger("zaelar.memory.prompt").debug(f"compose_state: the day's ledger unreadable ({e!r})")
        return []
    lines: list[str] = []
    for e in episodes:
        span = _hhmm(e["start"]) + (f"–{_hhmm(e['end'])}" if e.get("end") and e["end"] - e["start"] >= 60 else "")
        n = int(e.get("turns") or 0)
        line = f"· {span}" + (f" ({n} turnos)" if n > 1 else "") + f" él: «{e['u'][:110]}»"
        if e.get("a"):
            line += f" → tú: «{e['a'][:120]}»"
        if n > 2 and e.get("last_a") and e["last_a"] != e.get("a"):
            line += f" · al final: «{e['last_a'][:80]}»"
        lines.append(line)
    while lines and sum(len(x) for x in lines) > _DAY_MAX_CHARS:
        lines.pop(0)                       # the oldest episode goes first; the recent ones are what he means
    return lines


def _situation(st: dict, op: str) -> tuple[list[str], list[str]]:
    """B · the situational lines and the critical facts. What is on screen is NOT here: this block is served from a
    cache, and a cached screen went stale (refactor2710-08: 48 of 552 measured turns said «empty» over open cards).
    The screen is read live, once, by the turn's own live state."""
    sit: list[str] = []
    # IDENTITY WITHOUT AMBIGUITY (2026-09-09): renamed «Johnny», it greeted the OPERATOR as «Johnny». The OPERATOR
    # goes FIRST in the sentence — the small model takes the first name it sees as the vocative. Never «⚠️» here:
    # that marker is reserved for the critical facts (pinned by test_the_limit_is_the_last_thing_read.py).
    from genome import persona
    aname = str(st.get("assistant_name") or "").strip() or persona.default_name(st.get("language"))
    if op:
        sit.append(f"El operador se llama {op}: para dirigirte a él usa «{op}» y SOLO «{op}». Tú te llamas "
                   f"{aname} — «{aname}» eres TÚ (y es tu palabra de activación), JAMÁS un modo de llamarle "
                   f"a él.")
    else:
        # Before his name is known too (V2-929): the mission no longer names the agent, so this line is where it learns
        # its name — the catalogue's default or the one he gave it.
        sit.append(f"Te llamas {aname}.")
    if st.get("treatment"):
        sit.append(f"Trato preferido: {st['treatment']}.")
    # Spoken rules are rows of the rules table since V2-806: the voice turn composes them, not memory.
    if st.get("location"):
        sit.append(f"Ubicación: {st['location']}.")
    # CRITICAL safety facts (allergies, conditions) ALWAYS, outside the salient ranking: forgetting one is a safety
    # failure. The writer's guard marks them `meta.critical='health'`.
    try:
        crit = _p().critical_facts(limit=6)
    except Exception:
        crit = []
    if crit:
        sit.append("⚠️ CRÍTICO (tenlo SIEMPRE presente): " + " · ".join(crit))
    # Tastes are ACTIVE state, on their own line: in the top-5 ranking they always lost their seat.
    try:
        gustos = _p().tastes(limit=6)
    except Exception:
        gustos = []
    if gustos:
        sit.append("GUSTOS Y PREFERENCIAS suyos (dalo por sabido, sin buscar): " + " · ".join(gustos))
    for k, v in st.items():                    # the custom scalar fields of the state: his durable «stack»
        if k in _STATE_RENDERED:
            continue
        if isinstance(v, (str, int, float)) and str(v).strip():
            sit.append(f"{k.capitalize().replace('_', ' ')}: {v}.")
    sit += _processes(st) + _rails(st)
    return sit, crit


def _processes(st: dict) -> list[str]:
    """What runs, when no live worker session does (`activity`). A live session is NOT rendered here (V2-878 §2): the
    turn's running-errands block says it once, with its id and its card, read fresh each turn — and its changing phase,
    rendered here in the middle of the shared state, broke the prompt cache for everything after it every turn."""
    if any(isinstance(s, dict) and (s.get("goal") or s.get("phase")) for s in (st.get("sessions") or [])):
        return []
    activity = [str(a).strip() for a in (st.get("activity") or []) if str(a).strip()]
    return ["Tareas en marcha ahora: " + "; ".join(a[:80] for a in activity[:6]) + "."] if activity else []


def _rails(st: dict) -> list[str]:
    """Rails with a LIVE run (V2-042): what is being searched, what plays, the unresolved searches he can resume."""
    rails = [a for a in (st.get("rails") or []) if isinstance(a, dict) and (a.get("label") or "").strip()]
    if not rails:
        return []
    lines = []
    for a in rails[:5]:
        status = _RAIL_STATUS.get(str(a.get("status") or ""), str(a.get("status") or ""))
        line = f"  · [{str(a.get('kind') or '?')}] {status}: «{str(a['label']).strip()[:90]}»"
        det = (str(a.get("detail") or "")).strip()
        if det:
            line += f" — {det[:80]}"
        att = int(a.get("attempts") or 0)
        if att > 1:
            line += f" ({att} intentos)"
        lines.append(line)
    return ["Rails en curso (conducciones tuyas):\n" + "\n".join(lines)]


def _render(mission: str, sit: list[str], salient: list[str], errands: list[str], convo: list[str],
            crit: list[str]) -> str:
    parts: list[str] = []
    if mission:
        parts.append("── QUIÉN ERES ──\n" + mission)
    if sit or salient or errands:
        b = "── QUIÉN TIENES DELANTE (trátalo como sabido de siempre; salúdalo por su nombre sin volver a preguntar) ──"
        if sit:
            b += "\n" + "\n".join(sit)
        if salient:
            b += "\n[Lo que sabes de él, dalo por sabido sin buscar]\n" + "\n".join(salient)
        if errands:
            # Says what they ARE and nothing about what to do: «ignore» and «handle» are both measured failures.
            b += ("\n[Encargos que te hizo en algún momento — NO son hechos sobre él, y que lo pidiera no dice "
                  "cómo acabó. No empieces a trabajar en uno salvo que él lo saque en este turno]\n"
                  + "\n".join(errands))
        parts.append(b)
    if convo:
        parts.append("── DE QUÉ ÍBAIS HABLANDO (lo más reciente primero; el último MANDA si hay contradicción) ──\n"
                     + "\n".join(convo))
    # V2-490 — THE LIMIT AGAIN, LAST, AS A CHECK AND NOT AS BIOGRAPHY: with «⚠️ CRÍTICO» present, 2 of 4 rounds
    # still proposed pasta to a coeliac. Here it is the last thing read, worded as a check on what it is about to
    # say, governed by the CLASS of the fact (`meta.critical`) — no domain word anywhere.
    if crit:
        parts.append("── LÍMITES QUE NO PUEDES SALTARTE ──\n"
                     + "⚠️ " + " · ".join(crit) + "\n"
                     + "Antes de PROPONERLE nada que vaya a comer, beber, tomar o hacer, compruébalo contra esa "
                       "línea: si no la cumple, NO lo nombres y ofrécele otra cosa. Proponerlo y matizarlo "
                       "después cuenta como habérselo propuesto.")
    return "\n\n".join(parts)
