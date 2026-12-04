import sys

from widgets import check

if __name__ == "__main__":
    from loguru import logger
    logger.remove()                      # what this prints is what a worker reads
    if len(sys.argv) != 2:
        print("usage: python -m widgets.check <widget folder>")
        raise SystemExit(2)
    report = check.run(sys.argv[1])
    print("\n".join(check.lines(report)))
    raise SystemExit(0 if report["ok"] else 1)
