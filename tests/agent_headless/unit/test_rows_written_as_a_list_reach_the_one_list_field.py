"""Rows a worker writes as a JSON array reach the action's one list field (best-plumber-same-day ES, 2026-10-15).

The worker wrote its candidates to `rows.json` as an array; `widget_cli data results append @rows.json` died with
«el payload debe ser un objeto JSON», and a round went to rewrapping what `append {items: [...]}` could only have
meant. A list is wrapped only where the action declares exactly ONE list field; anywhere else it is still refused.
"""
import json

from nucleo.cli import widget as WC


def test_results_append_declares_one_list_field():
    assert WC._list_key("results", "append") == "items"


def test_an_array_file_becomes_that_field(tmp_path):
    f = tmp_path / "rows.json"
    f.write_text(json.dumps([{"title": "Fontanero Ruiz", "rating": "4,8"}]), encoding="utf-8")
    assert WC._read_payload(f"@{f}", "items") == {"items": [{"title": "Fontanero Ruiz", "rating": "4,8"}]}


def test_without_one_list_field_an_array_is_still_refused(tmp_path, capsys):
    f = tmp_path / "rows.json"
    f.write_text("[1, 2]", encoding="utf-8")
    assert WC._read_payload(f"@{f}") is None and "objeto JSON" in capsys.readouterr().out


# ── what the command prints is what the worker reads ─────────────────────────────────────────────────────────────
def test_asking_a_verb_for_help_prints_the_usage_and_engine_notices_stay_out_of_the_output():
    """`widget read --help` was taken as a widget called «--help»; and every result came after a validation WARNING of
    an engine module the command loads. Asking is answered with the usage (exit 0), and the command's process logs
    nothing into what the worker reads. Disarm: `main` reads argv[2] as the widget / `_quiet` removes no sink → red."""
    import subprocess
    import sys
    from pathlib import Path
    root = str(Path(__file__).resolve().parents[3])
    for verb in ("read", "card", "data"):
        got = subprocess.run([sys.executable, "-m", "nucleo.cli.widget", verb, "--help"], cwd=root, capture_output=True,
                             text=True, timeout=60)
        assert got.returncode == 0 and "nucleo.cli.widget read agenda" in got.stdout, (verb, got.stdout[:200], got.stderr[:200])
    noisy = subprocess.run([sys.executable, "-c", "from nucleo.cli import widget; widget._quiet(); "
                            "from loguru import logger; logger.warning('w_noise'); print('w_result')"],
                           cwd=root, capture_output=True, text=True, timeout=60)
    assert noisy.stdout.strip() == "w_result" and "w_noise" not in noisy.stderr + noisy.stdout, noisy.stderr[:300]
