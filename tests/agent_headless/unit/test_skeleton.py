#
# test_skeleton.py — the v2 brain skeleton (V2-001, T37). Verifies that `import nucleo` (and all its
# submodules) works and that the CONTRACT is fixed: signatures are present, stubs raise NotImplementedError
# when called (nothing wired to voice yet). Run: .venv/bin/pytest tests/agent_headless/unit/test_skeleton.py
#

import pytest


def test_fast_client_model_by_invocation():
    from nucleo.llm.fast_client import ModelSpec, FastClient
    spec = ModelSpec(model="deepseek-flash", provider="deepseek")
    assert spec.model and spec.provider == "deepseek"
    assert hasattr(FastClient(), "stream")


def test_flash_pieces_built():
    # V2-004: the FlashBrain pieces are NO longer stubs (frontend.show composes a tag; escalate logs + emits to the bus).
    from nucleo.acts import frontend
    from nucleo.acts import errand as escalate
    assert frontend.show("agenda") == "[[show:agenda]]"
    tid = escalate.escalate_to_slowbrain("haz algo")
    assert isinstance(tid, int) and tid > 0
    escalate.reset()
