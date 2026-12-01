"""The Windows one-line installer stops when it cannot check the publisher's signature (the same rule as get.sh).

`get.ps1` verified the signed update manifest only when `minisign` happened to be on PATH, and even then skipped a
release with no manifest or no signature with a line of text: on a PC without the tool — almost every one — the
install went on with the hash alone, and the hash is two files of the same release agreeing. Whoever can replace the
program and its sums can also delete the manifest, so every way of NOT being able to check is a refusal.

Read as text: no PowerShell runs on the machines of this suite (the release workflow parse-checks the script on
Windows). The structure is what is held — each failure of the block ends in `Die`, and nothing in it skips.
Disarms (each seen red): wrap the block again in `if (Get-Command minisign …) {`; turn a `catch { Die … }` back into
a flag and a `Say "… not checked"`; drop the «lists the file» check.
"""
from __future__ import annotations

import re
from pathlib import Path

PS1 = (Path(__file__).resolve().parents[4] / "daemon/packaging/get.ps1").read_text(encoding="utf-8")
START, END = "# ── the signed update manifest", "# ── install with the same script"
BLOCK = PS1[PS1.index(START):PS1.index(END)]
CODE = "\n".join(ln for ln in BLOCK.splitlines() if not ln.lstrip().startswith("#"))


def test_the_manifest_is_checked_after_the_hash_and_before_anything_runs():
    assert PS1.index("Get-FileHash") < PS1.index(START) < PS1.index("& $installer")


def test_a_pc_without_the_verifier_stops():
    m = re.search(r"if \(-not \(Get-Command minisign[^\n]*\)\) \{\s*\n\s*Die \"([^\n]*)\"", CODE)
    assert m, "no minisign must be a refusal"
    assert "Nothing was installed" in m.group(1) and "minisign" in m.group(1), "and it says what to install"
    assert not re.search(r"if \(Get-Command minisign", CODE), "the check is never conditional on the tool being there"


def test_every_download_of_the_block_that_fails_is_a_refusal():
    fetches = re.findall(r"try \{ Invoke-WebRequest [^\n]*\}\s*\n\s*catch \{ (\w+)", CODE)
    assert len(fetches) == 3 and set(fetches) == {"Die"}, f"manifest, signature and key: each failure dies ({fetches})"
    assert CODE.count("Invoke-WebRequest") == 3, "no download of the block outside a try that dies"


def test_nothing_in_the_block_skips():
    assert "not checked" not in CODE and "$haveManifest" not in CODE and "$haveSig" not in CODE
    branches = [ln for ln in CODE.splitlines() if re.search(r"\belse\b", ln) and not ln.lstrip().startswith("$KeyUrl =")]
    assert not branches, f"no branch that goes on without the check: {branches}"


def test_a_verifier_that_fails_or_cannot_run_is_a_refusal():
    assert re.search(r"\$minisignCode = 1\b[^\n]*\n\s*try \{ & minisign -V ", CODE), "refused unless the verifier said yes"
    assert re.search(r"if \(\$minisignCode -ne 0\) \{ Die ", CODE)
    assert re.search(r"if \(-not \(Select-String [^\n]*\$actual[^\n]*\)\) \{\s*\n\s*Die ", CODE), "and it lists the bytes that arrived"


def test_every_refusal_says_nothing_was_installed():
    dies = re.findall(r"Die [\"']([^\n]*)[\"']", CODE)
    assert len(dies) >= 6 and all("Nothing was installed" in d for d in dies), dies
