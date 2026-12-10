import sys

from widgets import check

if __name__ == "__main__":
    from loguru import logger
    logger.remove()                      # what this prints is what a worker reads
    if sys.argv[1:] == ["--installed"]:       # the release's migration step: installed widgets off the row contract
        from widgets.check import ids
        found = ids.installed()
        print("\n".join(f"{w}: {'; '.join(what)}" for w, what in found.items()) or "every installed widget keeps it")
        raise SystemExit(1 if found else 0)
    if len(sys.argv) != 2:
        print("usage: python -m widgets.check <widget folder> | --installed")
        raise SystemExit(2)
    report = check.run(sys.argv[1])
    print("\n".join(check.lines(report)))
    raise SystemExit(0 if report["ok"] else 1)
