#
# Telegram triage connector — zaelar reads the operator's PERSONAL Telegram (Telethon userbot, account
# linked by QR) and only interrupts with what DESERVES attention, marking already-summarized content as read.
# Read-only + mark-read (autoresponder out of scope, as in WhatsApp).
#
# Telegram is "black-box lib": a user-account client (the Bot API cannot read personal chats), so there is NO
# bridge to vendor. Pure in-process Python (asyncio). The classifier is the SHARED one (connectors/messaging), LOCAL
# by default -> nothing personal leaves the machine; does NOT go through the brain.
#
# Triage writes the UNIFIED store (widgets/_data/mensajeria.json, platform="telegram"); the single messaging widget
# READS it. Voice control ([[msg.*]]) and the numbered brief are SHARED (connectors/messaging).
#
