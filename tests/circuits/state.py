"""Start a circuit from a copy of an existing engine's state instead of an empty one.

A clean engine holds two contacts and two chats; the one a person uses holds thousands, and some failures only show
there (a question answered from what is in view on a small mailbox is answered by a read on a full one). `snapshot`
takes a read-only copy of what an engine KNOWS — its memory, its contacts, its messaging index — and `plant` puts
that copy in a sandbox workspace before it boots.

Never copied: a connector's session or OAuth tokens (the sandbox keeps `sandbox_engine`'s isolation and the
messaging double, so nothing leaves the process), media, and whatever an engine would ACT on by itself — the task
queue, pending notices, the event log, the conversation, the run switch. The source is only read; `clear` removes
the planted copy from a workspace kept for inspection.
"""
from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

#: The tables that ARE the memory (virtual ones bring their shadow tables). Every other table is emptied in the copy.
MEMORY = ("memories", "edges", "paraphrase_index", "state", "rules", "rules_meta", "playbook_routes",
          "fts_memories", "vec_memories", "vec_paraphrases")
#: The memory's own clocks in `sys_kv`: without them the copy would consolidate everything again at boot.
MEMORY_KV = ("decay_last_run", "rem_last_run", "concepts_fold_sig")
#: Widget data that is knowledge, by file. Nothing else of a widget's folder (media, history) is taken.
WIDGETS = {"contactos": ("state.json",), "mensajeria": ("state.json", "archive.db")}


def _backup(src: Path, dst: Path) -> None:
    """A consistent copy of a database another process may be writing; the source is opened read-only."""
    a = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    b = sqlite3.connect(dst)
    try:
        a.backup(b)
    finally:
        a.close()
        b.close()


def _keep_only_memory(db: Path) -> None:
    c = sqlite3.connect(db)
    try:
        rows = c.execute("select name, sql from sqlite_master where type='table'").fetchall()
        virtual = [n for n, sql in rows if (sql or "").lstrip().upper().startswith("CREATE VIRTUAL")]
        for name, _ in rows:
            if name in MEMORY or name.startswith("sqlite_") or any(name.startswith(v + "_") for v in virtual):
                continue
            if name == "sys_kv":
                c.execute(f"delete from sys_kv where key not in ({','.join('?' * len(MEMORY_KV))})", MEMORY_KV)
            else:
                c.execute(f'delete from "{name}"')
        c.commit()
    finally:
        c.close()


def snapshot(source: Path, dest: Path) -> Path:
    """Copy the state of the engine rooted at `source` (a checkout or a workspace) into `dest`."""
    source, dest = Path(source), Path(dest)
    db = source / "memory" / "_data" / "zaelar.db"
    if not db.is_file():
        raise FileNotFoundError(f"no engine state at {source} (expected {db})")
    dest.mkdir(parents=True, exist_ok=True)
    _backup(db, dest / "memory.db")
    _keep_only_memory(dest / "memory.db")
    sig = db.with_suffix(".db.embedsig")
    if sig.is_file():
        shutil.copyfile(sig, dest / "memory.db.embedsig")
    for wid, files in WIDGETS.items():
        for name in files:
            src = source / "widgets" / "_data" / wid / name
            if not src.is_file():
                continue
            out = dest / "widgets" / wid / name
            out.parent.mkdir(parents=True, exist_ok=True)
            _backup(src, out) if name.endswith(".db") else shutil.copyfile(src, out)
    return dest


def plant(snap: Path, workspace: Path) -> None:
    """Put a snapshot where a sandbox engine reads its state (`ZAELAR_DB`, `<workspace>/widgets/_data`)."""
    snap, ws = Path(snap), Path(workspace)
    mem = ws / "memory" / "_data"
    mem.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(snap / "memory.db", mem / "sandbox.db")
    if (snap / "memory.db.embedsig").is_file():
        shutil.copyfile(snap / "memory.db.embedsig", mem / "sandbox.db.embedsig")
    if (snap / "widgets").is_dir():
        shutil.copytree(snap / "widgets", ws / "widgets" / "_data", dirs_exist_ok=True)


def clear(workspace: Path) -> None:
    """Take the planted state back out of a workspace: what stays for inspection is the run's own logs."""
    ws = Path(workspace)
    for f in (ws / "memory" / "_data").glob("sandbox.db*"):
        f.unlink(missing_ok=True)
    for wid in WIDGETS:
        shutil.rmtree(ws / "widgets" / "_data" / wid, ignore_errors=True)
