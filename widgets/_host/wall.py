"""The wall around a widget's process, made by the system: no network, no files but Python's own, no other program.

`command()` says how the process is started on this system. Whether the wall STANDS is not assumed here: the process tries to
get out before it loads the widget, and says so (`child.sealed`). Where it does not stand, a widget made by a user does not run.
"""
from __future__ import annotations

import sys
from pathlib import Path

CHILD = Path(__file__).with_name("child.py")

#: Denies everything that is not named: the interpreter, its library, the system's own libraries and the time zones.
_MACOS = """(version 1)
(deny default)
(allow process-exec (literal (param "PYTHON")))
(allow sysctl-read)
(allow file-read-metadata (subpath (param "BASE")) (literal (param "CHILD")) (subpath "/usr/lib") (subpath "/System/Library")
  (literal "/") (literal "/private") (literal "/var") (literal "/etc") (subpath "/usr/share/zoneinfo") (subpath "/private/var/db/timezone"))
(allow file-read* (literal "/") (subpath (param "BASE")) (literal (param "CHILD")) (subpath "/usr/lib") (subpath "/System/Library")
  (subpath "/System/Volumes/Preboot/Cryptexes") (subpath "/private/var/db/dyld") (subpath "/usr/share/zoneinfo")
  (subpath "/private/var/db/timezone") (literal "/dev/urandom") (literal "/dev/null") (literal "/private/etc/localtime"))
(allow file-write-data (literal "/dev/null"))
"""


def _python() -> tuple[str, str]:
    """The interpreter itself and the folder of its library. A framework's `python3` only starts another program."""
    base = Path(sys.base_prefix).resolve()
    inside = base / "Resources/Python.app/Contents/MacOS/Python"
    return str(inside if inside.exists() else Path(sys._base_executable).resolve()), str(base)


def keep() -> list[str]:
    """Linux: the folders the process may see once it has shut itself in. Elsewhere the system's own tool does it."""
    if not sys.platform.startswith("linux"):
        return []
    lib = Path(sys.base_prefix).resolve() / "lib"
    return [str(lib), "/usr/lib", "/lib", "/lib64", "/usr/share/zoneinfo"]


def command() -> list[str]:
    python, base = _python()
    run = [python, "-I", "-S", "-B", str(CHILD.resolve())]
    if sys.platform == "darwin":
        named = {"PYTHON": python, "BASE": base, "CHILD": str(CHILD.resolve())}
        return ["/usr/bin/sandbox-exec", *(x for k, v in named.items() for x in ("-D", f"{k}={v}")), "-p", _MACOS, *run]
    return run
