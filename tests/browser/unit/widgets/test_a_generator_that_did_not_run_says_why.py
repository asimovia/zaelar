"""V2-776 D4 — a task whose agent never ran says WHY, in a class a person can act on: the network, the quota, the
key, a rate limit, or us."""
from __future__ import annotations

import pytest

from nucleo.failure_class import classify


@pytest.mark.parametrize("text,cls", [
    ("[Errno 8] nodename nor servname provided, or not known", "network"),
    ("httpx.ConnectError: Connection refused", "network"),
    ("API Error: Request rejected (429) · [1310][Weekly/Monthly Limit Exhausted. Your limit will reset", "credit"),
    ("402 Payment Required: insufficient balance", "credit"),
    ("Invalid API key · Please run /login", "auth"),
    ("HTTP 401 Unauthorized", "auth"),
    ("429 Too Many Requests", "rate"),
    ("", "ours"),
    ("KeyError: 'manifest'", "ours"),
])
def test_every_failure_lands_in_one_actionable_class(text, cls):
    assert classify(text) == cls
