"""V2-645 — a group message carries the group's SUBJECT, never its bare numeric id.

Measured live (2026-09-09): every WhatsApp group event shipped chatName = the id digits, so «el grupo del
viaje a La Mella» was unfindable BY NAME in the thread store and the communications archive — the whole
name-addressed design downstream was paper over a number. This pins the SEAM in the bridge's source,
comment-stripped: the event construction resolves the subject through the cached groupMetadata door, with the
digits only as a last resort.
"""
from tests.connectors.bridge_js import between, module


def test_the_event_resolves_the_group_subject_not_the_id():
    assert "groupMetadata" in between(module("books.js"), "export async function subjectOf(", "\n}\n")
    assert "isGroup(chatId) ? ((await book.subjectOf(chatId)) || digits(chatId))" in module("link.js"), \
        "the message event no longer walks through the subject resolver"


def test_a_failed_lookup_is_not_cached_so_the_next_message_retries():
    body = between(module("books.js"), "export async function subjectOf(", "\n}\n")
    assert "if (subject) subjects.set" in body, "caching an empty subject would freeze the id-digits fallback forever"
