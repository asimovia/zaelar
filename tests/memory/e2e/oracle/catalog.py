"""The oracle in the shared test entry (`python -m tests run memory`): one group, one entry per frozen diary."""
from __future__ import annotations

from typing import Any

from . import schema


def platform_group() -> dict[str, Any]:
    cases = []
    for index, case in enumerate(schema.load()):
        cases.append({
            "id": f"memory::oracle::{case['id']}", "ordinal": index + 1, "title": case["id"], "type": case["hand"],
            "dimension": case["lang"], "input": {"steps": [s["say"] for s in case["steps"]]},
            "expected": {q["ask"]: q["answer"] for q in case["questions"]},
            "verification": "each question at M1-M4: evidence by lineage, forbidden bindings, the judge's verdict",
            "source": f"tests/memory/e2e/oracle/cases/{case['id']}.json",
            "execution": {"kind": "command", "nested_events": False, "stateful": False,
                          "argv": ["{python}", "-m", "tests.memory.e2e.oracle.runner", "--cases", case["id"]]},
        })
    return {"id": "oracle", "label": "Memory oracle · answers, evidence, bindings at four moments",
            "mode": "one memory per diary", "count": len(cases), "cases": cases,
            "execution": {"kind": "command", "argv": ["{python}", "-m", "tests.memory.e2e.oracle.runner",
                                                     "--set", "reduced"], "nested_events": False, "stateful": False}}
