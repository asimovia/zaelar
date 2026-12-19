"""A numeric claim about data is published only if it matches its evidence — whole, not just the number.

The model states each numeric claim of its reply as structure: who (entity), when (period), what (metric), which way
(direction) and how much (value), naming the evidence it rests on. The evidence is what a tool of this run — or of an
earlier run, still valid — returned. A claim that does not match ALL of it blocks the publication: the run repairs it
once or stays silent. The checker never chooses a tool and never reads the reply's prose.

Three classes of claim (v3.1 §1.10 bis):
  · against STRUCTURED evidence (it carries a value): the whole match, as always;
  · against TEXT evidence (a read with no structure): its value is among the figures of that text, which the host's
    adapter read from the tool's output — this package reads no text. A KNOWN LIMIT: against a text, the entity,
    the period and the metric are not compared — a true figure said of the wrong thing passes; only structured
    evidence gives that;
  · DERIVED (the model counted or computed it from what it read): it cites evidence of THIS run, names its operation
    and its operands — each one a figure of that evidence — and its value is what the operation gives from them. A
    value this run already refused cannot come back as derived. With the door closed, a derived claim matches nothing.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from conversation.types import Evidence

TABLE = "evidence"


@dataclass(frozen=True)
class Claim:
    entity: str
    period: str
    metric: str
    direction: str
    value: float
    evidence_id: str
    derived: bool = False
    op: str = ""                              # a derived figure's operation (OPS)
    operands: tuple[float, ...] = ()          # …and what it was computed from, each a figure of its evidence
    cites: tuple[str, ...] = ()               # a derived figure's evidence: every id it cites (`evidence_id` first)
    unit: str = ""
    candidate_id: str = ""
    set_id: str = ""

    @classmethod
    def from_args(cls, d: dict) -> "Claim":
        """Never raises: a value that is absent or not a number is NaN — and NaN never matches."""
        try:
            value = float(d.get("value"))
        except (TypeError, ValueError):
            value = math.nan
        ids = d.get("evidence_id", "")                # one id, or — a derived figure — the ids it rests on
        cites = tuple(str(i) for i in (ids if isinstance(ids, (list, tuple)) else (ids,)) if str(i))
        return cls(str(d.get("entity", "")), str(d.get("period", "")), str(d.get("metric", "")),
                   str(d.get("direction", "")), value, cites[0] if cites else "", d.get("derived") is True,
                   str(d.get("op", "")), _numbers(d.get("operands")), cites, str(d.get("unit") or ""),
                   str(d.get("candidate_id") or ""), str(d.get("set_id") or ""))


def _numbers(v) -> tuple[float, ...]:
    out = []
    for x in v if isinstance(v, (list, tuple)) else ():
        try:
            out.append(float(x))
        except (TypeError, ValueError):
            out.append(math.nan)             # an operand that is not a number matches no figure
    return tuple(out)


def _count(a: tuple) -> float:
    return float(len(a))


def _sum(a: tuple) -> float:
    return math.fsum(a)


def _difference(a: tuple) -> float:
    return a[0] - a[1] if len(a) == 2 else math.nan


def _mean(a: tuple) -> float:
    return math.fsum(a) / len(a)


def _ratio(a: tuple) -> float:
    return a[0] / a[1] if len(a) == 2 and a[1] else math.nan


def _percent(a: tuple) -> float:
    return 100 * _ratio(a)


def _product(a: tuple) -> float:
    """«300 pounds at 1.1936»: a quantity times a rate."""
    return math.prod(a) if len(a) >= 2 else math.nan


#: the operations a derived figure may declare, each from its operands, named by its function
OPS = {f.__name__[1:]: f for f in (_count, _sum, _difference, _mean, _ratio, _percent, _product)}


def _same(a: str, b: str) -> bool:
    return a.strip().casefold() == b.strip().casefold()


def _near(a: float, b: float) -> bool:
    return abs(a - b) <= 0.005 * max(1.0, abs(b))


def _sig(f: float) -> int:
    """How many significant digits `f` carries as written."""
    digits = f"{abs(f):.12g}".split("e")[0].replace(".", "").lstrip("0").rstrip("0")
    return max(1, len(digits))


def _exact(a: float, b: float) -> bool:
    """The same number, but for the float's own noise: a rounding is said exactly, never «about» a rounding."""
    return abs(a - b) <= 1e-9 * max(1.0, abs(b))


def _round_sig(f: float, k: int) -> float:
    """`f` rounded half-up to `k` significant digits."""
    if f == 0:
        return 0.0
    q = 10.0 ** (math.floor(math.log10(abs(f))) - k + 1)
    return math.floor(abs(f) / q + 0.5) * q


#: a figure said rounded is at most this far from the figure («18» for 18.3, never «1000» for 1499)
ROUNDING = 0.05


def _said_as(x: float, f: float, percent: bool = False, scaled: bool = True, min_sig: int = 1) -> bool:
    """`x` is figure `f` of a TEXT as a person says it, whatever its sign («down 4.98» stated as -4.98: which way is
    the claim's `direction`): the figure itself, or the figure rounded half-up to fewer significant digits and at
    most `ROUNDING` away from it («18» for 18.3, «5 million» for 4,987,210). A percent and its fraction are the same
    quantity only when one side says it is a percent (`percent`). Nothing else."""
    x = abs(x)
    units = _scaled(abs(f)) if scaled and _sig(x) > 1 else ()
    for g in ((abs(f), abs(f) * 100, abs(f) / 100) if percent else (abs(f),)) + units:
        if _near(x, g):
            return True
        roundings = (_round_sig(g, k) for k in range(min_sig, _sig(g)))
        if any(_exact(x, r) and abs(r - g) <= ROUNDING * g for r in roundings):
            return True
    return False


#: a derived result is said rounded to at least this many significant digits: one would let almost any integer be some
#: pair's result («40» for 37.6)
DERIVED_MIN_SIG = 2
#: the scales a figure is said in («123.8 million» for 123,767,642): thousands, millions, thousands of millions
SCALES = (1e3, 1e6, 1e9)


def _scaled(f: float) -> tuple:
    """`f` as said in each scale it reaches — the same figure in other units, never another figure. Only a claim with
    two significant digits or more is read in a scale: a bare «5» or «2» would match any figure of its magnitude."""
    return tuple(f / k for k in SCALES if f >= k)


def _is_percent(claim: "Claim") -> bool:
    """The claim says its figure is a percent (its metric names it)."""
    return "%" in claim.metric or "percent" in claim.metric.casefold()


def _value_in(x: float, figures: tuple, percents: tuple = (), percent: bool = False) -> bool:
    return math.isfinite(x) and any(_said_as(x, f, percent or f in percents) for f in figures)


def _distinct(operands: tuple, figures: tuple) -> bool:
    """Each operand is a figure of the evidence, and each figure is used once — `count` of one figure repeated counts
    nothing (whatever its sign: a change read from «down 4.98»)."""
    free = list(figures)
    for x in operands:                      # as a person says a figure: itself, rounded, or in a scale
        i = next((i for i, f in enumerate(free) if math.isfinite(x) and _said_as(x, f)), None)
        if i is None:
            return False
        free.pop(i)
    return True


def _derived(claim: Claim, cited: list, refused: tuple) -> str | None:
    """`cited`: the evidence the figure cites — a figure derived from two reads («how many more people does Japan have
    than Germany», one search each) cites both. Its operands are figures of THOSE, each once; never of any other
    evidence still valid (from a pool of figures almost any value is some operation's result)."""
    figures = tuple(f for ev in cited for f in ev.numbers + ((ev.value,) if ev.value is not None else ()))
    if not figures:
        return "no_figures"
    if any(_near(claim.value, v) for v in refused):
        return "was_refused"                              # a value refused in this run does not come back derived
    if claim.op not in OPS or not claim.operands:
        return "no_operation"
    if not _distinct(claim.operands, figures):
        return "operand"
    got = OPS[claim.op](claim.operands)
    ok = math.isfinite(got) and math.isfinite(claim.value) and _said_as(claim.value, got, scaled=False,
                                                                        min_sig=DERIVED_MIN_SIG)
    return None if ok else "derived_value"      # rounded to two significant digits at least, never in another scale


def mismatch(claim: Claim, ev: Evidence | None, this_run: frozenset = frozenset(), derived_open: bool = True,
             refused: tuple = (), evidence: dict | None = None) -> str | None:
    """Why the claim does not match its evidence, or None when it does. `refused`: values this run already refused;
    `evidence`: all the evidence still valid, where a derived figure's cited ids are looked up. Evidence of an earlier
    run still valid counts as this run's (its rows expire); `this_run` only tells them apart for the count."""
    if claim.derived:
        if claim.candidate_id or claim.set_id:
            return "derived_candidate"
        if not derived_open:
            return "derived_closed"
        known = evidence if evidence is not None else {claim.evidence_id: ev}
        cited = [known.get(i) for i in (claim.cites or (claim.evidence_id,))]
        if any(e and e.unit and e.candidate_id for e in cited):
            return "derived_offer"
        return "no_evidence" if not cited or None in cited else _derived(claim, cited, refused)
    if ev is None:
        return "no_evidence"
    if ev.candidate_id and (ev.candidate_id, ev.set_id) != (claim.candidate_id, claim.set_id):
        return "candidate"
    if ev.candidate_id and not _same(claim.unit, ev.unit):
        return "unit"
    if ev.candidate_id and ev.unit and ev.value != claim.value:
        return "value"
    if ev.candidate_id and (not _same(ev.entity, claim.entity) or not _same(ev.metric, claim.metric)):
        return "fact"
    if ev.value is None and ev.numbers:                   # a text: the value is one of its figures
        return None if _value_in(claim.value, ev.numbers, ev.percents, _is_percent(claim)) else "value"
    for field_name in ("entity", "period", "metric", "direction"):
        if not _same(getattr(claim, field_name), getattr(ev, field_name)):
            return field_name
    if ev.value is None or not math.isfinite(claim.value) or not _near(claim.value, ev.value):
        return "value"                                    # a structured value: the value itself, never a rounding
    return None


def detail(claim: Claim, why: str, ev: Evidence | None) -> dict:
    """What a refused claim said and what its evidence holds nearest to it — so a refusal can be judged afterwards
    (a figure the checker missed, or one the model made up). Bounded: three figures, six operands."""
    if claim.candidate_id or (ev and ev.candidate_id):
        return dict(why=why, evidence_id=ev.id if ev else "")
    figures = (ev.numbers + ((ev.value,) if ev.value is not None else ())) if ev is not None else ()
    near = sorted(figures, key=lambda f: abs(abs(f) - abs(claim.value)) if math.isfinite(claim.value) else 0)[:3]
    return dict(why=why, value=claim.value if math.isfinite(claim.value) else None, evidence_id=claim.evidence_id,
                derived=claim.derived, op=claim.op, operands=list(claim.operands[:6]), near=near,
                figures=len(figures))


def check(claims: list[Claim], evidence: dict[str, Evidence], this_run: frozenset = frozenset(),
          derived_open: bool = True, refused: tuple = ()) -> list[tuple[Claim, str]]:
    """The claims that do not match, each with why. `this_run`: the evidence ids a read of this run returned."""
    return [(c, why) for c in claims
            if (why := mismatch(c, evidence.get(c.evidence_id), this_run, derived_open, refused, evidence)) is not None]


def offer_reply(conv, r, cmd, steps, evidence, bad):
    """Only the offered facts can state prices. A repair cannot detach the rejected prose from its proof."""
    from dataclasses import replace
    from conversation.manager.ending import _emit
    began = conv.clock.mono_ms()
    sets = [res for _, res in steps if any(e.candidate_id and e.unit for e in getattr(res, "evidence", ()))]
    citations = [c for c in cmd.claims if c.candidate_id or any(i.startswith("ev_offer_") for i in c.cites)]
    if not sets and not citations and not r.offer_review:
        return cmd, False
    selected = {res.data["set_id"]: res.data["selected"] for res in sets
                if isinstance(res.data, dict) and res.data.get("selected")}
    prices = [evidence[c.evidence_id] for c in citations if c.evidence_id in evidence and evidence[c.evidence_id].unit]
    # A number alone carries neither its unit nor its owner. Only a complete non-price
    # fact can pass verbatim alongside priced offers, never a figure borrowed from it.
    literal = set()
    for res in sets:
        if res.data.get("plain_answer") and not res.data.get("selected"):
            literal.add(res.data["answer"])
        for row in res.data["candidates"]:
            if selected.get(res.data["set_id"], row["candidate_id"]) != row["candidate_id"]:
                continue
            for item in row.get("facts", ()):
                if item.get("monetary"):
                    continue
                label, value = item.get("label"), str(item.get("value"))
                literal.update((value, f"{label} {value}", f"{row['title']} · {label} · {value}"))
    numeric = any(ch.isdecimal() for ch in cmd.text) or (conv.figures and conv.figures(cmd.text)[0])
    unsupported = sets and numeric and cmd.text.strip() not in literal
    required = bool(prices or r.offer_review or (citations and bad) or unsupported)
    if not required:
        return cmd, False
    r.offer_review = True
    if not bad and (not prices or any(selected.get(e.set_id, e.candidate_id) != e.candidate_id for e in prices)):
        bad.append((citations[0] if citations else Claim.from_args({}), "offer_required"))
    for ev in prices or [None]:
        _emit(conv, "command", r, command="offer_review", verdict="refused" if bad else "verified",
              event_id=conv.ids.new("ev"), cause_id=ev.set_id if ev else "", ms=conv.clock.mono_ms() - began,
              origin="evidence", destination="reply", set_id=ev.set_id if ev else "",
              candidate_id=ev.candidate_id if ev else "")
    if not bad:
        lines = [f"{e.entity} · {format(e.value, '.15g')} {e.unit} · {e.period}" for e in prices]
        for c in citations:
            ev = evidence[c.evidence_id]
            if not ev.unit:
                lines.append(f"{ev.entity} · {ev.metric} · {format(c.value, '.15g')}")
        cmd = replace(cmd, text="\n".join(lines))
    return cmd, True


def publication(conv, r, claims, evidence):
    from conversation.manager.ending import _emit
    began = conv.clock.mono_ms()
    for claim in claims:
        ev = evidence.get(claim.evidence_id)
        if ev and ev.candidate_id and ev.unit:
            _emit(conv, "command", r, command="offer_publication", verdict="allowed",
                  event_id=conv.ids.new("ev"), cause_id=ev.set_id, candidate_id=ev.candidate_id,
                  origin="reply", destination="mouth", ms=conv.clock.mono_ms() - began)


def remember(tx, items: tuple[Evidence, ...], now: int, ttl_ms: int) -> None:
    for ev in items:
        expires = min(now + ttl_ms, ev.expires_ms or now + ttl_ms)
        tx.put(TABLE, ev.id, {**ev.to_json(), "expires_ms": expires})


#: how many of the newest evidence rows a check reads: what a few runs returned, never the account's history
KEEP = 256


def valid(snapshot, now: int) -> dict[str, Evidence]:
    rows = {k: Evidence.from_json(r) for k, r in snapshot.recent(TABLE, KEEP) if r.get("expires_ms", 0) > now}
    latest = {}
    for ev in rows.values():
        if ev.unit and ev.candidate_id:
            key = ev.source, ev.entity
            latest[key] = max(latest.get(key, 0), ev.revision)
    return {k: e for k, e in rows.items() if not e.unit or e.revision >= latest.get((e.source, e.entity), 0)}


#: his newest entries read as his words: the bound the conversation window always read (TIMELINE does not widen it)
HIS_ROWS = 48


def his_words(conv, r) -> dict:
    """What the turn already carries, as TEXT evidence: his entries — the run's and those of the conversation window —
    by intervention (the figures he said are his, not invented: the host reads them, `Conversation.figures`), the
    NOW block, under its title (the time and date every turn shows, read off the same clock and zone; this minute's
    and the last one's, so a check across the minute stays true), and what the engine put in the prompt from its own
    stores, under its layer's title (HIM; TIMELINE's lines of what ended, the clock times of its lines and his turns — a
    clock time with its spoken forms, as NOW's — and what he said there, every turn of his and what an episode quotes
    of him). Never our lines, nor what an episode quotes of our replies: what we said is no evidence for itself."""
    from conversation.composer.compose import CONTENT, INBOX
    from conversation.manager.order import HIS_WORDS
    from conversation.types import Evidence
    if conv.figures is None:
        return {}
    texts = {e.refs.intervention_id: str(getattr(e.body, "text", "") or "") for e in r.ctx.batch.values()
             if e.is_user and e.refs.intervention_id}
    for _k, row in conv.store.view(conv.account).recent(INBOX, HIS_ROWS):
        body = (row.get("env") or {}).get("body") or {}
        if row.get("kind") in CONTENT and body.get("intervention_id"):
            texts.setdefault(body["intervention_id"], str(body.get("text") or ""))
    from conversation.composer.blocks import Title
    now = conv.clock.now_ms()
    out = {Title.NOW.value: Evidence(Title.NOW.value, Title.NOW.value.lower(), numbers=_now_figures(conv, now))}
    for title, known in (r.known or {}).items():        # the operator's decision 2026-11-24: the engine's own data
        numbers, percents, ids = conv.figures("\n".join((known["text"], known.get("his", ""))))
        spoken = [x for h, m in known["clocks"] for x in _spoken(h, m)]
        out[title] = Evidence(title, title.lower(), numbers=tuple(dict.fromkeys([*numbers, *spoken])),
                              percents=tuple(percents), identifiers=tuple(ids))
    for iv, text in texts.items():                      # an entry with no figure in digits is evidence too: a derived
        numbers, percents, ids = conv.figures(text)     # figure may cite what he asked, its operands read elsewhere
        out[iv] = Evidence(iv, HIS_WORDS, numbers=tuple(numbers), percents=tuple(percents), identifiers=tuple(ids))
    return out


def _now_figures(conv, now: int) -> tuple[float, ...]:
    """The NOW block's figures, for this minute and the last one, with the same instant in its other spoken forms — as
    a duration is also itself in its other units (`figures.durations`): the 12-hour hour and the hour.minute readings
    («4:36 PM», «las 4 y 36», «las 16.36» are all 16:36)."""
    from datetime import datetime, timedelta, timezone
    from conversation.composer.blocks import now_block
    from conversation.manager.ending import _zone
    out: list[float] = []
    for t in (now, now - 60_000):
        off, name = _zone(conv, t)
        local = datetime.fromtimestamp(t / 1000, tz=timezone(timedelta(minutes=off)))
        spoken = _spoken(local.hour, local.minute)
        out += [x for x in (*conv.figures(now_block(t, off, name, None, ""))[0], *spoken) if x not in out]
    return tuple(out)


def _spoken(hour: int, minute: int) -> tuple[float, ...]:
    """A clock time in its spoken forms: the 12-hour hour and the hour.minute readings."""
    twelve = hour % 12 or 12
    return (float(hour), float(minute), float(twelve), round(hour + minute / 100, 2), round(twelve + minute / 100, 2))


def unsourced(conv, text: str, claims, evidence: dict, *, declared: bool, identifiers: bool) -> list:
    """The operator's decision (2026-11-25): the figures of a reply it may not say as they are — (a) `declared`: one
    the model DECLARED as a datum it read (not derived) whose value is in no source at all, said as a person says it
    (`_value_in`: rounded, in a scale) — any read still valid, his words, TIMELINE, HIM, FOCUS, NOW: a stale citation
    with the value in sight is no invention; (b) `identifiers`: an IDENTIFIER it did not declare — a phone, an
    account, a code (`figures.identifiers`) — that no source holds; with its prefix or without it, one holding the
    other is the same. A year, a height, a count it did not declare is never one. [(case, figure)]."""
    seen = tuple(x for ev in evidence.values() for x in (*ev.numbers, *ev.percents, ev.value) if x is not None)
    held = {i for ev in evidence.values() for i in ev.identifiers}
    out: list[tuple[str, float | str]] = [("a", c.value) for c in claims if declared and not c.derived
                                          and math.isfinite(c.value) and not _value_in(c.value, seen)]
    return out + [("b", i) for i in (conv.figures(text)[2] if identifiers else ())
                  if not any(i in h or h in i for h in held) and ("b", i) not in out]


def cut(conv, text: str, missing: list, line: str) -> tuple[str, int]:
    """The reply without the sentences that carry a figure it may not say, and the language's line in their place —
    the rest goes out; a reply that was only those sentences is the line."""
    def carries(s: str) -> bool:
        numbers, _percents, ids = conv.figures(s)
        return any(v in numbers if case == "a" else v in ids for case, v in missing)
    whole = conv.words.sentences(text)
    kept = [s for s in whole if not carries(s)]
    return " ".join([*kept, line]).strip(), len(whole) - len(kept)


#: the line in place of a sentence whose figure had no source, and what the one round to read it asks
LOOKED_UP = "figure_looked_up"
FIGURES_READ = ("these figures have no source: read them (recall, read_widget, web_search, reopen_task), or say you "
                "will look them up, or — if you computed one — declare it derived with its operation and operands; "
                "never say them from memory")


def read_or_cut(conv, r, cmd, evidence: dict, steps: list, *, block: bool, last_try: bool):
    """A reply's figures it may not say as they are (`unsourced`, his rules: identifiers on, declared off): one round
    to read them — None, the round is in `steps` —, then only the sentence that carries one leaves and the language's
    line goes in its place (the reply returned with its text cut). With none, the reply as it is."""
    import dataclasses
    from conversation.manager.ending import _emit
    from conversation.manager.say import _line
    from conversation.ports import ToolCall, ToolResult
    missing = (unsourced(conv, cmd.text, cmd.claims, evidence,
                         declared=bool(conv.prefs("cut_unsourced_declared", False)),
                         identifiers=bool(conv.prefs("cut_unsourced_identifiers", True)))
               if not block and conv.figures and conv.words else [])
    if not missing:
        return cmd
    figures, cases = [v for _c, v in missing], [c for c, _v in missing]
    if not r.figures_round and not last_try:
        r.figures_round = True
        _emit(conv, "command", r, command="figures_round", figures=figures, cases=cases)
        steps.append((ToolCall("claims", "claims_check", {}), ToolResult("refused", data={
            "unsourced": figures, "do": FIGURES_READ})))
        return None
    text, removed = cut(conv, cmd.text, missing, _line(conv, LOOKED_UP, r))
    _emit(conv, "command", r, command="figures_cut", figures=figures, cases=cases, sentences=removed)
    return dataclasses.replace(cmd, text=text)


def count_sources(conv, r, claims, this_run: frozenset, his: dict) -> None:
    """A published reply's claims by what they rest on — his words, TIMELINE, HIM, a read of an earlier run still
    valid: counted, each source its own command."""
    from conversation.manager.ending import _emit
    cited = [i for c in claims for i in (c.cites or (c.evidence_id,))]
    counts = {"evidence_timeline": sum(e == "TIMELINE" for e in cited), "evidence_him": sum(e == "HIM" for e in cited),
              "evidence_focus": sum(e == "FOCUS" for e in cited),
              "evidence_his_words": sum(1 for e in cited if e in his and e not in ("TIMELINE", "HIM", "FOCUS")),
              "evidence_earlier_run": sum(1 for e in cited if e not in his and e not in this_run)}
    for command, n in counts.items():
        if n:
            _emit(conv, "command", r, command=command, claims=n)


def annotate(conv, r, bad, evidence: dict, steps=()) -> None:
    """In shadow (the `claims_block` preference off, operator 2026-11-24) a reply goes out as the model wrote it: each figure that
    matches no evidence is only said — which, why, and its source: `ours` when a reply of ours already said it, else
    `none` — with the figures of the text it declared no claim for (`unclaimed`), said even when they are all there
    is. What we said is what TIMELINE and FOCUS quote of us and a read's lines of this run said by us (a recall's
    `who: assistant` or `episode` — his words in one are evidence already)."""
    from conversation.manager.ending import _emit
    said = [known.get("ours", "") for known in (r.known or {}).values()]       # TIMELINE's, FOCUS's
    said += [str(x.get("text") or "") for _call, res in steps if isinstance(getattr(res, "data", None), dict)
             for x in res.data.get("lines") or () if isinstance(x, dict) and x.get("who") in ("assistant", "episode")]
    ours = set(conv.figures("\n".join(said))[0]) if conv.figures else set()
    _emit(conv, "claims_unsourced", r, claims=[why for _c, why in bad], unclaimed=r.unclaimed,
          detail=[detail(c, why, evidence.get(c.evidence_id)) for c, why in bad],
          sources=["ours" if c.value in ours else "none" for c, _why in bad])
