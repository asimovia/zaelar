---
title: Method
updated: 2026-12-05
status: stable
---

# Method — the order of a change

This file holds the ORDER and nothing else. Each step names where its rule lives; no rule is stated here.

| # | Step | Its rule lives in |
|---|---|---|
| 1 | Name the class of the failure and the piece that owns it. If the structural fix does not fit, stop here: the failure stays open with its class written down | `context/principles.md` §«Fix the class, never the case» |
| 2 | Read the criteria section of the area | `CLAUDE.md` §«If your task touches… read» |
| 3 | Open a worktree and a branch for this one pull request | `CLAUDE.md` §«Limits» |
| 4 | Change the owner piece | `context/principles.md` (design vs patch, the three tests) |
| 5 | Write the test with a variant the case did not have, map its node, see it red | `tests/README.md` |
| 6 | Run the tests of this commit | `CLAUDE.md` §«Limits»; the ratchet list in `tests/README.md` §«What runs for a commit» |
| 7 | Commit and push | `CLAUDE.md` §«Limits»; `Class:` / `Varied:` in `context/principles.md` |
| 8 | Open the pull request | `.github/pull_request_template.md` |
| 9 | Review for patches, then merge | `CLAUDE.md` §«Limits» |
| 10 | Close | `CLAUDE.md` §«Closing a change» |
