"""Every object id has ONE mint and its kind is registered once (T-conv-design-review §18.1, §20; identity standard S0).

The class: an object reference was untyped — ids were minted in ~70 places in as many forms (a slug of a title, a clock,
a counter, a hash, a random) and one prefix named several kinds (`r_` a request, a rule and a widget row). S0 gives the
standard its one door and its ratchet, and changes no id yet:
  · `runtime_ids.new_id(prefix)` mints `<prefix>_<8 of ID_ALPHABET>` (no look-alikes), the prefix three lowercase
    letters; `kind_of` reads the kind back and gives "" for anything else (a title, a number, «#n», a legacy id);
  · an owner registers its prefixes in its own declaration — `ID_PREFIXES = {prefix: what}` at its module's top level,
    or `collections.<c>.prefix` in its manifest — and a prefix registered twice fails, as does a `new_id` literal
    no owner registered. A key that is not three letters is a LEGACY form registered as it is (plumbing keeps its
    bytes: §20); a legacy head two owners share is debt in `LEGACY_CLASHES`, which only shrinks;
  · the mints outside the door (a random, a clock, a slug or a hash composed into an id) are counted by file and only
    go down. A counter composed into an id is not visible to this scan (`f"c{n}"`): those are listed in §20.
"""
from __future__ import annotations

import ast
import json
import pathlib
import subprocess
import sys

import pytest

from nucleo import runtime_ids

ENGINE = pathlib.Path(__file__).resolve().parents[4]
_RANDOM = {"uuid4", "uuid1", "token_hex", "token_urlsafe", "urandom"}
_SOURCES = _RANDOM | {"time", "time_ns", "sha1", "sha256", "md5", "hexdigest"}

#: the mint sites measured on 2026-12-12 (§20), by file: they only go down, as owners move to `new_id` (S1–S4). A file's
#: secrets and nonces are counted too (the scan cannot tell them apart); they never go up either.
MINTS = {
    "a2a/agent.py": 2, "a2a/envelope.py": 1, "a2a/grants.py": 1, "a2a/identity.py": 2, "a2a/relationships.py": 1,
    "a2a/transport/fake.py": 2, "connectors/architect/service.py": 1, "connectors/calendar/google_calendar.py": 1,
    "connectors/calendar/ics.py": 1, "connectors/email/service/orders.py": 2, "connectors/oauth_pkce.py": 2,
    "connectors/spotify/auth.py": 1, "connectors/whatsapp/service/outbound.py": 2, "daemon/config.py": 3,
    "daemon/relay/ws.py": 2, "nucleo/acts/data_ops.py": 1,
    "nucleo/cli/worker_api.py": 1, "nucleo/conversation_host/controls.py": 2,
    "nucleo/conversation_host/entry.py": 1, "nucleo/conversation_host/events_in.py": 2,
    "nucleo/conversation_host/tools_read.py": 1, "nucleo/daemon_egress/tokens.py": 1, "nucleo/dispatch/__init__.py": 1,
    "nucleo/dispatch/confirm.py": 1, "nucleo/errands/__init__.py": 1, "nucleo/mesh_dialog.py": 1,
    "nucleo/pulse/due.py": 1, "nucleo/pulse/webpush.py": 1, "nucleo/queue/__init__.py": 1, "observability/identity.py": 3,
    "rules/__init__.py": 1, "server/a2a_cards.py": 1, "server/livekit_api.py": 2, "server/memory_routes.py": 1,
    "server/notices_api.py": 1, "server/ui_session.py": 1, "voice/child_process.py": 1,
    "voice/engine/pipeline/body_link.py": 1, "voice/remote_session.py": 1, "voice/trace.py": 1,
    "widgets/agenda/writes.py": 1, "widgets/messages/outbound/queue.py": 1,
    "widgets/mint.py": 1, "widgets/musica/tracks.py": 1, "widgets/rows.py": 1, "widgets/uploads.py": 1,
    "widgets/voice_note.py": 1, "widgets/youtube/lists.py": 1,
}


def _product() -> list[str]:
    files = subprocess.run(["git", "ls-files", "*.py"], cwd=ENGINE, capture_output=True, text=True).stdout.split()
    return [f for f in files if not f.startswith("tests/") and "/tests/" not in f and (ENGINE / f).exists()]


def _name(call: ast.Call) -> str:
    return call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")


def _mints(tree: ast.AST) -> int:
    """Each place an id is composed from a random, a clock, a slug or a hash outside the door: a random call, a
    prefixed f-string over a source, a `_slug(x, "<prefix>")`. One per line."""
    lines = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and _name(n) in _RANDOM:
            lines.add(n.lineno)
        elif isinstance(n, ast.Call) and "slug" in _name(n).lower() and len(n.args) > 1 \
                and isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str):
            lines.add(n.lineno)
        elif isinstance(n, ast.JoinedStr) and n.values and isinstance(n.values[0], ast.Constant) \
                and isinstance(n.values[0].value, str) and n.values[0].value[-1:] in "_:-" \
                and 1 < len(n.values[0].value) <= 12 and n.values[0].value[:-1].isalnum() \
                and any(isinstance(c, ast.Call) and _name(c) in _SOURCES for c in ast.walk(n)):
            lines.add(n.lineno)
    return len(lines)


#: legacy heads two owners mint, measured 2026-12-12 (§20.4): debt, renamed when the owner is next opened anyway.
LEGACY_CLASHES = {"r_", "ev_", "up_"}


def _standard(prefix: str) -> bool:
    return len(prefix) == 3 and prefix.isalpha() and prefix.islower()


def _registered() -> list[tuple[str, str]]:
    """(prefix or legacy head, owner) for every registration: a module's top-level `ID_PREFIXES`, a manifest's
    collection (`prefix`; its `legacy` describes a form, not a head, and is not collected)."""
    out = []
    for rel in _product():
        tree = ast.parse((ENGINE / rel).read_text(encoding="utf-8"))
        for n in tree.body:
            if isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, ast.Dict) and any(
                    isinstance(t, ast.Name) and t.id == "ID_PREFIXES" for t in (n.targets if isinstance(n, ast.Assign)
                                                                                 else [n.target])):
                out += [(k.value, rel) for k in n.value.keys if isinstance(k, ast.Constant)]
    for man in sorted(ENGINE.glob("widgets/*/manifest.json")):
        m = json.loads(man.read_text(encoding="utf-8"))
        cols = m.get("collections") or (m.get("protocol") or {}).get("collections") or {}
        out += [(str(c["prefix"]), f"{man.parent.name}.{k}") for k, c in (cols if isinstance(cols, dict) else {}).items()
                if isinstance(c, dict) and c.get("prefix")]
    return out


def test_the_run_time_registry_is_what_the_tree_declares():
    """`runtime_ids.registered()` reads the declarations as LOADED (the owners `nucleo/id_owners.json` declares, the manifests through
    `widgets.runtime`), never the source: this scan proves its owner list and its kinds are the tree's."""
    scanned = _registered()
    owners = {rel[:-3].replace("/__init__", "").replace("/", ".") for p, rel in scanned if rel.endswith(".py")}
    assert set(runtime_ids.owners()) == owners, "`nucleo/id_owners.json` is not the list of modules that declare ID_PREFIXES"
    assert set(runtime_ids.registered()) == {p for p, _o in scanned if runtime_ids.kind_of(f"{p}_{'a' * 8}") == p}


def test_the_mint_gives_a_prefixed_random_id_whose_kind_reads_back():
    got = {runtime_ids.new_id("tsk") for _ in range(200)}
    assert len(got) == 200 and all(runtime_ids.kind_of(i) == "tsk" and len(i) == 12 for i in got)
    assert not set("".join(i[4:] for i in got)) & set("01ilo"), "an id carries a look-alike character"


@pytest.mark.parametrize("bad", ["Tsk", "ts", "task", "t_k", "ts1", ""])
def test_a_prefix_is_three_lowercase_letters(bad):
    with pytest.raises(ValueError):
        runtime_ids.new_id(bad)


@pytest.mark.parametrize("value", ["#1", "1", "t_buy_bread", "q-1765-abc123", "later-0123456789", "tsk_123",
                                   "tsk_abcdefgh2", "tsk_abcdefg0", "tsk_abcdefgl", "TSK_abcdefgh", "w1", None, 12])
def test_anything_the_mint_did_not_give_has_no_kind(value):
    assert runtime_ids.kind_of(value) == ""


def test_ratchet_a_prefix_is_registered_once_and_every_mint_names_a_registered_one():
    seen: dict[str, str] = {}
    twice, legacy = [], set()
    for p, owner in _registered():
        if seen.setdefault(p, owner) != owner and _standard(p):
            twice.append(f"{p}: {seen[p]} and {owner}")
        elif seen[p] != owner:
            legacy.add(p)
    assert not twice, f"a prefix registered by two owners: {twice}"
    assert legacy <= LEGACY_CLASHES, f"a NEW legacy head shared by two owners: {legacy - LEGACY_CLASHES}"
    assert LEGACY_CLASHES <= legacy, f"a legacy clash is gone: drop it from LEGACY_CLASHES: {LEGACY_CLASHES - legacy}"
    unregistered = []
    for rel in _product():
        for n in ast.walk(ast.parse((ENGINE / rel).read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and _name(n) == "new_id" and n.args and isinstance(n.args[0], ast.Constant) \
                    and not (n.args[0].value in seen and _standard(n.args[0].value)):
                unregistered.append(f"{rel}:{n.lineno} {n.args[0].value!r}")
    assert not unregistered, f"`new_id` with a prefix no owner registered: {unregistered}"


def test_ratchet_ids_minted_outside_the_door_only_get_rarer():
    counts = {rel: k for rel in _product() if rel != "nucleo/runtime_ids.py"
              if (k := _mints(ast.parse((ENGINE / rel).read_text(encoding="utf-8"))))}
    grew = {rel: (k, MINTS.get(rel, 0)) for rel, k in counts.items() if k > MINTS.get(rel, 0)}
    assert not grew, (f"an id minted outside `runtime_ids.new_id` (file: now, ceiling): {grew} — mint it with "
                      "`new_id(<your registered prefix>)`")
    stale = {rel: (counts.get(rel, 0), k) for rel, k in MINTS.items() if counts.get(rel, 0) < k}
    assert not stale, f"fewer mints than the ceiling: lower it to what it is now (file: now, ceiling): {stale}"


def test_disarm_a_standard_prefix_twice_or_a_new_legacy_clash_is_seen(monkeypatch):
    real = _registered()
    monkeypatch.setattr(sys.modules[__name__], "_registered", lambda: real + [("tsk", "another/owner.py")])
    with pytest.raises(AssertionError, match="two owners"):
        test_ratchet_a_prefix_is_registered_once_and_every_mint_names_a_registered_one()
    monkeypatch.setattr(sys.modules[__name__], "_registered", lambda: real + [("q-", "another/owner.py")])
    with pytest.raises(AssertionError, match="NEW legacy head"):
        test_ratchet_a_prefix_is_registered_once_and_every_mint_names_a_registered_one()


def test_disarm_a_new_mint_outside_the_door_is_seen():
    tree = ast.parse('import uuid, time\nrow = {"id": f"x_{int(time.time())}", "u": uuid.uuid4().hex}\n')
    assert _mints(tree) == 1
    assert _mints(ast.parse('import secrets\nkey = f"k_{secrets.token_hex(4)}"\nn = new_id("tsk")\n')) == 1
