"""The gate's rules, one code each. The page prints this table and a finding carries one of its codes."""
from __future__ import annotations

from dataclasses import dataclass

from widgets._host.schema import RULES


@dataclass(frozen=True, order=True)
class Finding:
    file: str
    line: int
    code: str
    what: str
    fix: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}  {self.code}  {self.what} → {self.fix}"


class Report:
    """What is wrong in one folder, each thing once."""

    def __init__(self):
        self.found: set[Finding] = set()

    def add(self, code: str, file: str, line: int, what: str, fix: str) -> None:
        assert code in RULES, code
        self.found.add(Finding(file, line, code, what, fix))

    def sorted(self) -> list[Finding]:
        return sorted(self.found)
