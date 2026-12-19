"""The blocks of the state the model sees, each thing ONCE (§«Cómo ve el modelo el estado»):

  HIM           who he is, as the host's snapshot keeps it
  NOW           the time and the device with the voice
  OPEN          what is open in the ledger (the person's requests, a reserved effect), newest first, under a budget
  TIMELINE      today: what is folded, then the turns and what ended (`composer/timeline.py`)
  INPUT         the batch, each entry with its id, channel and state

Pure functions of plain data. No word of a language is chosen here: titles are the contract's names, contents come
from the ledger, the turns and the batch. What the host keeps — its tasks, what it owes the person — reaches the state
as the blocks the host reads (`Memory.state_blocks`), never as a copy in this ledger.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import Enum

from conversation import envelopes as E
from conversation.ledger.items import in_course
from conversation.types import LOST_REASONS, Coverage, EnvelopeKind, ItemKind


class Title(Enum):
    NOW, OPEN, INPUT, VOICE_LOST, HIM, FOCUS = "NOW", "OPEN", "INPUT", "VOICE LOST", "HIM", "FOCUS"


def now_block(now_ms: int, tz_offset_min: int, tz_name: str, voice_endpoint: str | None,
              lang: str) -> str:
    """His local time, with its zone named and its offset: a time with no zone is read as whatever the model guesses."""
    t = datetime.fromtimestamp(now_ms / 1000, tz=timezone(timedelta(minutes=tz_offset_min)))
    sign, off = ("+" if tz_offset_min >= 0 else "-"), abs(tz_offset_min)
    parts = [f"{t.strftime('%a %Y-%m-%d %H:%M')} {tz_name or 'UTC'} (UTC{sign}{off // 60:02d}:{off % 60:02d})"]
    if voice_endpoint:
        parts.append(f"voice: {voice_endpoint}")
    if lang:
        parts.append(f"lang: {lang}")
    return f"{Title.NOW.value} " + " · ".join(parts)


def _line(row: dict) -> str:
    d = row.get("data") or {}
    bits = [f"[{row['id']}] {row['kind']} · {row['state']}"]
    what = d.get("summary") or (act_summary(d["tool"], d.get("args") or {}) if d.get("tool") else "")
    if what:                                    # an effect names its act: never «an effect» the model must guess
        bits.append(str(what))
    if row.get("owner", "conversation") != "conversation":
        bits.append(f"owner {row['owner']}")
    if row.get("waiting_on"):
        bits.append(f"waiting on {row['waiting_on']}")
    return " · ".join(bits)


def act_summary(tool: str, args: dict) -> str:
    """What an act IS, as its reservation names it: the tool and its first plain arguments (`widget_action ·
    contactos · set_auto`) — read off the call, never a table of tools."""
    return " · ".join([str(tool)] + act_label(args).split(" · ")) if act_label(args) else str(tool)


def act_label(args: dict) -> str:
    """The call's first plain arguments, short (`contactos · set_auto`): how the act is named to him."""
    plain = [str(v).strip() for v in (args or {}).values() if isinstance(v, (str, int, float)) and not isinstance(
        v, bool) and str(v).strip() and len(str(v)) <= 40]
    return " · ".join(plain[:2])


def open_items(items: list[dict]) -> list[dict]:
    return [r for r in items if in_course(ItemKind(r["kind"]), r["state"])]


def open_block(items: list[dict], budget: int) -> str:
    """The open items, newest first, at most `budget`, and how many more there are."""
    rows = sorted(open_items(items), key=lambda r: (-r.get("updated_ms", 0), r["id"]))[:budget]
    hidden = len(open_items(items)) - len(rows)
    lines = [_line(r) for r in rows] + ([f"(+{hidden} more open)"] if hidden > 0 else [])
    return "\n".join([Title.OPEN.value, *lines])


def lost_block(now_ms: int, lost: list[tuple[int, str, str]]) -> str:
    """His voice that reached nothing whole before this text: when, which, and why (a fact, never a reading)."""
    return "\n".join([Title.VOICE_LOST.value] + [f"[{iv} · {max(0, now_ms - at) // 1000} s ago · {why}]"
                                                  for at, iv, why in lost])


def alerted(env: E.Envelope) -> bool:
    return (env.kind is EnvelopeKind.USER_UTTERANCE and env.body.coverage is Coverage.INCOMPLETE
            and (bool(env.body.text.strip()) or env.body.reason in LOST_REASONS))


def input_block(batch: tuple[E.Envelope, ...], tz_offset_min: int = 0) -> str:
    """Each entry with its id, channel and time — facts, never our protocol's words: an entry «closed» read to the
    model as «already answered». Coverage problems name the possible cut, including a lost capture
    with no words. The model decides whether there is a complete thought."""
    lines = [Title.INPUT.value]
    for f in entry_facts(batch, tz_offset_min):
        tag = " · ".join(x for x in (f["iv"], f["channel"], f["at"], f["tag"]) if x)
        lines.append(f"[{tag}] «{f['text']}»" if f["text"].strip() else f"[{tag}] No words received.")
    return "\n".join(lines)


def entry_facts(batch: tuple[E.Envelope, ...], tz_offset_min: int = 0) -> list[dict]:
    """What INPUT says of each entry of his — id, channel, time, coverage and its tag («possible cut», «amends …») — as
    facts: the same the model reads, so the run's `input` event shows what the model saw."""
    tz, out = timezone(timedelta(minutes=tz_offset_min)), []
    for env in batch:
        b = env.body
        cut = alerted(env)
        if cut or (env.kind in (EnvelopeKind.USER_UTTERANCE, EnvelopeKind.USER_TEXT) and str(b.text or "").strip()):
            alert = ("possible cut" + (f" ({b.reason})" if b.reason else "")) if cut else ""
            tag = " · ".join(x for x in (alert, f"amends {b.amends}" if b.amends else "") if x)
            coverage = getattr(b, "coverage", None)
            out.append({"iv": b.intervention_id, "channel": f"{env.channel}", "t": env.sealed_ms,
                        "at": datetime.fromtimestamp(env.sealed_ms / 1000, tz=tz).strftime("%H:%M:%S"),
                        "coverage": f"{getattr(coverage, 'value', coverage) or ''}", "tag": tag, "text": b.text})
    return out
