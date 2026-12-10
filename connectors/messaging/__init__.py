#
# messaging — SHARED layer for triaged personal messaging. One mental model for ANY platform (WhatsApp,
# Telegram and, later, email): per-platform connectors (connectors/whatsapp, connectors/telegram) handle transport +
# pairing; THIS layer provides what is common to all:
#
#   · triage.py  — the LOCAL, platform-agnostic classifier (Ollama by default; does NOT go through the brain
#                  -> privacy + voice ACP invariant). Promoted from connectors/whatsapp.
#   · store.py   — the UNIFIED store (widgets/_data/mensajeria.json): per-platform link state + one item list across
#                  ALL platforms + pending_read queue (with its platform).
#   · notify.py  — the shared proactive notice (voice + [SYSTEM] note) and "what deserves attention" filter.
#   · brief.py   — the combined NUMBERED brief the brain sees (one list -> [[msg.read:N]] maps correctly).
#
# Boundary with the brain: the classifier is LOCAL and
# NEVER goes through the brain; no personal data leaves the machine.
#


from nucleo import consequence as _consequence

@_consequence.door("messaging.tag")
async def dispatch_tag(action: str, extra: dict) -> None:
    """Route a [[msg.*]] emitted by the brain (voice/chat/duo — never cluster turns: operator-only).

    read:N / dismiss:N / clear -> same mutation as the unified widget buttons (apply_action over the unified store).
    N is a place of the brief's numbered list, which is the screen's: it reaches the act as the row's stable id
    (`screen_index.at`), never as a number; a place the screen does not have acts on nothing.
    The action does NOT need to know the platform: item N already carries its `platform`, and each connector drains
    its part of `pending_read` (actual mark-read on its platform). Never raises."""
    try:
        from widgets.mensajeria import data
        name = action.split(".", 1)[1] if "." in action else action
        payload = {}
        if extra.get("n") is not None:      # a place on the screen: its id, by the card's own index (V2-965)
            from widgets.mensajeria import screen_index
            field = "chatId" if name in ("open", "readchat") else "messageId"
            rid = screen_index.at(extra.get("n"), field)
            if rid is None:
                return
            payload = {field: rid}
        data.apply_action(name, payload)
    except Exception:
        pass
