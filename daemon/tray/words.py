"""The tray's words in the computer's own language.

The install wizard in the agent's page names a menu item («Connect to my agent…» / «Conectar con mi agente…»), so
the menu has to read in the language the person reads their computer in — a wizard pointing at a label that is not
there is the bug this exists for. The page's language is not known here; the SYSTEM's is, and it is the one the
menu bar around this icon already speaks.

The words live in language packs beside this module (`lang/<code>.json`), never in it: a new language is a new
file. Standard library only. `ZAELAR_DAEMON_LANG` wins (tests, a person who wants another one); then the OS: macOS's
preferred languages, Windows' UI language, then `LANG`/`LC_ALL`. A language with no pack is English.
"""
from __future__ import annotations

import functools
import json
import os
import subprocess
import sys
from pathlib import Path

def _note(where: str, e: BaseException) -> None:
    """One line on stderr — the daemon's log: the language falls back to the next source, and says why."""
    print(f"zaelar-daemon tray: {where}: {type(e).__name__}", file=sys.stderr, flush=True)


LANG_DIR = "lang"   # `<code>.json` per language, beside this module: a new language is a new file


def _read(code: str) -> dict:
    """One language pack, or {} when it is not shipped. From the package (source tree, zipapp), else from the copy
    PyInstaller unpacked next to the frozen program — the same two places the tray icons are found."""
    name = f"{code}.json"
    for where in (_packaged, _frozen):
        text = where(name)
        if text:
            try:
                return json.loads(text)
            except ValueError as e:
                print(f"zaelar-daemon: the {name} language pack is unreadable ({e})", file=sys.stderr)
    return {}


def _packaged(name: str) -> str:
    from importlib import resources   # noqa: PLC0415
    try:
        return (resources.files(__package__) / LANG_DIR / name).read_text(encoding="utf-8")
    except (OSError, ModuleNotFoundError, TypeError) as e:
        if not isinstance(e, FileNotFoundError):
            _note(f"language pack {name} unreadable", e)
        return ""


def _frozen(name: str) -> str:
    path = Path(getattr(sys, "_MEIPASS", "") or ".") / "daemon" / "tray" / LANG_DIR / name
    return path.read_text(encoding="utf-8") if path.is_file() else ""


@functools.lru_cache(maxsize=8)
def pack(code: str) -> dict:
    return _read(code)


@functools.lru_cache(maxsize=1)
def shipped() -> list[str]:
    """The language codes with a pack (`en` always first: it is the fallback)."""
    try:
        from importlib import resources   # noqa: PLC0415
        found = sorted(p.name[:-5] for p in (resources.files(__package__) / LANG_DIR).iterdir()
                       if p.name.endswith(".json"))
    except (OSError, ModuleNotFoundError, TypeError) as e:
        frozen = Path(getattr(sys, "_MEIPASS", "") or ".") / "daemon" / "tray" / LANG_DIR
        found = sorted(p.stem for p in frozen.glob("*.json")) if frozen.is_dir() else []
        if not found:
            _note("language packs unlisted", e)
    return ["en"] + [c for c in found if c != "en"]


def _pick(raw: str) -> str:
    """`es-ES` / `es_ES.UTF-8` → `es` when that pack is shipped; anything else → `en`."""
    code = (raw or "").strip().lower().replace("_", "-").split("-")[0].split(".")[0]
    return code if code in shipped() else "en"


def _macos_first_language() -> str:
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                             timeout=3, check=False).stdout
    except (OSError, subprocess.SubprocessError) as e:
        _note("macOS languages unreadable", e)
        return ""
    tokens = [t.strip('"') for t in out.replace("(", " ").replace(")", " ").replace(",", " ").split()]
    return next((t for t in tokens if t), "")


def _windows_ui_language() -> str:
    try:
        import ctypes   # noqa: PLC0415 — Windows only
        import locale   # noqa: PLC0415
        return locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    except (AttributeError, OSError) as e:
        _note("Windows UI language unreadable", e)
        return ""


def _system() -> str:
    """The OS's first preferred language (`es-ES`, `en`…); the environment's when the OS cannot be read."""
    found = _macos_first_language() if sys.platform == "darwin" else (
        _windows_ui_language() if sys.platform.startswith("win") else "")
    return found or os.getenv("LC_ALL") or os.getenv("LANG") or ""


@functools.lru_cache(maxsize=1)
def lang() -> str:
    """`en` or `es`: the override, else the system's language. Read once per process."""
    return _pick(os.getenv("ZAELAR_DAEMON_LANG") or _system())


def say(key: str, lang_: str = "en", **values) -> str:
    text = pack(lang_).get(key) or pack("en")[key]
    return text.format(**values) if values else text
