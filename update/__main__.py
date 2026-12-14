"""`python -m update` — the release-time face of this module.

    python -m update                     what this tree would report (JSON, exactly the endpoint's payload)
    python -m update bump [--tag vX.Y]   raise the build number by one, write the tag's number into
                                         `version.VERSION`, and print both

`bump` is a step of the release procedure: bump, commit, then tag. Without `--tag` it takes the highest `v*`
tag of the repository plus one (`v3.234` -> `v3.235`); with no git and no `--tag` it refuses. The release
workflow refuses a build number that did not move and the local push gate a tag that is not `v<VERSION>`, so forgetting the bump fails loudly at the door instead of silently shipping «version 24» twice.
"""
from __future__ import annotations

import json
import sys

from . import bump, next_tag, state


def main(argv: list[str]) -> int:
    if argv and argv[0] == "bump":
        rest = argv[1:]
        if rest and (rest[0] != "--tag" or len(rest) != 2):
            print(__doc__)
            return 2
        tag = rest[1] if rest else next_tag()
        if not tag:
            print("bump needs the release tag: `python -m update bump --tag v3.235` (no git tag to count from)")
            return 2
        print(bump(tag=tag), tag)
        return 0
    if argv:
        print(__doc__)
        return 2
    print(json.dumps(state(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
