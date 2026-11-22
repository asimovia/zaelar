"""The canvas door's closes that are more than «hide a card» (C5): live work behind a card, and every card at once.

`close_widget` reaches these from `acts._canvas`: a close with live work behind it (the browser driving a tab, an errand
delivering into that sheet) is refused naming the work, and `widget: "all"` is the one bulk close of `bulk_close`, its
receipt the door's own line.
"""
from __future__ import annotations

from conversation.ports import ToolResult


def _apply(op: str, wid: str, src: str) -> ToolResult:
    from nucleo.conversation_host import acts
    return acts._apply(op, wid, src)


def live_work(cards: list[str]) -> list[str]:
    """The live work a close of `cards` would kill: the browser's driving tabs, or an errand delivering into one of
    these sheets — an unrelated worker never counts. Unreadable is live (fail-closed: the model says it or asks)."""
    try:
        if any(c.split("::", 1)[0] == "navegador" for c in cards):
            from widgets.navegador.tasks import store
            return [str(t) for t in store.active_ids()]
        sheets = [c for c in cards if c.split("::", 1)[0].startswith("results")]
        if sheets:
            from nucleo.dispatch import registry
            return ["results"] if registry.sheets_have_live_work(sheets) else []
        return []
    except Exception:  # noqa: BLE001
        return ["unknown"]


def every(mode: str, open_ids: list[str], src: str) -> ToolResult:
    """`widget: "all"` — the one bulk-close door (`bulk_close.close_all`: its spare, its scope from his words, its
    receipt said as the door's line), or every open card one step down (`minimize`)."""
    if mode == "minimize":
        for cid in open_ids:
            _apply("minimize", cid, src)
        return ToolResult("ok", {"op": "minimize", "widget": "all", "cards": open_ids}) if open_ids \
            else ToolResult("failed", {"reason": "nothing_open"})
    from nucleo.acts import bulk_close
    from nucleo.conversation_host import routing
    from voice import interrupt_grammar
    from voice.observer import emit
    said = routing.said()
    bulk_close.close_all(emit, src=src, text=said, said=said[:160], scope=interrupt_grammar.close_scope(said))
    line = bulk_close.take_receipt()
    return ToolResult("ok", {"op": "close", "widget": "all", **({"say": line, "says": "door"} if line else {})})
