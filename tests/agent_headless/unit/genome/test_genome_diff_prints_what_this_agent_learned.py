"""V2-859 T565 · `python -m genome diff` prints the heritable learned genes that differ from this generation.

With their evidence counts, refusals and privacy drops counted by kind (never by value), sorted, offline. An
operator-pinned route and his rules are personal and never appear; a route's target never appears.
"""
from __future__ import annotations

import json

from genome import __main__ as cli
from genome import diff


def _seed(monkeypatch):
    from memory import api as memory
    from widgets import directory

    monkeypatch.setattr(directory, "_contacts", lambda: [])
    memory.route_upsert("restaurant", "mesh", status="active", rank=10, source="learned", target="casa-ejemplo")
    memory.route_upsert("wellness", "mesh", status="none", rank=999, source="learned")
    memory.route_upsert("hotel", "browser", status="active", rank=1, source="operator", target="his-hotel-site")


def test_the_diff_is_the_heritable_difference_with_its_evidence(mem, monkeypatch):
    _seed(monkeypatch)
    d = diff.diff()
    assert [(g["type"], g["key"]) for g in d["genes"]] == [
        ("nothing_serves", {"domain": "wellness", "channel": "mesh"}),
        ("route", {"domain": "restaurant"}),
    ]
    assert d["refused"] == {}
    out = json.dumps(d)
    assert "casa-ejemplo" not in out and "his-hotel-site" not in out and "hotel" not in out
    assert d["identity"]["generation"] >= 1
    assert diff.diff() == d, "deterministic"


def test_the_command_prints_one_line_per_gene_and_the_counts(mem, monkeypatch, capsys):
    _seed(monkeypatch)
    assert cli.main(["diff"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].startswith("genome generation ") and lines[1] == "2 heritable learned gene(s)"
    assert json.loads(lines[3])["key"] == {"domain": "restaurant"}
    assert cli.main(["diff", "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["genes"]) == 2
