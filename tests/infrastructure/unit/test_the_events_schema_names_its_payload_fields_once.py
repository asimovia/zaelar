"""The events table's schema names each column's payload field once, in the column's own row (`bus/log._COLUMNS`).

A row is (column, SQL type[, payload field]); the third element appears only where the payload names it differently.
`payload_fields()` (what the tagger never rewrites, `observability/pii._structural`) and the migration both read the
rows, so retiring a column leaves no orphan alias behind. Variants: the structural set is the one main had; each
column reads its own payload field; every field the tagger keeps survives it, aliased or not; an old table gains the
columns in order and type. Disarm: a row whose alias is wrong — the tagger rewrites the real field.
"""
from __future__ import annotations

import sqlite3

from bus import log
from observability import pii

#: Measured on origin/main before the schema carried its aliases (b80522f2d, `_FIELD` + `_COLUMNS`).
MAIN = frozenset({"cat", "completion_tokens", "kind", "label", "model", "ms", "piece", "piece_src", "prompt_tokens",
                  "sid", "span", "trace", "uid", "ver"})
#: Free text by its shape (a run of digits, spaces): what the tagger rewrites in any field it does not keep.
TEXT = "flow 1734567890123 seq 4"


def _field(row) -> str:
    return (row[2:] or row[:1])[0]


def _kept(columns=None) -> dict:
    fields = frozenset(_field(r) for r in (columns or log._COLUMNS))
    return pii.tag_obj({_field(r): TEXT for r in log._COLUMNS}, names={}, _fields=fields)


def test_the_structural_fields_are_the_ones_main_had():
    assert log.payload_fields() == MAIN


def test_each_column_reads_its_own_payload_field():
    for i, row in enumerate(log._COLUMNS):
        value = 7 if row[1] == "INTEGER" else 12.5 if row[1] == "REAL" else "t-1"
        got = log._columns_from({_field(row): value})[i]
        assert got == (float(value) if row[1] == "REAL" else value), (row, got)


def test_every_field_the_tagger_keeps_survives_it():
    kept = _kept()
    assert all(v == TEXT for k, v in kept.items()), {k: v for k, v in kept.items() if v != TEXT}


def test_an_old_table_gains_every_column_in_order_and_type():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts_ms REAL NOT NULL, topic TEXT NOT NULL, "
                 "payload TEXT, corr_id TEXT)")      # an install that already had the first column
    log._migrate_columns(conn)
    log._migrate_columns(conn)                       # idempotent
    have = [(r[1], r[2]) for r in conn.execute("PRAGMA table_info(events)").fetchall()][4:]
    assert have == [(r[0], r[1]) for r in log._COLUMNS]


def test_disarm_a_wrong_alias_lets_the_tagger_rewrite_the_real_field():
    wrong = tuple(("corr_id", "TEXT", "flow") if r[0] == "corr_id" else r for r in log._COLUMNS)
    assert _kept(wrong)["trace"] != TEXT, "the disarm stayed green"
