"""voice_lock.py — «Stick to my voice»: only the enrolled voice reaches the brain (V2-651 F1, behind a switch).

The browser fingerprints every speech segment against the voice it enrolled first (`frontend/app/lib/speaker-id.js`,
which measured in SHADOW until now) and, while the switch is on, sends each verdict here over the room's data channel
(`zaelar-speaker`), plus the switch itself and whether a voice is enrolled at all (`zaelar-voicelock`). The
conversation's ear guard (`nucleo/conversation_host/guards.py`) asks `admit_now()` before anything else: a turn whose
segments were all judged ANOTHER voice (a TV, someone across the room) is dropped there, before any model runs.

ON BY DEFAULT (2026-11-21) and SAFE BY CONSTRUCTION — never deaf to him by accident: switch off, no voice enrolled
yet, NO verdict for the turn (failing closed waits for a classifier measured on labelled sessions: today's put some of
his own orders at a distance of 16), or any segment judged his → it passes. Only a turn whose every verdict says
«another voice» is dropped. Verdicts are consumed by the decision that reads them; `judged` keeps them for the log.

OFF LANGUAGE (R4, 2026-11-24) — a SHADOW mark, never a discard: a turn of at most `SHORT_WORDS` words none of which is
in the configured language's packs and one of which is in another language's (`i18n.packs.vocabulary`) is marked
`off_language` on the guard's `conv_ear voice_lock` event, and goes in. The packs' vocabulary is a screen's, not a
language model: it misreads loanwords and a request to switch language, so dropping on it waits for a measured
language-ID signal. Never marked while the first run is still finding his language.
"""
from __future__ import annotations

import logging
import time
from collections import deque

_log = logging.getLogger("zaelar.voice.voice_lock")

#: How long a verdict may arrive after the turn's transcript: the browser closes a segment on ~300 ms of silence,
#: which can land just after the STT's final. Paid only while the switch is on and a voice is enrolled.
GRACE_S = 0.6
_SLACK_S = 0.5          # a verdict this much older than the utterance's onset belongs to an earlier one
_FALLBACK_S = 10.0     # with no onset known, how far back a verdict may still speak for this turn

_state: dict = {"on": False, "enrolled": False, "verdicts": deque(maxlen=64), "judged": []}


def set_state(on: bool, enrolled: bool) -> None:
    """The browser's switch and whether it holds an enrolled voice (`zaelar-voicelock`)."""
    _state["on"] = bool(on)
    _state["enrolled"] = bool(enrolled)
    if not (_state["on"] and _state["enrolled"]):
        _state["verdicts"].clear()   # off, or a voice being re-learned: what was judged against the old one is void


def note_verdict(label: str, now: float | None = None, dist: float | None = None) -> None:
    """One segment's verdict (`zaelar-speaker`): `operator`, `other` or `known:<id>`, and its distance (for the log)."""
    lab = str(label or "").strip()
    if lab and lab != "enroll":
        _state["verdicts"].append((time.time() if now is None else now, lab, dist))


def decide(*, on: bool, enrolled: bool, labels: list[str]) -> tuple[bool, str]:
    """PURE: `(keep, reason)` for one turn from the switch, the enrolment and its segments' verdicts."""
    if not on:
        return True, "off"
    if not enrolled:
        return True, "no_enrollment"
    if not labels:
        return True, "no_verdict"
    if "operator" in labels:
        return True, "operator"
    return False, "other_voice"


#: A turn this short is judged by its words' language: longer ones carry enough for the provider's own language model.
SHORT_WORDS = 2


def off_language(text: str, code: str | None = None) -> bool:
    """PURE over the packs: is this short turn another language's and not the account's? `code`: the account's."""
    from i18n import langs, packs
    words = packs.WORD.findall(str(text or "").lower())
    if not words or len(words) > SHORT_WORDS:
        return False
    if code is None:
        if langs.first_run_auto():
            return False
        code = langs.current_code()
    own = packs.vocabulary(code)
    if any(w in own for w in words):
        return False
    others = [c for c in (*packs.PRESET, *packs.generated_codes()) if c != code]
    return any(w in packs.vocabulary(c) for c in others for w in words)


def _labels_since(since: float) -> list[str]:
    _state["judged"] = [{"label": lab, "dist": d} for ts, lab, d in _state["verdicts"] if ts >= since]
    return [v["label"] for v in _state["judged"]]


def judged() -> list[dict]:                     # the verdicts the last decision read, `{label, dist}`: the ear's log
    return list(_state["judged"])


def admit_now(onset: float = 0.0, now: float | None = None) -> tuple[bool, str]:
    """`admit` with no grace, for a judge that runs AFTER the turn closed (the conversation manager's ear closes past
    its provider's end of turn, after the browser's segment): never on a loop, never waits."""
    now = time.time() if now is None else now
    since = (onset - _SLACK_S) if onset and onset <= now else (now - _FALLBACK_S)
    keep, why = decide(on=_state["on"], enrolled=_state["enrolled"], labels=_labels_since(since))
    _state["verdicts"].clear()
    return keep, why


def judged_other(onset: float, now: float | None = None) -> bool:
    """Is the voice that rose at `onset` another person's? READ ONLY — nothing is consumed: the close of that voice
    still judges it by its own verdicts (`admit_now`). True only with the switch on, a voice enrolled, at least one
    verdict since that onset and none of them his; an unknown onset or no verdict yet is False (it may be his)."""
    now = time.time() if now is None else now
    if not (_state["on"] and _state["enrolled"]) or not onset or onset > now:
        return False
    labels = [lab for ts, lab, _d in _state["verdicts"] if ts >= onset - _SLACK_S]   # read only: `judged` untouched
    return bool(labels) and "operator" not in labels


def state() -> dict:
    return {"on": _state["on"], "enrolled": _state["enrolled"], "pending": len(_state["verdicts"])}


# ── CALIBRATION (INI-078 item 4) ───────────────────────────────────────────────────────────────────────────────
# The browser's classifier is a speaker embedding whose verdict is a cosine to his enrolled voice; the threshold that
# turns it into «his» / «another voice» is a property of HIS mic and room, so it is read from three labelled sessions,
# never assumed: the page opened with `?spk_calib=alone|tv|both` tags every segment's row in the session log
# (`🎙️ speaker`, fields `cos` and `calib`). The threshold keeps ≥ 98 % of his own segments (never deaf to him) and is
# only proposed when it also rejects most of the TV's; setting it on the device (`?spk_thr=`) is the operator's call.

CALIB_LABELS = ("alone", "tv", "both")
CALIB_MIN_SEGMENTS = 15        # per labelled session (alone, tv) before a number is proposed
CALIB_KEEP_HIS = 0.98          # share of his own segments the threshold must keep
CALIB_MAX_TV_PASS = 0.10       # share of the TV's segments that may still pass for a threshold to be proposed


def calibrate(rows: list[dict]) -> dict:
    """PURE: the labelled segment rows (`{calib, cos}`) → per-label counts and quantiles, and the proposed threshold
    (`None`, with the reason, when there is too little or the voices do not separate on this mic)."""
    by: dict[str, list[float]] = {k: [] for k in CALIB_LABELS}
    for r in rows:
        lab, cos = r.get("calib"), r.get("cos")
        if lab in by and isinstance(cos, (int, float)):
            by[lab].append(float(cos))
    for v in by.values():
        v.sort()

    def q(v: list[float], p: float):
        return round(v[min(len(v) - 1, int(p * len(v)))], 3) if v else None

    out = {"n": {k: len(v) for k, v in by.items()},
           "quantiles": {k: {"p02": q(v, 0.02), "p50": q(v, 0.5), "p98": q(v, 0.98)} for k, v in by.items()},
           "threshold": None, "reason": ""}
    his, tv = by["alone"], by["tv"]
    if len(his) < CALIB_MIN_SEGMENTS or len(tv) < CALIB_MIN_SEGMENTS:
        out["reason"] = f"too few labelled segments (alone {len(his)}, tv {len(tv)}; need {CALIB_MIN_SEGMENTS} each)"
        return out
    thr = his[int((1 - CALIB_KEEP_HIS) * len(his))]
    tv_pass = sum(c >= thr for c in tv) / len(tv)
    out.update(tv_pass=round(tv_pass, 3), his_kept=round(sum(c >= thr for c in his) / len(his), 3))
    if by["both"]:
        out["both_pass"] = round(sum(c >= thr for c in by["both"]) / len(by["both"]), 3)
    if tv_pass > CALIB_MAX_TV_PASS:
        out["reason"] = f"the TV passes {tv_pass:.0%} at the threshold that keeps his voice — not separable on this mic"
        return out
    out["threshold"] = round(thr, 3)
    return out


def calibration_rows(paths) -> list[dict]:
    """The labelled `🎙️ speaker` rows of the session logs at `paths` (JSONL)."""
    import json
    rows = []
    for p in paths:
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    if '"calib"' not in line:
                        continue
                    try:
                        ev = json.loads(line)
                    except ValueError:
                        _log.debug("calibration: a torn line in %s skipped", p)
                        continue
                    if ev.get("kind") == "client" and ev.get("calib") in CALIB_LABELS:
                        rows.append({"calib": ev["calib"], "cos": ev.get("cos"), "t_ms": ev.get("t_ms")})
        except OSError as e:
            _log.warning("calibration: %s not readable: %s", p, e)
    return rows


def _main(argv: list[str]) -> int:
    import argparse
    import glob
    import json
    import os
    ap = argparse.ArgumentParser(prog="python -m voice.voice_lock",
                                 description="Propose the speaker threshold from the labelled sessions.")
    ap.add_argument("cmd", choices=["calibrate"])
    ap.add_argument("--hours", type=float, default=72, help="session logs modified within this window (default 72)")
    ap.add_argument("--logs", default="", help="the sessions folder (default: the engine's own)")
    a = ap.parse_args(argv)
    folder = a.logs or os.path.join(os.getenv("ZAELAR_LOG_DIR") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".meshkore", "logs"), "sessions")
    cut = time.time() - a.hours * 3600
    paths = [p for p in glob.glob(os.path.join(folder, "*.jsonl")) if os.path.getmtime(p) >= cut]
    print(json.dumps(calibrate(calibration_rows(paths)), indent=2))
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(_main(sys.argv[1:]))
