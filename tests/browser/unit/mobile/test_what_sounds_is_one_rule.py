"""4.735 — what sounds is ONE rule with two readers: the engine's (`state_decl.stop_of` on the report fields, the audio
output of `producers.spec`) and the phone's (`state-reporter.js` `stopsOf`/`soundsBy`). Both read `what_sounds_cases.json`;
this is the engine's half, the .mjs of 4.735 the phone's. Disarm: drop the audio-output condition here → the no-channel countdown
case goes red."""

import json
from pathlib import Path

from widgets import producers, state_decl as decl

CASES = json.loads(Path(__file__).with_name("what_sounds_cases.json").read_text())["cases"]


def _sounds(man: dict, report: dict) -> bool:
    sp = producers.spec(man)
    if not sp or sp["output"] != "audio":
        return False
    stops = {f: got[1] for f, s in decl.report_fields(man.get("state")).items() if (got := decl.stop_of(s))}
    return any(f in report and report[f] == when for f, when in stops.items())


def test_the_engine_reads_every_case_as_written() -> None:
    for c in CASES:
        assert _sounds(c["manifest"], c["report"]) is c["sounds"], c["name"]
