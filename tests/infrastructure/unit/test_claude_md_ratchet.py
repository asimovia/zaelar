# CLAUDE.md is RULES; the diary is its own file — and neither may grow past being readable (2026-09-15).
#
# The operator, looking at a 394KB CLAUDE.md that was 80% decision log: «no sé por qué tienes que mencionar ahí
# números de tarea o cosas así. Se supone que ese archivo es para setear las reglas… dónde se encuentra el
# contexto, las listas de tareas y qué reglas necesitamos seguir para trabajar con este proyecto».
#
# He is right, and the size was the symptom of the category error. Three invariants now:
#   · CLAUDE.md stays SMALL — it is loaded whole by every agent on every session, so a decision entry there is
#     a tax on every turn of every session forever. The diary goes to the `docs/decisions` note;
#   · the DIARY has its own ceiling, paid by ARCHIVING byte-for-byte into `docs/decisions-archive` and leaving a
#     one-line citation — never by deleting (that history is the only record of what was already tried);
#   · every initiative cited in the archive stays cited in the live log — `test_roadmap_closure` requires a
#     delivered initiative to be written down somewhere findable, and an archive pass that drops an index line
#     would silently break that for whoever delivers next.
#
# Run: .venv/bin/pytest tests/infrastructure/unit/test_claude_md_ratchet.py -q
import re
from pathlib import Path

import pytest

from tests import _project

ENGINE = Path(__file__).resolve().parents[3]
CLAUDE = ENGINE / "CLAUDE.md"
# The diary and its archive are notes in the local project database (tests/_project.py), never repo files.
DECISIONS = "docs/decisions"
ARCHIVE = "docs/decisions-archive"

# CLAUDE.md was 394_000 bytes on 2026-09-15 and came out at ~55_000 once the diary and the dense module
# inventory moved to their own docs. The headroom is for rules, not for entries.
CLAUDE_CEILING_BYTES = 80_000
# The live diary: compacted to 211KB on 2026-09-06, ~21KB/day ⇒ an archive pass every week or two.
DECISIONS_CEILING_BYTES = 400_000

# Since 2026-10-10 the diary and its archive are LOCAL-ONLY: they named people and private runs, so they left the
# public repo. They still live and grow on the operator's machine, where these guards keep biting; on a fresh clone
# or in CI they are absent by design, and absence there is not a regression.
diary_is_local = _project.skip_if_absent


def test_claude_md_stays_a_rules_file():
    size = CLAUDE.stat().st_size
    assert size <= CLAUDE_CEILING_BYTES, (
        f"CLAUDE.md is {size} bytes (> {CLAUDE_CEILING_BYTES}). It is loaded WHOLE by every agent on every "
        "session: what belongs here is rules and pointers. A decision entry goes to "
        "the docs/decisions note; a dense inventory goes to its own doc in the project notes. Never raise "
        "this ceiling."
    )


def test_the_diary_is_not_in_the_rules_file():
    """The category error, made red. A `V2-xxx` may be CITED here (a rule can name where it came from); what
    may not live here is the log itself."""
    body = CLAUDE.read_text(encoding="utf-8")
    assert "docs/decisions" in body, "CLAUDE.md no longer points readers at the diary"
    refs = len(re.findall(r"\bV2-\d{3}\b", body))
    assert refs <= 40, (
        f"CLAUDE.md cites {refs} initiatives — the decision log is creeping back in. An entry belongs in "
        "the docs/decisions note; here, a rule may name at most the initiative it came from."
    )


@diary_is_local
def test_the_diary_fits_under_its_own_ceiling():
    size = len(_project.doc(DECISIONS).encode("utf-8"))
    assert size <= DECISIONS_CEILING_BYTES, (
        f"docs/decisions is {size} bytes (> {DECISIONS_CEILING_BYTES}). Pay it with an archive "
        "pass — move the oldest full entries to docs/decisions-archive and leave their one-line index entry, as "
        "the note at the top of that file describes. Never raise this ceiling and never delete an entry."
    )


@diary_is_local
def test_the_archive_and_the_policy_note_exist():
    assert _project.exists(ARCHIVE), "the decisions archive vanished — the index points at nothing"
    assert _project.exists(DECISIONS), "the decision log vanished — CLAUDE.md points at nothing"
    body = _project.doc(DECISIONS)
    assert "decisions-archive" in body, "the live log no longer points readers at the archive"
    assert "### Archived decisions — index" in body, "the citation index section was removed"
    assert "## Moved on " in _project.doc(ARCHIVE), "archive passes must keep their dated markers"


@diary_is_local
def test_no_citation_is_lost_to_the_archive():
    """Everything cited in the archive is still cited in the live log (its index line carries the refs)."""
    ref = re.compile(r"\b(?:V2|INI)-\d{3}\b")
    live = set(ref.findall(_project.doc(DECISIONS)))
    archived = set(ref.findall(_project.doc(ARCHIVE)))
    lost = sorted(archived - live)
    assert not lost, (
        f"archived entries cite {lost} but the live log no longer does — an archive pass dropped index "
        "lines; restore them (the closure trinquete needs delivered initiatives cited somewhere findable)"
    )


# The archive is append-only history. On 2026-10-02 an archive pass WROTE the file instead of appending to it
# (`b0aab8d5`: 22 lines in, 10 389 lines out) and the next pass overwrote the stub again (`c0407eec`); the index
# in decisions.md kept pointing at full text that no longer existed. Restored from git on 2026-10-04 at 10 456
# lines. This floor is the line count of that restore: an archive pass can only make the file longer.
ARCHIVE_FLOOR_LINES = 10_456


@diary_is_local
def test_the_archive_only_grows():
    n = _project.doc(ARCHIVE).count("\n")
    assert n >= ARCHIVE_FLOOR_LINES, (
        f"docs/decisions-archive has {n} lines (< {ARCHIVE_FLOOR_LINES}). The archive is append-only: an archive pass "
        "adds a dated «## Moved on …» section and never rewrites what is below it. If it shrank, restore it from git "
        "(`meshkore.py history docs/decisions-archive`) before anything else. Never lower this floor."
    )
