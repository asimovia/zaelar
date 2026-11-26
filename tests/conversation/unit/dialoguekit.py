"""The judge of a replayed dialogue: a real session's pieces, at their real instants, through the whole manager.

`play(name)` replays `fixtures/dialogues/<name>.jsonl` with a model that behaves as the worst honest one would: it
thinks for a while, ACTS whenever its batch carries a piece whose thought asks for an act — whole or not — thinks
again and replies. What it did is then read back from the manager's own events and the tools' record, never from the
script:

  `acts`   — each act that landed: when, and the pieces its run carried
  `lines`  — each answer said by voice: when, and the pieces it answered
  `voices` — each stretch of his voice that ended in words: (onset, close)

and judged by six questions (`verdict`): a thought acted on or answered in pieces (`split`), a piece acted on twice
(`twice`), a line of ours started inside his voice (`over`), an answer or an act that left a newer piece of his out
(`stale`), a piece no answer ever carried (`missed`: a manager that drops every waiting reply is never stale and
never speaks over him), and how many runs it took (`runs`).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from conversation.config import Config
from conversation.ports import Done, ToolCall
from conversation.replay import Replay, load
from conversation.testing.scripted_model import reply

FIX = Path(__file__).resolve().parents[1] / "fixtures" / "dialogues"
LABELS = json.loads((FIX / "labels.json").read_text())
NAMES = sorted(k for k in LABELS if not k.startswith("_"))
THINK_MS, AFTER_ACT_MS = 1800, 700         # the measured model: ~1.8 s to its first order, ~0.7 s after a receipt
#: his voice is his from this long after its rise (before it, the rise has not reached anybody) to its close
RISE_MS = 300


@dataclass
class Dialogue(Replay):
    name: str = ""
    piece_of: dict = field(default_factory=dict)      # intervention → the index of the piece it closed as

    def _pieces(self, ids: list[str]) -> list[int]:
        for kind, label, p in self.tel.events:
            if kind == "conv_ear" and label == "closed" and p["refs"]["iv"] not in self.piece_of:
                self.piece_of[p["refs"]["iv"]] = len(self.piece_of)
        return sorted(self.piece_of[i] for i in ids if i in self.piece_of)

    def _answer(self, ids: list[str]) -> list:
        lab = LABELS[self.name]
        pieces = self._pieces(ids)
        self.asked += 1
        think = lambda ms: (lambda: self.until(self.clock.now_ms() + ms))   # noqa: E731
        act = [ToolCall(f"a{self.asked}", "agenda_add", {"what": "+".join(map(str, pieces)), "n": self.asked}),
               think(AFTER_ACT_MS)] if set(pieces) & set(lab["acts"]) else []
        self.issued += bool(act)
        return [think(THINK_MS), *act, reply("ok " + "+".join(map(str, pieces)), complete=True), Done()]


def play(name: str, config: Config | None = None) -> Dialogue:
    sig = load((FIX / f"{name}.jsonl").read_text().splitlines())
    d = Dialogue(sig, think_ms=THINK_MS, config=config or Config(), name=name)
    d.run()
    d._pieces([])
    return d


def _carried(text: str) -> list[int]:
    return [int(x) for x in text.split(" ", 1)[1].split("+") if x.isdigit()] if " " in text else []


def acts(d: Dialogue) -> list[tuple[int, list[int]]]:
    """(when, the pieces its run carried) of every act that LANDED, from the gateway's receipts."""
    args = {eff: a for _n, a, eff in d.tools.calls if eff}
    out = []
    for kind, label, p in d.tel.events:
        if kind == "conv_effect" and label == "receipt" and p["refs"].get("effect") in args:
            out.append((p["t_ms"], [int(x) for x in args[p["refs"]["effect"]]["what"].split("+") if x]))
    return out


def lines(d: Dialogue, channel: str | None = "voice") -> list[tuple[int, list[int]]]:
    """(when, the pieces it answers) of every ANSWER that went out by voice (`channel=None`: by any channel): the
    pieces its run read, and those of a reply that waited for his voice and that it took over (`absorbed`: one answer
    for both)."""
    when = [p["t_ms"] for kind, label, p in d.tel.events if kind == "conv_mouth" and label == "say"]
    iv_of = {r["id"]: r["env"]["refs"].get("intervention_id") for r in d.conv.inbox.rows()}
    took: dict = {}
    for kind, label, p in d.tel.events:
        if kind == "conv_run" and label == "command" and p.get("command") == "absorbed":
            took.setdefault(p["refs"]["run"], []).extend(
                d.piece_of[iv_of[e]] for e in p["batch_envs"] if iv_of.get(e) in d.piece_of)
    return [(t, sorted(set(_carried(o.text) + took.get(o.run_id, [])))) for t, o in zip(when, d.mouth.orders, strict=True)
            if (channel is None or channel in o.channels) and o.text.startswith("ok")]


def voices(d: Dialogue) -> list[tuple[int, int, int]]:
    """(piece, onset, close) of every stretch of his voice that ended in words."""
    onset = {p["refs"]["iv"]: p["t_onset_ms"] for kind, label, p in d.tel.events
             if kind == "conv_ear" and label == "onset"}
    return [(d.piece_of[p["refs"]["iv"]], onset[p["refs"]["iv"]], p["t_ms"]) for kind, label, p in d.tel.events
            if kind == "conv_ear" and label == "closed"]


def verdict(d: Dialogue) -> dict:
    lab, did, said, heard = LABELS[d.name], acts(d), lines(d), voices(d)
    assert len(heard) == lab["pieces"], f"the replay heard {len(heard)} pieces, the session had {lab['pieces']}"
    closed = {piece: close for piece, _o, close in heard}
    out: dict = {"split": [], "twice": [], "over": [], "stale": []}
    told = {piece for _t, carried in lines(d, None) for piece in carried}
    out["missed"] = [piece for piece in range(lab["pieces"]) if piece not in told]
    for t, carried in did + said:
        for thought in lab["thoughts"]:
            if set(carried) & set(thought) and not set(thought) <= set(carried):
                out["split"].append((thought, carried))
        newer = [p for p, close in closed.items() if close < t and carried and p > max(carried)]
        if newer:
            out["stale"].append((carried, newer))
    for piece in range(lab["pieces"]):
        if sum(piece in carried for _t, carried in did) > 1:
            out["twice"].append(piece)
    for t, carried in said:
        for piece, on, close in heard:
            if on + RISE_MS < t < close:
                out["over"].append((carried, piece))
    out["runs"] = d.tel.labels("conv_run").count("conv_run/started")
    out["acts"], out["lines"] = len(did), len(said)
    return out
