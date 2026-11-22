"""Mark `"direct": true` on a manifest that declares it nowhere (a widget of his written before the key, a fork).

    python -m widgets.mark_direct [DIR ...] [--write]

Until a manifest declares `direct`, `widgets/actions.direct` reads it by the old rule: what does not leave runs at the
conversation manager. This marks exactly those actions (offered, not ESCALATE) so the manifest says it itself; a
manifest that already declares the key on any action is left as it is. With no DIR, the user widgets (`widgets/_user`);
without `--write`, it only says what it would mark. The file's own formatting is kept: one line per marked action.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def marks(text: str) -> tuple[str, list[str]]:
    """The manifest's text with its old-rule actions marked, and their names — unchanged when it declares `direct`."""
    from widgets import actions
    acts = (json.loads(text).get("actions") or {}) if text.strip() else {}
    if not isinstance(acts, dict) or not acts or actions.declares_direct(acts) or '"actions"' not in text:
        return text, []
    start = text.index('"actions"')
    lvl = re.compile(r'\n(\s*)"').search(text, start).group(1)
    named = []
    for name, spec in acts.items():
        if not isinstance(spec, dict) or spec.get("internal") is True or spec.get("row_verb") is True \
                or actions.classify(spec, name) == actions.ESCALATE:
            continue
        m = re.compile(r'(\n(%s)"%s": \{)' % (lvl, re.escape(name))).search(text, start)
        if m:
            text = text[:m.end()] + f'\n{m.group(2)}  "direct": true,' + text[m.end():]
            named.append(name)
    json.loads(text)
    return text, named


def main(argv: list[str]) -> int:
    write = "--write" in argv
    roots = [Path(a) for a in argv if a != "--write"] or [Path(__file__).resolve().parent / "_user"]
    for f in sorted(p for r in roots for p in r.glob("*/manifest.json")):
        new, named = marks(f.read_text(encoding="utf-8"))
        if named:
            print(f"{f.parent.name}: {', '.join(named)}" + ("" if write else "  (dry run)"))
            if write:
                f.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
