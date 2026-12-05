"""nucleo/agentes/web.py — the short title of a browser errand, for its card.

What is left of the old browser work agent: its pilot and its plan are gone (INI-083 A11/A25) — a browser errand is a
worker's, through the `hbweb` bridge. `_synthesize_goal` names the errand for the card (`dispatch/prepare.py`).
"""
from __future__ import annotations

from loguru import logger


async def _synthesize_goal(goal: str) -> str:
    """ESENCIA del objetivo para MOSTRAR en la app: objetivo + criterios en UNA línea (≤140 car), sin el
    volcado en primera persona. Modelo RÁPIDO/barato (FastClient), off-hot-path, best-effort. Una petición puede
    ser larga y con criterios ('...cerca de donde vive Ricardo. Necesito anuncios activos, modelos populares...') →
    se destila a «Moto de enduro para principiante · Wallapop · cerca · precio razonable». El `goal` operativo
    completo NO se toca (sigue guiando la búsqueda)."""
    goal = (goal or "").strip()
    if not goal:
        return ""
    from nucleo.llm.fast_client import FastClient, spec_from_config
    try:
        from voice.engine.core import langs
        native = langs.current_language().native
    except Exception:
        native = "español"
    prompt = (
        f"Comprime esta petición de búsqueda en su ESENCIA, en UNA sola línea de ≤140 caracteres, en {native}. "
        "Formato «Objetivo · criterio · criterio». CONSERVA todas las restricciones clave (tipo/categoría EXACTA "
        "—no la generalices—, rango de precio, ubicación, sitio/marketplace) y ELIMINA el relleno en primera "
        "persona ('necesito', 'quiero', 'me gustaría'), los nombres propios del operador y las cortesías. No "
        "añadas nada que no esté en la petición. Devuelve SOLO la línea, sin comillas ni prefijos.\n\n"
        f"Petición: «{goal}»"
    )
    try:
        parts: list[str] = []
        async for chunk in FastClient().stream(
                [{"role": "user", "content": prompt}], spec=spec_from_config(), max_tokens=90):
            parts.append(chunk)
        line = " ".join("".join(parts).split()).strip().strip('"').strip("«»")
        return line[:180]
    except Exception as e:  # noqa: BLE001
        logger.warning(f"web: síntesis del goal falló (sigo con el crudo): {e}")
        return ""
