"""The tray's words in the computer's own language (English, or Spanish when the system says so).

The install wizard in the agent's page names a menu item («Connect to my agent…» / «Conectar con mi agente…»), so
the menu has to read in the language the person reads their computer in — a wizard pointing at a label that is not
there is the bug this exists for. The page's language is not known here; the SYSTEM's is, and it is the one the
menu bar around this icon already speaks.

Standard library only. `ZAELAR_DAEMON_LANG` wins (tests, a person who wants the other one); then the OS: macOS's
preferred languages, Windows' UI language, then `LANG`/`LC_ALL`. Anything not Spanish is English.
"""
from __future__ import annotations

import functools
import os
import subprocess
import sys

LANGS = ("en", "es")

_WORDS = {
    "en": {
        "not_running": "Zaelar — not running",
        "downloading": "Zaelar {version} — downloading the browser {pct}%",
        "choose_folders": "Zaelar {version} — choose the folders it may read",
        "running": "Zaelar {version} — running",
        "pair": "Connect to my agent…",
        "open": "Open Zaelar",
        "folders": "Allowed folders…",
        "signin_open": "Open sign-in window",
        "signin_close": "Close sign-in window",
        "signin_off": "Sign-in window",
        "download_cancel": "Cancel browser download ({pct}%{tail})",
        "download_of": " of {size} MB",
        "download_start": "Download the browser for sign-ins…",
        "egress_na": "Outbound tunnel",
        "egress_off": "Outbound tunnel: off",
        "egress_on": "Outbound tunnel: on",
        "egress_carrying": "Outbound tunnel: on (carrying)",
        "update_install": "Install Zaelar {version} (build {build}) and restart",
        "update_downloading": "Downloading the update…",
        "updates": "Check for updates",
        "quit": "Quit Zaelar",
        # the pairing dialog, and what the tray says after it
        "pair_prompt": "Type the code shown on your agent’s page",
        "pair_ok_button": "Connect",
        "pair_cancel_button": "Cancel",
        "pair_done": "Connected to your agent.",
        "pair_bad_code": "A code looks like ABCD-EFGH. Try again from the Zaelar icon.",
        "pair_rejected": "That code did not work: it may be mistyped, already used or expired. "
                         "Get a new one on your agent's page.",
        "pair_unreachable": "Your agent could not be reached. Check the internet connection and try again.",
        "pair_no_relay": "This copy of Zaelar has no agent to connect to.",
    },
    "es": {
        "not_running": "Zaelar — no está en marcha",
        "downloading": "Zaelar {version} — descargando el navegador {pct}%",
        "choose_folders": "Zaelar {version} — elige las carpetas que puede leer",
        "running": "Zaelar {version} — en marcha",
        "pair": "Conectar con mi agente…",
        "open": "Abrir Zaelar",
        "folders": "Carpetas permitidas…",
        "signin_open": "Abrir la ventana para entrar en webs",
        "signin_close": "Cerrar la ventana para entrar en webs",
        "signin_off": "Ventana para entrar en webs",
        "download_cancel": "Cancelar la descarga del navegador ({pct}%{tail})",
        "download_of": " de {size} MB",
        "download_start": "Descargar el navegador para entrar en webs…",
        "egress_na": "Navegar desde tu conexión",
        "egress_off": "Navegar desde tu conexión: apagado",
        "egress_on": "Navegar desde tu conexión: encendido",
        "egress_carrying": "Navegar desde tu conexión: encendido (en uso)",
        "update_install": "Instalar Zaelar {version} (build {build}) y reiniciar",
        "update_downloading": "Descargando la actualización…",
        "updates": "Buscar actualizaciones",
        "quit": "Salir de Zaelar",
        "pair_prompt": "Escribe el código que ves en la página de tu agente",
        "pair_ok_button": "Conectar",
        "pair_cancel_button": "Cancelar",
        "pair_done": "Conectado con tu agente.",
        "pair_bad_code": "Un código tiene esta forma: ABCD-EFGH. Vuelve a probar desde el icono de Zaelar.",
        "pair_rejected": "Ese código no ha funcionado: puede estar mal escrito, usado o caducado. "
                         "Pide uno nuevo en la página de tu agente.",
        "pair_unreachable": "No se ha podido llegar a tu agente. Revisa la conexión a internet y vuelve a probar.",
        "pair_no_relay": "Esta copia de Zaelar no tiene ningún agente con el que conectarse.",
    },
}


def _pick(raw: str) -> str:
    return "es" if (raw or "").strip().lower().replace("_", "-").startswith("es") else "en"


def _macos_first_language() -> str:
    try:
        out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                             timeout=3, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    tokens = [t.strip('"') for t in out.replace("(", " ").replace(")", " ").replace(",", " ").split()]
    return next((t for t in tokens if t), "")


def _windows_ui_language() -> str:
    try:
        import ctypes   # noqa: PLC0415 — Windows only
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
    except (AttributeError, OSError):
        return ""
    return "es" if primary == 0x0A else "en"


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
    table = _WORDS.get(lang_) or _WORDS["en"]
    text = table.get(key) or _WORDS["en"][key]
    return text.format(**values) if values else text
