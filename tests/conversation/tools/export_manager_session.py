"""Turn a session the conversation manager itself recorded into ear signals, every word a token. For the dialogues.

    ./.venv/bin/python -m tests.conversation.tools.export_manager_session <events.jsonl> --out <dir> --name d1
        [--review <file>]

`export_envelopes.py` reads the archive of the path the manager replaced; this one reads the manager's own events
(`conv_ear`, `conv_inbox`, the voice's edges, the interims), which carry what the ear decided and when: each onset,
each provider end with its probability, each close with its window, each discard. The output replays through
`conversation.replay` and reproduces HIS side of the session — the same pieces, at the same instants — whatever the
manager under test then does with them.

Writes `<name>.jsonl` (the signals, times relative to the session's first one) and prints, per intervention that
closed with words, its index, its close's probability, whether its transcript ended a sentence, how long after the
previous close its voice rose and whether the recorded agent spoke in between. `--review` also writes those lines with
his words beside them, for the person who labels the thoughts: that file holds the original text and never leaves the
machine. Nothing of the text, the names or the ids reaches the fixture: a word is `wNNNN`, stable within the session.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tests.conversation.tools.export_envelopes import Tokens, _spread

DEVICE = "d1"
#: the marks a provider closes a sentence with (the language packs declare theirs; the recorded provider used these)
SENTENCE_END = (".", "?", "!", "…")


def _events(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        payload = row.get("payload")
        row["p"] = json.loads(payload) if isinstance(payload, str) and payload else (payload or {})
        rows.append(row)
    rows.sort(key=lambda r: (r["ts_ms"], r.get("id", 0)))
    return rows


class Words:
    """His words as he said them, split on spaces — for a bench that runs a REAL model in memory (`flashbrain_bench`);
    never written to a fixture."""

    @staticmethod
    def of(text: str) -> list[str]:
        return text.split()


def convert(rows: list[dict], words: bool = False) -> tuple[list[dict], list[dict]]:
    """(signals, pieces). A piece is one intervention that closed with words: what the labels are written over.
    `words`: keep his words (in memory only) instead of tokens; a typed entry is his text, or its tokens."""
    tok = Words() if words else Tokens()
    signals: list[dict] = []
    pieces: list[dict] = []
    text_of = {r["p"].get("refs", {}).get("iv"): str(r["p"].get("text") or "")
               for r in rows if r["kind"] == "conv_inbox" and r["label"] == "accepted"}
    seq, rev, last_close, spoke, onset_of = 1, 0, None, False, {}
    for r in rows:
        kind, label, p, t = r["kind"], r["label"], r["p"], int(r["ts_ms"])
        iv = (p.get("refs") or {}).get("iv")
        if kind == "vad" and p.get("edge") in ("on", "off"):
            signals.append({"sig": "VadEdge", "endpoint": DEVICE, "edge": "rise" if p["edge"] == "on" else "fall",
                            "t_ms": t})
        elif kind == "interim" and str(p.get("text") or "").strip():
            rev += 1
            words = tok.of(p["text"])
            signals.append({"sig": "WordSpan", "stream": DEVICE, "seq": seq, "revision": rev, "final": False,
                            "words": _spread(words, max(t - 40 * len(words), 0), t), "window": [t, t]})
        elif kind == "conv_ear" and label == "typed":
            signals.append({"sig": "TypedSubmit", "endpoint": DEVICE, "client_id": iv or f"c{len(signals)}",
                            "text": " ".join(tok.of(text_of.get(iv, ""))), "t_ms": t})
        elif kind == "conv_ear" and label == "onset":
            onset_of[iv] = int(p.get("t_onset_ms") or t)
        elif kind == "conv_ear" and label in ("tentative", "extended"):
            signals.append({"sig": "EotHint", "stream": DEVICE, "source": "flux",
                            "kind": "eager" if label == "tentative" else "resumed", "prob": p.get("eot_prob"),
                            "t_ms": t})
        elif kind == "conv_ear" and label == "closed":
            text = text_of.get(iv, "")
            words = tok.of(text)
            t0, t1 = int(p.get("t0_ms") or t), int(p.get("t1_ms") or t)
            rev += 1
            signals.append({"sig": "WordSpan", "stream": DEVICE, "seq": seq, "revision": rev, "final": True,
                            "words": _spread(words, t0, max(t1, t0 + len(words))), "window": [t0, t]})
            terminal = text.rstrip().endswith(SENTENCE_END)
            signals.append({"sig": "EotHint", "stream": DEVICE, "source": "flux", "kind": "end",
                            "prob": p.get("eot_prob"), "t_ms": t, "terminal": terminal})
            pieces.append({"n": len(pieces), "words": len(words), "prob": p.get("eot_prob"), "terminal": terminal,
                           "onset_ms": onset_of.get(iv, t0), "close_ms": t,
                           "gap_ms": None if last_close is None else onset_of.get(iv, t0) - last_close,
                           "agent_spoke": spoke, "_text": text})
            seq, rev, last_close, spoke = seq + 1, 0, t, False
        elif kind == "conv_mouth" and label == "started":
            spoke = True
            signals.append({"sig": "AgentLine", "endpoint": DEVICE, "t_ms": t})
    return signals, pieces


def relative(signals: list[dict], pieces: list[dict]) -> None:
    def times(s: dict):
        return [s[k] for k in ("t_ms",) if k in s] + list(s.get("window", ())) + [x for w in s.get("words", ())
                                                                                  for x in w[1:3]]
    base = min(t for s in signals for t in times(s))
    for s in signals:
        if "t_ms" in s:
            s["t_ms"] -= base
        if "window" in s:
            s["window"] = [x - base for x in s["window"]]
        if "words" in s:
            s["words"] = [[w, a - base, b - base, c] for w, a, b, c in s["words"]]
    for p in pieces:
        p["onset_ms"] -= base
        p["close_ms"] -= base


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    ap.add_argument("events")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--review", help="also write the pieces WITH his words here (private: never commit it)")
    args = ap.parse_args(argv)
    signals, pieces = convert(_events(Path(args.events)))
    if not signals:
        print("no signal in that file", file=sys.stderr)
        return 1
    relative(signals, pieces)
    signals.sort(key=lambda s: s["t_ms"] if "t_ms" in s else s["window"][1])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{args.name}.jsonl", "w", encoding="utf-8") as fh:
        for s in signals:
            fh.write(json.dumps(s, sort_keys=True) + "\n")
    for p in pieces:
        print(json.dumps({k: v for k, v in p.items() if not k.startswith("_")}))
    if args.review:
        with open(args.review, "w", encoding="utf-8") as fh:
            for p in pieces:
                fh.write(f"{p['n']:3d} gap={p['gap_ms']} prob={p['prob']} term={int(p['terminal'])} "
                         f"agent={int(p['agent_spoke'])} t={p['onset_ms'] // 1000}-{p['close_ms'] // 1000} | "
                         f"{p['_text']}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
