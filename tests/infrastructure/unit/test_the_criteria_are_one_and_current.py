"""The standing criteria are ONE document, dated, tested, and without contradictions (V2-776 J, 2026-09-29).

The operator: «me gustaría empezar a simplificar criterios y que no haya contradicciones. En plan, en la V200
dijiste esto, en la V300 te contradijiste y dijiste esto, en la V421 dijiste lo otro. Necesitaríamos realmente
eliminar histórico y dejar solamente los últimos criterios de las cosas.» Measured that day: four sources said
what the engine must do (CLAUDE.md, decisions.md, the archive, principles.md), CLAUDE.md carried eight
"norma del operador" sections written at different dates, and one topic (the ack after a short order) had three
readable rules of which only the last was true. This ratchet keeps the fix from rotting.
"""
import re
from pathlib import Path

import pytest

from tests import _project

ENGINE = Path(__file__).resolve().parents[3]
#: One note per section since the criteria left the pinned context: an agent reads the section of the area it
#: touches. `docs/criteria/README` carries how to read a line and the contradictions table; the ratchet reads every
#: section. The criteria are notes in the local project database (tests/_project.py); on a clone they are absent.
CRITERIA_PREFIX = "docs/criteria/"
CRITERIA = CRITERIA_PREFIX + "README"
#: A section file is read whole by whoever touches its area: it stays a section, not the old single file again.
SECTION_LINE_CEILING = 360
CLAUDE = ENGINE / "CLAUDE.md"
AGENTS = ENGINE / "AGENTS.md"
DECISIONS = "docs/decisions"
TESTMAP = ENGINE / "tests/run_testmap.py"

#: CLAUDE.md came out at 688 lines once the eight rule sections and the workflow prose became pointers (from
#: 1,074; 265 of them are the MeshKore preamble the daemon renders). It only shrinks.
#: V2-778 (2026-10-02) — measured on the OPERATOR_CONTENT block only, the part this repo writes: the daemon re-rendered
#: its preamble (266 → 279 lines) and the whole-file count went red over text nobody here wrote or can trim. 422 is the
#: operator block today, unchanged by that render. It only shrinks.
#: 2026-12-05 — 97 once the block became rules, limits and the «if your task touches… read» table; the long text of each
#: rule lives in its owner (`context/principles`, `context/method`, the criteria sections, `tests/README.md`).
#: 2026-12-08 — measured on the project's `operator_block` (CLAUDE.md is rendered from it by `meshkore.py render`).
CLAUDE_LINE_CEILING = 110


def _criteria_bullets() -> list[str]:
    body = "\n".join(_project.doc(ref) for ref in _section_files())
    # a bullet ends where the next bullet or the next heading starts
    return [b.split("\n#")[0].strip() for b in re.split(r"\n- \*\*CRIT-", body)[1:]]


def _section_files() -> list[str]:
    return sorted(r["id"] for r in _project.query("doc") if r["id"].startswith(CRITERIA_PREFIX) and r["id"] != CRITERIA)


def _node_ids() -> set[str]:
    return set(re.findall(r'"id": "(\d+\.\d+)"', TESTMAP.read_text(encoding="utf-8")))


@_project.skip_if_absent
def test_every_criterion_is_dated_and_guarded_by_a_real_node():
    bullets = _criteria_bullets()
    assert len(bullets) >= 40, "the criteria file lost its lines"
    ids = _node_ids()
    for b in bullets:
        name = b.split("·", 1)[0].strip()
        assert re.search(r"—\s+since\s+\d{4}-\d{2}-\d{2}", b), f"CRIT-{name}: no date"
        m = re.search(r"nodes\s+([\d.,\s]+?)(?:·|$)", b, re.S)
        if not m:
            assert "⚠ sin test" in b, f"CRIT-{name}: neither a node nor the ⚠ sin test mark"
            continue
        for nid in [x.strip(" .\n") for x in m.group(1).split(",") if x.strip(" .\n")]:
            assert nid in ids, f"CRIT-{name} cites node {nid}, which is not in tests/run_testmap.py"


@_project.skip_if_absent
def test_no_topic_has_two_lines_and_the_contradictions_table_is_empty():
    bullets = _criteria_bullets()
    names = [b.split("·", 1)[0].strip() for b in bullets]
    assert len(names) == len(set(names)), f"a criterion id is repeated: {sorted(set(n for n in names if names.count(n) > 1))}"
    tail = _project.doc(CRITERIA).split("## Contradicciones", 1)[1]
    rows = [ln for ln in tail.splitlines() if ln.startswith("|") and not ln.startswith("| topic") and not ln.startswith("|---")]
    assert rows == [], f"the contradictions table must be resolved, not kept: {rows}"


@_project.skip_if_absent
def test_the_debt_of_untested_criteria_only_shrinks():
    untested = sum("⚠ sin test" in b for b in _criteria_bullets())
    assert untested <= 5, f"{untested} criteria without a test — the debt was 5 on 2026-09-29 and only goes down"


def test_claude_md_is_rules_and_pointers_not_a_diary():
    body = CLAUDE.read_text(encoding="utf-8")
    dated = re.findall(r"^## .*\((?:norma|regla) del operador, \d{4}|^## .*\(operator rule, \d{4}", body, re.M)
    assert dated == [], f"a dated rule section grew back into CLAUDE.md — it belongs in criteria.md: {dated}"
    assert "docs/criteria/" in body, "CLAUDE.md no longer points at the standing criteria"
    if not _project.available():
        return                           # the block's own size is measured where the block lives
    lines = _project.config("operator_block").count("\n")
    assert lines <= CLAUDE_LINE_CEILING, (f"CLAUDE.md's operator block is {lines} lines (> {CLAUDE_LINE_CEILING}); "
                                          f"never raise this ceiling")


def test_the_rendered_files_carry_one_operator_block():
    """CLAUDE.md and AGENTS.md are one render of the project's `operator_block` (`meshkore.py render`); measured
    2026-09-29 they had drifted 264 lines apart because agents hand-edited the render."""
    a, b = CLAUDE.read_text(encoding="utf-8"), AGENTS.read_text(encoding="utf-8")
    assert a == b, "CLAUDE.md and AGENTS.md differ: both are the same render — run `meshkore.py render`"
    if _project.available():
        assert _project.config("operator_block").strip() in a, "CLAUDE.md is not the render of the operator block"


@_project.skip_if_absent
def test_the_diary_declares_itself_history():
    head = _project.doc(DECISIONS)[:3000]
    assert "Este fichero es HISTORIA" in head and "criteria" in head


#: The reading test of V2-776 J: the questions an agent asks before touching the engine, each answered by ONE
#: criterion. If the criterion vanishes, so does the answer. (V1, K2 and M1 answered three more about the old turn's
#: ack, verdict backstops and rules prompt; they went with it, INI-078.)
READING_TEST = {
    "when do I ask before acting?": "C1",
    "who decides which app an order goes to?": "K1",
    "does a delete on the agenda ask?": "C3",
    "what happens to a send the verdict does not back?": "C5",
    "is a provider error ours or theirs?": "R1",
    "how do I run the whole suite?": "W5",
    "is this sentence a rule or a mechanism?": "W1",
}


@_project.skip_if_absent
def test_the_reading_test_has_its_criteria():
    names = {b.split("·", 1)[0].strip() for b in _criteria_bullets()}
    missing = {q: c for q, c in READING_TEST.items() if c not in names}
    assert not missing, f"questions whose criterion is gone: {missing}"


#: A file path a criterion cites in backticks: a relative path with a folder and an extension, a `::name` allowed after.
_CITED = re.compile(r"`([A-Za-z_][\w.-]*(?:/[\w.-]+)+\.(?:py|js|mjs|json|md|sh|html|css))(?:::[\w.]+)?`")


def _cited_paths_that_do_not_exist() -> list[tuple[str, str]]:
    import subprocess
    root = ENGINE
    tracked = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True).stdout.split()
    out = []
    for b in _criteria_bullets():
        cid = b.split(" ", 1)[0]
        for path in _CITED.findall(b):
            if any(f == path or f.endswith("/" + path) for f in tracked):
                continue                 # cited from its root or by its tail under a module (`services/x.js`)
            if subprocess.run(["git", "check-ignore", "-q", path], cwd=root).returncode == 0:
                continue                 # a runtime file the UI writes (`config/v2.json`): gitignored on purpose
            out.append((cid, path))
    return out


@_project.skip_if_absent
def test_no_criterion_cites_a_file_that_does_not_exist():
    """INI-078 L1: deleting the old turn left criteria citing modules that were gone, so a reader followed a rule to
    code that no longer ran. A criterion that names a file names one that exists; a moved file is cited where it
    lives, a deleted mechanism takes its criterion with it or is rewritten against what replaced it."""
    gone = _cited_paths_that_do_not_exist()
    assert not gone, f"criteria citing files that do not exist: {gone}"



@_project.skip_if_absent
def test_the_criteria_are_read_by_section_and_never_pinned():
    """The criteria are ~40 000 words: pinned, every agent paid for all of them before reading its task. They are
    one file per section, each listed in the folder's README, and the context index never loads them whole."""
    files = _section_files()
    assert len(files) >= 9, "the criteria are one file again: they are read by section"
    readme = _project.doc(CRITERIA)
    for ref in files:
        name = ref.rsplit("/", 1)[1]
        assert re.search(rf"`{re.escape(name)}(?:\.md)?`", readme), f"{name} is not listed in {CRITERIA}, so nobody is sent to it"
        n = _project.doc(ref).count("\n")
        assert n <= SECTION_LINE_CEILING, f"{ref} is {n} lines (> {SECTION_LINE_CEILING}): split the section"
        assert _project.record(ref).get("load") != "pinned", f"{ref} is pinned: the criteria are read by section"
    assert not _project.exists("docs/criteria"), "the single criteria note is back beside its sections"
    assert _project.record(CRITERIA).get("load") != "pinned", "the criteria are pinned again: they are read by the section a task touches"


#: An operator's architecture decision (INI-090 protocol): its criterion line carries `🔒 operator <date>`, and its
#: seam's docstring carries the versioned copy git can see — `CRIT-<id> 🔒 · <the line's sentence> — nodes <ids>`.
#: The public gate refuses a commit touching that paragraph or its nodes' tests without `Operator-decision:`.
_LOCKED_LINE = re.compile(r"🔒 operator \d{4}-\d{2}-\d{2}")
_LOCKED_SEAM = re.compile(r"CRIT-([A-Z]+\d+[a-z]?) 🔒 · (.+?)\s+—\s+nodes\s+([\d.,\s]+?)\s*$", re.S)


def _norm(text: str) -> str:
    return " ".join(text.split())


def _locked_lines() -> dict[str, dict]:
    """`{id: {sentence, nodes, text}}` for every criterion line marked 🔒."""
    out = {}
    for b in _criteria_bullets():
        if not _LOCKED_LINE.search(b):
            continue
        cid, rest = b.split(" · ", 1)
        m = re.search(r"nodes\s+([\d.,\s]+?)(?:·|$)", b, re.S)
        out[cid.strip()] = {"sentence": _norm(rest.split("**", 1)[0]), "text": b,
                            "nodes": {x.strip(" .\n") for x in (m.group(1).split(",") if m else []) if x.strip(" .\n")}}
    return out


def _locked_seams() -> list[tuple[str, str, str, set[str]]]:
    """`(path, id, sentence, nodes)` for every docstring paragraph `CRIT-<id> 🔒 · …` in a tracked Python file."""
    import ast
    import subprocess
    files = subprocess.run(["git", "grep", "-l", "🔒", "--", "*.py"], cwd=ENGINE, capture_output=True,
                           text=True).stdout.split()
    out = []
    for path in files:
        tree = ast.parse((ENGINE / path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for para in re.split(r"\n\s*\n", ast.get_docstring(node) or ""):
                if "🔒" in para and (m := _LOCKED_SEAM.search(_norm(para))):
                    out.append((path, m.group(1), _norm(m.group(2)), {x.strip(" .") for x in m.group(3).split(",")}))
    return out


@_project.skip_if_absent
def test_an_operator_decision_lives_in_its_seam_word_for_word():
    """A 🔒 line has a real node, ONE seam docstring in a file the line names, and that docstring says the line's
    sentence and nodes word for word; a 🔒 docstring without its 🔒 line is an orphan."""
    lines, seams = _locked_lines(), _locked_seams()
    assert len(lines) >= 5, "the operator's 🔒 lines are gone from the criteria"
    for cid, line in lines.items():
        assert line["nodes"] and "⚠ sin test" not in line["text"], f"CRIT-{cid} 🔒 has no node: a lock measures its invariant"
        mine = [s for s in seams if s[1] == cid]
        assert len(mine) == 1, f"CRIT-{cid} 🔒 needs exactly one seam docstring `CRIT-{cid} 🔒 · …`, found {len(mine)}"
        path, _cid, sentence, nodes = mine[0]
        stem = Path(path).stem
        assert path in line["text"] or f"{stem}." in line["text"], f"CRIT-{cid} 🔒: its seam {path} is not named in the line"
        assert sentence == line["sentence"], f"CRIT-{cid} 🔒: {path} says «{sentence}», the line says «{line['sentence']}»"
        assert nodes == line["nodes"], f"CRIT-{cid} 🔒: {path} cites nodes {sorted(nodes)}, the line {sorted(line['nodes'])}"
    orphans = [(p, c) for p, c, _s, _n in seams if c not in lines]
    assert not orphans, f"a 🔒 docstring without its 🔒 criterion line: {orphans}"
