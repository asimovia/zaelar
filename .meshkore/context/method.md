---
title: Method
updated: 2026-12-05
status: stable
---

# Method — the life of a change

One change, ten steps. Each step is one line and a pointer; the detail lives where the pointer leads.

1. **Name the class.** The class of failure, not the case that showed it, and the piece that produces it:
   `context/principles.md` §«Fix the class, never the case».
2. **Read the criteria of the area.** One file per section under `.meshkore/docs/criteria/`; the table in
   `CLAUDE.md` says which section an area reads. Not all of them.
3. **Work in a worktree**, on a branch that lives for this one pull request. The shared checkout is never
   stashed, switched or overwritten with a remote version.
4. **Change the owner piece.** The knowledge goes where its owner declares it once (a manifest, a playbook of a
   type of task, a language pack, the rules table) and a general mechanism reads it. Simplicity: make an existing
   piece general before adding one.
5. **Write the test, with its node, and see it red.** The test carries a variant the case did not have, has a
   node in `tests/run_testmap.py`, and is disarmed once: break the guard, assert the break landed, watch it
   fall, restore. `tests/README.md`.
6. **Run the tests of this commit:** the tests of the files you touched, their disarm, and the ratchets listed
   in `tests/README.md` §«What runs for a commit». Nothing wider; the wide pass belongs to the release
   candidate and the orchestrator launches it.
7. **Commit with a pathspec** (`git commit -- <paths>`) after `git diff --cached --name-only` is empty. The
   message says WHAT and WHY; a commit that touches product code carries `Class:` and `Varied:`; it ends with
   one `Co-Authored-By:` trailer naming the agent that wrote the change. Push.
8. **Open the pull request** with the sections of `.github/pull_request_template.md` (class, variant, the
   three tests, what was not verified). You do not merge it.
9. **Review and merge.** The pull request is read for patches by someone who did not write it. Only the
   orchestrator merges, once the class and the variant are written, the reading is done and no doctrine ratchet
   was raised. The branch and its worktree are deleted when it lands.
10. **Close.** The rule that changed has its line in the criteria; the architecture map and the docs follow the
    code (`.meshkore/docs/ops/zaelar-docs-sync.md`); the unit of work gets one diary entry in
    `.meshkore/log/<YYYY-MM-DD>.md`: what changed, the rule that now holds, the test that guards it.

If the structural fix does not fit, stop at step 1: the failure stays open with its class written down.
