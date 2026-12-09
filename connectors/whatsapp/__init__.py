#
# WhatsApp triage connector (unified store in connectors/messaging) — zaelar reads the operator's personal WhatsApp and
# only interrupts with what DESERVES attention, marking already-summarized content as read. Read-only + mark-read.
#
# The bridge in connectors/whatsapp/bridge/ is our own Node process on the Baileys library: a linked device of the
# person's account that presents itself as Zaelar and observes, never replying on its own. The
# classifier is SHARED (connectors/messaging) and LOCAL by default — nothing personal leaves the machine.
#
# Modules: bridge/ (Node) · bridge_proc (lifecycle+QR) · client (HTTP) · service (engine). Triage, the
# unified store, proactive notice, brief, and tag dispatch live in connectors/messaging/ (common to all platforms).
# Bridge config is in config.py.
#
