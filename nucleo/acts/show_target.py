"""Which card is at full screen now — one reader for every door (`at_full_screen`, node 2.927). The show/close
resolution and the canvas verdict that lived here were the old turn's and went with it (INI-078 L1)."""
from __future__ import annotations


def at_full_screen() -> str:
    """The card at full screen NOW, or "": the screen of the turn (`screen_doc.canvas`), else the full screen his own
    order set and nothing undid (`canvas_focus.ordered_fullscreen`). ONE reader for every door — the verdict completion
    read focus instead and «go back to normal size» found no target with two cards open (node 2.927)."""
    from widgets import screen_doc
    c = screen_doc.canvas()
    if c and (maxw := (c.bases([c.full]) or [""])[0]):
        return maxw
    try:
        from nucleo import canvas_focus as _cf
        return str(_cf.ordered_fullscreen() or "").strip()
    except Exception as e:  # noqa: BLE001
        from loguru import logger
        logger.debug(f"show_target: ordered full screen unreadable — {e}")
        return ""

