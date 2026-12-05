# Closure protocol — how a batch of work is closed in this repo

The MeshKore preamble points here. The standard's own text is at
<https://meshkore.com/standard#91-commit-attribution--agent--model--meshkore-trailers-v12-revised-v21>.

What this repo adds on top of it (the operator's rules win over the preamble):

1. **The test and its node.** A new test is seen RED under a disarm first, then mapped in `tests/run_testmap.py`.
   A test outside the map does not exist for «is everything green?».
2. **The why** goes in `.meshkore/docs/decisions.md` (local-only and gitignored — written, never committed);
   a line in `.meshkore/docs/criteria/` only if a rule changed.
3. **The module log** under `.meshkore/modules/<module>/logs/<YYYY-MM>/` (gitignored on purpose).
4. **Commit with a pathspec** (`git commit -- <paths>`) after checking `git diff --cached --name-only` is empty,
   ending with one `Co-Authored-By:` trailer naming the agent that wrote the change (the only trailer this repo
   requires), then push.
5. **The diary.** One entry per unit of work in `.meshkore/log/<YYYY-MM-DD>.md`: what changed, the rule that now
   holds, the test that guards it. No snapshot is taken before an edit: git holds the previous state.
