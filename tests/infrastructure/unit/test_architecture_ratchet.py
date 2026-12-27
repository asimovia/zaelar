"""The architecture ratchet — frozen on 2026-08-23, the day the audit measured where complexity actually lives.

Every number below is a MEASUREMENT, not a wish: the audit (over `485c283` + the in-flight work that landed with
`2cb5739`/`c3110f8`) found 70k LOC of engine Python whose complexity is not spread but CONCENTRATED — four god
files, two of them holding the SAME turn implemented twice (`_run_inner` = 2,603 lines in one function,
`run_turn` = 1,051), stitched together by 21 literal «impl PARALELA — cablear en AMBOS» markers and by hundreds
of function-local imports that exist to paper over import cycles.

This file is the F0 of the refactor plan: it does not fix any of that. It freezes it, so it can only SHRINK.
Same mechanism as `test_roadmap_closure`'s declared debt: the values are edited DOWNWARD when a file is split
(that edit is the celebration), and never upward — growth in a listed file means EXTRACT, not raise the ceiling.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ENGINE)) if str(ENGINE) not in sys.path else None


def _loc(p: Path) -> int:
    return p.read_text().count("\n") + 1


def _lazy_imports(p: Path) -> int:
    """Imports INSIDE functions — each one is an import cycle papered over, i.e. hidden coupling."""
    n = 0
    for node in ast.walk(ast.parse(p.read_text())):
        if isinstance(node, (ast.Import, ast.ImportFrom)) and node.col_offset > 0:
            n += 1
    return n


# ── the frozen table: {file: (max LOC, max lazy imports)} ────────────────────────────────────────────────────
#
# ⚠️ A ceiling WENT UP on 2026-08-23, the ratchet's second day of life, and it is worth recording because it is
# the proxy failing rather than the rule yielding: `owner.py` and `probe.py` each gained ONE line—the `import` of
# helper `nucleo.errors.brief`—when 10 and 1 copies, respectively, were removed from a language that blew up on
# exceptions without messages (node 7.24). LOC measures size, not complexity, and measured it backwards here. The
# increase is auditable: +1 line, −11 fragile copies. If someone invokes this precedent without being able to say
# WHAT duplication they removed and HOW MANY copies, they are raising the ceiling, which is exactly what this table
# exists to prevent.
# Measured 2026-08-23. Only ever edit DOWNWARD. If a change you are making pushes a file over its ceiling, the
# ratchet is telling you to extract a module — which is the entire point of the audit this was born from.
#
# ── 2026-08-24: THREE ceilings GO DOWN, and it is worth saying why they went up first ───────────────────────
# The ratchet had been red since the night of the 23rd and I broke it, in three consecutive commits (`41355d9`,
# `195a77a`, `58aba18`)—and did not notice because I ran the suites I thought were affected (`agent_headless`,
# `browser`, `use_cases`), while this guard lives in `infrastructure`. Separate lesson from the fix: someone who
# runs only their neighborhood does not see a SHARED ratchet.
#
# The temptation was to invoke the `owner.py`/`probe.py` precedent above, but that is not allowed: it requires being
# able to say WHAT duplication was removed and HOW MANY copies, and I had removed none—I had only written the
# evidence for three fixes, which this repo deliberately preserves and which LOC counts as though it were
# complexity. So extract it, which is what the table requires:
#
#   nucleo/flash/prompt.py     1104 → 843   the BROWSER block (5 facets + 3 helpers)       → flash/live_blocks.py
#   nucleo/dispatch.py         2045 → 1910  the SHEET as the progress surface             → nucleo/sheets.py
#
# ── 2026-08-24, later: 1910 → 1879 ─────────────────────────────────────────────────────────────────────────
# `record_phase` goes with the sheet (V2-281). It is the same concern—what the PROCESS tab renders—and its body
# is pure over the record, so `dispatch` is left only to resolve it, which is all it has. It is extracted instead
# of raising the ceiling by ONE line (a new field in the browser tab): shaving comments to make a number fit is
# exactly the instinct this table exists to correct.
#   nucleo/workers/session.py   879 → 825   the two failure-text constructors                 → workers/handoff.py
#
# ── 2026-08-24, V2-287: 1172 → 1062 ────────────────────────────────────────────────────────────────────────
# `widgets/results/data.py` exceeded the ceiling by TWENTY lines when a fact was added to the prompt digest (that
# the row carries its link), with its evidence behind it. It is extracted instead of raising the ceiling, and the
# boundary was clear: the digest is a PURE function of a sheet dict—it reads neither the store nor writes anything—
# so it moves in full to `widgets/results/digest.py`, while `data.py` keeps `prompt_digest()`, the only function
# that needs to know WHICH sheets exist and the name that `widgets/refs.py` looks up by convention.
#   widgets/results/data.py    1172 → 1061  the prompt digest (header + sheet)              → widgets/results/digest.py
#   widgets/results/data.py    1094 → 1030  the LIVE process (narrative + numbers)         → widgets/results/live.py
#   nucleo/dispatch.py         1768 → 1759  this engine's address (pure function)          → nucleo/engine_url.py
#
# ── 2026-08-24, V2-289: 1879 → 1763 ────────────────────────────────────────────────────────────────────────
# `dispatch.py` exceeded the ceiling by FIVE lines when resolving whether the driving model reads images. It is
# extracted, and the boundary had long been clear: the CLASSIFICATION of the errand (`_classify_kind` + its five
# regexes + the label) is a PURE function over the request TEXT—it does not inspect the session record, touch the
# pool, or write.
#   nucleo/dispatch.py         1879 → 1762  what KIND of errand this is                → nucleo/request/kind.py
#
# All three were boundaries that were ALREADY drawn—the browser block had its own `try`, the sheet section its
# banner since V2-227, and the two text functions are pure over the record—and in two of the three there was also
# a layer asking its neighbor for what is not its responsibility (`widgets/results/data.py` importing from
# `dispatch` what its box is called). `sheets.py` is born SHEET: it receives the record as an argument instead of
# importing it, which is the cycle V2-112 already paid for.
_CEILINGS: dict[str, tuple[int, int]] = {
    # nucleo.py 3461→3475: 246007a («enséñamelo» resolves to the ERRAND's sheet — round 24 opened the bare
    # box beside a 20-row delivery) net of dde26a2's shared confirm gate (−9). F1/F2 still own this file's debt.
    # …and 3475→3493 on 2026-08-28 (V2-457: `show_images`), raised WITH the audit the rule requires and after
    # after extracting what could be extracted, rather than instead of it. What remains is 18 net lines of WIRING
    # for a new capability in the voice channel: the tool branch (7) lives inside the `_on_tool_call` closure,
    # which shares 13 turn-state dicts through the closure—moving it is the `TurnState` redesign that V2-112 left
    # written and DELIBERATELY deferred to its own session; the declaration, fallback-gate signal, and post-stream
    # block are one line each and do not form a module. What COULD be extracted was extracted:
    # `image_turn.voice_turn()` took the body of the post-stream branch AND language resolution,
    # so this file also gains no lazy import (155 remains 155). The DEBT remains and is the same: F1/F2 of V2-112.
    # A ceiling that cannot be paid without touching the voice hot path at three in the morning is raised with its
    # name above it, which is what this table has been doing since 24-08.
    # 2026-09-02: 3493 → 3470, 155 → 145. First cut of the god file, and deliberately the SMALL one: the
    # pending-confirmation pair (`_similar_pending`, `_human_confirm_question`) → `confirm_gate.py`. It was
    # chosen because it is the only pair in the file that needs NOTHING from it — verified, not assumed —
    # so the move carries no risk of a cycle. The 2713-line `NucleoLLMStream` class is still the real debt.

# ── 2026-09-02, V2-556: THREE ceilings go down, and the biggest drop is a CATALOG that was never logic ────────
# The listing fast pass landed on three files that sat AT their ceiling (3469/3470, 1162/1163, 928/930), so the
# ratchet went red the moment the feature existed — and it stayed red for a day because I ran the suites of my
# neighbourhood (`agent-headless`, `browser`) and this guard lives in `infrastructure`. That is the SAME lesson
# already written twenty lines above, paid a second time. The extractions:
#
#   nucleo/flash/router.py         964 → 326   the TOOL CATALOG (pure data)        → nucleo/flash/router_catalog.py
#   voice/…/providers/nucleo.py   3495 → 3327  the widget-intent readers            → providers/widget_intent.py
#   nucleo/flash/probe.py         1180 → 1147  `_running_goals` → show_target.py; the window write → dialog.py
#
# And three copies of V2-556's own shape collapsed into `listing_turn.py`: the tool DEFINITION (the router only
# places it now), `request_from` (the router and both channels built the same dict), and `voice_turn` (fast pass
# → face → stream, which was written twice — the wording had already drifted apart by one paragraph).
    # 2026-08-24 — raised WITH the audit the rule demands, after sitting red for hours with nobody's name on it.
    # dispatch.py 1759→1851: 41355d9 (a relay inherits its sheet, +31), 7e3c144 (live errand absorbs non-errands),
    # 1a98f80 (the tab says which sheet it belongs to), 6e3d4d4 (the last sweep tells the conversation, +11).
    # All behaviour fixes measured on live rounds; none extractable alone. The DEBT stands: dispatch is F3's
    # remaining seam list and these lines are candidates when its `_SESSIONS` design question is answered.
    # …and again on 25-08 (the walk's fix sprint): 1851→1927 (e8b0de8 parallel brief, 73daeac dead-worker
    # face, 25d7ebd session-window relay). The treadmill IS the finding: F3's split is the fix, not the table.
    # …and 1927→1960 within the same day (e315b89 V2-314 exhausted-window guard + walk fixes). Same audit.
    # 2026-08-26 — the treadmill PAID one instalment instead of raising again: V2-342 added `_leave_resume`
    # (a cancelled errand keeps its resumable trace) and crossed the ceiling by 23, and the web-continuity
    # subsystem (V2-049 dict + persist/restore/goal_key/entry/leave/find) was a cohesive concern all along →
    # extracted to `nucleo/workers/resume.py`, dispatch 1983→1859. Aliases keep the historical names alive.
    # 2026-09-03 — the treadmill PAID a second instalment instead of raising again: V2-566 added the sheet to
    # the ended-session snapshot and the follow-up that inherits it, crossing the ceiling by 27, and the
    # ENDING as a fact (V2-198/199/222/224/238: the two state enums, `_ENDED_SESSIONS` and its four
    # operations) was a cohesive concern all along → extracted to `nucleo/workers/ended.py`, dispatch
    # 1892→1770. Aliases keep the historical names alive, as `resume.py` did.
    "nucleo/dispatch/__init__.py": (1587, 39),   # 2026-10-01 V2-778 F1-11: run_listener → dispatch_listener.py (1790 → 1587)
    # nucleo/flash/probe.py left the table with the text channel's own turn (refactor2710-01): the typed
    # channel runs the voice turn, so there is no second copy left to bound.
    # branch in the worker directive: inject before killing—directive prose, nothing extractable)
    # 26-09-11: V2-675 · −21 — the CRON line moved to `live_blocks.py` (same precedent as the browser and
    # background-task blocks), paying for the context-pack seam. Lowering the number IS the celebration.
    "nucleo/workers/session.py": (696, 16),   # 2026-10-01 V2-778 F1: its notes → workers/session_notes.py
}

#: No god file may be BORN either: any engine module NOT in the table stays under this. The largest unlisted
#: file was `connectors/meshkore/bridge.py` at 863 until refactor2710-13 split it into a package; 900 still bounds the
#: rest of the tree with margin.
_UNLISTED_MAX = 900

#: The mirror annotation: the turn's decisions copied between the voice provider and probe, each marked «this
#: block lives in both, keep them in sync». 21 on the day of the audit, 18 after F1's first extraction (the
#: vault gate). Each retirement lowers this number; at 0 a NEW mirror is a red test — two channels needing the
#: same rule means extract first.
#:
#: ⚠️ The marker is a CODE ANNOTATION, not narration vocabulary, and the ratchet counts the literal string —
#: so prose ABOUT the pattern counts as the pattern. Caught the first time it mattered: the docstrings written
#: to explain a retired mirror pushed the count from 19 back to 22, i.e. the celebration read as a regression.
#: When you retire one, describe it without quoting the marker.
#:
#: ⚠️ IT WAS COUNTING THE MARK NOBODY USES (V2-711 T0.6). This ratchet existed, sat GREEN at 13 against a
#: ceiling of 15, and measured «impl PARALELA» — while the mark the two channels are ACTUALLY stitched with
#: is «cablear en AMBOS», which stood at 29 and was invisible to it. Measured 2026-09-16 over the same files
#: this ratchet already walks: `voice/…/nucleo.py` 3+5, `nucleo/flash/probe.py` 10+19,
#: `nucleo/flash/probe_scheduling.py` 0+5. So every mirror written with the second spelling — the common one,
#: the one `probe_scheduling.py`'s own docstring quotes — cost nothing and the number never moved. A ratchet
#: that measures the less-used half of its own vocabulary is a ratchet that reports the wrong debt while
#: passing. Both literals are counted now and frozen TOGETHER at what the tree holds today.
_MIRROR_MARKS = ("impl PARALELA", "cablear en AMBOS")
_MIRROR_MAX = 42

# `.meshkore` holds no product code — docs, roadmap, and the daemon's `snapshots/`, which are
# VERBATIM COPIES of the very files this ratchet measures (standard §20 writes one before each edit).
# Counting them multiplied every god file by however many snapshots the operator's machine happened
# to hold: measured 2026-09-20, the parallel-mirror count read 124 against a ceiling of 42 while the
# real files summed to exactly 42. A ratchet that reads a developer's local runtime state is not
# measuring the repo, and its red says nothing about the code (V2-726).
_SKIP_DIRS = {".venv", "tests", "node_modules", "__pycache__", ".git", "frontend/vendor", ".meshkore",
              ".claude"}   # .claude/worktrees: another session's checkout is not this tree


def _engine_py_files():
    for p in ENGINE.rglob("*.py"):
        rel = p.relative_to(ENGINE).as_posix()
        if any(part in _SKIP_DIRS for part in rel.split("/")):
            continue
        yield rel, p


def test_a_listed_file_only_shrinks():
    over = []
    for rel, (max_loc, _max_lazy) in _CEILINGS.items():
        p = ENGINE / rel
        assert p.exists(), f"{rel} está en la tabla y no en el disco: si se partió, baja su techo o retíralo"
        n = _loc(p)
        if n > max_loc:
            over.append(f"{rel}: {n} > {max_loc}")
    assert not over, ("un fichero-dios ha CRECIDO — el trinquete pide extraer un módulo, no subir el techo:\n  "
                      + "\n  ".join(over))


def test_no_god_file_is_born_outside_the_table():
    born = []
    for rel, p in _engine_py_files():
        if rel in _CEILINGS:
            continue
        n = _loc(p)
        if n > _UNLISTED_MAX:
            born.append(f"{rel}: {n} LOC")
    assert not born, ("un fichero nuevo nació gigante — trocéalo antes de que herede la tabla:\n  "
                      + "\n  ".join(born))


def test_hidden_coupling_only_goes_down():
    over = []
    for rel, (_max_loc, max_lazy) in _CEILINGS.items():
        n = _lazy_imports(ENGINE / rel)
        if n > max_lazy:
            over.append(f"{rel}: {n} imports lazy > {max_lazy}")
    assert not over, ("más imports dentro de funciones = más ciclos tapados. Se arregla EXTRAYENDO, no importando "
                      "más tarde:\n  " + "\n  ".join(over))


def test_no_new_parallel_mirror():
    hits = []
    for rel, p in _engine_py_files():
        try:
            text = p.read_text()
        except Exception:
            continue
        n = sum(text.count(m) for m in _MIRROR_MARKS)
        if n:
            hits.append((rel, n))
    total = sum(n for _r, n in hits)
    assert total <= _MIRROR_MAX, (
        f"{total} marcas de espejo {_MIRROR_MARKS} (techo {_MIRROR_MAX}). Un espejo NUEVO está vetado: si dos "
        f"canales necesitan la misma decisión, se extrae a un módulo y ambos lo importan. Dónde están: {hits}")


def test_every_testmap_node_id_is_unique():
    """A node's id is how it is referenced from CLAUDE.md and the initiatives. Two nodes with the same id are two
    things claiming to be the same: on 2026-08-23 there were FIVE such pairs (2.14, 2.15, 7.10, 7.11, 7.13), and
    a sixth nearly entered without anyone noticing. The five least-cited ones were renumbered."""
    from tests.platform.catalog import DOMAINS

    seen: dict[str, str] = {}
    dups = []
    for d in DOMAINS:
        for node in d.get("nodes", []):
            nid = node["id"]
            if nid in seen:
                dups.append(f"{nid}: «{seen[nid][:50]}» vs «{node['title'][:50]}»")
            seen[nid] = node["title"]
    assert not dups, "ids de nodo duplicados en el testmap:\n  " + "\n  ".join(dups)


def test_process_identity_has_ONE_owner():
    """F5. Three incidents in 48h had the same shape — a per-instance counter read as global: `escalate._seq`
    keyed the sheet and a restart wiped the previous session's results (32c7dc6); the relay booleans lived on a
    record every relay renews, so six workers ran one errand (0399a1d). The fixes landed where they hurt; this
    closes the CLASS: a module-level sequence counter born anywhere but `nucleo/runtime_ids.py` goes red with a
    name. `itertools.count()` at module level counts too — it is the same pattern wearing a nicer coat."""
    import re
    pat = re.compile(r"^_?[a-z_]*(?:seq|counter)[a-z_]*\s*=\s*(?:0|itertools\.count)", re.M)
    born = []
    for rel, p in _engine_py_files():
        if rel == "nucleo/runtime_ids.py":
            continue
        try:
            src = p.read_text()
        except Exception:
            continue
        for m in pat.finditer(src):
            line = src[:m.start()].count("\n") + 1
            born.append(f"{rel}:{line}: {m.group(0).strip()}")
    assert not born, ("un contador de módulo nació fuera del dueño — usa runtime_ids.next_seq(name), y si el id "
                      "debe sobrevivir a un reinicio, compón boot_id():\n  " + "\n  ".join(born))


# ── 2026-10-27, refactor2710-00: the PACKAGE ratchet ─────────────────────────────────────────────────────────
# The per-file table above caught god files but not god PACKAGES: `nucleo/flash` grew to 176 files and 37k lines
# one small, under-the-ceiling module at a time, and nothing went red. The deep refactor (V2-826) is measured
# against these totals — the same line count `python -m tests.infrastructure.import_graph --summary` prints, bucketed by its
# `package_of`. Edit DOWNWARD when a section lands (that edit is the section's exit); a new bucket is red until
# someone writes its number here on purpose.
_PACKAGE_CEILINGS: dict[str, int] = {
    "a2a": 2586,  # +53 2026-11-14 V2-866 wake audit: `NonceWindow` (nonces of verified signatures, by timestamp, capped), the gate verifies first and budgets only failures, pulls serialised; +66 2026-11-14 V2-866 wake admission: `wake_exempt` (exact path, POST, tiny body) and the wake gate's rate limit, coalescing, 503 when unpinned; +99 2026-11-14 V2-866 F3 (6.13): the runtime holder the turn and widgets reach it by, contact_block, declare_manifest, connect_contact, sharing(), the recent-rows ring; born 2026-11-14 V2-866 (6.10-6.12): the agent-to-agent library — envelope, E2E, relationships, grants, handlers, transports, jobs, events
    "genome": 617,  # +77 2026-11-17 V2-929 (2.1795, 3.236, 3.237): the default name «Johnny» as a per-language genome catalogue read by one door (`genome/persona.py`), its STT spellings as wake words, the first-run presentation said once (`packs/presentation.py`); new 2026-11-09 V2-859 T563-T566 (2.1650-2.1653): identity, generation, closed genes, privacy filter, diff, absorption
    "nucleo/conversation_host": 228,   # 2026-11-20 V2-941 v3.1 B1: the conversation manager's host — its store over zaelar.db, its own thread and clock
    "nucleo/routes": 352,  # renamed 2026-11-09 from `nucleo/workflows` (V2-859 T563): the playbook route table
    "bus": 749,  # +10 2026-11-10 V2-875: permissions, location into the state, stored observability and its tags; +32 2026-11-07 (2.1372): every event names its architecture piece: the dispatch reads the publisher's path, the log stores `piece`; +1 V2-837 G4: the usage shape's `ms` reaches the duration column; +11 V2-831 audit A4 (2.990): the lock budget is one clock, BUSY/LOCKED read from sqlite's code; +49 V2-831 T-22 (2.990): the event record waits out a locked db, batched, loud drops
    "config": 2633,  # +53 2026-11-17 V2-928 presence (measured at release v3.168): the face's settings row (`config/settings.py` presence keys, validated) and its voice controls (`nucleo/acts/self_controls.py`); +4 2026-11-17 V2-929 (2.1795, 3.236, 3.237): the default name «Johnny» as a per-language genome catalogue read by one door (`genome/persona.py`), its STT spellings as wake words, the first-run presentation said once (`packs/presentation.py`); +15 2026-11-16 (2.1763): an optional worker rung's settings, landed without its ceiling; +6 2026-11-15 V2-909: the one programme of a declared action, built beside the existing path with its stages off (the `play` section); +7 2026-11-14 V2-866 (6.11): the `a2a` section, off by default; +6 2026-11-14 V2-907 T2: the `screen` section, every stage off by default; +2 2026-11-12 A7 (2.1734, 3.206): the first turn is one system note (`turn/kickoff.py`, the i18n note read by catalog at the gate, the window and the ledger), the introduction phase reads the turn (`packs/introduction_block.py` split out: the kickoff opens its block with the name-and-voice offer, his answer to our question leaves the unknowns), the watcher always armed, the close on two facts (`intro_offer_told`), `answer_frame.answers_ours` the one answer rule; +14 2026-11-10 V2-875: permissions, location into the state, stored observability and its tags; +1 V2-831 T-25 (2.997): the CLI's fast slot per rung
    "connectors": 22322,  # +7 2026-11-18 V2-938 his session: each Google service declares the act that imports its data, named in the live line; +4 2026-11-18 V2-938 audit round 4: the Google line names the widget where each service is seen; +13 2026-11-18 V2-938: the People API base is a seam (`contacts/service._api`) and his Google accounts' live state is one line (`google/brain.live_line`); +4 2026-11-18 (swallowed-failure ratchet): the bounded import's silent excepts now say what failed; +158 2026-11-18 V2-935 (2.1814, 2.1815, 4.590): leaving a messaging group is a declared act with its own circuit — the order and its echo on the bus (`messaging/group_leave.py`), the WhatsApp and Telegram drains, the bridge client; +239 2026-11-18 V2-936 (4.588): the past is copied inside declared bounds — the policy and its readers (`messaging/history.py`), an on-demand ask per conversation (`archive.want`/`wanted`/`served`), the Telegram walk as a bounded first import plus asks served first (`telegram/backfill.py`), the per-file media cap on both platforms; +85 2026-11-18 V2-934 (2.1811): the WhatsApp bridge learns the phone behind a linked id from every message, keeps its contact book on disk and says what changed since a cursor; the service pushes those changes (`contacts_bus.push`), and the address book brings its nicknames; +3 2026-11-18 V2-931 P5: one act, one question — his order over a draft he was shown is the yes again (CRIT-C9 rewired at the exit door, followed to its receipt), an offer he accepted no longer skips the money question, and two questions left Spanish literals for his language; +5 2026-11-16 V2-919 audit 3 (2.1784): a WhatsApp group with no id back settles its order failed; +1 2026-11-15 V2-909 (4.408): a link report carries `reported`; +14 2026-11-15 V2-909 (2.1758): a polling connector's nap is the shared one (`ingest.nap`), cut short by a pending order while connected — WhatsApp and Telegram join email; +3 2026-11-13 V2-880 (5.72): a provider he NAMED whose app is not with the asking screen plays here and the reply says so; +145 2026-11-11 (2.1707): a cluster wakes the brain only for what its subscription attends to — attention flags with defaults by kind, one door (`connectors/meshkore/attention.py`, `_brain_turn(kind=)`), boot migration; +13 2026-11-10 V2-873 (4.440): a music lookup skips (public `youtube_resolve.resolve`) the songs the page player refused (`youtube_resolve._resolve(skip=)`, `youtube_audio.refused_ids`); +161 2026-11-10 V2-872 F2 (#265-#267): the email cursor — what was already taken in never reaches the model again, durable across processes (`email/cursor.py`, the mailbox's UID reads, the service seeding from it); +380 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet, the source can be named — `on_unmet`, `here`, outbox, writes log, set_seq/rev/fetched_at);   # +9 2026-11-08 V2-861 (5.72): a sounding episode is read with its show (`_now_item`, `additional_types`); +37 2026-11-08 V2-861 (5.72): one of two players whatever the screen (the Spotify of THIS computer), the kind he names reaches the media door, and a start hands back what it found (`_found`, `_found_extra`); +169 2026-11-08 V2-860 F2 (3.177, 5.71, 2.1633): what can be PLAYED is one door — `search/media.py` ranks his words against every kind's NAME, the music connector plays the whole it names by its uri or says `needs_app` (`play_whole`), the card's search and tap share it, Spotify knows podcasts and marks episodes, a refused card action hands back its declared payload; +7 2026-11-07 (2.1372): every event names its architecture piece: an arrival is from its platform's piece; +24 2026-11-06 (4.392): an appointment's notice follows its row — the Google tick fetches without the lock and merges under it (`service.fetch`/`merge`), the asked notice rings on the row written (`_row`), the tick sweeps notices no row carries (`reminders.drop_orphans`); +105 capture gaps 2026-11-06 (5.70): a message that arrives and a send a connector made are one observer row each (`messaging/calls.py`, the SMTP/bridge/Telethon seams); +6 V2-857 phase 3: a held cluster send and a cluster connect wait on a row (`send_gate`, `server_api.confirm`); +136 V2-854 F4: a WhatsApp send that did not leave says its real cause, a link failure is retried once on reconnect, and a send goes to the chat id the contact has before her phone (`whatsapp/service/outbound.py`, client); +46 V2-850 (4.358): the WhatsApp import reads the chat book — a named one-to-one chat is a person (`person_of_chat`, `chat_people`); +26 V2-849: a feed is not a conversation at the ingest door (`ingest.is_feed`), a linked identity is never a phone in the WhatsApp address book; +6 V2-847 (2.1008): the three «confirm it» send notes went; the comment says why no note announces a send; +53 V2-839 (5.65): a phone with its own Spotify app plays there, else the page and the connector says the app is missing (`placement.note_app`, the row's `warning`); +26 V2-833 F4 (3.174): `music.control` observes every act it plays (the event left post_stream_lanes); +7 V2-833 F0 fix: a report never breaks the call it describes; +113 V2-833 F0: every provider call reports what happened (`connectors/outcome.py`); refactor2710-13: eight splits paid by folding five copies of the OAuth flow; refactor2710-01: +10, the consequence doors (music, messaging, mesh)
    "library": 806,
    "memory": 9437,  # +16 2026-11-17 V2-929 (2.1795, 3.236, 3.237): the default name «Johnny» as a per-language genome catalogue read by one door (`genome/persona.py`), its STT spellings as wake words, the first-run presentation said once (`packs/presentation.py`); +67 V2-891 (3.190-3.194): the voice in its OWN process — a read never waits on a LOCAL embedding past `embed_budget_ms` (`retriever/recall._embed_query`, its bounded pool and its event); +7 2026-11-10 V2-872 F2: an owed notice's next retry is a wake instant (`notices_store.owed_next_try`); +102 V2-865 second cut (2.1646-2.1649): the live chain, the answer over the echo, his words first, the order after a recall (`history.live_conv_ids`/`_is_repeat`/`_episodes_of`, `_prompt.compose.day_block`); +186 V2-865 (2.1641-2.1645): the day's episodes in the state, recall's conversation lane, relevance over recency, the kickoff stamp (`_prompt/reads.day_ledger`, `_prompt/compose._day_lines`, `history.conversation(by, skip_newest)`/`is_kickoff`); +10 2026-11-07 (2.1372): every event names its architecture piece: memory.updated names the store it speaks for; +23 V2-858: REM merges by distance only on a calibrated embedding backend (rem/dedup.py); +197 V2-858 T547/T549: the light-sleep heal of the raw commitment-net orders; the concept fold (one hub per meaning: plan, fold, alias resolution in the writer, the REM door); +236 V2-854 F3: the contacts lane, unembedded kinds, exact-slot clear, lexical read, sleep doors, rem/contacts.py; -33 V2-851 last round: the waiting rows left the cached memory block for the per-turn live state; refactor2710-11: 9117 → 8532 (splits by concern, orphans out; recall timing event)
    "nucleo (top)": 8932,  # +10 2026-11-19 INI-042 G1: `pending_work._may_declare` — a widget data module that does not name the hook is not imported on the loop to list pending rows; +1 2026-11-18 V2-938: a reset forgets the message being written (`reset.abandon_work`); +9 2026-11-18 V2-935 (2.1816): a process the gate holds is told as not started and his word starts it — its three facts (`wording.FACTS`); +6 2026-11-18 V2-935 (2.1813): his style knob for the still-working line (`style_policy.still_working_lines`); +1 2026-11-18 V2-935 (2.1812): the fact of a chunk a process took hands the model nothing of his to say back; +34 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +1 2026-11-18 V2-931 (2.1808): one live confirmation question per act — a replaced one is superseded, an answered one leaves its record line (`circuit/ask_trace.py`); +133 2026-11-18 V2-933 (2.1806): a declared new mechanism — `wording.py`: every fact the engine tells him is worded by a model, the fixed lines are its examples and last resort; +29 2026-11-17 INI-071 B3/B4 audit (2.1792, 2.1793): an empty delivery is read after the target's gap and only for a declared sheet of a worker that said it delivered (`surfaces.guessed`), the judge's «enough» stands, the sent text is named by its start; +21 2026-11-16 V2-924 (4.553): the phone app's foreground is a gesture and its leave starts the short idle window; +114 2026-11-16 V2-918 (4.550): the remote-browser seam — a consumer reaches a Chromium over CDP instead of launching one (`nucleo/remote_browser.py`: mode, lease and renewal, connect, a named failure; trimmed from 172 before raising); +16 2026-11-16 V2-910 (3.234/3.235): no voice room outlives a freeze (`voice_rooms`), a dead mic is taken again (the suspend's close and resume hooks); +18 2026-11-15 V2-909 (2.1759): a task's exit door asks a card act with the act's own question (`on_his_behalf.question`, read through the `ACT_QUESTION` seam the gate registers); +14 2026-11-13 demo sandbox b138 F1 (2.1747): an act of the turn still WRITING a card is a fact for its later passes (`canvas_focus.writing`/`this_turn_writes`); +1 2026-11-13 V2-903 phone UI audit (2.1745), operator-approved: `phone_front` is None for a deck that reports no front app; +12 2026-11-13 V2-903 phone UI §5a (2.1745), operator-approved, after folding two helpers into one: the app in front of the phone this turn runs on (`canvas_focus.phone_front`), None off a phone; +17 2026-11-13 (8.27): the shared zaelar.db is put in WAL once at boot, before any writer thread (`workspace.db_wal`, called from `server/__main__`) — a new file switched by three openers at once failed at once; +3 2026-11-13 V2-895 (3.223): the https form of a handed-back link; +770 2026-11-13 V2-895 (3.220-3.223, approved up to +1019; after two Fable audits): a conversation with a network agent — one declared skill and its price (`mesh_call`), the agent's questions to the operator and his answers back (`mesh_dialog`, the class), a job owned by a row (`mesh_jobs`), a step it hands back done once and reported (`mesh_handoff`), the bridge's `call/report` (`cli/mesh_converse`); +6 2026-11-12 A7 (2.1734, 3.206): the first turn is one system note (`turn/kickoff.py`, the i18n note read by catalog at the gate, the window and the ledger), the introduction phase reads the turn (`packs/introduction_block.py` split out: the kickoff opens its block with the name-and-voice offer, his answer to our question leaves the unknowns), the watcher always armed, the close on two facts (`intro_offer_told`), `answer_frame.answers_ours` the one answer rule; +6 2026-11-11 (2.1710): a freeze is cut out of an open voice span — `suspend._on_resume` tells the voice clock, the inline-200 resume carries its gap; +9 2026-11-11 V2-886 D5 (2.1691): `on_his_behalf.shown_who`, the recipient as he knows her in a question; +12 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +4 2026-11-10 V2-875: permissions, location into the state, stored observability and its tags; +125 2026-11-10 V2-875: permissions, location into the state, stored observability and its tags; +135 2026-11-10 V2-872 F1 (#265-#267): suspend instead of exit and resume detection — the idle stop split by concern, `idle_stop.py` the decision (presence = a connected person, the short grace after boot or resume) and `suspend.py` the sleep it carries out (report → goodnight → sleep endpoint or the clean exit) and the resume read from the clocks; the split's own headers are part of the number; -13 V2-851 F1 (2.1050): the honest line, promise_send/errand/backstop and what only they read went; refactor2710-10: the worker CLIs → nucleo/cli/, energy → nucleo/energy/, the pulse → nucleo/pulse/; refactor2710-02: circuit, request_row, spec, harness, verify, deliverable_gate moved to their packages; refactor2710-11: processor moved to memory_agent; refactor2710-01: `consequence.py` (the door registry, each door an event), `dispatch_soon.py` (moved)
    "nucleo/actionmap": 787,   # +12 2026-11-11 (4.487): his own 🔊/⏻ by voice — one `controls` act (`acts/self_controls.py`) for the action map's seeds and the model's `agent_controls` (the executor's `controls` arm); +3 V2-859 T567 (2.1374): a new seed pack is one factory `gene` event; refactor2710-04: its canvas writes cross nucleo.acts.canvas.apply
    "nucleo/acts": 5958,  # +31 2026-11-18 V2-938 his session: the promise backstop looks before it acts: an act of the card read, its end state not already met; +4 2026-11-18 V2-935 (2.1817): a stray text is the row a call names only where the action needs a row (`card_target.payload_ref`); -35 2026-11-18 dead code of the deleted flow router (thread events nobody emits, the flow door's disagreement counter); +5 2026-11-17 V2-932 (7.134, 2.1802): the agent knows itself — the `about_self` door queues one question for after the stream; -12 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +54 2026-11-17 V2-930 (4.571): his voice's volume, the mic and one-way acts by voice — the acts, a level clamped at the door, each act once per turn, the one-way line said over the model's words (`acts/self_controls.py`); +4 2026-11-17 V2-928 presence (measured at release v3.168): the face's settings row (`config/settings.py` presence keys, validated) and its voice controls (`nucleo/acts/self_controls.py`); +11 2026-11-15 V2-909 (2.1760): `payload_ref` reads the one text under an undeclared key as the row it names; +3 2026-11-14 V2-866 F3 (6.13): the four A2A doors join the catalogue; +21 2026-11-14 V2-907 T5: `canvas.apply` stamps a seq and issues it with its target screens (`_issue`, shadow only); +7 2026-11-14 class A widening (3.232): a turn never reads another turn's verdict — every by-trace verdict store registers on `trace.turn_scoped` and the admission starts its trace fresh (a prefired brief is re-stamped to it); the stop lane ends what every app DECLARES running (`state.report.<f>.stop`, validated) instead of fixed names; +8 2026-11-13 demo sandbox b138 F1 (2.1747): the search answer pass is told the card being written, the order-after-search repair never acts on it again; +20 2026-11-13 demo sandbox b137 B1 (2.212): a repair's call on the picture viewer without pictures is the picture search, as the model's own is (`repair_after_lookup.as_picture_search`/`_carry`); +1 2026-11-13 V2-903 a4 (2.911): a close of the whole screen names no card, so no in-card act takes its place while the canvas leans to close (`card_verdict.order_is_inside`); +2 2026-11-13 demo C2 (2.1741): a sure verdict's lens that answers beats the model's lens that answers nothing (`card.vetoes`); +4 2026-11-13 V2-893 L3 RESTORED (2.1738) — a165c08f4 had reverted it: substitution at VETO when what enters leaves or deletes, a substituted send born asking (`substitution.py`), one owner in the band, a cut stream's gate, a channel doubt asked as which; +2 2026-11-12 V2-893 L1b (2.1736): a send's backing has three states, an unanswered door is unknown (`message_channel.backs_a_send`); +104 2026-11-12 (2.1727): a correction onto the other row is ONE unit — the corrected act recorded at the door, its door question `correction_kind`, the completion from the card's end state (`correction_undo.complete`, `agenda.correction_owed`); +94 2026-11-12 (2.1725): a sure correction onto ANOTHER row of the card's last act runs the card's undo first (`correction_undo`); +2 2026-11-12 V2-887 step 8 (3.197): the directive call fires the rename door; +16 2026-11-11 (4.487): the agent controls' act ids are a closed `Enum` (`acts/self_controls.Act`), not a word table; +15 2026-11-11 (4.487): his own 🔊/⏻ by voice — one `controls` act (`acts/self_controls.py`) for the action map's seeds and the model's `agent_controls`; +9 2026-11-11 V2-879 O3 (4.478): what the sheet KEPT is one declared reading (`results.holding`) and the listing pass reports it, never the ladder's own list; +13 2026-11-10 V2-873 (2.884/2.126): a critical errand class asks at birth only on a sure verdict; a named card's close reads a close verdict at the licence; +20 2026-11-09 (#225 finished): the canvas door split by concern — which card his words name and which is on screen now moved out of `canvas_verdict.py` into `acts/card_names.py` (its module header, a lazy base reader; the door back under its ceiling); +60 V2-865 second cut (2.1646-2.1649): the live chain, the answer over the echo, his words first, the order after a recall (`repair_after_lookup.call_after_recall`/`voice_after_recall`, `card_pass._SYS_AFTER_RECALL`); +1 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — the canvas door tells it which card an errand showed; +13 2026-11-07 (2.1373): `canvas_verdict.sure_no_canvas` — a sure «no canvas verb» outranks the word show guard; +1 V2-857 merge: the arbiter event says what failed instead of swallowing it; +7 V2-857 review: the canvas door's `arbiter` event writer split by concern into `acts/arbiter_event.py` (its module header; the door back under its ceiling); -1 V2-857 phase 8: the stop door passes no word reader; +14 V2-857 phase 4 (2.1614): the errand class is the brief's verdict alone, said once (`errand.class_of`), only a critical class asks at birth; +20 V2-857 phase 2 (2.1612): the widget door resolves the person an act reaches (`act_policy._subject`) and reads her rule; -1 V2-857 phase 1: `asks_first` reads the level off the event type; +63 V2-852 audit: his sure order over a held row travels to the worker's door (`message_held.note_his_order`, split out of `message.py` with the held-row reading); +1 V2-852 M2: a rung's leaving act stays the commission (`card_verdict`); +10 demo sandbox 2026-11-05 (761b26333): the late catalogue's slot licenses a show (`canvas_turn._slot`); +58 V2-854 F4: a stopped agent's request is refused at the one portal and its flow closed (V2-852 T21), the portal's refusals split by concern into `acts/errand_refusals.py` and the name reading into `acts/message_names.py` (two module headers; errand.py and message.py back under 300); +22 V2-854: his words naming someone else whole never name the favorite (`_names_someone_else`); +8 V2-852 B: a word he gave a person names her on the send door; +14 V2-852 I1: a wall is signed by the row driving its tab; +21 V2-852 T11 seam: the card owner hears `task.ended` on the bus (2.1450); +122 V2-852 T11 (2.1450): one card per task — `acts/card_owner.py`: a task is named by its row, a live task's card is refused to another, an ended one's is taken over, a cancelled task's empty card closes with it; -16 V2-851 F5: the dropped-act note and the need_capability arm went; V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); +2 V2-851 F4 (2.1171): the portal carries the brief's errand kind with its class (`request.kind.carry`); +6 V2-851 F2 (2.1090/2.1092): one reading of whom he named takes `found` (a worker's recipient), the leave rule reads a session's taint (`stranger`); +24 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); +1 V2-850 (4.358): the recipient check reads every name of the contact; +32 V2-850 (2.1010): our own «which one?» is a question (`message.asked_which`); +31 V2-850 (2.1010): a contact he never said goes back to his word (`message.his_recipient`); +3 V2-849 D5: one reading of «he named this recipient» (`message.is_his` reads `on_his_behalf.named` and the directory) — its docstring says the rule; +30 V2-844 F2 (2.1005/2.1006): one door routes every request — `flow_of.route` (conversation, list, join outcomes, begun beside the model call) and its consequence at the portal (`turn/flow_door.py`), the dedup a backstop that warns, the worker's `not_mine`;  +65 V2-844 F1a (2.1004): an errand is born in its turn with his whole request — the birth door (`acts/errand_birth.py`), its row born/forgotten/closed (`circuit/ledger.py`), the dispatcher forgetting a folded birth;  +281 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`);  +19 V2-843 (2.1002): a covered request lands in its errand's sheet, a new hunt's sheet is its reserved errand id (`errand.reserve`), a parked errand takes the words and relaunches nothing; +3 V2-834 T45/T46 (S1 audit H13/H18/H7): plain imports for the series' inline __import__ calls; a meeting's bookkeeping read from its manifest; +11 V2-834 T35 (2.405): the connectors backstop goes through the one show_panel door, its prose with it; +16 V2-834 S1 (T05-T30): the series' mechanisms (a view's selector, an exact key in his words, an object already named, a searched reply's source, the connectors surface, what the turn did, live work that covers its order, an unspoken refusal, his line before) were paid for by trimming the prose beside them; S1 audit H3 put the prose back (modularity §8: split, never trim) and reply.py split by concern into reply_news; +6 V2-833 F7 (3.175): the `not_understood` door;         # +1 V2-831 T-02c (3.171): the canvas door records a gesture; A2b's close_picks MOVED to nucleo/turn/brief_screen; +48 V2-832 (audit A13, 3.169): an empty card fills by its declaration — `nucleo/acts/fill.py`, the card-name tables went; demo sandbox 2026-10-28: +19 — the catalogue verdict and the verdict-backed send at the after-read pass (2.926), the one veto floor (2.930); refactor2710-04b T-05/T-06: the target leaves (wall_tab, named_target, close_target) MOVED in beside the door; T-01..T-04: the close, show-under-close, reopen and size licences are the door's; refactor2710-05: the tool catalogue (T-01) + what frontend.py decided about a card (T-05); refactor2710-04: the one canvas door, the arbiter and the turn it reads; refactor2710-05: the tool catalogue (T-01) + what frontend.py decided about a card (T-05); refactor2710-06: the search, memory (vault), media (player) and message doors, from nucleo/flash
    "nucleo/agentes": 797,   # +2 V2-851 F3 (2.1150): the code agent's Claude Code runs with the engine's config home; refactor2710-04: its canvas writes cross nucleo.acts.canvas.apply
    "nucleo/circuit": 4501,  # +4 2026-11-19 INI-042 #26: a sent errand WAITS for the reply (`waiting_for=reply`) instead of reading as running; +17 2026-11-18 V2-934 (2.1810): a contrary reading of a report made BEFORE the act is no verdict on it — it waits as asked inside the grace (`reported.unheard`); +2 2026-11-18 V2-931 (2.1809): his no or his stop takes back the draft the request wrote, with the act the card declares (`taken_back_by`); +32 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +132 2026-11-18 V2-931 (2.1808): one live confirmation question per act — a replaced one is superseded, an answered one leaves its record line (`circuit/ask_trace.py`); +13 2026-11-18 V2-931: his go-ahead before the question exists is the yes (his own words only), a send taken to its receipt is never relaunched and keeps its model, and the wake backstop does not answer what the paid ear delivered; -16 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +20 2026-11-17 INI-071 B3/B4 audit (2.1792, 2.1793): an empty delivery is read after the target's gap and only for a declared sheet of a worker that said it delivered (`surfaces.guessed`), the judge's «enough» stands, the sent text is named by its start; +17 2026-11-17 INI-071 B4 (2.1793): a landed send whose words are not his says the words that left (`_sent_fact`); +29 2026-11-17 INI-071 B3 (2.1792): an errand is judged on what it DELIVERED — `breadth.delivered_nothing` reads its sheet or its reported count, and `close` makes an empty delivery unmet; +3 2026-11-16 V2-916 audit 2 minors (2.1775): one notice per close, expired lines, bounded buffer, a raising resume note, a failed judge stays a failure; +1 2026-11-16 V2-911..916 audit (2.1775): memory: one outcome writer — a judge that raised still stamps its verdict, the dead resu; +4 2026-11-16 V2-916 (2.1775): the close remembers through the one gate; +2 2026-11-13 V2-903 phone UI audit (2.1745), operator-approved: the harness says «sigue VACÍA» only of an EMPTY sheet, never of a full one out of sight; +12 2026-11-13 V2-884 players audit P2-5 (4.520): a start closes «not confirmed» at the ack window only if its screen said nothing since the order — one that speaks gets `INLINE_GRACE_S` (`reported.spoke_since`), no window raised; +132 2026-11-13 V2-884 1b-rest (4.411, 4.520): an act's end state reads what the app's surface REPORTS — its own module (`nucleo/circuit/reported.py`: known / pending / no_ack, the base of `changed`, the spec's `awaiting` mark), the pulse settling `unverifiable/no_ack`, a correction the app's late tell already said not said twice; +5 2026-11-13 V2-886 D1 (2.1740): a clarification ends with its conversation — moved on, by id, or expired by the pulse (`request/clarify_end.py`, one `ask_closed` event); +57 2026-11-13 V2-893 L4 RESTORED (2.1739) — 30f211b4b had reverted it: binding by identity (`circuit/asked_last.py`, frozen at the line this turn answers); +92 2026-11-11 V2-878 §1+§4a (2.1671, 2.1680): the errand's card on its row (`progress.card`), every gate question waits on a row through the one asker; +1 2026-11-11 V2-878 §0: the waits read the store lazily through `ledger.store()` (memory boundary); +38 2026-11-10 V2-872 F2: one wake instant with deadlines — a waiting row carries its `deadline` and re-marks the wake report when what it waits for moves; the waits split by concern into `circuit/waits.py` (ledger back under 800, re-exported there); +70 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet, the source can be named — `on_unmet`, `here`, outbox, writes log, set_seq/rev/fetched_at);  # +196 2026-11-07 (2.1370): the task row's state as it moves, on the timeline — `task_progress` from every door that moves a row, a delta named by its writer, a snapshot with its harness at birth/open (`circuit/progress.py`); +6 2026-11-06 (2.1359): the end-state grammar's SHAPE declared once (`spec_declares.SHAPE`), read by the door's help and the brief; +22 V2-857: his no to the act a task asked about ends it skipped, never retried (`circuit.declined`); +50 2026-11-06 (2.1358): the goal door's refusal names what the cards the clauses name declare (`spec_declares.py`), and a rows clause is read on the sheet INSTANCE it names; +9 V2-852 T10: a field that is only there is presence; +8 V2-852 T10: the goal door refuses an unreadable end state and says why; +8 V2-852 T10 split: `spec_names.py` (the assistant's names out of the end-state grammar, file ceiling 800); +4 V2-852 T11 seam (2.1355): settle publishes `task.ended` when a row moves into its ending; +10 V2-852 T10 (2.1351): `spec.presence_only` — a card's presence is never a row's end state, read at the three births (escalation, inference, the worker's goal); -245 V2-851 F5 (2.931): the write harness (compose.after_turn/check/_missing_calls/grounded) and the claim grammar went; +3 V2-851 F4 (2.1172): a stream row is not ended by one item's run — settle lets it rest (`events.stream.rests`); +163 V2-851 F1e (2.1110/2.1111): THE asker moved out of the worker CLI so the inline door shares it (asker.py), and the ledger's died-worker wait (worker_died, worker_resumes_due); V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); -5 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); +16 V2-851 F1a (2.1015): a wait for his answer ends at his rule — answer_wait_days (genesis default 7, global row), the pulse settles it cancelled past it and says one line; +56 V2-851 F1a (2.1014): a task that waits is state on its row — ledger.waiting/resumed with what for, since when and the question, the pulse beat writes it, the sweep and a restart keep it waiting; +30 V2-851 F1a (7.91/2.1013): circuit.settle is the one writer of a row's ending — state as well as verdict, the task_state event naming the writer, the ledger/list/mirror writers routed through it; +9 V2-851 F1a (2.1012): a task row carries its wait and its trace — the wait columns, the trace an upsert never blanks, an inline row joined to its turn; +6 V2-850 (2.1008): a send whose echo lands after the turn is said sent (`SENT`);     # +83 V2-847 (2.1008): `circuit/baseline.py` — what an end state remembers at birth (the `changed` snapshot MOVED in from spec.py, the new `added` row baseline) — and the pulse's unconfirmed-send ending (`_settle_unconfirmed_send`, `_say_now` speaking a given fact); +41 V2-844 F1a (2.1004): an errand is born in its turn with his whole request — the birth door (`acts/errand_birth.py`), its row born/forgotten/closed (`circuit/ledger.py`), the dispatcher forgetting a folded birth;  +370 V2-840 H2/H5 (12.840): the breadth judge — the brief's target in the end state, one model question, one bounded round or a delivery that says why (`circuit/breadth.py`) — and a correction that reopens a finished errand (`circuit/reopen.py`); +124 V2-835 T4 (2.1001): a relaunch is judged by its commission's end state, read from the row at the one door (`circuit/continuation.py`), and a state another commission produced on an inherited sheet is never met; +24 V2-834 S1 (T05-T30): the series' mechanisms (a view's selector, an exact key in his words, an object already named, a searched reply's source, the connectors surface, what the turn did, live work that covers its order, an unspoken refusal, his line before) were paid for by trimming the prose beside them; S1 audit H3 put the prose back (modularity §8: split, never trim) and reply.py split by concern into reply_news; +9 V2-831 audit A5 (2.725): a spec is born with its turn, the ack reads its own turn's end states by that identity; +2 V2-831 T-29 (3.158): a settled request ends its errand; T-19 R6b/R10: +27, the harness owes only rows its own actions create (`via.put`) and stops on a sure END «none» (2.956); a write absorbed into a row he held answers `existing` and reads met (spec.landed, 2.957). T-19 R2/R6: +55, a row is owed with the data his order gave it (`with`, compose.grounded, 2.931) and every errand ending closes its spec, a sure END «none» infers none (2.932); demo sandbox 2026-10-28: +8, a row clause owes a row only when its selector names one (compose._names_a_row); refactor2710-02: born (moves + verdict.py); 02b: the row half of request.model.settle MOVED in as circuit.settle, flash/write_outcome MOVED in (compose.py)
    "nucleo/context_packs": 568,
    "nucleo/daemon_egress": 746,  # born V2-836 (7.123): the engine end of the egress tunnel — tokens, the stream mux, the local forwarder, the offer loop
    "nucleo/dispatch": 2894,  # +7 2026-11-18 V2-935 (2.1816): a process the gate holds is told as not started and his word starts it — the registry's projections carry `held`; +2 2026-11-18 V2-935 (2.1812): a session resumed by his answer is its row coming back, compared with no other errand; -4 2026-11-18 dead code of the deleted flow router (thread events nobody emits, the flow door's disagreement counter); +44 2026-11-18 V2-931 PL-3 (step 1 of 2): nothing needs the old flow router any more — what is open and the listing's re-run live in `turn/open_flows.py`, the dispatcher's fold in `dispatch/fold.py`, and a parked errand takes what he adds at the switchboard; the router's four files leave in the next commit, with these ceilings; +3 2026-11-18 V2-931 P5: one act, one question — his order over a draft he was shown is the yes again (CRIT-C9 rewired at the exit door, followed to its receipt), an offer he accepted no longer skips the money question, and two questions left Spanish literals for his language; +41 2026-11-18 V2-933 (2.1806): the start gates park through ONE door that puts the question on its row before it is said; every stop of the turn ends in the row's cancel door and «everything» closes what only waits; a send asks once, at its exit; +5 2026-11-16 V2-911/915/916 gate (2.1770-2.1775): the dispatcher's trusted blocks, a rowless result, the original headlines and note restored; -1 2026-11-16 V2-911/916 audit 2 (2.1770/2.1775): the handoff's commands get the real interpreter; a failure with a report is told by its line; +4 2026-11-16 V2-916 audit 2 minors (2.1775): one notice per close, expired lines, bounded buffer, a raising resume note, a failed judge stays a failure; -2 2026-11-16 V2-911 audit 2 C (2.1770): the whole SENT brief fits by an explicit drop order, the act last (`first_act.fit`); -2 2026-11-16 V2-911..916 audit (2.1770): workers: the handoff fits the live brief's ceiling, rides once, and goes only to the erran; +3 2026-11-16 V2-916 (2.1775): his mid-task line on the row; +51 2026-11-11 V2-877 #2 (2.1688/2.1689): `confirm.CONFIRMED_SLOT`/`passed`/`confirmed`: his yes is a fact of the ROW, read by both start gates; one ask id per ask; +4 2026-11-11 V2-878 §5 SHADOW (2.1679/2.1686/2.1687): the screen↔errand arbiter and the deferred choice (`turn/pick_pending.py`) emitted through `thread_event`, nothing he hears or sees changes; +30 2026-11-11 V2-878 §4a (2.1680): a remembered offer gets a durable row; the brief's pick, never the most recent row; +1 2026-11-10 V2-874 (2.1667): a live errand carries what he asked — his commissioning sentence on its line in the running-errands block (`live_tasks.asked_line`, bounded by ASKED_MAX), `heard` on `pending_summaries`; +1 2026-11-10 V2-873 (2.884): the worker door hands the class verdict to `asks_first`; +3 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — the session installs the discard of an unheard turn; +15 V2-867 F0+F1 (2026-11-09): the envelope's wait says its true reason, a shed by source released on recovery, admission by measured room one worker at a time (`session._say_held`, `_runs`); +7 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — born at the single door, closed where the sheets close; +7 V2-857 review (2.1624): a parked errand's question declares its two answers and the brief's pick decides it (`rerun_start(choice=)`); +67 V2-857 P0-1: a parked errand's question is durable on its own row and the yes relaunches it there (`confirm.make_durable`, `rerun_start`, `_relaunch`); +1 V2-852: the record keeps the turn's reading (`rec.reading`); +1 V2-852 I1 (2.1356): a worker is named by its row and registered before its first act; +21 V2-852 T07 (2.1354): his cancel button ends THAT row — `control.row_of`/`cancel_row` (row or session id, workers told, settle); -4 V2-851 last round: the reach_gap wiring went; V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); +3 V2-851 F4 (2.1170/2.1171/2.1172): the kind is the brief's verdict, the card gate's sentence reads it, a session runs under its mandate; +4 V2-851 F3 (2.1151): the playbook is chosen and recorded on the row before the worker acts; +8 V2-851 F1b (2.1030/2.1031): an answer resumes any kind by id in the stored cwd, re-briefed from the row; +12 V2-844 F1a (2.1004): an errand is born in its turn with his whole request — the birth door (`acts/errand_birth.py`), its row born/forgotten/closed (`circuit/ledger.py`), the dispatcher forgetting a folded birth;  +5 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`);  +34 V2-843 (2.1002): a covered request lands in its errand's sheet, a folded launch gives its sheet to the parked errand or closes it; +1 V2-840 H3 (12.840): the brief event carries its market and sources; +2 V2-837 (7.84): a failed brief record is said; +57 V2-837 G9 (7.84): the brief's own door records the brief (`brief_door.py`); refactor2710-09 T-01: moved from top and split; target 1 200
    "nucleo/energy": 2269,       # refactor2710-10: born — meter, lease, tariffs, limits, routing, account, egress, keys MOVED from the top
    "nucleo/play": 651,  # -161 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +2 2026-11-15 V2-909 (2.1754): the route counts a row opened at the close or a reply that asks as asked (`opened`/`said`); +166 2026-11-15 V2-909 P7-P8: the programme walks a send as the owner of its row (stage off); +90 2026-11-15 V2-909 P6: the route of a turn recorded beside what it did (stage off): `route_shadow.py`; +171 2026-11-15 V2-909 P5: the programme's shadow on the send path (stage off): `shadow.py` — the path's reports as events of the table, `play/drift`; born 2026-11-15 V2-909: the one programme of a declared action, built beside the existing path with its stages off: the transition table as data, its one writer, the programme read from the manifest, the destination of a request, the driver that walks it, the switch
    "nucleo/audit": 61,    # 2026-11-21 INI-078 segregation S1: the auditor's read-only reader of the decider's `route` records
    "nucleo/queue": 173,   # 2026-11-21 INI-078 orchestrator step 2: the queue of his tasks and its one writer (signals, jumps, add, view)
    "nucleo/pulse": 5241,  # +46 2026-11-18 V2-935 (2.1816): a process the gate holds is told as not started and his word starts it — the pulse says a held errand has not begun, at doubling intervals (`still_on_it.held_due`); +138 2026-11-18 V2-935 (2.1813): while an errand runs and nobody talks he is told it goes on (`still_on_it.py`), a courtesy the mouth drops when it cannot be said (`notices.notify(ephemeral=True)`); +2 2026-11-18 V2-933 (2.1806): a question among several requests is worded, off the loop; +9 2026-11-17 V2-931 polish (2.1803, 2.1804): the ask of the only open process is relayed bare (`relay_line`); +2 2026-11-16 V2-910: voice_rooms says the two failures it used to swallow; +243 2026-11-16 V2-910 (3.234/3.235): no voice room outlives a freeze (`voice_rooms`), a dead mic is taken again (`nucleo/pulse/voice_rooms.py`, a new mechanism); +5 2026-11-13 (3.193/3.194, floor-by-pieces audit): the ladder and the watchdog answer to ONE pressure band (`envelope.pressure_band`), never the admission floor, and a misspelt piece in `free_floor.pieces` is refused loudly; +2 2026-11-13 V2-886 D1 (2.1740): a clarification ends with its conversation — moved on, by id, or expired by the pulse (`request/clarify_end.py`, one `ask_closed` event); +11 2026-11-13 V2-895 (3.220-3.223, after the audit): the pulse advances the network jobs; +143 2026-11-12 E0 (3.201): born `loop_lag.py` — the body measures its own loop (stalls recorded with their end, one health event, quiet shed, `give_way` for threads) and the ladder reads it beside the voice's lag; +5 2026-11-12 (3.198): a dead voice is counted from the FIRST unanswered ask — `voice_recycle.alive_at`, a page that keeps asking no longer re-stamps the clock; +447 V2-891 (3.190-3.194): the voice in its OWN process — budgets per deployment (`budgets.py`), the nice/OOM actuators (`priority.py`), the shed ladder and its hands (`shed_ladder.py`, `shed_actuators.py`), LiveKit's degraded marks from either process (`lk_marks.py`), the voice RSS ceiling (`voice_recycle.check_ceiling`); +13 V2-887 (2.1705): the watchdog names the machine apart from the engine, its notice once per `machine_notice_s`; +21 2026-11-11 V2-877 #2 (2.1688/2.1689): `notice_ask.bind_ask`: the notice that said a start question settles once it is answered; the boot never buries a row waiting on its worker; +73 2026-11-11 V2-878 §4a (2.1682): a scheduled notice that ASKS opens a waiting row (`pulse/notice_ask.py`); §1: a resumed errand gets its card back; +18 2026-11-10 V2-873 (3.185): the token door asks whether this process's embedded worker is registered (`voice_recycle.starting`, `use_app`); +377 2026-11-10 V2-872 F1+F2 (#265-#267): one wake instant with deadlines and listeners — `pulse/deadlines.py` (errand expiry, a waiting row's deadline, an owed notice's retry), `pulse/listeners.py` (a channel is a listener only when something reacts to it and it can be caught up), overdue jobs out of the wake report (`due.next_owed`), the series roll at ring time (`scheduler.take_rung`, `loop._after_rung`), the resume check first on every beat (`loop._note_resume`), the report itself (`wake.py`); +141 V2-872 W2 2026-11-10: a starved CPU is not a dead worker — `starvation.py` samples /proc/stat steal and cgroup throttling between beats, its marks never recycle, one notice per episode; liveness from the live-session registry and the session grace; +10 capture gaps 2026-11-06 (7.92): the loop measures each cycle and its `loop.*` signals are mirrored on the timeline; -5 V2-851 F5: the notes retract went; +23 V2-851 F4 (2.1172): the pulse's event beat and a due job routed through the one door first (`_supervise_events`, `due._routed`); +45 V2-851 F1e (2.1110/2.1111): the pulse resumes a died worker by id after its pause, re-shows open questions on screen once after a boot, and never relays a question the turn already said; V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); +64 V2-851 F2 (2.1070/2.1071): one out-of-turn mouth — every line out of a turn through notices.notify with its task_id or notice key (pulse relays, circuit, list report, browser sign-in, op receipts, late reports, widget builds, Architect), shown on the screen he is at, the devices split out (notice_devices.py); +14 V2-851 F1a (2.1015): a wait for his answer ends at his rule — answer_wait_days (genesis default 7, global row), the pulse settles it cancelled past it and says one line; +14 V2-851 F1a (2.1014): a task that waits is state on its row — ledger.waiting/resumed with what for, since when and the question, the pulse beat writes it, the sweep and a restart keep it waiting; +3 V2-831 audit A15: health alerts from the voice pack, the lag's take_worst, a failed turn by its declared kind; +128 V2-831 T-31 (3.161): the off-host summary; +148 V2-831 T-28 (3.160): the self watchdog; refactor2710-10: born — loop split into loop/workers/flows/due/signals (same beat); scheduler, sparks, homeostasis, wake, cron_api, rehydrate, notices, webpush, notice_today MOVED
    "nucleo/errands": 2637,  # +50 2026-11-19 INI-042 #44 P-1: a plain message's follow-up only WATCHES — `watch._mandate_for`, `mandate.watch_only`, `wake._told` (her answer told to him, nothing sent); +14 2026-11-10 V2-872 F2: an open errand's expiry is a wake instant (`next_expiry`, `live_rows` read without sweeping) and moving one re-marks the wake report; +11 V2-857 phase 2 (2.1612): an errand's party is the subject of its reply's consent (`directory.subject_of`); -12 V2-857 phase 1: the grant vocabulary moved to `nucleo/events/vocabulary` (re-exported); +19 V2-857 P0-3: one grant vocabulary (`mandate.MAY`, `acts`); +7 V2-851 F4 (2.1172/2.1173): an inbound answer reaches its errand as the router's claimant (`watch.claim`/`on_claimed`); its matters go to its row (`task_event`)
    "nucleo/events": 859,  # +3 2026-11-18 V2-935 (2.1814, 2.1815, 4.590): leaving a messaging group is a declared act with its own circuit — its event type, sensitive, so it asks once; +20 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +1 2026-11-18 V2-931 PL-3 (step 1 of 2): nothing needs the old flow router any more — what is open and the listing's re-run live in `turn/open_flows.py`, the dispatcher's fold in `dispatch/fold.py`, and a parked errand takes what he adds at the switchboard; the router's four files leave in the next commit, with these ceilings; +7 2026-11-14 V2-866 F3 (6.13): the `a2a.<verb>` consent classes; +63 2026-11-10 V2-872 F2: delivery once across processes — `events/once.py`, the one door every arrival passes, so a re-delivered message resumes no row and runs no rule twice; +175 V2-857 phase 7 (2.1617): the stream's bounded playbook (`stream_reply.py`) — a rule that only answers takes one tool-less model turn, the engine sends through `mandate.deliver`; `_launch` chooses between it and `launch_session` by the grant; +1 V2-857 phase 4: `errand.sends_for_him` declared as a reading decided at its exit; +158 V2-857 phase 1 (2.1610/2.1611): THE vocabulary of events (`vocabulary.py`) — types, grants and their readers' accessors, declared once; +14 V2-857 P0-2: a task matter's question goes through the one asker (`task_event._ask`); -47 V2-851 trim A: three unpublished topics and an unread drain flag went, one said() for the flow events, one-caller helpers folded; V2-851 F4 (2.1172/2.1173): born — the topics and the event (`__init__`), the pump that routes what arrives, the stream worker, a task matter told to its task (`task_event.py`)
    "nucleo/cli": 3491,  # +5 2026-11-18 V2-938 (2.1801): a message the exit door would ask about is handed to its owner (`nucleo/send/worker`); +2 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +3 2026-11-18 V2-931 (2.1808): one live confirmation question per act — a replaced one is superseded, an answered one leaves its record line (`circuit/ask_trace.py`); +1 2026-11-18 V2-931: his go-ahead before the question exists is the yes (his own words only), a send taken to its receipt is never relaunched and keeps its model, and the wake backstop does not answer what the paid ear delivered; +4 2026-11-18 V2-931 P5: one act, one question — his order over a draft he was shown is the yes again (CRIT-C9 rewired at the exit door, followed to its receipt), an offer he accepted no longer skips the money question, and two questions left Spanish literals for his language; +3 2026-11-18 V2-933 (2.1806): the exit door's question is worded for him; +9 2026-11-17 V2-931 polish (2.1803, 2.1804): a plain yes runs the retained send and its receipt is followed; a plain no ends the row; -170 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +4 2026-11-16 V2-911/915/916 gate (2.1770-2.1775): the dispatcher's trusted blocks, a rowless result, the original headlines and note restored; +8 2026-11-16 V2-911/912/915/916 audit 3 (2.1770-2.1775): one literal rule for `field=value`, null typed = absent, fit cuts only the new blocks; +15 2026-11-16 V2-915 audit 2 B (2.1774): typed one-command values (`field:=`), ambiguity refused; -1 2026-11-16 V2-912 audit 2 A (2.1771): the hold reads only a declared CAUSE (`missing`, `selector_missing`), his yes and a session close clear it; +13 2026-11-16 V2-915 audit (2.1774): `cli/widget_fields.py` split from `cli/widget.py` (its file ceiling); +5 2026-11-16 V2-911..916 audit (2.1774): workers: a one-command act never changes a value — text stays text, single quotes keep t; +21 2026-11-16 V2-915 (2.1774): `cli.widget data` takes declared fields as arguments (`_field_args`); +9 2026-11-16 V2-914 (2.1773): the bridge act and `cli.widget card`; +3 2026-11-16 V2-913 (2.1772): the bridge act `state`; +10 2026-11-16 V2-912 (2.1771): the bridge holds a row that lacks a datum (`worker_api._one_act`); +2 2026-11-15 V2-909 (2.1631): the model and the reader naming the one waiting row bind it; +8 2026-11-13 demo b138 trip errand: `find`/`serve` take `--errand` as the same field as their positional, the shape `call` teaches; +5 2026-11-13 V2-903 phone UI audit B (2.1746), operator-approved: a doubt beside a sure screen order is asked, never dropped, and the two a5 rules stated in the module header; +14 2026-11-13 V2-903 a5 (2.1746), operator-approved: one waiting row is asked its own question, never «which task» (`worker_api_bind._which`), and a sure screen order is not its answer (`_screen_order`); +6 2026-11-13 V2-884 step 0 (4.501): an app's state is what its surface REPORTS — the door `POST /widgets/{id}/state`, the store per mount and the order ledger (`widgets/state.py`), the declaration (`state_decl.py`), the one reader and clause (`state_render.py`), the move listener and `playing_on` (`voice/screens.py`), `canvas_api.open_on`; +72 2026-11-13 V2-893 L4 RESTORED (2.1739) — 30f211b4b had reverted it: the bind identifies the row that asked before any pick, a named row is asked again (REASK); +111 2026-11-13 V2-895 (3.220-3.223, approved up to +1019; after the Fable audit, one question path and `hbmesh reply` gone): a conversation with a network agent — one declared skill and its price (`mesh_call`), the agent's questions to the operator and his answers back (`mesh_dialog`, the class), a job owned by a row (`mesh_jobs`), a step it hands back done once and reported (`mesh_handoff`), the bridge's `call/report` (`cli/mesh_converse`); +2 2026-11-11 (4.487): his own 🔊/⏻ by voice — one `controls` act (`acts/self_controls.py`) for the action map's seeds and the model's `agent_controls` (the text channel names the act); +4 V2-887 (2.1703): a send the model called in silence is said as a start and named as the act; +49 2026-11-11 V2-877 #2 (2.1688/2.1689): `worker_api_answer.refusal`: the bind door and the answer door read one refusal, a spent question said once; +8 2026-11-08 V2-861 (5.72): the text test channel names the screen it types from (`/api/flash/say` `dev`); +1 2026-11-06 (2.1359): the goal help reads the one declared shape; +18 audit 2026-11-06 H1: `worker_api_answer.decision` — the one reader of his answer, three ways (yes / no / not a decision), used by the three doors; +20 V2-857: his no is recorded on the row (`worker_api_answer._declined`); +5 V2-857 phase 3: the one reader of his yes is public for the browser click (`worker_api_answer.says_yes`); lowered to what is measured (slack earlier trims left under the old 3310); -7 V2-857 phase 5 (2.1615): the bridge and the answer path ask one declared exit door (`exit_gate.leave`) and nothing by name; # +64 V2-851 F2 (2.1092-2.1097): the worker door's exit gate wiring and one outcome per act (`_one_act`), the acts it admits now each with an executor (mesh_serve, rules, propose_rule, file_put, files, verify; V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); refactor2710-10: the worker CLIs MOVED in (nav, mesh, widget, mem, git, report, bridge, worker_api/policy, sandbox, usage); 01: born
    "nucleo/flash": 17812,  # +2 2026-11-18 V2-938 audit round 6: a line said out of turn tells the open message (`dialog.note_spoken` → `send.heard.other_line`); the brief rides into `speak`; +4 2026-11-18 V2-938 (2.1801): the model's message call is handed to its owner (`send.turn.claim`) and the owner speaks after the stream; +11 2026-11-18 V2-935: an opened native panel is said as a surface opened, never «done» (`tool_executor_calls._panel_line`); +1 2026-11-18 V2-931 P5: one act, one question — his order over a draft he was shown is the yes again (CRIT-C9 rewired at the exit door, followed to its receipt), an offer he accepted no longer skips the money question, and two questions left Spanish literals for his language; +16 2026-11-17 V2-931 polish (2.1803, 2.1804): a remark about a result commissions nothing (`annulment_verdict`); +9 2026-11-17 V2-932 (7.134, 2.1802): the agent knows itself — its schema in the catalogue, its family, its lane after the stream, and its turn counts as an act; -370 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +5 2026-11-17 V2-930 (4.571): the one-way line after the turn's words, `value` of `agent_controls`, a one-word declared order survives a stop (`hard_turn.remainder`); +4 2026-11-17 V2-929 (2.1795, 3.236, 3.237): the default name «Johnny» as a per-language genome catalogue read by one door (`genome/persona.py`), its STT spellings as wake words, the first-run presentation said once (`packs/presentation.py`); -14 2026-11-17 E-04 audit (2.1790): the code-word readers and the composer call of a refusal went — a card's `error` never reaches the mouth; +16 2026-11-16 E-04 (2.1790): a refusal said aloud carries no code-shaped word (`refusal_line.without_code`, the bound in `data_ops`); +6 2026-11-16 V2-919 M2 (2.1783): `payload_fill.declared_optional` — ONE reading of a field declared optional (the two spellings first_act and payload_fill read apart); +4 2026-11-14 V2-866: every caught exception logs what it caught (measured after it landed); +21 2026-11-14 V2-866 T583 (6.13): `a2a_send` crosses `consent.decide_act(messaging.send_new@a2a, subject)` and says a refused/held send; +89 2026-11-14 V2-866 F3 (6.13): `tools_a2a` (four state-gated schemas, their bodies and spoken lines); +26 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +47 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — the card door's retained call and the bound answer's quoted text; +3 V2-850: a refused op closes its spec with its row; +9 V2-865 second cut (2.1646-2.1649): the live chain, the answer over the echo, his words first, the order after a recall (the recall lane's call, the widened `_RECENT_RE`); +7 V2-865 (2.1641-2.1645): the day's episodes in the state, recall's conversation lane, relevance over recency, the kickoff stamp (`needs_recent` knows a span ago and «I explained»); +141 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet, the source can be named — `on_unmet`, `here`, outbox, writes log, set_seq/rev/fetched_at);      # +2 2026-11-08 V2-861 (5.72): the router's music decision keeps the kind he named; +38 2026-11-08 V2-861 (5.72): the music lane opens the card on his search and keeps its findings (`_open_music_search`, `_keep_music_findings`), `play_music.kind`; +12 2026-11-08 V2-860 (3.173): a failed whole is worded with WHAT was found and WHERE (`music_outcome._found_as`: the act's kind and provider); +4 2026-11-08 V2-860 T4.1 (5.71, 3.173): a whole that could not sound is worded from what was found and why — `music_outcome` offers `open_app` for `needs_app` and names the found object; +2 2026-11-08 V2-860 T1.1 (2.1632): a call to one of our players is not swallowed by a sure escalate — `is_player` reads `acts/media.CARD_OF_TOOL`, the gate lets it through and marks the brief, the Hold says its words; +7 2026-11-07: a card only the catalogue names is held to the end state the brief named (837ba9366 skipped it); +6 2026-11-07 (2.1373): the show guard stays silent under a sure «no canvas verb» and says so; +6 (2.1631): a claimed act nobody ran is said undone — the model's calls beside what the turn's doors ran reach `reply.after_acts` as an `unmet` verdict (`nucleo/turn/unserved`, one door, no model after the stream); +20 2026-11-06 (2.1628): the empty-turn completion compares the question reading with the action's (`direct_action.a_question_outranks_the_action`); +18 V2-857 review (2.1622): a leaving call against a sure verdict for a non-leaving act on its card runs the verdict, before the call is routed as a task (`_verdict_instead`, the existing ≥sensitive arbitration made one helper both sites read); -33 V2-857 phase 8 (2.1620/2.1621): `_LOGIN_INTENT_RE`/`looks_like_login_request` and the `_says_stop` veto went (lowered to what landed); -691 V2-851 F5 (2.1190/2.1191): the re-runs after the main stream went — second_pass (its tool round kept as tool_round.py), the detached follow-up, the deliberate look, the late catalogue, the claim harness, the hollow-turn guards, the second trip's hatch; +16 V2-851 F2e (2.1145): the data-op door asks the request's ending door whether this op ends the request, and its ending is one helper it can hold; +3 V2-851 F2c (2.1130/2.1132): the data-op door records whom an act reached, and puts his channel into the call; +10 V2-851 F1e (2.1110): the data-op door holds a row its door asked on, and runs an answered act on that row; V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); -471 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); -2296 (the slack earlier deletions left, lowered to what landed) V2-851 F2 (2.1008/2.160): the refusal correction went — corrected_retry, call_for_refusal, refusal_redirect, parked_refusal, the 🔔 and the note; a refusal is the turn's mouth's one line (card copy in the other language → the generic line), a late one said once out of turn; refactor2710-02: the model client MOVED to nucleo/llm/; refactor2710-03: the word gates over our own reply went; refactor2710-05: the arms and the card decisions → nucleo/acts; refactor2710-04: the text channel's canvas mirrors went; refactor2710-02: the model client (7 files) MOVED to nucleo/llm/; refactor2710-03: the word gates over our own reply went; refactor2710-02: the model client MOVED to nucleo/llm/; refactor2710-03: the word gates over our own reply went; refactor2710-05: the arms and the card decisions → nucleo/acts; refactor2710-02: the model client (7 files) MOVED to nucleo/llm/; refactor2710-03: the word gates over our own reply went; refactor2710-06: search_turn, search_routing, listing_turn folded into acts/search; vault_carrier, vault_flow, vault_rules into acts/memory; player_control, player_outcome into acts/media; the wait lines of reminder_guards into nucleo/turn; the reminder rails (reminder_guards, reminder_fact, reminder_year, reminder_promise) went
    "nucleo/input": 800,  # +5 2026-11-18 V2-938 audit round 7: `typed.last_onset()` — when his latest utterance began; +5 2026-11-18 V2-938 audit round 5: `typed.speaking()` — is his voice on the microphone now (what a confirmation said under it is not); +10 2026-11-18 V2-935: a typed line no longer waits for an utterance a closed mic cut off (`typed.note_ear_closed`); +7 2026-11-14 audit of 072fc6da7 (3.233, 3.232): the ear keeps a heard commit on reopen, the closed switch licenses its turn per window (preemptive drafts), ⏻ swallows it, a late final glued to the interim is one sentence, the silence guard says once when LiveKit lacks it, a typed cut supersedes a reply still composing; +3 2026-11-14 CRIT-V22 (3.232): the typed-order docstring says a typed line still barges into OUR speech; +31 V2-888 (3.188): a pause that was a start is not a turn — his resumed voice supersedes a reply (`typed.resumed_since`), the close keeps a superseded reply out of the window (`turn/resume_cut.py`); refactor2710-01: born — the STT accumulator and the typed order, MOVED from nucleo/flash
    "nucleo/jev": 838,          # +2 2026-11-12 V2-887 step 8 (3.197): a door question still flying reads `in_flight`, not `absent`; +20 V2-887 step 1 (2.1698): what observability keeps stays readable — one brief call bills its tokens once; +2 V2-837 (7.83): a failed usage block is said; +42 V2-837 G5 (7.83): a decision call and each read carry the usage shape; +5 V2-833 F4a (2.816): `key_in`, the one parser of the key file (the sandbox lends it); +8 V2-831 audit A2 (3.165): a close's follow-up questions ride the brief's thread, never the voice loop; refactor2710-07: born — jev.py split into the client, select and decide (dead calls out)
    "nucleo/llm": 2122,         # +5 2026-11-19 INI-042 G1: a loop's first fast-model client is built in a thread (`FastClient._client_ready`) — on the loop it held a cloud host 1.0 s at boot; +18 2026-11-12 E0 (3.202): a stall while the body's loop was stopped counts no streak and relays nobody (`note_stall` asks `loop_lag`); +3 V2-889 F1 (2.889): the cached prefix does not move — the widget catalogue is a fixed shelf and this turn's cards are state (`brief.for_prompt_split`), the state is its own system message (`builder.split_state`), always-offered tools first; +19 2026-11-10 V2-872 W3: a host that stops when idle does not warm the search Chromium at boot (`prewarm.browser_prewarm_wanted`); refactor2710-02: born — fast_client, provider_chain and the rest of the model client, MOVED
    "nucleo/memory_agent": 3461,  # +4 2026-11-18 V2-938 (2.1801): the `send` seat for the read of his words against the open message; +1 2026-11-18 V2-933 (2.1806): the wording seat; +1 2026-11-17 V2-931 (2.1800): the switchboard's decision takes `errand_scope`'s seat under its own task name; +14 2026-11-16 V2-911/915/916 gate (2.1770-2.1775): the dispatcher's trusted blocks, a rowless result, the original headlines and note restored; -14 2026-11-16 V2-911..916 audit (2.1775): memory: one outcome writer — a judge that raised still stamps its verdict, the dead resu; +8 2026-11-16 V2-916 (2.1775): `writer.admits`, the one memory gate; +7 2026-11-12 A7 (2.1734, 3.206): the first turn is one system note (`turn/kickoff.py`, the i18n note read by catalog at the gate, the window and the ledger), the introduction phase reads the turn (`packs/introduction_block.py` split out: the kickoff opens its block with the name-and-voice offer, his answer to our question leaves the unknowns), the watcher always armed, the close on two facts (`intro_offer_told`), `answer_frame.answers_ours` the one answer rule; +10 2026-11-12 V2-889 F2 (2.1721): the `whisperer` task routed from the model table (`llm_routes._from_the_table`); +113 V2-858 T547/T549: the net files a dated request only on a miss (request_frame.py); the concept-fold REM phase and its grouping hook; the distiller is shown the hubs that exist; +1 V2-854 integration: the contacts' relations read says what failed; +320 V2-854 F3: contacts.py (index, who, link_fact, unify) + the distiller person field; -80 V2-851 F5 (3.78): the rename trip (rename_decision.py) went — the turn's own verdict decides; -14 V2-851 F1 (2.1050): the honest line, promise_send/errand/backstop and what only they read went; refactor2710-11: 1949 + processor moved in from top (1520), 3123 → 3088 (write events); refactor2710-01: +2, the memory.ingest door
    "nucleo/request": 3388,  # +19 2026-11-18 V2-935 (2.1131): our closing question is a row only when an ACT of the card was read (`ask_outside_door._reads_an_act`); +64 2026-11-18 V2-934 (4.586): the worker's lookup of a name is ranked with how sure each match is and says when a word he said is nobody's (`send_contact.py`, moved out of `send_errand.py` with the open conversation that shares part of the name); +23 2026-11-18 V2-934 (4.582): the worker's lookup of a name hands back the conversation he has open when his word names it (`send_errand._in_front`); +28 2026-11-18 V2-931 (2.1809): his no or his stop takes back the draft the request wrote, with the act the card declares (`taken_back_by`); +93 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +9 2026-11-18 V2-931: his go-ahead before the question exists is the yes (his own words only), a send taken to its receipt is never relaunched and keeps its model, and the wake backstop does not answer what the paid ear delivered; +14 2026-11-18 V2-931 P5: one act, one question — his order over a draft he was shown is the yes again (CRIT-C9 rewired at the exit door, followed to its receipt), an offer he accepted no longer skips the money question, and two questions left Spanish literals for his language; +24 2026-11-18 V2-933 (2.1806): a sure order to build or change a card starts unasked, doubt asks once (`kind.sure_order`, `asked`); +27 2026-11-17 V2-931 (2.1805): a remark is not an order (`kind.a_remark`, `dropped`): no card is built or asked about from a comment or a complaint; +158 2026-11-17 V2-931 polish (2.1803, 2.1804): a declared new piece — `send_receipt.py` follows a queued send to the connector's own receipt and says the final line from it; -1332 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +52 2026-11-16 V2-922 (2.1787, with its audit: a one-shot yes, the order voided unless the turn reads an answer): his yes to the exit door's question is kept on the row, stamped with its payload, and a later call's value voids the commissioning order; +4 2026-11-16 V2-919 audit 2b (2.1786): one rule, read by an answer and by the answering turn's merge — a list the row holds is replaced by nothing (field_types.keeps); +4 2026-11-16 V2-919 audit (2.1785): an unread payload declaration fails toward asking; +3 2026-11-16 V2-919 audit 6 (2.1783): a field declared another kind asks by its label, the send's line is for a field of one value; +5 2026-11-16 V2-919 audit 5 (2.1782): a text for a list field is its one item (field_types.as_declared); +1 2026-11-16 V2-919 audit 2 (2.1786): «which channel?» is asked and answered under the channel slot's declared key; +5 2026-11-16 V2-919 audit 1 (2.1786): «which one?» is for a field of one person, and an answer never replaces a list that has people; +3 2026-11-16 V2-919 M2 (b) (2.1783): the hand-off requires only what the exit door judges (the person; a composed text unless declared optional); +43 2026-11-16 V2-919 M2 (2.1783): what a retained act lacks is what the action DECLARES (`send_task_fields.required`, one generic field question) and a filled slot goes on to the next declared field on the same row (`send_task_answer._go_on`); +4 2026-11-16 V2-919 M1 (2.1782): a retained slot is read by its declared kind (`field_types.filled`), several people his only when each is; +3 2026-11-16 V2-911/915 audit 4 (2.1770/2.1774): the send row's block never cut, its command only declared fields; +2 2026-11-16 V2-915 (2.1774): the send row's one command; +7 2026-11-15 (2.1756): `send_task_turn.HELD` — a turn that holds its send task opens no second row at its close; +3 2026-11-15 V2-909 P7-P8: the programme walks a send as the owner of its row (stage off); +8 2026-11-15 V2-909 P5: the programme's shadow on the send path (stage off): the send task reports its birth, its door and its return; +3 2026-11-13 (3.230): `model.begin` notes his words; +85 2026-11-13 V2-886 D1 (2.1740): a clarification ends with its conversation — moved on, by id, or expired by the pulse (`request/clarify_end.py`, one `ask_closed` event); +65 2026-11-13 V2-893 L3+L4 RESTORED (2.1738, 2.1739) — a165c08f4 and 30f211b4b had reverted them: the substituted send born asking (`substitution.py`), the anchor by identity; +11 2026-11-12 V2-893 L1 (2.1736): the claimed send at the close awaits the doors that back a send, off the loop, only for an order leaning out (`claimed` async, `_leans_out` shared with `_an_order_nothing_served`); the send task's channel reading keeps its door's answer in the carried reading; the send task's worker awaits its portal class; +83 2026-11-12 A6 (2.1731): a second prose question about the same send is asked on the row that waits — born `send_task_anchor.py` (the one declared candidate his words name fills by identity, the slot that lacks is asked on that row), never a second row; +170 2026-11-12 A5 (2.1730): the answer's re-run split by concern into `inline_answer.py` (its module header; `inline_ask` back under 300); our own question about an act of a card is a row — born `answered_offer.py` (a no cancels, a yes or a fact composes the act by one bounded pass and runs it on the row), `ask_outside_door.named_act`, the answering call as the same answer (`inline_ask.claim`); +236 2026-11-12 A2 (2.1729): the order the brief identified, served with another tool, opens ITS row — born `order_unserved.py` (sure order vs the acts that ran, a send task or a card completion or ONE fact question on the order's row); a send task's question is said through the mouth, out of turn once the turn closed; +180 2026-11-12 (2.1724): a send reaches whom he named or asks ONE «which?» on its row (`send_task_who`), the answering call under the card's keys, our prose «which?» holds the primary act; +13 2026-11-12 V2-887 step 8 (3.197): the send task asks the channel he named at its exit (`send_task_run._his_channel_asked`); +7 (+30 new `one_row.py`) V2-887 step 7 (2.1657): one row per intent — a new call of the same act replaces the row that waited; +1 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +48 2026-11-11 V2-878 §2+§4b (2.1673, 2.1685): the judge's menu is each errand's card, `declared_answer` reads the row's two declared answers (the yes/no word tables went); +11 2026-11-11 V2-878 §6 (7.130): the judge emits one `thread.judged` event per answer; +977 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — `send_task{,_answer,_run,_words,_turn}.py`: the call retained on the row with its slots' origin, one durable question per missing slot, the verdict commissions it; +63 V2-857 phase 8 (2.1620/2.1621): `request/login.py` born with its header — the sign-in question of the brief; `stop.reading`, what a stop decision read for its event; +52 V2-857 phase 3: a card's delete/restore and a cluster act wait on a row, and his yes runs their door (`consent_ask.ACTS`, `inline_ask.rerun`); +80 V2-857 phase 3 (2.1613), `request/consent_ask.py` born with its header: a card's irreversible act waits for his yes on its row (`inline_ask.ask_consent`, `yes_no`, `open_for_widget`, the chosen answer in `rerun`);  # +7 V2-857: the asker's answer for a parked errand and a task matter (`inline_ask.rerun`); +9 V2-852 M1: a claimed leaving act's hand-off is one function (`ask_outside_door.to_message_task`); +31 V2-852: a sure order whose leaving act no door reached becomes its task; +200 V2-852 T03-T05 (2.1301-2.1303): `stop_row` — a stop resolves against rows, the mouth says the row's state, the stop writes its cause on the row; V2-851: a claimed leaving act no door reached becomes its task (2.1240); -13 V2-851 last round: own_question folded into ask_outside_door; one public spec_for_naming; -147 V2-851 trim A: the unset resumed-turn marker, own_question.resume and the held ending's second stale sweep went, one note/base/acts_of/leaving_acts for the package, one-caller helpers folded; -4 V2-851 F5: operator_half went; V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); -112 V2-851 F4 (2.1171): request/kind.py's six regexes and its site/money chain went — the kind is the brief's verdict;     # +170 V2-851 F1e (2.1110): inline_ask — a door's consent ASK on an inline act makes its row wait, and the answer re-runs the retained act on it; +3 V2-851 F1a (2.1012): a task row carries its wait and its trace — the wait columns, the trace an upsert never blanks, an inline row joined to its turn; +2 V2-844 F2 (2.1005/2.1006): one door routes every request — `flow_of.route` (conversation, list, join outcomes, begun beside the model call) and its consequence at the portal (`turn/flow_door.py`), the dedup a backstop that warns, the worker's `not_mine`;  +18 V2-831 T-29 (3.158): a settled request ends its errand; +7 T-19 R7e (3.151: an errand's own sheet is the errand's act, not his); +6 T-19 R7d (3.151: the corrected card the repair acts on); demo sandbox 2026-10-28: +14, a steer sees the turn's own acts, lanes and a sure card act; refactor2710-02: born — request_row (model), errand_kind/title, dedup+continuity (append), stop_decision MOVED in
    "nucleo/susurro": 1386,
    "nucleo/self": 400,  # +19 2026-11-18 V2-928 audit (2.1807): only the names the pack words pass the door, his arriving and leaving are plain facts, what was answered is read off what played; +92 2026-11-18 V2-928 (2.1807, operator): the agent knows what its face just did and saw — `nucleo/self/face_recent.py` cleans the screen's gesture names and words them from the pack, one live line only while fresh; +3 2026-11-17 the two silent excepts now log what failed (swallow ratchet); 2026-11-17 V2-932 (7.134, 2.1802): a declared new mechanism — the agent's catalogue of itself is answered by `about_self` (`about.py`: the entry in his language + the live facts it names) and one reader per truth (`snapshot.py`: name, wake mode, face, voice, connectors, clusters, screens and their camera, host, desktop app, build)
    "nucleo/send": 2031,  # +19 2026-11-19 INI-042 #44 P0a: the go-ahead's six guards in ONE function, `heard.answers`, each refusal with its reason; +17 2026-11-18 V2-938 live on his engine: «yes, delete them» to «all or which?» is the go-ahead, naming back what was offered is all of them; +27 2026-11-18 V2-938 live: the owner asks «all of them, or which?» over a name several groups carry; +47 2026-11-18 V2-938 audit of the messaging acts: decide the new order before cancelling the open one, an act's yes said last, every carrier listed, declared fields apart; +114 2026-11-18 V2-938 his session: `read_act.py` — an act's own read and the choice among the card's DECLARED acts, apart from the message's measured read; an order on the card leans to its acts; +235 2026-11-18 V2-938 his session: `act.py` (every act toward a messaging platform), `go.py` (the act on his yes), a new order supersedes one only waiting for his yes; +26 2026-11-18 V2-938 audit round 7: a go-ahead never after another line of ours or from a sentence begun before the confirmation; a second order read on its own; +65 2026-11-18 V2-938 audit round 6: namesakes by row, other lines after the confirmation, the playout window, our offer, a reply elsewhere queued, the compound errand; +24 2026-11-18 V2-938 audit round 5: the heard confirmation dropped on a change, not heard under his voice, a superseded fragment not taken; +76 2026-11-18 V2-938 audit round 4: `heard.py` (a confirmation he spoke over is read again), the queue clock, forwards through send_to, the open chat for «answer her»; +98 2026-11-18 V2-938: audit round 3: a confirmation counts only when SAID (`owner.heard`), a reply threads by message id, a forward's files checked, a time read from his words; +160 2026-11-18 V2-938 audit round 2: `intake.py` split out, `deliver.adopt`, the shielded send, the queue said; +236 2026-11-18 V2-938 audit: `ask.py` (the lines, the verified confirmation) and `deliver.py` (the check before asking, the act and its fields) split out of the owner, the lock, the queue; born 2026-11-18 V2-938 (2.1801): a message has ONE owner — draft, the read of his words, the people, the owner, its receipt, the turn's and the worker's hand-over
    "nucleo/switchboard": 742,  # +103 2026-11-18 V2-935 (2.1816): a process the gate holds is told as not started and his word starts it (`held.py`), and the conversation is entry 0 of the list the decision reads (`board.conversation_line`); +1 2026-11-18 V2-935 (2.1812): the judge names a progress question as the assistant's; +16 2026-11-18 V2-935 (2.1812): a running process never mutes the conversation — words for the assistant itself are nobody's (`TALK`), the board names an errand by what it does, a chunk a process takes is answered at once; +3 2026-11-18 V2-931 (2.1800): the switchboard's judge names a `screen` kind — an order on his screen or an app is the assistant's, never a process's words; +4 2026-11-18 V2-931 (2.1809): his no or his stop takes back the draft the request wrote, with the act the card declares (`taken_back_by`); +18 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +58 2026-11-18 V2-931: a go-ahead he gives WITH the order is read once at the exit door, in his own words; +74 2026-11-18 V2-931: his go-ahead before the question exists is the yes (his own words only), a send taken to its receipt is never relaunched and keeps its model, and the wake backstop does not answer what the paid ear delivered; +18 2026-11-18 V2-931 PL-3 (step 1 of 2): nothing needs the old flow router any more — what is open and the listing's re-run live in `turn/open_flows.py`, the dispatcher's fold in `dispatch/fold.py`, and a parked errand takes what he adds at the switchboard; the router's four files leave in the next commit, with these ceilings; +20 2026-11-18 V2-931 P5: a step of a running process parked on his OK is that process's question on the board, and his yes or no answers that step; +10 2026-11-18 V2-933 (2.1806): its lines are worded after the delivery, off the loop; +73 2026-11-17 V2-931 (2.1805): his stop is the switchboard's to read (`stop`, `all`) and ends the row through its one cancel door — what a decision does lives in `act.py`; +60 2026-11-17 V2-931 polish (2.1803, 2.1804): the decision also says what the chunk IS (yes · no · other · fragment): a plain yes or no decides the retained act, a cut-off piece is held; +7 2026-11-17 V2-931 cleanup (8256ca742): the errand seat alias, measured after it landed; 2026-11-17 V2-931 (2.1800): a declared new mechanism — ONE board of what is open and ONE decision per chunk he says, before the model
    "nucleo/turn": 10763,  # +1 2026-11-18 V2-938 audit round 5: the gate hands the turn's `superseded` to the open message; +5 2026-11-18 V2-938: his Google accounts' live state is said every turn; +14 2026-11-18 V2-938 (2.1801): the open message first at the gate, every message lane at the close handed to its owner, the draft in the live state; +65 2026-11-18 V2-935: a completion line stands only on an attested act (`reply_receipts.declares_done`), the unmet line needs an act the turn read (`unserved.reads_an_act`), the turn's facts say not started and name an open native panel; +8 2026-11-18 V2-935 (3.239): the screen question reads each open card once (`brief_screen._possible_now` memo); +6 2026-11-18 V2-934 (2.1810): the mouth says «asked» over an end state read from a report older than the act (`reply_receipts._asked`); -105 2026-11-18 dead code of the deleted flow router (thread events nobody emits, the flow door's disagreement counter); -595 2026-11-18 V2-931 PL-3 (step 2 of 2): the old flow router's four files are gone — whose his words are is decided once, at the switchboard; +69 2026-11-18 V2-931 PL-3 (step 1 of 2): nothing needs the old flow router any more — what is open and the listing's re-run live in `turn/open_flows.py`, the dispatcher's fold in `dispatch/fold.py`, and a parked errand takes what he adds at the switchboard; the router's four files leave in the next commit, with these ceilings; -126 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +89 2026-11-17 V2-929 (2.1795, 3.236, 3.237): the default name «Johnny» as a per-language genome catalogue read by one door (`genome/persona.py`), its STT spellings as wake words, the first-run presentation said once (`packs/presentation.py`); +28 2026-11-17 E-04 audit (2.1788): a refused write is not an act that ran (`acts_asked.refused`), only the call that IS the turn's write is counted and only the slots the card declares as rows (`items_asked.one_single_write`, `_rows_slots`); +154 2026-11-16 E-04 (2.1788/2.1789): several entries asked and one written is said (`items_asked`, read at the call door with `acts_asked`), and a cut turn's owed words reach the model as one message (`owed_words`); +18 2026-11-15 V2-909 F1 (2.1631): a turn whose words wait behind an act is not a silent one (`unserved.waiting`); +45 2026-11-15 V2-909 F1 (2.1631): a sure order served on ANOTHER card is said undone (`served_elsewhere`), and an empty reply never reads as asking; +3 2026-11-15 V2-909 (2.1754): the close reports the row it opened and records the route after it; +11 2026-11-15 V2-909 P7-P8: the programme walks a send as the owner of its row (stage off); +3 2026-11-15 V2-909 P6: the route of a turn recorded beside what it did (stage off): the close of the turn calls it; +2 2026-11-15 V2-909 P5: the programme's shadow on the send path (stage off): the unmet line reports its claim; +3 2026-11-14 class A widening (3.232): a turn never reads another turn's verdict — every by-trace verdict store registers on `trace.turn_scoped` and the admission starts its trace fresh (a prefired brief is re-stamped to it); the stop lane ends what every app DECLARES running (`state.report.<f>.stop`, validated) instead of fixed names; +1 2026-11-13 V2-903 phone UI audit (2.1745), operator-approved: the phone focus keeps the two measured counterweights; +1 2026-11-13 V2-903 a2b (2.1745): the phone's home is a named screen, its words from the packs (`mobile.home_screen`); +11 2026-11-13 V2-903 phone UI §5a (2.1745), operator-approved: on a phone turn the screen line names the app in front and its home, and the brief's focus is the front app (`live_state.screen_line`, `brief_screen.target_question`); +18 2026-11-13 V2-903 P2-7 (2.1744), operator-approved: a verdict that cannot be read is said once a minute per (key, type) and marks the engine row (`verdicts._unreadable`), never a silent lifted veto; +15 2026-11-13 V2-884 players audit P2-1 (4.520): the mouth reads the same wait the row reads — a «met» on a card whose end state awaits the app's confirmation is `started`, the bare «done» over it says «asked» (`reply_receipts.unconfirmed`, `done_asked`); +74 2026-11-13 V2-893 L2 (2.1737): the words follow the act — one decision per turn (`route_by_verdict.Turn`) releases the calls, the words and the inline tags on one state, the in-flight and band words and tags wait with the calls for `settle` off the loop, a tag leaves as declared; +8 2026-11-12 V2-893 L1 (2.1736): a reading's three states in one helper (`verdicts.sure`), a door key read fires its door (never on a carried copy, never the `call` door), `landed_sync` awaits several doors under one bound; +236 2026-11-12 A7 (2.1734, 3.206): the first turn is one system note (`turn/kickoff.py`, the i18n note read by catalog at the gate, the window and the ledger), the introduction phase reads the turn (`packs/introduction_block.py` split out: the kickoff opens its block with the name-and-voice offer, his answer to our question leaves the unknowns), the watcher always armed, the close on two facts (`intro_offer_told`), `answer_frame.answers_ours` the one answer rule; +10 2026-11-12 A2 (2.1729): the close hands the sure order the acts that ran and the card door (`pipeline_errands` → `order_unserved.open_the_order`); +14 measured on main at 81a0e7795 (E0 b2a8e9816 landed over its ceiling); +20 2026-11-12 E0 (3.202): the silence deadline that fires while the body's loop was stopped keeps waiting and says so; the close hands the verdict the host's seconds; +3 2026-11-12 (2.1727): a correction onto the other row is ONE unit — the corrected act recorded at the door, its door question `correction_kind`, the completion from the card's end state (`correction_undo.complete`, `agenda.correction_owed`); +5 2026-11-12 (CRIT-W10 ratchet): the whisperer's closed name sets are declared data (`whisper/schema.json`), read by the gate and the slot; +3 2026-11-12 (2.1721): the whisperer's default mode follows the deployment (off on a hosted deployment: a shadow call costs a model call and serves nobody yet); +597 2026-11-12 V2-889 F2 SHADOW (2.1721, 2.1191): the whisperer between turns — `turn/whisper/` (a deterministic gate over the turn's paid verdicts, a typed slot with no instruction field, a bounded renderer wired nowhere, the off-loop run with stale key/TTL/one in flight), `turn.closed` at the close, the thread decisions kept per trace; +187 2026-11-12 V2-887 step 8 (3.196/3.197): a question only one door reads is asked AT that door into the turn's brief — `turn/brief_doors.py` (the door table, its own-thread trip merged into the handle, the bounded off-loop waits), the acts-asked reply waits for its door; +21 V2-889 F1 (2.889): the cached prefix does not move — the widget catalogue is a fixed shelf and this turn's cards are state (`brief.for_prompt_split`), the state is its own system message (`builder.split_state`), always-offered tools first (+3 resume_cut says what failed); +31 V2-888 (3.188): a pause that was a start is not a turn — his resumed voice supersedes a reply (`typed.resumed_since`), the close keeps a superseded reply out of the window (`turn/resume_cut.py`); +18 V2-887 (2.1704, 2.1701): a home card act runs under a sure escalate (`route_by_verdict.stays_home`); a card ref tie counts one thing once (`refs._one_per_spelling`); +6 V2-887 (2.1703): a send the model called in silence is said as a start and named as the act; +14 V2-887 step 5 (2.1700): a routed send is said as a start (`reply.routed_send_line`); +26 V2-887 step 3 (2.1699): an open card names the sources that feed it, from its manifest; +14 V2-887 step 1 (2.1698): what observability keeps stays readable — the turn record keeps the model calls with their arguments; +73 2026-11-11 V2-879 O1 (4.482): a card's act is the card's — `turn/card_act.py` (one reading of the catalogue verdict for a CLOSED card, read by the owner rule and the route), the `card` route, the settled route re-read with the landed brief; +200 2026-11-11 V2-878 §5 SHADOW (2.1679/2.1686/2.1687): the screen↔errand arbiter and the deferred choice (`turn/pick_pending.py`) emitted through `thread_event`, nothing he hears or sees changes; +130 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +2 2026-11-11: the brief says when the errands' cards are unread (no silent except); +22 2026-11-11 V2-878 §1+§2 (2.1671–2.1675): `known()` carries the card, `card_line` is the one description every reader gets, the recall lane skips the window's real turns (−38 from §4b's deleted word readers); +190 2026-11-11 V2-878 §6 (7.130): one thread event per decision — `thread_event.py` (decided · judged · judge_timeout · recall · would_split) and `commission.shadow.promise`; +10 2026-11-10 V2-874 (2.1669): the launch's event says what happened, a join is not an escalation (`pipeline_errands.launch_label`); +4 2026-11-10 V2-874 (2.1668): that held turn says it is still on it, whatever his words share with the errand's title (`mute_backstop(reached_worker=)`); +7 2026-11-10 V2-874 (2.1668): a held turn that reached a live worker is never mute — `wait_lines.owes_a_line`, read by the close's mute backstop; +19 2026-11-10 V2-874 (2.1667): a live errand carries what he asked — his commissioning sentence on its line in the running-errands block (`live_tasks.asked_line`, bounded by ASKED_MAX), `heard` on `pending_summaries`; +181 2026-11-10 V2-874 (3.186): who wins the commission, measured in shadow (rules a and b; the words the Hold kept unsaid — handed to `route` — and the calls the gate held reach it; below the licence the turn's own path stands) — `turn/commission.py` (the one rule: route, hold_send, silence_words, open_new; the `🧭 commission (shadow)` event), `flow_of.peek`, the two shadow calls (route, close); +6 2026-11-10 V2-873 (2.1659): a yes/no word that answered nothing is said (`confirm_gates.resolve_all(say=)`, `Answered.waiting`), the words decide alone only a reply made of them; +37 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — the escalation and the close commission the send task; +30 V2-865 second cut (2.1646-2.1649): the live chain, the answer over the echo, his words first, the order after a recall (`prompt/recall.conversation_lines(his_words)`, the day in `live_state`, the live seed); +52 V2-865 (2.1641-2.1645): the day's episodes in the state, recall's conversation lane, relevance over recency, the kickoff stamp (`prompt/recall.conversation_lines`, the stamp in `pipeline_close`); +45 V2-863 (2.1636-2.1639): Flux as the ear (eager end of turn, `stt` turn detection), the brief fired on the preflight, the cover decided before the model, the preemptive tap;  +27 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — the reopen door rebuilds a KEPT report and a kept card; +6 2026-11-08 V2-861 (5.72): `acts_asked`: count results, not verbs — a search that only finds what is then played is one act; +35 2026-11-08 V2-860 T1.1 (2.1632): a call to one of our players is not swallowed by a sure escalate — `is_player` reads `acts/media.CARD_OF_TOOL`, the gate lets it through and marks the brief, the Hold says its words; +2 2026-11-07 (2.1372): every event names its architecture piece: the recall signal names its piece; +131 (2.1631): a claimed act nobody ran is said undone — the model's calls beside what the turn's doors ran reach `reply.after_acts` as an `unmet` verdict (`nucleo/turn/unserved`, one door, no model after the stream); +17 V2-857 review (3.61): the identity sentence verdict flies through `jev.ask_async` and the loop awaits its handle (`identity._landed`) — no blocking Jev call on the voice path; +11 V2-857 phase 8 (2.1620): the login fallback is one helper that reads the brief (`pipeline_close.login_fallback`), its question in the brief's table; -18 V2-857 phase 8 (2.1618): the irreversible-order word backstop went, the route event names its verdict; +19 V2-857 P0-4: who owns an arriving event, with no model call (`flow_events.owned`); +50 V2-852: the turn's reading travels with its task (`brief.carried`/`revived`) and a sentence ends and a name stands in every script (`identity._names`, audit H13); +77 V2-852 audit: a routed send is never lost — its own slot folded back at the launch (`turn/routed_sends.py`); +57 demo sandbox and identity 2026-11-05 (761b26333, e4a30a787): a stop-then-close of one thing is one act (`acts_asked`), a rename the model declared is asked again when the step reads unsure (`identity`); +96 V2-854 F4: when he asked for several acts and the doors ran one, the mouth says the rest is not done (`turn/acts_asked.py`, the brief's acts_asked); «I'm on it» only for a start the portal took; the irreversible-order backstop extracted from `launch_the_errands`; +3 V2-852 T01 (2.1300): the mouth of a typed turn renews no voice window; V2-851: a claimed leaving act no door reached becomes its task (2.1240); +51 V2-851 last round: a waiting row is read from the ledger into every turn and recorded on its trace (`live_tasks.waiting_lines`, MOVED from memory/_prompt/compose, 2.1234) and a routed commission is final at the close (`route_by_verdict.owns`, 2.1231); +1573 V2-851 F5 (2.1190-2.1192): the ONE pipeline MOVED in from voice/engine/llm/providers (_run_inner, turn_after/admit/failure/unclear → nucleo/turn/pipeline*.py, split by stage), the in-turn mouth's door entry (mouth.py), the route by a sure escalate verdict (route_by_verdict.py), the notes mailbox's readers gone; V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); +74 V2-851 F4 (2.1170-2.1172): flow_of.route routes events too — its event branch (`turn/flow_events.py`: a waiting row, a claimant, a subscribed rule); a no to a build read from state (`declined_build`); +482 V2-851 F2 (2.1091-2.1097): the worker's trust boundary — per-session taint (`taint.py`), the exit gate over the message door and mesh (`exit_gate.py`), his rules as data (`rules_bridge.py`), the task's artefacts/files/verify and the door's one event (`task_files.py`), the session's mandate; -175 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); +2 V2-851 F2 (2.1008/2.160): the refusal correction went — corrected_retry, call_for_refusal, refusal_redirect, parked_refusal, the 🔔 and the note; a refusal is the turn's mouth's one line (card copy in the other language → the generic line), a late one said once out of turn; +2 V2-851 F2 (2.1070/2.1071): one out-of-turn mouth — every line out of a turn through notices.notify with its task_id or notice key (pulse relays, circuit, list report, browser sign-in, op receipts, late reports, widget builds, Architect), shown on the screen he is at, the devices split out (notice_devices.py); -537 V2-851 F1 (2.1050): the honest line, promise_send/errand/backstop and what only they read went; +1 V2-850 (4.358): the people block names what his chats call a person; +3 V2-850 (2.1010): the turn end asks `message.asked_which` before owing «not done»; +1 V2-849 (4.356): the people block carries how many more share a first name — a count, not an order; +24/+25 V2-845 (7.89): a write a veto kept unrun is no act — `promise_kept.write_kept_unrun`, read by the promise door, `landed` and the turn end; +90 V2-844 F2 audit fixes (2.1005/2.1007): a turn's cut and discard marks (`turn/turn_marks.py`), the whole request only for a cut turn's tail, list parts by identity, conversation only when no flow claims chat, the judge decides a fold into a parked or finished errand;  +247 V2-844 F2 (2.1005/2.1006): one door routes every request — `flow_of.route` (conversation, list, join outcomes, begun beside the model call) and its consequence at the portal (`turn/flow_door.py`), the dedup a backstop that warns, the worker's `not_mine`;  +4 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`);  +11 V2-843 (2.1002): a covered request lands in its errand's sheet, a folded launch gives its sheet to the parked errand or closes it; +1 V2-834 T48: the report-question hold back at the licence, its measurement beside it; +4 V2-834 T38 (S1 audit H9): the report-question hold reads the operator's threshold, its prose with it; +87 V2-834 S1 (T05-T30): the series' mechanisms (a view's selector, an exact key in his words, an object already named, a searched reply's source, the connectors surface, what the turn did, live work that covers its order, an unspoken refusal, his line before) were paid for by trimming the prose beside them; S1 audit H3 put the prose back (modularity §8: split, never trim) and reply.py split by concern into reply_news; +1 V2-833 F8 (3.175): the `readable` question in the brief;        # +12 V2-831 audit A2b (3.170): close_picks MOVED in beside named_to_close; +25 V2-831 audit A10b: promise_kept split by concern into promise_repair / promise_errand / promise_send (three module headers; off the oversized list); +23 V2-831 audit A10 (2.936): the memory door is the act only for an order aimed at no card (promise_kept splits next); +35 V2-831 audit A2 (3.165): a close's follow-up questions ride the brief's thread, never the voice loop; +3 V2-831 pass 10 (2.936): a cannot over a memory write says nothing; +5 V2-831 T-19 pass 9 (3.159): an order the data already meets is met; +1 V2-831 T-19 R1+R4 combined (2.936/2.940); demo sandbox 2026-10-28: +4, a bare ack reads only the end states THIS sentence owes; refactor2710-03: `reply.py` + `reply_receipts.py` (the mouth); refactor2710-07: `brief.py` + `verdicts.py` (moved from nucleo/flash); refactor2710-04: its canvas writes cross nucleo.acts.canvas.apply; refactor2710-03: `reply.py` + `reply_receipts.py`, the mouth that speaks the verdict (paid by nucleo/flash); refactor2710-03: `reply.py` + `reply_receipts.py`, the mouth that speaks the verdict (paid by nucleo/flash); refactor2710-06: `wait_lines.py`, the holding/mute/follow-up lines from flash/reminder_guards+29 2026-11-12 A step 6 (3.188): a superseded turn that acted is counted — the act, his fragment, ms from the act to his resumption (`resume_cut`); nothing undone; +10 2026-11-12 A2 (2.1729): the close hands the sure order the acts that ran and the card door (`pipeline_errands` → `order_unserved.open_the_order`); +14 measured on main at 81a0e7795 (E0 b2a8e9816 landed over its ceiling); +20 2026-11-12 E0 (3.202): the silence deadline that fires while the body's loop was stopped keeps waiting and says so; the close hands the verdict the host's seconds; +3 2026-11-12 (2.1727): a correction onto the other row is ONE unit — the corrected act recorded at the door, its door question `correction_kind`, the completion from the card's end state (`correction_undo.complete`, `agenda.correction_owed`); +5 2026-11-12 (CRIT-W10 ratchet): the whisperer's closed name sets are declared data (`whisper/schema.json`), read by the gate and the slot; +3 2026-11-12 (2.1721): the whisperer's default mode follows the deployment (off on a hosted deployment: a shadow call costs a model call and serves nobody yet); +597 2026-11-12 V2-889 F2 SHADOW (2.1721, 2.1191): the whisperer between turns — `turn/whisper/` (a deterministic gate over the turn's paid verdicts, a typed slot with no instruction field, a bounded renderer wired nowhere, the off-loop run with stale key/TTL/one in flight), `turn.closed` at the close, the thread decisions kept per trace; +187 2026-11-12 V2-887 step 8 (3.196/3.197): a question only one door reads is asked AT that door into the turn's brief — `turn/brief_doors.py` (the door table, its own-thread trip merged into the handle, the bounded off-loop waits), the acts-asked reply waits for its door; +21 V2-889 F1 (2.889): the cached prefix does not move — the widget catalogue is a fixed shelf and this turn's cards are state (`brief.for_prompt_split`), the state is its own system message (`builder.split_state`), always-offered tools first (+3 resume_cut says what failed); +31 V2-888 (3.188): a pause that was a start is not a turn — his resumed voice supersedes a reply (`typed.resumed_since`), the close keeps a superseded reply out of the window (`turn/resume_cut.py`); +18 V2-887 (2.1704, 2.1701): a home card act runs under a sure escalate (`route_by_verdict.stays_home`); a card ref tie counts one thing once (`refs._one_per_spelling`); +6 V2-887 (2.1703): a send the model called in silence is said as a start and named as the act; +14 V2-887 step 5 (2.1700): a routed send is said as a start (`reply.routed_send_line`); +26 V2-887 step 3 (2.1699): an open card names the sources that feed it, from its manifest; +14 V2-887 step 1 (2.1698): what observability keeps stays readable — the turn record keeps the model calls with their arguments; +73 2026-11-11 V2-879 O1 (4.482): a card's act is the card's — `turn/card_act.py` (one reading of the catalogue verdict for a CLOSED card, read by the owner rule and the route), the `card` route, the settled route re-read with the landed brief; +200 2026-11-11 V2-878 §5 SHADOW (2.1679/2.1686/2.1687): the screen↔errand arbiter and the deferred choice (`turn/pick_pending.py`) emitted through `thread_event`, nothing he hears or sees changes; +130 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +2 2026-11-11: the brief says when the errands' cards are unread (no silent except); +22 2026-11-11 V2-878 §1+§2 (2.1671–2.1675): `known()` carries the card, `card_line` is the one description every reader gets, the recall lane skips the window's real turns (−38 from §4b's deleted word readers); +190 2026-11-11 V2-878 §6 (7.130): one thread event per decision — `thread_event.py` (decided · judged · judge_timeout · recall · would_split) and `commission.shadow.promise`; +10 2026-11-10 V2-874 (2.1669): the launch's event says what happened, a join is not an escalation (`pipeline_errands.launch_label`); +4 2026-11-10 V2-874 (2.1668): that held turn says it is still on it, whatever his words share with the errand's title (`mute_backstop(reached_worker=)`); +7 2026-11-10 V2-874 (2.1668): a held turn that reached a live worker is never mute — `wait_lines.owes_a_line`, read by the close's mute backstop; +19 2026-11-10 V2-874 (2.1667): a live errand carries what he asked — his commissioning sentence on its line in the running-errands block (`live_tasks.asked_line`, bounded by ASKED_MAX), `heard` on `pending_summaries`; +181 2026-11-10 V2-874 (3.186): who wins the commission, measured in shadow (rules a and b; the words the Hold kept unsaid — handed to `route` — and the calls the gate held reach it; below the licence the turn's own path stands) — `turn/commission.py` (the one rule: route, hold_send, silence_words, open_new; the `🧭 commission (shadow)` event), `flow_of.peek`, the two shadow calls (route, close); +6 2026-11-10 V2-873 (2.1659): a yes/no word that answered nothing is said (`confirm_gates.resolve_all(say=)`, `Answered.waiting`), the words decide alone only a reply made of them; +37 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — the escalation and the close commission the send task; +30 V2-865 second cut (2.1646-2.1649): the live chain, the answer over the echo, his words first, the order after a recall (`prompt/recall.conversation_lines(his_words)`, the day in `live_state`, the live seed); +52 V2-865 (2.1641-2.1645): the day's episodes in the state, recall's conversation lane, relevance over recency, the kickoff stamp (`prompt/recall.conversation_lines`, the stamp in `pipeline_close`); +45 V2-863 (2.1636-2.1639): Flux as the ear (eager end of turn, `stt` turn detection), the brief fired on the preflight, the cover decided before the model, the preemptive tap;  +27 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — the reopen door rebuilds a KEPT report and a kept card; +6 2026-11-08 V2-861 (5.72): `acts_asked`: count results, not verbs — a search that only finds what is then played is one act; +35 2026-11-08 V2-860 T1.1 (2.1632): a call to one of our players is not swallowed by a sure escalate — `is_player` reads `acts/media.CARD_OF_TOOL`, the gate lets it through and marks the brief, the Hold says its words; +2 2026-11-07 (2.1372): every event names its architecture piece: the recall signal names its piece; +131 (2.1631): a claimed act nobody ran is said undone — the model's calls beside what the turn's doors ran reach `reply.after_acts` as an `unmet` verdict (`nucleo/turn/unserved`, one door, no model after the stream); +17 V2-857 review (3.61): the identity sentence verdict flies through `jev.ask_async` and the loop awaits its handle (`identity._landed`) — no blocking Jev call on the voice path; +11 V2-857 phase 8 (2.1620): the login fallback is one helper that reads the brief (`pipeline_close.login_fallback`), its question in the brief's table; -18 V2-857 phase 8 (2.1618): the irreversible-order word backstop went, the route event names its verdict; +19 V2-857 P0-4: who owns an arriving event, with no model call (`flow_events.owned`); +50 V2-852: the turn's reading travels with its task (`brief.carried`/`revived`) and a sentence ends and a name stands in every script (`identity._names`, audit H13); +77 V2-852 audit: a routed send is never lost — its own slot folded back at the launch (`turn/routed_sends.py`); +57 demo sandbox and identity 2026-11-05 (761b26333, e4a30a787): a stop-then-close of one thing is one act (`acts_asked`), a rename the model declared is asked again when the step reads unsure (`identity`); +96 V2-854 F4: when he asked for several acts and the doors ran one, the mouth says the rest is not done (`turn/acts_asked.py`, the brief's acts_asked); «I'm on it» only for a start the portal took; the irreversible-order backstop extracted from `launch_the_errands`; +3 V2-852 T01 (2.1300): the mouth of a typed turn renews no voice window; V2-851: a claimed leaving act no door reached becomes its task (2.1240); +51 V2-851 last round: a waiting row is read from the ledger into every turn and recorded on its trace (`live_tasks.waiting_lines`, MOVED from memory/_prompt/compose, 2.1234) and a routed commission is final at the close (`route_by_verdict.owns`, 2.1231); +1573 V2-851 F5 (2.1190-2.1192): the ONE pipeline MOVED in from voice/engine/llm/providers (_run_inner, turn_after/admit/failure/unclear → nucleo/turn/pipeline*.py, split by stage), the in-turn mouth's door entry (mouth.py), the route by a sure escalate verdict (route_by_verdict.py), the notes mailbox's readers gone; V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); +74 V2-851 F4 (2.1170-2.1172): flow_of.route routes events too — its event branch (`turn/flow_events.py`: a waiting row, a claimant, a subscribed rule); a no to a build read from state (`declined_build`); +482 V2-851 F2 (2.1091-2.1097): the worker's trust boundary — per-session taint (`taint.py`), the exit gate over the message door and mesh (`exit_gate.py`), his rules as data (`rules_bridge.py`), the task's artefacts/files/verify and the door's one event (`task_files.py`), the session's mandate; -175 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); +2 V2-851 F2 (2.1008/2.160): the refusal correction went — corrected_retry, call_for_refusal, refusal_redirect, parked_refusal, the 🔔 and the note; a refusal is the turn's mouth's one line (card copy in the other language → the generic line), a late one said once out of turn; +2 V2-851 F2 (2.1070/2.1071): one out-of-turn mouth — every line out of a turn through notices.notify with its task_id or notice key (pulse relays, circuit, list report, browser sign-in, op receipts, late reports, widget builds, Architect), shown on the screen he is at, the devices split out (notice_devices.py); -537 V2-851 F1 (2.1050): the honest line, promise_send/errand/backstop and what only they read went; +1 V2-850 (4.358): the people block names what his chats call a person; +3 V2-850 (2.1010): the turn end asks `message.asked_which` before owing «not done»; +1 V2-849 (4.356): the people block carries how many more share a first name — a count, not an order; +24/+25 V2-845 (7.89): a write a veto kept unrun is no act — `promise_kept.write_kept_unrun`, read by the promise door, `landed` and the turn end; +90 V2-844 F2 audit fixes (2.1005/2.1007): a turn's cut and discard marks (`turn/turn_marks.py`), the whole request only for a cut turn's tail, list parts by identity, conversation only when no flow claims chat, the judge decides a fold into a parked or finished errand;  +247 V2-844 F2 (2.1005/2.1006): one door routes every request — `flow_of.route` (conversation, list, join outcomes, begun beside the model call) and its consequence at the portal (`turn/flow_door.py`), the dedup a backstop that warns, the worker's `not_mine`;  +4 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`);  +11 V2-843 (2.1002): a covered request lands in its errand's sheet, a folded launch gives its sheet to the parked errand or closes it; +1 V2-834 T48: the report-question hold back at the licence, its measurement beside it; +4 V2-834 T38 (S1 audit H9): the report-question hold reads the operator's threshold, its prose with it; +87 V2-834 S1 (T05-T30): the series' mechanisms (a view's selector, an exact key in his words, an object already named, a searched reply's source, the connectors surface, what the turn did, live work that covers its order, an unspoken refusal, his line before) were paid for by trimming the prose beside them; S1 audit H3 put the prose back (modularity §8: split, never trim) and reply.py split by concern into reply_news; +1 V2-833 F8 (3.175): the `readable` question in the brief;        # +12 V2-831 audit A2b (3.170): close_picks MOVED in beside named_to_close; +25 V2-831 audit A10b: promise_kept split by concern into promise_repair / promise_errand / promise_send (three module headers; off the oversized list); +23 V2-831 audit A10 (2.936): the memory door is the act only for an order aimed at no card (promise_kept splits next); +35 V2-831 audit A2 (3.165): a close's follow-up questions ride the brief's thread, never the voice loop; +3 V2-831 pass 10 (2.936): a cannot over a memory write says nothing; +5 V2-831 T-19 pass 9 (3.159): an order the data already meets is met; +1 V2-831 T-19 R1+R4 combined (2.936/2.940); demo sandbox 2026-10-28: +4, a bare ack reads only the end states THIS sentence owes; refactor2710-03: `reply.py` + `reply_receipts.py` (the mouth); refactor2710-07: `brief.py` + `verdicts.py` (moved from nucleo/flash); refactor2710-04: its canvas writes cross nucleo.acts.canvas.apply; refactor2710-03: `reply.py` + `reply_receipts.py`, the mouth that speaks the verdict (paid by nucleo/flash); refactor2710-03: `reply.py` + `reply_receipts.py`, the mouth that speaks the verdict (paid by nucleo/flash); refactor2710-06: `wait_lines.py`, the holding/mute/follow-up lines from flash/reminder_guards
    "nucleo/workers": 10817,  # +10 2026-11-18 V2-935 (2.1816): a process the gate holds is told as not started and his word starts it — the gate's forced entrance, held then by the memory floor only (`envelope.reason(forced=True)`); +15 2026-11-18 V2-935 (4.590): the exit door's question may be filled by the card with what it FOUND for the call (`exit_risk._card_values` reads a data module's `confirm_values`); +103 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +2 2026-11-18 V2-931: a go-ahead he gives WITH the order is read once at the exit door, in his own words; +4 2026-11-18 V2-931: his go-ahead before the question exists is the yes (his own words only), a send taken to its receipt is never relaunched and keeps its model, and the wake backstop does not answer what the paid ear delivered; +3 2026-11-18 V2-931 P5: one act, one question — his order over a draft he was shown is the yes again (CRIT-C9 rewired at the exit door, followed to its receipt), an offer he accepted no longer skips the money question, and two questions left Spanish literals for his language; +13 2026-11-17 V2-931 polish (2.1803, 2.1804): the host hold needs a sustained stall and never re-holds a task resumed with his answer; the ask names her as he says it; +7 2026-11-17 V2-931 cleanup (8256ca742): `claude_tier.py`, the worker on Claude first, measured after it landed; -175 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +19 2026-11-17 INI-071 B4 (2.1793): `exit_slots.words_not_his` — the declared composed text read against his words; +6 2026-11-16 V2-922 (2.1787): an unreleased held slot reads unknown at the exit, and a voided order is not read; +1 2026-11-16 V2-911/915/916 gate (2.1770-2.1775): the dispatcher's trusted blocks, a rowless result, the original headlines and note restored; +19 2026-11-16 V2-911/912/915/916 audit 3 (2.1770-2.1775): one literal rule for `field=value`, null typed = absent, fit cuts only the new blocks; +6 2026-11-16 V2-911/916 audit 2 (2.1770/2.1775): the handoff's commands get the real interpreter; a failure with a report is told by its line; +5 2026-11-16 V2-916 audit 2 minors (2.1775): one notice per close, expired lines, bounded buffer, a raising resume note, a failed judge stays a failure; +35 2026-11-16 V2-911 audit 2 C (2.1770): the whole SENT brief fits by an explicit drop order, the act last (`first_act.fit`); +12 2026-11-16 V2-915 audit 2 B (2.1774): typed one-command values (`field:=`), ambiguity refused; +24 2026-11-16 V2-912 audit 2 A (2.1771): the hold reads only a declared CAUSE (`missing`, `selector_missing`), his yes and a session close clear it; +8 2026-11-16 V2-911..916 audit (2.1775): workers: his mid-task line is served once and never stale, the transcript keeps what did n; -1 2026-11-16 V2-911..916 audit (2.1774): workers: a one-command act never changes a value — text stays text, single quotes keep t; +15 2026-11-16 V2-911..916 audit (2.1771): workers: the missing-datum hold reads only a field the card declares, clears after his que; +76 2026-11-16 V2-911..916 audit (2.1770): workers: the handoff fits the live brief's ceiling, rides once, and goes only to the erran; +5 2026-11-16 V2-911..916 audit (2.1775): workers: a failed close is told exactly once, also across a conversation's rotation (2.177; +107 2026-11-16 V2-916 (2.1775): the row keeps his mid-task lines and the transcript, one notice per close (`task_record.py`); +11 2026-11-16 V2-915 (2.1774): the act rendered as one command (`first_act.command`); +40 2026-11-16 V2-914 (2.1773): a widget card on demand, without its data (`widget_card.py`); +103 2026-11-16 V2-913 (2.1772): the state now in the worker's brief and its refresh act (`state_now.py`); +73 2026-11-16 V2-912 (2.1771): a missing datum holds the row at one question (`missing_datum.py`, `SessionRecord.missing_datum`); +77 2026-11-16 (2.1763): an optional worker rung (`providers/health.py`), landed without its ceiling; +78 2026-11-16 V2-911 (2.1770): the worker's first step is the act the turn identified — his words and the declared action handed over (`prompts/first_act.py`); +5 2026-11-15 (2.1757): the exit door reads a send task's own words (`own_words`) and a declared recipient slot's source decides its question; +2 2026-11-13 (live booking): PASO 0 names `mesh call <agent> <skill>` for the skill that does the errand, a `free:false` one asked of him with its cost (`context._mesh_first_block`); +23 2026-11-13 (3.178/3.193, floor-by-pieces audit): admission also waits while the body loop stalled within `loop_hold_s` (`envelope.host_stalled`, reason `waiting_host`: a paging macOS host shows it in the loop, not in «available») and the pressure band the ladder and the watchdog share (`envelope.pressure_floor`/`pressure_band`); +11 2026-11-13 V2-893 L3 RESTORED (2.1738) — a165c08f4 had reverted it: substitution at VETO when what enters leaves or deletes, a substituted send born asking (`substitution.py`), one owner in the band, a cut stream's gate, a channel doubt asked as which; +10 2026-11-12 V2-893 L1b (2.1736): the exit door's doors are awaited off the loop by its three callers (`exit_gate.cross`); +17 V2-891 (3.190-3.194): the voice in its OWN process — a worker at an ABSOLUTE nice and its OOM score (`envelope.preexec`), the deployment's floor; +84 2026-11-11 V2-877 #2 (2.1688/2.1689): `ended.SHUTDOWN`/`his_cancel`, `session_finish.interrupted`/`_kept_for_restart`: a host stop leaves the row resumable by id; +55 2026-11-11 V2-879 O2 (4.483): the just-ended pool bound to the conversation (`ended._bound`/`forget`, the reset race) and reopen grace declared per end (`REOPEN_GRACE_S`, `end_of`); +14 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — the exit door's taint asks only about a stranger's slot; +47 V2-867 F0+F1 (2026-11-09): the envelope's wait says its true reason, a shed by source released on recovery, admission by measured room one worker at a time (`envelope.reason`/`unshed`/`settled`/`floor`); +5 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — the record says it has a box and which file it kept; +16 2026-11-08 V2-860 F3 (2.1634): the worker's level 1 opens with our `search` family (the players are cards), the network is asked first only for what none of ours covers, each card's mission on level 2 (`prompts/catalog.py`, `context._mesh_first_block`); +23 2026-11-07 (2.60, V2-859 T562): one notion of playbook — meeting/booking join the catalogue (not offered to a web worker) and the exit door stamps the task's named playbook on a send that can open a follow-through (`exit_gate._continues_as`); the errands' word table (`kind_for`) went; +3 2026-11-07 (2.1370): the playbook a task follows is a move of its row on the timeline (`task_progress`); +155 capture gaps 2026-11-06 (7.94/7.95): one `model_call` row per Brain Worker model call with its input and output (`claude_calls._map_with_calls`, `session_events._emit_model_call`) and a worker search or page read leaves its evidence (`web_search_bridge._record`); +24 2026-11-06 (2.1359): the playbook block carries the grammar's shape and what its deliverable card declares (`playbook.goal_grammar`, `DELIVERABLE`); +143 V2-857 phase 5 second slice (2.1619): one question per declared slot of a leaving act (`exit_slots.py`: the closed table of source rules a manifest's `slots` name, each slot's source on the exit event; the door's stacked readers went); +67 V2-857 phase 5 (2.1615): one declared exit door (`exit_gate.leave`, `EXITS`), the bridge asks nothing by name; # +13 V2-852: the exit door reads the commissioning turn's channel and order (`exit_gate`, `rec.reading`); +15 V2-852: checkpoint 1 is read from what the task keeps, its row and its spec (`playbook._durable`); +7 V2-852 audit: the exit door reads the act's own refusal and says his recorded order released the row (`exit_gate`); +50 V2-852 T19b: the worker names its playbook, checkpoint 1 holds what leaves; +1 V2-852 T14: the taint reads what leaves; +31 V2-852 T14 (2.1400): `mesh serve` through the leave door (scan, recipient, consent, taint); -48 V2-851 last round: reach_gap went (no brief declares a window); V2-851 trim B: -275 — the «top N» completion (named_top), a search answer's prose parsed into rows (answer_rows), the menu-probe exception (probes), the search budget and page-read bridge folded into web_search_bridge, one copy of the step helpers, one pack reader, no unread re-exports; V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); +282 V2-851 F3 (2.1150/2.1151): the isolated config home (claude_home), the playbook (playbook.py) and the two-layer catalogue (catalog.py, the families registered from the blocks that already existed), the results sheet's contract as a family; +30 V2-851 F1e (2.1111): a worker that died without finishing leaves its place instead of failing (died, _left_its_place); V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); +40 V2-846 F6 (12.849): a worker reads a page through `scrape.read` (`scrape_bridge.py`), the panel names the door the bridge took, Codex's web search off on a resumed run too; +53 V2-840 H1/H3/H4 (12.840): the composer decides how many to show (no default), the brief carries market and sources to the worker, media first, the judge before the harness, the worker's search carries its market; +2 V2-837 (7.83): a failed turn usage is said; +56 V2-837 G4 (7.83): each worker turn carries the usage shape on its first row; +1 V2-831 audit A15: health alerts from the voice pack, the lag's take_worst, a failed turn by its declared kind; +2 V2-831 audit A6b (3.167): the Origin fact written and read through the language packs; +10 V2-831 audit A1 (3.164): the stall clock waits while WE hold the process; +1 V2-831 T-31 (3.161): the off-host summary; +1 V2-831 T-29 (3.158): a settled request ends its errand; +11 V2-831 T-30 (3.157): the voice measures its own lag (shed holds new workers); +113 V2-831 T-27 (3.156): the worker envelope; +18 V2-831 T-25 (2.997/2.998): the CLI's fast slot per rung, skeleton first; +13 V2-831 T-19 R14b (2.980): Claude Code deltas count as liveness; +19 V2-831 T-19 R14 (2.975); +2 T-19 R7c (3.151: an Inject keeps the turn that sent it); refactor2710-10: source_outcomes MOVED in from the top; refactor2710-09: + research (590) as workers/brief*, providers and session split; target 4 500
    "nucleo/workflows": 352,   # +37 V2-859 T567 (2.1374): every write to a learned route emits one `gene` event with the row before and after
    "observability": 1849,  # +39 2026-11-12 group A step 7 (2.1733): a phone, a date and a year each recognised by their own shape (`pii._Shape`, `_a_date`, `_a_phone`) — a date or a time was stored as [PHONE]; +19 flow initiator 2026-11-11 (7.7): every flow declares who started it (user/system) at birth and the pulse beat joins no flow; +107 2026-11-11 (2.1710/2.1712): transport billed on the voice room's connected time, booked to the session that ran it (`identity` voice clock, `voice.up`/`voice.down`); the observer gate's `note_event` stores engine-clock work `paced`; an open session is not an active one (`flows.REAL_ACTIVITY_WHERE`, `is_active`, the rows' `active`); +10 V2-887 step 1 (2.1698): what observability keeps stays readable — a lowercase piece of a known name is a word; +39 2026-11-11 INI-063 D13 (7.131): the server log wears the same mask as the stored events — one loguru patcher (`log_mask.py`); +10 2026-11-10 V2-875: permissions, location into the state, stored observability and its tags; +202 2026-11-10 V2-875: permissions, location into the state, stored observability and its tags; +24 2026-11-10 V2-872 F1: a widget's background tick is not activity — `identity.paced()`/`is_paced()`, the engine's own clock never moves the activity clock; +6 V2-872 W2 2026-11-10: the pressure block carries `cpu_steal_pct` and `cpu_throttled_ms`; +206 2026-11-07 (2.1372): every event names its architecture piece: `observability/pieces.py`, the module→piece resolver over the map; +59 V2-852 T15/T16 (2.1401/2.1402): the pressure block carries the engine's tree and the host's wired memory; `faults()` lists every counted error; +116 V2-837 (7.83/7.84): the usage shape and the pressure block, one module each
    "scrape": 1496,             # +302 V2-846 F5 (12.848): the markup rung (dom.py, markup.py) and the model-on-text last rung; +12 V2-846: a read marks the activity clock; +12 V2-846: its failures say what failed; +20 V2-846 (12.845/12.846): more records win, composed titles, retry, encoded url; V2-846 F1/F2 (12.845-12.847): born — reading a page, one door
    "rules": 1530,  # +7 2026-11-10 V2-872 F2: a rule written re-marks the wake report — a subscription can turn a channel into a listener; +66 V2-857 phase 2 (2.1612): the `subject:` rung — `scope.subject_scope`/`path(subject=)`, the declared subject scopes, PEOPLE NAMED in the shaper's message, a subject row labelled as the person; +10 V2-857 phase 1: the scopes a rule may name come from the event vocabulary, described by the type's `what`; +7 V2-857 P0-3: the rule reader asks for the one grant vocabulary (`subscriptions._acts`); +26 V2-854 F2: widget prefs as default rows (`widget_rows`, the directory's clear_margin); +149 V2-851 F4 (2.1172): a rule that says «when X arrives, do Y» is a subscription — the on_event row read once from his note, matched on declared fields, its pre-condition a declared verdict (`rules/subscriptions.py`); +3 V2-851 F1a (2.1015): a wait for his answer ends at his rule — answer_wait_days (genesis default 7, global row), the pulse settles it cancelled past it and says one line; +50 V2-838 (12.838): an exclusion is a row — `excluded` shaped once at `search`, rows add up, `rules.excluded(path)`; refactor2710-01: +3, the rules.write door
    "search": 5802,  # +6 2026-11-17 video widget phone pass (4.565 batch): a results row carries the video's length and the card keeps his recent searches (`search/video._LENGTH_RE`); +33 2026-11-16 V2-918 (4.550): the remote-browser seam — a consumer reaches a Chromium over CDP instead of launching one (`browser._ensure_remote`: a context on the remote browser, never a launch); +12 2026-11-10 V2-872 W3: the boot status probe never starts the Chromium (`api.prime_cache`: its rows say `unprobed` while it is cold); +44 V2-836 (4.431): the search Chromium and its direct fetch leave through his egress tunnel while it is up — the `hooks.proxy` seam, a relaunch when idle on a change; +15 2026-11-08 V2-861 (5.72): the media door prefers the kind he named (`named_whole(kind=)`, `ASKED_KINDS` read off `_KINDS`); +150 2026-11-08 V2-860 F2 (3.177, 5.71, 2.1633): what can be PLAYED is one door — `search/media.py` ranks his words against every kind's NAME, the music connector plays the whole it names by its uri or says `needs_app` (`play_whole`), the card's search and tap share it, Spotify knows podcasts and marks episodes, a refused card action hands back its declared payload; -4 V2-851 last round: the NUMBER_WORDS alias went; +16 V2-846: the listing hunt reads its candidate pages at once, under its deadline; -456 V2-846: the listing fetch, the Bright Data client and extract.py moved to scrape/; +50 V2-782 (12.5): one provider table for web search — Tavily is its own declared provider (`search/providers/tavily.py`: basic depth, its score floor so weak evidence escalates); +17 V2-840 H3 (12.840): discovery carries the brief's market (`listing._discovery_words`, `find(market=)`); +158 V2-840 H4 (7.88/7.87): one guarded GET for a URL from the open web (`search/public_fetch.py`: public addresses at every hop, pinned connection, byte cap, declared type) and a page's declared cover (`extract.declared_cover`); +14 V2-837 G10 (7.86): each off row says which gate turned it away (`row_fit._tag`); +42 V2-835 T1/N1 (12.835/12.836): an exclusion is a declared name ruled out over the row's text and link; a link to another page is another item (`row_dedupe._page`); +8 V2-833 F3 (3.173): a failed music act is worded from its facts (`nucleo/flash/music_outcome.py`), the lookup's outcome travels; +143 V2-833 F1 (3.172): a video lookup is a search — `search/video.py`, two declared providers, their probes (the private scrapes in widgets/connectors went); +19 V2-831 audit A6b (3.167): the Origin fact written and read through the language packs; +45 V2-831 pass 10 I1 (3.163): his turn's search goes first in the browser
    "server": 7151,  # +1 2026-11-18 V2-935: the screen report event carries the open native panel; +6 2026-11-18 V2-928 (2.1807, operator): the agent knows what its face just did and saw — `nucleo/self/face_recent.py` cleans the screen's gesture names and words them from the pack, one live line only while fresh (the beat takes `face`); +2 2026-11-17 V2-932 (7.134, 2.1802): the agent knows itself — the screen beat carries the camera FLAG; +1 2026-11-16 E-04 (4.556): a typed line with no session leaves one trace of its wait; +3 2026-11-16 V2-924 (4.553): the phone app's foreground is a gesture and its leave starts the short idle window; +13 2026-11-16 V2-910 (3.234/3.235): no voice room outlives a freeze (`voice_rooms`), a dead mic is taken again (the token door notes the room it mints); +17 2026-11-14 V2-866 wake audit: the key is pinned only over TLS and only if it is a key (`_pin`), the wake passes the operator gate, its pull runs off the loop; +47 2026-11-14 V2-866 wake admission: the one exemption in `api_guard` and `ingress` for the signed wake push, the handler's size cap and 503; +210 2026-11-14 V2-866 F3 (6.13): durable consent cards (`a2a_cards`), the Network read + card answer routes, widget-declared item readers, the contact.saved hook; +222 2026-11-14 V2-866 (6.11): the A2A door (`a2a_api`: two routes 404 while off, the jobs thread) and its seams (`a2a_wiring`: grants as rules rows, the policy, calendar intervals, contacts, the scanner); +24 2026-11-14 V2-907 A5 (4.545): the drift is measured against the screen's own legacy report (`_legacy_of`, shared with `_adopt`), with a cause, said once per change; +38 2026-11-14 V2-907 T10 (4.545, shadow): the drift of the legacy canvas state from the screen's document is an event — `canvas_api.drift_check`, after a counted report and at every turn start; +24 2026-11-14 V2-907 T4: the one writer of a screen's document, `POST /api/screen/report` (shadow only); +1 2026-11-13 V2-903 phone UI audit (2.1745), operator-approved: a screen's adopted report says whether it reports a front app (`front_reported`); +9 2026-11-13 V2-903 phone UI §5a (2.1745), operator-approved: a deck's report names its front app — stored as `maximized_widget`, the rest as `minimized_widgets`, kept per screen and adopted with it (`canvas_api._front_of`); +1 2026-11-13 (8.27): the shared zaelar.db is put in WAL once at boot, before any writer thread (`workspace.db_wal`, called from `server/__main__`) — a new file switched by three openers at once failed at once; +3 2026-11-13 V2-884 step 0 audit fixes (4.501): the budget per app and in all (`state_render.lines`), an instance the store holds, replaced mounts refused, marks apart from values, a close forgets, the ledger seeded before the first save, names checked in the declaration; +5 2026-11-13 V2-884 step 0 (4.501): an app's state is what its surface REPORTS — the door `POST /widgets/{id}/state`, the store per mount and the order ledger (`widgets/state.py`), the declaration (`state_decl.py`), the one reader and clause (`state_render.py`), the move listener and `playing_on` (`voice/screens.py`), `canvas_api.open_on`; +14 2026-11-12 E0 (3.201): `GET /api/debug/loop`, the boot starts the loop probe; +87 V2-891 (3.190-3.194): the voice in its OWN process — the body's three loopback doors for its voice process (`voice_child_api.py`), the boot starting the process; +6 2026-11-11 (2.1711): a client state report runs on the engine's own clock (`paced`) — not activity; +4 2026-11-11 (2.1707): a cluster wakes the brain only for what its subscription attends to — attention flags with defaults by kind, one door (`connectors/meshkore/attention.py`, `_brain_turn(kind=)`), boot migration; +1 2026-11-11 (sleeping veil): the wake-by-name endpoint answers the veil; +5 2026-11-11 V2-877 #2 (2.1688/2.1689): `/api/tasks/reopen` says a host-stopped task was interrupted, never «nothing was kept»; +6 2026-11-11 INI-063 D13 (7.131): the boot installs the log masker; +3 2026-11-11 V2-878 §0: a daemon tag with no readable release is logged, not swallowed; +33 2026-11-10 V2-875: permissions, location into the state, stored observability and its tags; +100 2026-11-10 V2-869 §5 (7.129): the 🖥 screen links the daemon's OWN release line (highest daemon-vX.Y.Z version, an engine release only as fallback) — `server/daemon_release_line.py`, a byte-equal copy of `daemon/update/release_line.py` because the engine may not import `daemon/` (not in the cloud image), resolved in the background in `daemon_downloads`; +68 2026-11-10 V2-869 §5 (7.127): `/api/daemon/status` says whether the published daemon release is signed — read from its update manifest in the background, cached, through the outcome door (`daemon_downloads._release_signed`); +6 2026-11-10 V2-873 (3.185): `/api/token` answers 503 `voice_starting` until the worker is registered; the worker hands its app over; +3 2026-11-10 V2-872 F1: presence = connection — the screen beat with `present` records a connected person; +2 2026-11-10 V2-872 (edge wake gate): a stream reopened on a gesture (`wake=1`) is input; +4 2026-11-10 V2-872 W1: the stream's hello carries `tab_sleep_min`; +10 V2-872 W2 2026-11-10: the live-session registry stamps the last session start (`active.last_registered_at`); +167 V2-836 (7.124/7.125): the tunnel his daemon dials (`server/daemon_tunnel.py`), the WebSocket half of the admission gate (allowlist, replay by token prefix), `status.egress` and the switch route; +45 measured on main before it (V2-575 P3 relay, desktop shell); +7 2026-11-07 (2.1372): every event names its architecture piece: the memory bridge carries the piece; +2 V2-852 T07 (2.1354): POST /api/tasks/{id}/cancel; +21 V2-851 F2 (2.1091): a recall of the messages lane taints the worker that read it; V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); +2 V2-846: the activity seam wired; +9 V2-846 (12.845): scrape's HTTP face mounted, its two seams wired at boot; +11 V2-837 G7 (7.84): the switch's cause and device reach the run state; +2 V2-831 pass 10 I1 (3.163): his turn's search goes first in the browser; +7 V2-831 T-31 (3.161): the off-host summary; +12 V2-831 T-28 (3.160): the self watchdog; refactor2710-04: its canvas writes cross nucleo.acts.canvas.apply, /api/canvas/reconcile (V2-825 F5); refactor2710-13: lifespan in one file, routers ≤ 300, three dead routes gone
    "voice": 13844,  # +4 2026-11-18 V2-935: the ear's close and the session's close end an utterance in course for the typed door; +8 2026-11-18: the language that lands in the voice process re-points the live voice (`remote_brain.apply_env` → `live_tts.apply_current`); +52 2026-11-18 (3.238): his live caption is latest-wins on the line to the body — coalesced, re-queued after a failed batch, retried on its own short gap; +1 2026-11-18 V2-931 (2.1808): one live confirmation question per act — a replaced one is superseded, an answered one leaves its record line (`circuit/ask_trace.py`); +16 2026-11-18 V2-931: his go-ahead before the question exists is the yes (his own words only), a send taken to its receipt is never relaunched and keeps its model, and the wake backstop does not answer what the paid ear delivered; +3 2026-11-18 V2-928 (2.1807, operator): the agent knows what its face just did and saw — `nucleo/self/face_recent.py` cleans the screen's gesture names and words them from the pack, one live line only while fresh (the screen keeps it beside `camera`); +5 2026-11-18 V2-931: the model starts when the ear CONFIRMS the turn (a setting), and a sentence that was not part of the next one stays in the conversation instead of being asked again; +3 2026-11-17 V2-932 (7.134, 2.1802): the agent knows itself — each screen holds its camera flag (a boolean, never an image); +8 2026-11-17 V2-930 (4.571): a stop's ONE-word remainder counts when the caller's reading of declared orders knows it («cállate y apágate», `interrupt_grammar._kept_order`); +12 2026-11-17 V2-929 (2.1795, 3.236, 3.237): the default name «Johnny» as a per-language genome catalogue read by one door (`genome/persona.py`), its STT spellings as wake words, the first-run presentation said once (`packs/presentation.py`); +24 2026-11-16 E-04 (4.556): a typed line with no session leaves one trace of its wait (`screens.note_unheld`); +38 (with its audit: a screen on again cancels the leave, a session that ended restarts the window) 2026-11-16 V2-924 (4.553): the phone app's foreground is a gesture and its leave starts the short idle window; +31 2026-11-16 V2-910 (3.234/3.235): no voice room outlives a freeze (`voice_rooms`), a dead mic is taken again (the voice never speaks into an empty room); +1 2026-11-15 V2-909 P5: the `play` kind has its family in `observer._CAT`; +2 2026-11-14 V2-866: the `a2a` family in `_CAT`; +6 2026-11-14 V2-907 T10 (4.545, shadow): the drift of the legacy canvas state from the screen's document is an event — `screens.on_turn`, a listener at every turn start; +23 2026-11-14 V2-907 T5: `screens.scope_of`, the server's reading of `event-scope.js` (`voice/event_scope.json`); +1 2026-11-14 V2-907 T4: the `screen` event kind; +11 2026-11-14 audit of 072fc6da7 (3.233, 3.232): the ear keeps a heard commit on reopen, the closed switch licenses its turn per window (preemptive drafts), ⏻ swallows it, a late final glued to the interim is one sentence, the silence guard says once when LiveKit lacks it, a typed cut supersedes a reply still composing; +19 2026-11-14 class A widening (3.232): a turn never reads another turn's verdict — every by-trace verdict store registers on `trace.turn_scoped` and the admission starts its trace fresh (a prefired brief is re-stamped to it); the stop lane ends what every app DECLARES running (`state.report.<f>.stop`, validated) instead of fixed names; +70 2026-11-14 audit class C (3.233): closing the mic keeps what was heard — one ear door (`agent_events.set_ear`) for the session and the voice process commits the heard words on every closed state, clears the leftover on open and holds his silence while closed; the closed switch lets that one turn through; +69 2026-11-14 audit class A (3.232): stopping and closing by text always work — a typed line opens its own trace, the hard close crosses the door as `interrupt`, a typed hard interrupt cuts the speech sounding (both voice processes), a stop that cut our speech is the voice's, and a stop pauses every app that reports `playing` and declares `pause`; +32 2026-11-13 V2-896 re-audit P3 (3.231): the relay bound's probe of a titular already down is bounded, an armed bound cools down after `armed_jumps`, its policy is read at most every 30 s, the ear judges a span before a later word counts and starts over each session, a socket error names no endpoint; +31 2026-11-13 V2-896 P2-C (3.231): a titular mute MID-answer is said in shadow (`relay_bound._mid_answer`: a whole sentence ready after the last audio, or the input closed, and no audio for the bound); +37 2026-11-13 V2-896 P2-A (3.231): the relay bound's watcher is fenced — a failure of its own (a renamed LiveKit field, a null declared bound) is said once (`relay_bound._off`) and stops watching, never takes the titular down nor breaks the session's handler; +15 2026-11-13 V2-896 P3 (3.231): one door for both families' switch alerts (`relay.switched`) that says when nothing is left and when the titular cut a sentence it does not redo, an unknown metric label said once; +153 2026-11-13 V2-896 P1-4 (3.231): the relay's bound on a provider that HANGS (`speech/relay_bound.py`) — the voice titular watched until its first audio on the provider's own clock (no first audio after the sentence reached it / no sentence sent after one was ready → down, no retry), the ear's silent speech spans judged lazily, both declared in `relay_bound`, shadow until the fleet's TTFB is measured; +27 2026-11-13 V2-896 P1-2 (3.231): the switch names its cause for every exception the adapter caught (`tts._Stream._try_synthesize` → `relay.note`; a raw refused socket or a 402 at the upgrade never fired an `error` event), one episode per cause (`relay.take_cause`), the status of aiohttp errors, no spoken words from LiveKit's own `APIError`; +10 2026-11-13 V2-896 P1-3 (3.231): a voice marked down is probed with the whole text when each stream ends (`tts._Stream._probe_the_fallen`) — without it one blip kept the stand-in until restart; +109 2026-11-13 V2-896 (3.231): the voice stand-in is attributed and billed to who served (`speech/relay.py`: the last error of each provider rides the switch alert, a metric is billed by its plugin label), STT `active_provider()`, and an unused relay holds no audio back (`tts._PassThrough`); +21 2026-11-13 V2-884 step 0 (4.501): an app's state is what its surface REPORTS — the door `POST /widgets/{id}/state`, the store per mount and the order ledger (`widgets/state.py`), the declaration (`state_decl.py`), the one reader and clause (`state_render.py`), the move listener and `playing_on` (`voice/screens.py`), `canvas_api.open_on`; +70 2026-11-12 E0 (3.203): an unreachable body tried once more then said slow (his line kept as `prior`, read into the window), one connection per gap while it fails, transcripts/items asked once more, the BODY lag source; +43 2026-11-12 (3.200): a TTS prewarm runs on the session's loop — `tts.start_prewarm` (no call off-loop, an awaitable scheduled, a failure said), the failover warms every voice through it, `agent._warm_tts` before the room connects in both entrypoints; +1822 V2-891 (3.190-3.194): the voice in its OWN process — the process itself (`engine/pipeline/child.py`, `child_session.py`), its line to the body (`body_link.py`), the brain as a stream (`remote_brain.py`), the body's replay of the session's facts and its remote session (`remote_session.py`), the supervisor (`child_process.py`), the observer's forward (`observer_link.py`), one kickoff decision (`first_air.decide_kickoff`); +122 V2-889 row 10 (3.189): the ear and the voice each have a REMOTE stand-in (OpenAI) — `stt/__init__` builds the failover adapter and says every switch, `stt/openai_stt.py`, `tts/openai_tts.py`, the stand-in voice keeps his gender; +22 flow initiator 2026-11-11 (7.7): every flow declares who started it (user/system) at birth and the pulse beat joins no flow; +11 2026-11-11 (2.1710/2.1712): the voice room's billing (`agent_events.bill_voice_room`); the observer gate asks `identity.note_event`, and engine-clock work opens no session; +58 V2-887 (2.1705/2.1706): the ears never wait in a pool (VAD inline), the voice thread asks for interactive QoS (`pipeline/thread_qos.py`, its failures logged); +13 2026-11-11 (sleeping veil): the first-run greeting offers a new name and a voice (`first_air.py`); +2 2026-11-11 (4.487): his own 🔊/⏻ by voice — one `controls` act (`acts/self_controls.py`) for the action map's seeds and the model's `agent_controls` (its family in `observer._CAT`); +8 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +4 2026-11-11 V2-878 §6 (7.130): kind `thread` in the observer categories and the recall emit; +27 2026-11-10 V2-872 F1: presence = connection — `screens.present`/`last_presence_ms`, a visible tab with its stream open is a person; +14 2026-11-10 V2-872: presence is a person's input — `screens.last_input_ms`, moved by a touch and his turn, never by a stream or a beat; +44 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — a discarded turn leaves no words in the speech engine; +4 V2-867 F0+F1 (2026-11-09): the envelope's wait says its true reason, a shed by source released on recovery, admission by measured room one worker at a time (`lag.note` releases its own shed); +139 V2-864 (2.1640): a cover that sounded is never heard twice — the reply's echo of it is cut (`voice/engine/speech/echo_cut.py`); +273 V2-863 (2.1636-2.1639): Flux as the ear (eager end of turn, `stt` turn detection), the brief fired on the preflight, the cover decided before the model, the preemptive tap;  +4 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — the `artifact` kind in the worker family; +29 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet, the source can be named — `on_unmet`, `here`, outbox, writes log, set_seq/rev/fetched_at);             # +4 V2-859 T567 (2.1374): the `gene` kind has its family in `_CAT`; +18 2026-11-07 (2.1372): every event names its architecture piece: `emit(piece=)` and the stamp at the one gate; +4 2026-11-07 (2.1370): `task_progress` classified in the worker family (`observer._CAT`); +41 capture gaps 2026-11-06 (7.93): a voice metric names its provider as a field, and the five new kinds are classified (`observer._CAT`); +19 audit 2026-11-06 H2/H3: Kokoro off Metal speaks in-process through onnx when its model is on disk, and a titular left without a stand-in says so at boot; +3 V2-856 (2026-11-06): Kokoro refuses to build where it cannot sound, so the TTS stand-in is never a mute one; -189 V2-851 F5: the notes mailbox (brain_notes.py) and proactive's carry-as-a-note went; V2-851 F2 merged into F3, measured on the merged tree (F2c-F2e: one answer runs once, Flash's own question durable, an answered send is a worker task); V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); +5 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); +8 V2-851 F2 (2.1070/2.1071): one out-of-turn mouth — every line out of a turn through notices.notify with its task_id or notice key (pulse relays, circuit, list report, browser sign-in, op receipts, late reports, widget builds, Architect), shown on the screen he is at, the devices split out (notice_devices.py); +1 V2-851 F1a (7.91/2.1013): circuit.settle is the one writer of a row's ending — state as well as verdict, the task_state event naming the writer, the ledger/list/mirror writers routed through it; +4 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`);  +5 V2-837 (7.82): a failed stamp is said; +29 V2-837 G1/G3/G7/G8 (7.82/7.84): the stamp at the gate, the close's cause, the pressure stamp; +3 V2-833 F0: every provider call reports what happened (`connectors/outcome.py`); +7 V2-831 audit A15: health alerts from the voice pack, the lag's take_worst, a failed turn by its declared kind; +8 V2-831 audit A3 (3.166): a late line belongs to its turn; +26 V2-831 pass 10 (3.157): voice lag is the audio path only; +104 V2-831 T-30 (3.157): the voice measures its own lag; +3 V2-831 T-23b (3.152): a say queued for a turn carries its trace; +19 V2-831 T-23 (2.995): spoken words carry their turn's trace; +2 T-19 R7c (3.151: each trace keeps whose stimulus it is); +28 T-19 R13 (2.970: bounded proactive say, in-turn say scheduled); refactor2710-01: +3, `typed_turn.py` (the typed front door) and the lent speaker
    "voice/engine/llm": 2468,  # +12 2026-11-18 V2-931: the model starts when the ear CONFIRMS the turn (a setting), and a sentence that was not part of the next one stays in the conversation instead of being asked again; +1 2026-11-17 V2-930 (4.571): a one-way seed's line is said even with short acks off (`fast_lane`); +1 2026-11-15 V2-909 (2.1761): a list placeholder of an act's own question reads as the names joined; +36 2026-11-15 V2-909 (2.1759): the act's own question split from the desc fallback (`confirm_gate.own_question`/`_from_desc`) so the exit door asks with it, its manifest placeholders filled from the call's payload; +2 2026-11-14 V2-866 F3 (6.13): the turn passes `a2a_live`; +7 2026-11-14 audit class A (3.232): a typed line adopts no spoken chain's trace; +2 V2-891 (3.190-3.194): the voice in its OWN process — the providers are imported on first use, never with the package (the voice process never builds the brain); +1 V2-889 F1 (2.889): the cached prefix does not move — the widget catalogue is a fixed shelf and this turn's cards are state (`brief.for_prompt_split`), the state is its own system message (`builder.split_state`), always-offered tools first; +11 V2-852 M1: the confirm gate reads the act first and says its own reason (`confirm_gate.decide` kind `refused`); +8 V2-852 T01/T04: the typed admission and the stop's hold reach the voice turn; V2-851 trim C: -79 — turn_errands folded into nucleo/turn/pipeline_errands, fifteen pass-through aliases of the provider (names nothing reads through it) went; -1331 V2-851 F5 (2.1191): _run_inner and turn_after/admit/failure/unclear MOVED to nucleo/turn/pipeline*.py — the provider is the pipeline's adapter; V2-851 F2 merged into F3, measured on the merged tree (F2c-F2e: one answer runs once, Flash's own question durable, an answered send is a worker task); -115 V2-851 F1 (2.1050): the honest line, promise_send/errand/backstop and what only they read went; +4 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`);  +3 V2-837 (7.83): a failed usage merge is said; +19 V2-837 (7.83): the flash reply completed with the one usage shape; +1 V2-834 S1 (T05-T30): the series' mechanisms (a view's selector, an exact key in his words, an object already named, a searched reply's source, the connectors surface, what the turn did, live work that covers its order, an unspoken refusal, his line before) were paid for by trimming the prose beside them; S1 audit H3 put the prose back (modularity §8: split, never trim) and reply.py split by concern into reply_news; +26 V2-833 F7/F8 (3.175): the deliberate look out of `_run_inner` (`turn_unclear.py`), the Hold's deadline handed in;   # refactor2710-04: its canvas writes cross nucleo.acts.canvas.apply; refactor2710-01: +64, a failed turn keeps his words; the vault is a door
    "widgets": 47327,  # +21 2026-11-18 V2-938 live: a group name read by its sound, «all of them» taken; +2 2026-11-18 V2-938 audit of the messaging acts: the directory's groups only by their own chat id, never a hidden row; +22 2026-11-18 V2-938 his session: his groups found in his directory too; +7 2026-11-18 V2-938 audit round 7: a chat chosen by id only on the platform the card knows it on; +4 2026-11-18 V2-938 audit: a conversation chosen by its chat id; +6 2026-11-18 V2-938 (2.1801): the chosen row by id (`resolve_target` `contact_id`) and the send act's `how` for the model; +201 2026-11-18 V2-934 (4.592): one directory whatever order the sources arrive in — the look back joins what only a full name joins (`identity.by_name`), a group's member nobody else knows and an account named by a number are kept out of sight and come back by themselves (`keep_back`/`surface`, `imports.merge_groups` over one index), «which … do I have» names every carrier (`lookup`), a first name plus the word a chat app writes reaches the turn (`digest._said_in_two_words`); +1 2026-11-18 (swallowed-failure ratchet): the bounded import's silent excepts now say what failed; +201 2026-11-18 V2-935 (2.1814, 2.1815, 4.590): leaving a messaging group is a declared act with its own circuit — resolved among his groups, one outbox row settled when every chat is gone (`mensajeria/actions/leave.py`); +126 2026-11-18 V2-936 (4.588): media leaves oldest first over its disk budget (`mensajeria/media.py`), a search that names a conversation and finds nothing asks its platform for it (`views/deeper.py`), a message from nobody's row marks its source owed a read (`contactos/sources.nudge`); +287 2026-11-18 V2-934 (4.586): a said name scored word by word against every row — sound, stem, slip, any order, an address that sounds like it (`contactos/who.py`, read by `directory.resolve` when nothing matched word for word); a linked source read by itself with the names its conversations carried (`sources._due`, `_names_seen`); one address book's two entries of a person (`identity.akin`); +74 2026-11-18 V2-934 (4.583): a widget declares a step at the engine's start (`widgets/start_steps.py`, `"background": {"on_start": true}`) — a store's migration is lazy, so the contacts card folds the rows that are one person and WRITES it at start (`contactos/data.on_start`); +646 2026-11-18 V2-934 (4.581, 4.582): one person is one row whatever the source — what proves a person and the look back (`contactos/identity.py`), the fold with its undo and the id that keeps answering (`contactos/fusion.py`, his rules about the folded row moved to the person), his word for it (`contactos/person_actions.py`), the names other sources give kept with their source, the daily look at a linked source, and the open conversation as the first reading of a name (`mensajeria/outbound/in_front.py`); +4 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +1 2026-11-18 V2-931 P5: one act, one question — his order over a draft he was shown is the yes again (CRIT-C9 rewired at the exit door, followed to its receipt), an offer he accepted no longer skips the money question, and two questions left Spanish literals for his language; +4 2026-11-17 V2-931 polish (2.1803, 2.1804): a draft opens her conversation with the text in its box; -17 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +15 2026-11-17 video widget phone pass (4.565 batch): a results row carries the video's length and the card keeps his recent searches (`youtube/actions._remember_query`); +20 2026-11-17 demo sandbox S2 (4.220): a results layout named by a declared alias is that layout for the act and its end state (`results/spec_call.py`, V2-754 aliases); +54 2026-11-17 E-04 audit (4.558): a notice's day and hour slots are read strictly (`notice.instant_of`, `_hour_of`, `when._read_date`) and the door asks in the card's own words; +54 2026-11-16 E-04 (4.557/4.558/4.559): a list is born with its rows (`tasklists._add_list` + `items`), a standalone notice reads the card's own day and hour (`notice`), a list's name keeps its line on a phone; +51 2026-11-16 V2-923 (4.551): a widget's name is the same name in the plural — `runtime.identify` gets a second, number-folding pass (`_sing`/`_canon`, `_FOLD`) only when the exact names name nothing; +7 2026-11-16 V2-919 audit 2b (2.1786): one rule, read by an answer and by the answering turn's merge — a list the row holds is replaced by nothing (field_types.keeps); +12 2026-11-16 V2-919 audit 5 (2.1782): a text for a list field is its one item (field_types.as_declared); +4 2026-11-16 V2-919 audit 4 (2.1784): an outbox row names its class when its order is not a message to a person; +7 2026-11-16 V2-919 M3 (2.1784): the group order's receipt (outbox row by ref, settled by the connector's echo); +29 2026-11-16 V2-919 M1 (2.1782): `field_types.filled` — one reader of «does this value fill its field» by the declared kind (`list` declared), the group card reads his answer as items; +5 2026-11-16 V2-915 audit 3 (2.1774): a null or empty typed field is absent (`field_types`); +52 2026-11-16 V2-915 audit 2 B (2.1774): one conversion of a declared non-text field at the widget door (`field_types.py`, `types` in 5 manifests); +29 2026-11-16 V2-918 (4.550): the remote-browser seam — a consumer reaches a Chromium over CDP instead of launching one (`owner_page._connect_remote`; the context preparation shared by both paths instead of written twice); +18 2026-11-15 V2-909 (4.408): «nothing connected» is known once every link reported — the owner reports the switched-off ones, a send on a down channel is refused, named or not; +3 2026-11-14 V2-866: every caught exception logs what it caught (measured after it landed); +12 2026-11-14 V2-866 (4.549): the contacts view carries each contact's A2A status for the card badge (`data._a2a_status`); +70 2026-11-14 V2-866 F3 (6.13): the contact card A2A buttons + contact.saved publish (`contactos/a2a_actions`); +15 2026-11-14 V2-907 A7 (4.536): a crowd of windows is cut to the top MAX_OPEN with the front kept and `truncated`, never refused whole; +1 2026-11-14 V2-907 A5 (4.545): the drift says why a full screen is not compared; +6 2026-11-14 V2-907 A1 (4.546): a reloaded screen reports `unknown` until its restore settles — `screen_doc` stores it as the mount with no document; +33 2026-11-14 V2-907 T10 (4.545, shadow): the drift of the legacy canvas state from the screen's document is an event — `screen_doc.drift`, the comparison in the legacy store's terms; +9 2026-11-14 V2-907 T4: `screen_doc.version`, the report door's change detector; +117 2026-11-14 V2-907 T3: the ledger of canvas orders and the screens' answers (`widgets/screen_orders.py`, shadow only); +39 2026-11-14 V2-907 T2: the screen-state stages, off until switched (`widgets/screen_switch.py`); +185 2026-11-14 V2-907 T1: one screen document per dev, its writer and its readers (`widgets/screen_doc.py`, shadow only); +12 2026-11-14 demo sandbox b140 F2 (2.1748): a key naming an action of the same card never folds into another action's text field (`contract._names_an_action`), and a call filling none of its act's slots is not the valid call that runs over the verdict (`contract.fills_no_slot`); +10 2026-11-14 class A widening (3.232): a turn never reads another turn's verdict — every by-trace verdict store registers on `trace.turn_scoped` and the admission starts its trace fresh (a prefired brief is re-stamped to it); the stop lane ends what every app DECLARES running (`state.report.<f>.stop`, validated) instead of fixed names; +22 2026-11-13 demo sandbox b138 F2 (4.533): documento finds a passage by its body (word-start stems, hyphen = space) and its goto names where it landed; +24 2026-11-13 demo sandbox b137 W1 (3.230): a place whose name BEGINS with a name he said where his phrase paused is his («the getty» → «The Getty Center»), a word inside a longer phrase names none (`map/sheet._names_he_ended`/`_said_by_him`); +42 2026-11-13 demo b136 E2/U2 (4.531, 4.532): one resolver for the mail veto and open, held = holding that message id; the refusal walk bounded per order for both page players; what remained after the zero-cost offset (+107 → +42), operator-approved; +39 2026-11-13 V2-898 (4.530): the activity app as a stable base app — sensor-start order, kind asked never defaulted, sparkline/7-day/summary data, the digest at rest; the growth the operator approved for #317 (2026-11-13), a ceiling #317 did not run; +23 2026-11-13 V2-884 step-5 audit P2-5 (4.510): the state lines keep the app the turn is about — equal screens fold into one clause (`state_render.clause`), the apps the turn names lead, then the turn's screen (`lines(named)`, `selection` marks an open app the phrase names, `brief._named`); the 700 budget unchanged; +2 2026-11-13 V2-884 step-5 audit P2-4 (4.512): `static` only for an app that declares no actions (structural); +23 2026-11-13 V2-884 players audit P1: the music state line is painted only while the page plays (`surface_acts`, one rule with the card's mode) — beside Spotify on his device it said «!playing» or «unreported»; +20 2026-11-13 V2-884 C8 step 6 (4.523): `state` is required — the gate's sentence (`state_decl.MISSING`), the generator's contract bullet, an undeclared app named once at load (`runtime._undeclared`); +14 2026-11-13 V2-884 step 5, found in passing (4.521): a number in the passage he names is its identity — `widgets/numbers_said.numbers_in` (digits, ordinal marks, the shared spoken-number table) read by documento's matcher; +8 2026-11-13 V2-884 step-4 audit P2-4 (4.509): a host fact is the host's at every door — the body names it and the door refuses it unnamed or forgotten by the card, `state.served` carries every declared one, the shells hand data to the reporter through one line (`refreshed`); +8 2026-11-13 V2-884 step-3 audit P2-1 (4.511): asking whether an instance exists never creates it — `store.has_state` only looks, read by the data route, the state door and the facts reader; +6 2026-11-13 V2-884 step-4 audit P1-2 (4.509): the page's site is its hostname through `urlsplit`, http(s) only — no credentials, query, fragment or port reach the state line (`navegador.domain`); +16 2026-11-13 V2-884 step-3 audit P1-1 (4.510): a state line keeps the field that says WHICH — a text value is shortened inside its quotes before any field is dropped, the turn's screen takes what it needs first, surfaces away from rest and most recent are the ones shown (`state_render._fit`/`clause`/`read`); +22 widgets / +26 total 2026-11-13 V2-884 step 4 (navegador, 4.509): a page's site and title are the HOST's facts (`by: "host"`, checked in `state_decl`), the browser's data carries them (`_host`, its `domain` shared with `card_face`), and a task tab the app holds outside the store is still its own (`instance_exists`, asked by the state door); +10 2026-11-13 V2-884 step 3 (agenda, 4.505): a report field may follow SEVERAL order keys (`state_decl.follows_all`, read by `state_render`) — one face of a shared data app is moved by more than one order (the agenda's day and tasks pushes); +5 2026-11-13 V2-884 1b audit: a forgotten field is said apart from the patch (`forget`), so the new player's first value never hides it; +29 2026-11-13 V2-884 1b audit (4.504): his hand is SAID (the player had the focus) and only it adopts; a drag adopts where it stops (`hand`); a rebuilt player, any command or a forgotten field starts the agreement over; a replaced player's queued message dropped; +92 2026-11-13 V2-884 1b (4.504): his hand on the player is adopted by the state door — the per-mount settlement (`widgets/state_adopt.py`: agreed → contrary on the current revision only), the adoption through the card funnel as his, YouTube's `player_adopt` replacing `player_audio`; +146 2026-11-13 V2-884 step 0 audit fixes (4.501): the budget per app and in all (`state_render.lines`), an instance the store holds, replaced mounts refused, marks apart from values, a close forgets, the ledger seeded before the first save, names checked in the declaration; +475 2026-11-13 V2-884 step 0 (4.501): an app's state is what its surface REPORTS — the door `POST /widgets/{id}/state`, the store per mount and the order ledger (`widgets/state.py`), the declaration (`state_decl.py`), the one reader and clause (`state_render.py`), the move listener and `playing_on` (`voice/screens.py`), `canvas_api.open_on`; +7 2026-11-13 V2-880 (4.401): a files call may name its place — served there this once, his choice kept; +24 2026-11-13 V2-880 (4.400): a row Google refused while connected is offered again on each sync pass (`gcal._push`/`repush`); +2 of the total: flash's fallback lines read the base pack (3.187); +1 2026-11-13 V2-877 #10 (4.500): a missing local file is refused in his language; +30 2026-11-13 V2-877 #10 (4.500): an app's answers read the UI pack through one door (`widgets/say.py`) instead of Spanish literals — youtube, navegador, results, musica, agenda, contactos, producers; +4 2026-11-13 V2-880 (4.410): a failed navigation is an outcome — it moves `rev` and lands in `failed`, never in `error` (the reader's «cannot read this card»); +3 2026-11-13 V2-880 (4.402): his contacts sync stamps `sync.lastManual`, its end state (the hourly pass moves `last` too); +18 2026-11-13 V2-880 (5.76): the messages card's answers read the UI pack through one door (`mensajeria/words.py`) instead of Spanish literals; +23 2026-11-13 V2-882 (4.497): the generator's gate refuses a widget's own wrapping `…bar` and names the house bar (`validator_js._own_wrapping_bar`, plain string reading — no new regex), `lib/toolbar.js` shared with widgets (`client_files`); +85 2026-11-12 E0 (3.204/3.205): the merges give way every N rows; twin notices share one job (`_twin`, `_shared`, `rows_in_hand`); +46 2026-11-12 (2.1727): a correction onto the other row is ONE unit — the corrected act recorded at the door, its door question `correction_kind`, the completion from the card's end state (`correction_undo.complete`, `agenda.correction_owed`); +126 2026-11-12 (2.1725): two appointments of one title on one day are two rows — `currentTime` narrows, an ambiguous pair asks, a no-op move refuses, a moved row says where it was, the card's `undo_of`; +14 V2-891 (3.190-3.194): the voice in its OWN process — the shed ladder's `pause_background` hold (`background.hold`); +218 V2-890 F1 (4.493): the activity card (`widgets/activity/data.py` — the track, its figures, one owning screen, a batch counted once); +5 V2-890 (measured on rebase) (4.491): the generator contract teaches the device bridge (`ctx.device` details/activity) and the gate refuses a native API in widget.js; +74 V2-889 F1 (2.889): the cached prefix does not move — the widget catalogue is a fixed shelf and this turn's cards are state (`brief.for_prompt_split`), the state is its own system message (`builder.split_state`), always-offered tools first; +21 V2-887 (2.1704, 2.1701): a home card act runs under a sure escalate (`route_by_verdict.stays_home`); a card ref tie counts one thing once (`refs._one_per_spelling`); +18 V2-887 step 9 (2.1702, 5.29): a contacts sync pass says it is running until it ends (`gcontacts.running`); +23 V2-887 step 6 (2.1701): one person is one candidate — a handle-named row that spells a matched full name (`directory._one_row_per_person`); +56 2026-11-11 V2-877 #2 (2.1688/2.1689): the generator keeps an interrupted build (`_KEPT`, journal marked with its row) and the boot leaves it to its row; +13 2026-11-11 V2-879 O3 (4.478): what the sheet KEPT is one declared reading (`results.holding`) and the listing pass reports it, never the ladder's own list; +94 2026-11-11 V2-879 (4.472–4.474): an act that fills none of its declared slots and changes nothing is not done (`widgets/empty_act.py` at the one funnel), the named card's acts carry their slots; +71 2026-11-11 V2-877 #6 (4.471): a video whose owner refuses the embed is never offered — `widgets/youtube/embed_check.py` asks oEmbed for the search hits (fail-open) and feeds the player's blocklist; +29 2026-11-10 V2-873 (4.440/4.411/2.1659): «here» written by the page player's report, youtube's `player_state`, the answer-words reader; +77 2026-11-10 V2-873: the music card's `player_error` (4.440), the one reader of a waiting question's answer in `confirm.py` (`answer_alone`, `orders_a_card`, 2.1659), a `range` that names no period refused (4.218); -4 2026-11-10: the agenda mirror's English line lives only in the voice pack (`langs.words` already falls back to English); +75 2026-11-10 V2-872 F1+F2: the series roll at ring time — an appointment series keeps its NEXT notice in the scheduler (`agenda.roll_notices`, `reminders.roll_series`); a passive tick runs on the engine's own clock (`background.py` under `paced()`); the messaging triage drops what was already taken in before the model (`mensajeria/owner/apply.py`); +67 2026-11-10 V2-872 W3: a passive tick follows presence (`background.effective_period`/`due`, `background.always` validated); +14 V2-836 (4.431): the navigator's launch adds `--proxy-server` while his tunnel is up; +308 measured on main before it (V2-575 P3 relay, desktop shell); +10 V2-850: a who-question leaves the conversation the card stood on; +47 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — documento keeps a report (library file + task copy) and restores it; +717 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet, the source can be named — `on_unmet`, `here`, outbox, writes log, set_seq/rev/fetched_at);           # +40 2026-11-08 V2-861 (5.73): a result on screen is picked by its number or name on the results sheet, the file explorer and the gallery; +126 2026-11-08 V2-861 (5.72): the music card opens blank on his search, keeps the numbered candidates with their owners, `play_result` picks one (`browse.begin_search/after_play/a_play_result`, digest block); `result_refs` shared from widgets/; +1 2026-11-08 V2-860 T3.3: `widgets.brief.purpose`, the public name of the mission cut a worker reads; +56 2026-11-08 V2-860 F2 (3.177, 5.71, 2.1633): what can be PLAYED is one door — `search/media.py` ranks his words against every kind's NAME, the music connector plays the whole it names by its uri or says `needs_app` (`play_whole`), the card's search and tap share it, Spotify knows podcasts and marks episodes, a refused card action hands back its declared payload; +55 2026-11-06 (4.392): an appointment's notice follows its row — the Google tick fetches without the lock and merges under it (`service.fetch`/`merge`), the asked notice rings on the row written (`_row`), the tick sweeps notices no row carries (`reminders.drop_orphans`); +2 V2-857 review: the conversation's contact is ONE reader (`directory.subject_of`) for the autoresponder and the errand mandate, which each had a copy; +13 V2-857 phase 6: each automatic reply is read by the one act door with the person it goes to (`directory.subject_of`, one reader shared with the errand mandate); +2 V2-857 phase 3: the browser click reads his yes through the one reader; +7 2026-11-06 (2.1358): a sheet instance declares what its card declares, and `schema` carries the declared fields of an empty sheet; +29 V2-857 phase 3 (2.1613), `widgets/confirm_answer.py`: the card's button answers the open question of its row (`server_api.confirm_widget`); +8 V2-857 phase 2 (2.1612): `directory.subject_id` — one person or nothing; +9 V2-857 phase 1: an action's class implies its effect (`effects.of`); the click gate reads its level off the type; +16 V2-857 P0-4: the autoresponder yields to the message's owner (`apply._owned_elsewhere`); +51 V2-852 M1: an act's dry refusal is readable before any question (`contract.would_refuse`, `mensajeria.would_refuse`/`draft_named`); +352 V2-854 F4/F5: a person's word is refused at the card's alias door and a shipped card keeps his words in an overlay (`widgets/aliases.py`); a group mirrored from its members' contact ids; a relation files a person in its native group, a WhatsApp group of the same name mirrors his, a message to a group from the card is his order (`contactos/group_actions.py`, groups, views); +515 V2-854 F1/F2: groups as rows with ids, set_agent, the one-ranking resolver with sound() and the act filter; +23 V2-852 T03/T08 (2.1301/2.1352): a browser step is named by its row (`tasks.row_of`); a click that sends nothing never asks; V2-851 F5b merged into F5, measured on the merged tree (susurro's removal, task matters to their task, the declared tasks, the missing-recipient question); +1 V2-851 F3 (2.1150): the widget generator's Claude Code runs with the engine's config home; +3 V2-851 F1e (2.1110): the messaging door declares the slot its candidates fill; -5 V2-851 F2 (2.1008/2.160): the refusal correction went — corrected_retry, call_for_refusal, refusal_redirect, parked_refusal, the 🔔 and the note; a refusal is the turn's mouth's one line (card copy in the other language → the generic line), a late one said once out of turn; +14 V2-851 F2 (2.1070/2.1071): one out-of-turn mouth — every line out of a turn through notices.notify with its task_id or notice key (pulse relays, circuit, list report, browser sign-in, op receipts, late reports, widget builds, Architect), shown on the screen he is at, the devices split out (notice_devices.py); +10 V2-850 (4.358): people_named carries what his chats call a person (`aka`); +1 V2-850 (2.1010): the which-question carries its names (`say_args`); +4 V2-850 (4.358): the contact record says the name its chat shows; +9 V2-850 (4.358): a person is found by every name his chats show (`directory.names`); +20 V2-850 (2.1010): a first name many share answers «which one», closest three (`contactos/lookup`); +44 V2-849 (4.356): the directory readers closest first, the window cached; +164 V2-849: the directory's levels, closest-first ladder and his answered «which one?» (`directory.py`), the reply's one reading of «number N» and who it reaches (`mensajeria`), aliases and relation (`contactos`); +2 V2-842 (music, 24a420ad5/4544306d9): one app with a desktop and a phone face — the card's layout read from its box; +2 V2-840 H5 (12.840): the criteria op hands a finished errand to the circuit; +301 V2-840 H4 (7.87): every row brings its picture — the door backfills a page's cover and copies every remote picture into the results folder, in the background, counted in the door event (`results/media.py`); +79 V2-838 (12.838): the sheet's door reads his standing exclusions and names the rule, `apply_rules` on write, an on-screen card's payload keys; +196 V2-837 G6/G10 (7.85/7.86): every navigation's outcome (`navegador/page_outcome.py`) and one door event per sheet push (`results/door_event.py`); +65 V2-835 T2 (12.837): the hunt's pool beside the list's selection (`widgets/results/pool.py`), `criteria.excluded` accumulated; +66 V2-835 T5: a login wait ends with its task, its tab or its time and gives the window back (owner_login._abandon_login), a fallen-back launch is labelled and blocked, a wall note knows its errand's owner; +61 V2-834 T37 (S1 audit H8): what a card shows him is in the brain's reading (the player's state, the picture in front) and served as read (widgets/reading.py, /context moved in with it); +24 V2-833 F0: every provider call reports what happened (`connectors/outcome.py`); +8 V2-831 audit A8 (4.322): a row with a link or a picture of its own is kept; refactor2710-01 +42 (payload_digest, sheet.rebuild); refactor2710-12 split and condensed; refactor2710-06: `agenda/notice.py`, the notice's consequence bounds read off its slots
}

#: A new file under `nucleo/` is born small. 300 lines, not the tree-wide 900 above: the refactor splits the brain
#: into doors and mechanisms, and a 400-line file there is a second concern waiting to be named. The files that were
#: already over it on 2026-10-27 are grandfathered BY NAME and the list only shrinks — when one drops under the
#: line, it leaves the list in the same commit.
_NUCLEO_NEW_FILE_MAX = 300
_NUCLEO_GRANDFATHERED: frozenset[str] = frozenset({
    "nucleo/circuit/later.py",   # 304 LOC: the scheduling door distinguishes a refused clock from an uncertain write.
    "nucleo/circuit/__init__.py",   # MOVED from nucleo/circuit.py (refactor2710-02 T-00)
    "nucleo/consent.py",
    "nucleo/dispatch/confirm.py",
    "nucleo/errands/__init__.py",
    "nucleo/errands/book.py",
    "nucleo/errands/watch.py",
    "nucleo/acts/data_ops.py",
    "nucleo/llm/fast_client.py",
    "nucleo/llm/provider_chain.py",
    "nucleo/input/segmenter.py",    # MOVED from nucleo/flash/segmenter.py (INI-078 F2 step 8, T1)
    "nucleo/routes/site_catalog.py",   # MOVED from nucleo/flash/site_catalog.py (INI-078 F2 step 8, T1)
    "nucleo/jev/__init__.py",
    "nucleo/memory_agent/gates.py",
    "nucleo/mesh_agents.py",
    "nucleo/runstate.py",
    "nucleo/sheets.py",
    "nucleo/circuit/spec.py",
    "nucleo/conversation_host/acts.py",   # 2026-11-22 C5 audit (operator rule: one piece, no file beside it): the canvas door holds its live-work guard and «close all» itself (319)
    "nucleo/circuit/ledger.py",
})

# +103 voice, +11 voice/engine/llm — 2026-11-18 V2-651 F1 (4.584), «Stick to my voice»: the enrolled voice's verdicts
# reach the voice process (`voice/voice_lock.py`, two data-channel topics in `agent_events`), `attention.utterance_onset`
# dates them, and the attention gate asks `voice_lock.admit` first. Written as an addendum, not in the rows above,
# because the public-repo gate refused re-adding those rows' older text (fold it in on the next edit of those rows).
_PACKAGE_CEILINGS["voice"] += 103
_PACKAGE_CEILINGS["voice/engine/llm"] += 11

# +65 voice, +18 server — 2026-11-18 V2-937 (3.240), the device controls mirror the devices: after an engine restart
# the STT input opened at the boot default before any screen had spoken for its mic (session af04be1f), so
# `voice/mic_input.py` keeps it closed until the voice holder declares its switch (a bounded grace for a client that
# never does, a change of hands undeclares), and the lock routes in `server/livekit_api.py` carry the switch.
_PACKAGE_CEILINGS["voice"] += 65
_PACKAGE_CEILINGS["server"] += 18

# +69 nucleo/pulse, +5 voice, +2 nucleo/turn — 2026-11-19, support fixes from the operator's sessions: a held loop
# names the code that held it (`loop_lag` samples the loop thread's stack while its heartbeat is overdue, the stall
# event carries `where`; eleven ~20 s stalls on an account Machine could not be traced); a proactive say whose voice
# closed while it waited is not spoken (`proactive._say_bounded`); a turn with no user text closes quietly
# (`pipeline_gate`). Written as an addendum, not in the rows above.
_PACKAGE_CEILINGS["nucleo/pulse"] += 69
_PACKAGE_CEILINGS["voice"] += 5
_PACKAGE_CEILINGS["nucleo/turn"] += 2
_PACKAGE_CEILINGS["nucleo/turn"] += 46   # 2026-11-19 support fix (3.243): the loop no longer held by a turn's reading — the directory's index memoised by its store's version, the brief's table reading each open card once (`turn/screen_read.py`), the widget folders scanned once per trust window
_PACKAGE_CEILINGS["widgets"] += 73   # same cause
# +5 connectors — 2026-11-19: the broker's 404 «no client for this family» is an answer (`empty`, held an hour), not
# an outage reported every minute (`oauth_broker._fetch`).
_PACKAGE_CEILINGS["connectors"] += 5
# +61 server — 2026-11-19: a fact the voice process asks twice is replayed once (`server/voice_child_once.py`, at the
# body's three doors): a batch answered late and asked again put his sentence and the reply twice on the wall.
_PACKAGE_CEILINGS["server"] += 61
# +40 nucleo/input, +4 server — 2026-11-19 INI-042 #37: a typed `LOG:` line is a note on the timeline, never a turn
# (`nucleo/input/support_note.py`, checked at the typed door).
_PACKAGE_CEILINGS["nucleo/input"] += 40
_PACKAGE_CEILINGS["server"] += 4
# +84 nucleo/input, +2 nucleo/turn — 2026-11-19 INI-042 #37: a note he SAYS for support is a note too — proposed by
# the sentence naming support, decided by the brief's `support_note` verdict, ended at the turn gate.
_PACKAGE_CEILINGS["nucleo/input"] += 84
_PACKAGE_CEILINGS["nucleo/turn"] += 2
_PACKAGE_CEILINGS["observability"] += 46   # 2026-11-19 V2-939: a session records who drove it (User-Agent, webdriver, harness tag) — `identity.py`, `flows.py`, `api.py`
_PACKAGE_CEILINGS["server"] += 1   # 2026-11-19 INI-042 #42: the voice child's once-only replay, one line its own raise missed

def _package_totals() -> dict[str, int]:
    from tests.infrastructure.import_graph import package_of, product_modules

    totals: dict[str, int] = {}
    for _name, (path, src) in product_modules().items():
        bucket = package_of(path)
        totals[bucket] = totals.get(bucket, 0) + src.count("\n") + 1
    return totals


#: The sum of every package. A package ceiling is set to what was measured only in the PR that MOVES code between
#: packages or introduces a declared mechanism, with the cause beside it — and with this total lower (refactor2710-01:
#: 178503 → 173251, with refactor2710-11 and -13 merged; → 172847 with -01 and -12; -02 and -03: → 171441; the rest of -02: → 171300; -02b: → 171265; -09: → 171151; refactor2710-07: → 170777). Since V2-831 a ceiling also moves for a declared new mechanism, to the
#: measured number with its cause beside it: an alarm that makes growth visible, not a goal to golf toward
#: (note `docs/architecture/zaelar-modularity` §8). A big growth asks for a split into cohesive files.
_TOTAL_MAX = 212060   # +270 2026-11-18 V2-935, live round: a held process told as not started and started on his word, the conversation as entry 0, completion lines only on attested acts; +201 2026-11-18 V2-934 (4.592): one directory whatever order the sources arrive in; +5 2026-11-18 (swallowed-failure ratchet): the bounded import's silent excepts now say what failed; +565 2026-11-18 V2-935: a running process never mutes the conversation, the still-working line, and leaving a group as a declared act with its circuit through both connectors; +365 2026-11-18 V2-936 (4.588): the messaging past and its media inside declared bounds, on-demand per conversation; +351 2026-11-18 V2-934 (4.586): one directory — every linked source feeds it, a said name is ranked with its confidence; +8 2026-11-18: the live voice follows the language that lands in the voice process; +81 2026-11-18 V2-934 (4.583): a widget's declared step at the engine's start, and the contacts card's look back run and written there; +782 2026-11-18 V2-934: one person is one row whatever the source (identity, fold and undo, the look back in the store's migration, pushed and daily refresh, the bridge learning the phone behind a linked id) and a report older than the act is no verdict; -285 2026-11-18: the benchmarks screen and the dead SettingsModal leave, the settings pages share one layout; -144 2026-11-18 dead code of the deleted flow router (thread events nobody emits, the flow door's disagreement counter); +3 2026-11-18 V2-931 (2.1800): the switchboard's judge names a `screen` kind — an order on his screen or an app is the assistant's, never a process's words; +34 2026-11-18 V2-931 (2.1809): his no or his stop takes back the draft the request wrote, with the act the card declares (`taken_back_by`); +306 2026-11-18 V2-931 (2.1809): whether a leaving act ASKS is read off the risk its event type declares (`workers/exit_risk.py`) — a group runs unasked and is told as a group, his answers on the row are read at the door, a landed act is final; +52 2026-11-18 (3.238): the live caption survives a stalled body (`body_link`, latest wins); +137 2026-11-18 V2-931 (2.1808): one live question per act and its record line; -595 2026-11-18 V2-931 PL-3 (step 2 of 2): the old flow router is deleted; +60 2026-11-18 V2-931: his go-ahead given with the order; +120 2026-11-18 V2-931: a yes said first, a send that owns its verdict, one greeting; +19 2026-11-18 V2-928 audit (2.1807): the face list passes the door only with the pack's names; +101 2026-11-18 V2-928 (2.1807, operator): the agent knows what its face just did and saw — `nucleo/self/face_recent.py` cleans the screen's gesture names and words them from the pack, one live line only while fresh; +132 2026-11-18 V2-931 PL-3 (step 1 of 2): the replacements of the old flow router, before its four files leave; +20 2026-11-18 V2-931 P5: a parked step is its process's question on the board; +29 2026-11-18 V2-931 P5: one act, one question (CRIT-C9 rewired, the offer no longer skips the money gate, two literals into the language table); +17 2026-11-18 V2-931: no draft of an unfinished sentence acts, and an earlier sentence is kept, never asked again; +214 2026-11-18 V2-933 (2.1806): lines worded by a model (`nucleo/wording.py`), one door for every stop and for parking a start question, and a sure order to build or change a card that starts unasked; +100 2026-11-17 V2-931 (2.1805): his stop read by the switchboard and a remark that commissions no card work; +272 2026-11-17 V2-931 polish (2.1803, 2.1804): a send has one voice — the receipt follower (request +158), the yes/no/fragment reading of a chunk (switchboard +60) and their wiring (cli +9, flash +16, pulse +9, workers +13, widgets +4); +13 2026-11-17 the V2-931 cleanup (switchboard +7, workers +7) and nucleo/self logging its failures (+3), net of small cuts; +307 2026-11-17 V2-932 (7.134, 2.1802): the agent knows itself — `nucleo/self` (286) and its wiring (acts +5, flash +9, server +2, voice +3, turn +1); -2102 2026-11-17 V2-931 (2.1800/2.1801): the switchboard routes his words and a send is one worker task — the send lanes, the exit-door slot readers and the answer binder are deleted; +68 2026-11-17 V2-930 (4.571): his voice's volume, the mic and one-way acts by voice (self_controls, the one-way tail, a stop's one-word declared remainder); +57 2026-11-17 V2-928 presence (measured at release v3.168): the face's settings row (`config/settings.py` presence keys, validated) and its voice controls (`nucleo/acts/self_controls.py`); +227 2026-11-17 V2-929 (2.1795, 3.236, 3.237): the default name «Johnny» as a per-language genome catalogue read by one door (`genome/persona.py`), its STT spellings as wake words, the first-run presentation said once (`packs/presentation.py`); +21 2026-11-17 video widget phone pass (4.565 batch): a results row carries the video's length and the card keeps his recent searches; +20 2026-11-17 demo sandbox S2 (4.220): results layout aliases for the act and its end state; +49 2026-11-17 INI-071 B3/B4 audit (2.1792, 2.1793): an empty delivery is read after the target's gap and only for a declared sheet of a worker that said it delivered (`surfaces.guessed`), the judge's «enough» stands, the sent text is named by its start; +36 2026-11-17 INI-071 B4 (2.1793): the words that left are his or said (`exit_slots.words_not_his`, `circuit._sent_fact`); +29 2026-11-17 INI-071 B3 (2.1792): an empty delivery is not met (`breadth.delivered_nothing`, read by `close`); +68 2026-11-17 E-04 audit (2.1788, 2.1790, 4.558): a refused write is never «part», only writes and declared rows are counted, a notice asks when its day or hour is not one, a card's `error` never reaches the mouth (-14); +249 2026-11-16 E-04 (2.1788-2.1790, 4.556-4.559): entries asked vs written, owed words, refusal without code words, the unheld typed line, a list born with its rows, a notice on the card's own day and hour; +62 (with its audit) 2026-11-16 V2-924 (4.553): the phone app's foreground is a gesture and its leave starts the short idle window; +51 2026-11-16 V2-923 (4.551): the plural pass of `widgets/runtime.identify`; +61 2026-11-16 V2-922 (2.1787, with its audit): his yes to the exit door's question is kept on the row, stamped with its payload, and a later call's value voids the commissioning order; +11 2026-11-16 V2-919 audit 2b (2.1786): one rule, read by an answer and by the answering turn's merge — a list the row holds is replaced by nothing (field_types.keeps); +4 2026-11-16 V2-919 audit (2.1785): an unread payload declaration fails toward asking; +3 2026-11-16 V2-919 audit 6 (2.1783): a field declared another kind asks by its label, the send's line is for a field of one value; +17 2026-11-16 V2-919 audit 5 (2.1782): a text for a list field is its one item (field_types.as_declared); +4 2026-11-16 V2-919 audit 4 (2.1784): an outbox row names its class when its order is not a message to a person; +5 2026-11-16 V2-919 audit 3 (2.1784): a WhatsApp group with no id back settles its order failed; +1 2026-11-16 V2-919 audit 2 (2.1786): «which channel?» is asked and answered under the channel slot's declared key; +5 2026-11-16 V2-919 audit 1 (2.1786): «which one?» is for a field of one person, and an answer never replaces a list that has people; +3 2026-11-16 V2-919 M2 (b): the exit door's two slots; +7 2026-11-16 V2-919 M3 (2.1784): an order a widget queues has a receipt; +48 2026-11-16 V2-919 M2 (2.1783): what a retained act lacks, by its declaration; +28 2026-11-16 V2-919 M1 (2.1782): one reader of a slot value by its declared kind; +24 2026-11-16 V2-911/915/916 gate (2.1770-2.1775): the dispatcher's trusted blocks, a rowless result, the original headlines and note restored; +3 2026-11-16 V2-911/915 audit 4 (2.1770/2.1774): the send row's block never cut, its command only declared fields; +5 2026-11-16 V2-915 audit 3 (2.1774): `field_types` absent rule; +27 2026-11-16 V2-911/912/915/916 audit 3 (2.1770-2.1775): one literal rule for `field=value`, null typed = absent, fit cuts only the new blocks; +5 2026-11-16 V2-911/916 audit 2 (2.1770/2.1775): the handoff's commands get the real interpreter; a failure with a report is told by its line; +12 2026-11-16 V2-916 audit 2 minors (2.1775): one notice per close, expired lines, bounded buffer, a raising resume note, a failed judge stays a failure; +33 2026-11-16 V2-911 audit 2 C (2.1770): the whole SENT brief fits by an explicit drop order, the act last (`first_act.fit`); +52 2026-11-16 V2-915 audit 2 B (2.1774): `widgets/field_types.py`; +27 2026-11-16 V2-915 audit 2 B (2.1774): typed one-command values (`field:=`), ambiguity refused; +23 2026-11-16 V2-912 audit 2 A (2.1771): the hold reads only a declared CAUSE (`missing`, `selector_missing`), his yes and a session close clear it; +2 2026-11-16 V2-910: voice_rooms says the two failures it used to swallow; +13 2026-11-16 V2-915 audit (2.1774): `cli/widget_fields.py` split from `cli/widget.py` (its file ceiling); +8 2026-11-16 V2-911..916 audit (2.1775): workers: his mid-task line is served once and never stale, the transcript keeps what did n; -13 2026-11-16 V2-911..916 audit (2.1775): memory: one outcome writer — a judge that raised still stamps its verdict, the dead resu; +4 2026-11-16 V2-911..916 audit (2.1774): workers: a one-command act never changes a value — text stays text, single quotes keep t; +15 2026-11-16 V2-911..916 audit (2.1771): workers: the missing-datum hold reads only a field the card declares, clears after his que; +74 2026-11-16 V2-911..916 audit (2.1770): workers: the handoff fits the live brief's ceiling, rides once, and goes only to the erran; +5 2026-11-16 V2-911..916 audit (2.1775): workers: a failed close is told exactly once, also across a conversation's rotation (2.177; +181 2026-11-16 V2-918 (4.550): the remote-browser seam — a consumer reaches a Chromium over CDP instead of launching one; +122 2026-11-16 V2-916 (2.1775): the row keeps its record; +303 2026-11-16 V2-910 (3.234/3.235): no voice room outlives a freeze (`voice_rooms`), a dead mic is taken again; +34 2026-11-16 V2-915 (2.1774): an act is one model turn; +49 2026-11-16 V2-914 (2.1773): a widget card on demand; +106 2026-11-16 V2-913 (2.1772): the state now in the worker's brief; +83 2026-11-16 V2-912 (2.1771): a missing datum stops the worker at one question; +109 2026-11-16 (2.1763): an optional worker rung, landed without its ceiling; +81 2026-11-16 V2-911 (2.1770): the handoff of the identified act to the worker (`prompts/first_act.py`); +4 2026-11-15 V2-909 (2.1761, 2.1631): a list recipient is his only when every member is; the one waiting row two readers name is bound; +18 2026-11-15 V2-909 F1 (2.1631): a turn whose words wait behind an act is not a silent one; +11 2026-11-15 V2-909 (2.1760): a name under an undeclared payload key is the reference (`payload_ref`); +20 2026-11-15 V2-909 (2.1759): the own-question seam and the manifest placeholders filled from the payload; +45 2026-11-15 V2-909: a sure order served on another card is said undone; an empty reply never reads as asking; +19 2026-11-15 V2-909: «nothing connected» is known once every link reported; a send on a down channel is refused; +5 2026-11-15 V2-909: the route of a turn counts a row opened at the close or a reply that asks; +30 2026-11-15 V2-909: a task's exit door asks a card act with the act's own question; +14 2026-11-15 V2-909: a polling connector's nap is the shared one, woken by a pending order while connected; +5 2026-11-15 (2.1757): a send task's exit door reads the row's own words, the recipient slot's source decides the question; +7 2026-11-15 (2.1756): a turn that holds its send task answers `HELD` at the close — no second row; +180 2026-11-15 V2-909 P7-P8: the programme walks a send as the owner of its row (stage off); +94 2026-11-15 V2-909 P6: the route of a turn recorded beside what it did (stage off); +181 2026-11-15 V2-909 P5: the programme's shadow on the send path (stage off) (see nucleo/play, nucleo/request, nucleo/turn); +389 2026-11-15 V2-909: the one programme of a declared action, built beside the existing path with its stages off (see nucleo/play, config); +77 2026-11-14 V2-866 wake audit (see a2a, server) and the logged exceptions of nucleo/flash and widgets; +113 2026-11-14 V2-866 wake admission (see a2a, server); +33 2026-11-14 V2-866 T583 + badge (6.13/4.549): the send door and the contact badge status; +548 2026-11-14 V2-866 F3 (6.13): the owner surfaces (cards, turn tools, manifest items, contact hook); +2599 2026-11-14 V2-866 (6.10-6.12): the a2a library (2368) and its engine door and seams; +15 2026-11-14 V2-907 A7 (4.536): a crowd of windows is cut, not refused; +25 2026-11-14 V2-907 A5 (4.545): the drift against the screen's own legacy report, with a cause, deduped; +6 2026-11-14 V2-907 A1 (4.546): a reloaded screen is unknown until restored; +77 2026-11-14 V2-907 T10 (4.545, shadow): the drift of the legacy canvas state from the screen's document is an event; +44 2026-11-14 V2-907 T5: every canvas order gets a seq and its target screens in the ledger; the server reads the event scope; +34 2026-11-14 V2-907 T4: the screen's report door (`POST /api/screen/report`), the doc's stored version, the `screen` event kind; +117 2026-11-14 V2-907 T3: the ledger of canvas orders and the screens' answers (`widgets/screen_orders.py`, shadow only); +46 2026-11-14 V2-907 T2: the screen-state stages, off until switched (`widgets/screen_switch.py`, `config/v2` `screen`); +185 2026-11-14 V2-907 T1: one screen document per dev, its writer and its readers (`widgets/screen_doc.py`, shadow only); +12 2026-11-14 demo sandbox b140 F2 (2.1748): `show {"goto": …}` no longer replaces the document over a sure `goto` verdict; +30 2026-11-14 audit of 072fc6da7 (3.233, 3.232): the ear keeps a heard commit on reopen, the closed switch licenses its turn per window (preemptive drafts), ⏻ swallows it, a late final glued to the interim is one sentence, the silence guard says once when LiveKit lacks it, a typed cut supersedes a reply still composing; +42 2026-11-14 class A widening (3.232): a turn never reads another turn's verdict — every by-trace verdict store registers on `trace.turn_scoped` and the admission starts its trace fresh (a prefired brief is re-stamped to it); the stop lane ends what every app DECLARES running (`state.report.<f>.stop`, validated) instead of fixed names; +69 2026-11-14 audit class C (3.233): closing the mic keeps what was heard — one ear door (`agent_events.set_ear`) for the session and the voice process commits the heard words on every closed state, clears the leftover on open and holds his silence while closed; the closed switch lets that one turn through; +123 2026-11-14 audit class A (3.232): stopping and closing by text always work — a typed line opens its own trace, the hard close crosses the door as `interrupt`, a typed hard interrupt cuts the speech sounding (both voice processes), a stop that cut our speech is the voice's, and a stop pauses every app that reports `playing` and declares `pause`; +8 2026-11-13 hbmesh find/serve accept --errand (one surface for the three verbs); +47 2026-11-13 demo sandbox b138 F1+F2 (2.1747, 4.533): a card being written is a fact for the turn's later passes; documento's goto finds a passage by its body and names where it landed; +9 2026-11-13 demo sandbox b137 B2 (2.109): a wallpaper search ranks desk-sized pictures by how much of his search the title carries before area (`image_turn._asked_words`); +50 2026-11-13 demo sandbox b137 B1/W1 (2.212, 3.230), operator-approved after compacting the new prose: a repair's empty picture-viewer show is its search (`repair_after_lookup.as_picture_search`); a place whose name begins with one he said where his phrase paused is his (`map/sheet._names_he_ended`); +13 2026-11-13 V2-903 phone UI audit B (2.1746, 2.911), operator-approved: a5 completed (a doubt beside a screen order is asked; one row never «which»), a bare close with no id is total only when the brief reads that no app is named (`card_verdict._names_nothing`); +20 2026-11-13 V2-903 phone UI audit (2.1745), operator-approved: the phone audit fixes — a full sheet out of sight is not «VACÍA», the front app off the cached memory block and the dossier, DELANTE instead of a full-screen toggle the deck lacks and its exit as a minimize, an old deck read as before, the focus counterweights kept; +14 2026-11-13 V2-903 a5 (2.1746): one waiting row is never asked «which task», a sure screen order is not its answer; +1 2026-11-13 V2-903 a4 (2.911): a whole-screen close is never an in-card act; +1 2026-11-13 V2-903 a2b (2.1745): the phone's home line read from the packs; +34 2026-11-13 V2-903 phone UI §5a (2.1745), operator-approved, after zero-cost offsets (one helper, the deck's two lines folded, a docstring line): the phone reports its front app and the brain reads it — server store, «that» never from the desktop geometry on a phone turn, the screen line and the brief's focus; +19 2026-11-13 V2-903 P2-7 (2.1744), operator-approved: an unread verdict is said once a minute per (key, type) and marks the engine row (`verdicts._unreadable`); +8 2026-11-13 V2-903 E3 (2.1742), operator-approved, after a −11 offset (`meeting_time.align_payload` folded into `at_composition`, its one caller): words held for a stop no door can run are said at the stream's end (`follow_up_pass.stop_may_run`), a routed send is a START, a row's refusal after its turn closed is said out of turn (`data_ops._mouth_closed`); +42 2026-11-13 demo b136 E2/U2 (4.531, 4.532): mail veto+open one resolver, page players refusal walk bounded per order; after the zero-cost offset, operator-approved; +17 2026-11-13 V2-898 (4.530): the activity app as a stable base app — sensor-start order, kind asked never defaulted, sparkline/7-day/summary data, the digest at rest; the growth the operator approved for #317 (2026-11-13), a ceiling #317 did not run; +12 2026-11-13 V2-884 players audit P2-5 (4.520): a start closes «not confirmed» at the ack window only if its screen said nothing since the order — one that speaks gets `INLINE_GRACE_S` (`reported.spoke_since`), no window raised; +18 2026-11-13 (8.27): the shared zaelar.db is put in WAL once at boot, before any writer thread (`workspace.db_wal`, called from `server/__main__`) — a new file switched by three openers at once failed at once; +32 2026-11-13 V2-896 re-audit P3 (3.231): the probe of a down titular bounded, an armed cooldown, the policy cached, the ear's order and per-session reset, no endpoint in a cause; +23 2026-11-13 V2-884 step-5 audit P2-5 (4.510): the state lines keep the app the turn is about — equal screens fold into one clause (`state_render.clause`), the apps the turn names lead, then the turn's screen (`lines(named)`, `selection` marks an open app the phrase names, `brief._named`); +32 2026-11-13 V2-884 players audit P2-1 (4.520): the mouth reads the same wait the row reads — a «met» on a card whose end state awaits the app's confirmation is `started`, the bare «done» over it says «asked» (`reply_receipts.unconfirmed`, `done_asked`); +31 2026-11-13 V2-896 P2-C (3.231): a titular mute MID-answer is said in shadow (`relay_bound._mid_answer`); +2 2026-11-13 V2-884 step-5 audit P2-4 (4.512): `static` only for an app that declares no actions (structural); +37 2026-11-13 V2-896 P2-A (3.231): the relay bound's watcher is fenced — a failure of its own (a renamed LiveKit field, a null declared bound) is said once (`relay_bound._off`) and stops watching, never takes the titular down nor breaks the session's handler; +2 2026-11-13 (live booking): the worker is taught to call the skill that does the errand by its id (`context._mesh_first_block`); +23 2026-11-13 V2-884 players audit P1: the music state line is painted only while the page plays (`surface_acts`, one rule with the card's mode) — beside Spotify on his device it said «!playing» or «unreported»; +20 2026-11-13 V2-884 C8 step 6 (4.523): `state` is required — the gate's sentence (`state_decl.MISSING`), the generator's contract bullet, an undeclared app named once at load (`runtime._undeclared`); +15 2026-11-13 V2-896 P3 (3.231): one door for both families' switch alerts (`relay.switched`) that says when nothing is left and when the titular cut a sentence it does not redo, an unknown metric label said once; +153 2026-11-13 V2-896 P1-4: the relay's bound on a hung provider (`speech/relay_bound.py`), shadow until measured; +29 2026-11-13 V2-884 step 5, found in passing (4.521): a number in the passage he names is its identity — `widgets/numbers_said.numbers_in` (digits, ordinal marks, the shared spoken-number table) read by documento's matcher; +6 2026-11-13 (3.73): the catalogue rung clears the commission BEFORE the card's act, so an act declared to need a worker keeps it (`card_commission.before_worker`: «Done.» ran nothing); +5 2026-11-13 V2-884 C8 step 5 (4.512): a static face declares it with its reason (`{"static": why}`, checked in `state_decl`); +2 2026-11-13 V2-884 step-3 audit P3: two «computer»s mark the one he speaks from (`(here)`, `state_render.clause`); +8 2026-11-13 V2-884 step-4 audit P2-4 (4.509): a host fact is the host's at every door — the body names it and the door refuses it unnamed or forgotten by the card, `state.served` carries every declared one, the shells hand data to the reporter through one line (`refreshed`); +113 2026-11-13 V2-884 1b-rest (4.411, 4.520): an act's end state reads what the app's surface REPORTS — its own module (`nucleo/circuit/reported.py`: known / pending / no_ack, the base of `changed`, the spec's `awaiting` mark), the pulse settling `unverifiable/no_ack`, a correction the app's late tell already said not said twice (YouTube's `player_state` and its store fields retired: −22); +8 2026-11-13 V2-884 step-3 audit P2-1 (4.511): asking whether an instance exists never creates it — `store.has_state` only looks, read by the data route, the state door and the facts reader; +28 2026-11-13 (3.178/3.193/3.194, floor-by-pieces audit): the worker floor from the declared pieces, the host-stall hold and one pressure band for the ladder and the watchdog; +27 2026-11-13 V2-896 P1-2: every caught exception names the switch, one episode per cause; +6 2026-11-13 V2-884 step-4 audit P1-2 (4.509): the page's site is its hostname through `urlsplit`, http(s) only — no credentials, query, fragment or port reach the state line (`navegador.domain`); +16 2026-11-13 V2-884 step-3 audit P1-1 (4.510): a state line keeps the field that says WHICH — a text value is shortened inside its quotes before any field is dropped, the turn's screen takes what it needs first, surfaces away from rest and most recent are the ones shown (`state_render._fit`/`clause`/`read`); +10 2026-11-13 V2-896 P1-3: the down voice is probed when each stream ends; +22 widgets / +26 total 2026-11-13 V2-884 step 4 (navegador, 4.509): a page's site and title are the HOST's facts (`by: "host"`, checked in `state_decl`), the browser's data carries them (`_host`, its `domain` shared with `card_face`), and a task tab the app holds outside the store is still its own (`instance_exists`, asked by the state door); +110 2026-11-13 V2-896 (3.231): the voice stand-in is attributed and billed to who served (`speech/relay.py`: the last error of each provider rides the switch alert, a metric is billed by its plugin label), STT `active_provider()`, and an unused relay holds no audio back (`tts._PassThrough`); +10 2026-11-13 V2-884 step 3 (agenda, 4.505): a report field may follow SEVERAL order keys (`state_decl.follows_all`, read by `state_render`) — one face of a shared data app is moved by more than one order (the agenda's day and tasks pushes); +5 2026-11-13 V2-884 1b audit: a forgotten field is said apart from the patch (`forget`), so the new player's first value never hides it; +29 2026-11-13 V2-884 1b audit (4.504): his hand is SAID (the player had the focus) and only it adopts; a drag adopts where it stops (`hand`); a rebuilt player, any command or a forgotten field starts the agreement over; a replaced player's queued message dropped; +92 2026-11-13 V2-884 1b (4.504): his hand on the player is adopted by the state door — the per-mount settlement (`widgets/state_adopt.py`: agreed → contrary on the current revision only), the adoption through the card funnel as his, YouTube's `player_adopt` replacing `player_audio`; +149 2026-11-13 V2-884 step 0 audit fixes (4.501): the budget per app and in all (`state_render.lines`), an instance the store holds, replaced mounts refused, marks apart from values, a close forgets, the ledger seeded before the first save, names checked in the declaration; +509 2026-11-13 V2-884 step 0 (4.501): an app's state is what its surface REPORTS — the door `POST /widgets/{id}/state`, the store per mount and the order ledger (`widgets/state.py`), the declaration (`state_decl.py`), the one reader and clause (`state_render.py`), the move listener and `playing_on` (`voice/screens.py`), `canvas_api.open_on`; +2 2026-11-13 demo C2 (2.1741): a sure verdict's lens that answers beats the model's lens that answers nothing (`card.vetoes`); +7 2026-11-13 V2-880 (4.401): a files call may name its place — served there this once, his choice kept; +26 2026-11-13 V2-880 (4.400): a row Google refused while connected is offered again on each sync pass (`gcal._push`/`repush`); +2 of the total: flash's fallback lines read the base pack (3.187); +3 2026-11-13 (3.230): his words are noted when his turn is born, for the doors of that turn; +93 2026-11-13 V2-886 D1 (2.1740): a clarification ends with its conversation — moved on, by id, or expired by the pulse (`request/clarify_end.py`, one `ask_closed` event); +245 2026-11-13 V2-893 L3+L4 RESTORED (2.1738, 2.1739) — reverted by a165c08f4 and 30f211b4b, put back whole; +1 2026-11-13 V2-877 #10 (4.500): an app's answers through `widgets/say.py` (the rest of the widgets package's +31 fit the headroom the total had); +3 2026-11-13 V2-880 (5.72): a provider he NAMED whose app is not with the asking screen plays here and the reply says so; +4 2026-11-13 V2-880 (4.410): a failed navigation is an outcome — it moves `rev` and lands in `failed`, never in `error` (the reader's «cannot read this card»); +3 2026-11-13 V2-880 (4.402): his contacts sync stamps `sync.lastManual`, its end state (the hourly pass moves `last` too); +18 2026-11-13 V2-880 (5.76): the messages card's answers read the UI pack through one door (`mensajeria/words.py`) instead of Spanish literals; +24 2026-11-13 V2-882 (4.497): the aggregate of the widgets package's +23 / client_files +1 above (the house bar's gate and the shared toolbar module), no other growth; +3 2026-11-13 V2-895 (3.223): a handed-back http link is offered in its https form, never dropped nor followed in clear; +928 2026-11-13 V2-895 (3.220-3.223, approved up to +1019; after two Fable audits, one question path, `mesh_skills`/`mesh_relay` folded, the send through `mesh_agents.ask`): a conversation with a network agent — one declared skill and its price (`mesh_call`), the agent's questions to the operator and his answers back (`mesh_dialog`, the class), a job owned by a row (`mesh_jobs`), a step it hands back done once and reported (`mesh_handoff`), the bridge's `call/report` (`cli/mesh_converse`); +83 2026-11-12 A6 (2.1731): `send_task_anchor.py` born — one row per intention for the turn's questions too; +178 2026-11-12 A5 (2.1730): `inline_answer.py` split out of `inline_ask.py`; `answered_offer.py` born — our question about an act of a card is a row, his answer runs the act on it; +13 2026-11-12 A7 (3.51): the lead-in cover knows the channel (`filler_audio.arm(typed=…)`) and «smart» is silent on `social` (`style_policy._SMART_SILENT`); +213 2026-11-12 A7 (2.1734, 3.206): the first turn is one system note (`turn/kickoff.py`, the i18n note read by catalog at the gate, the window and the ledger), the introduction phase reads the turn (`packs/introduction_block.py` split out: the kickoff opens its block with the name-and-voice offer, his answer to our question leaves the unknowns), the watcher always armed, the close on two facts (`intro_offer_told`), `answer_frame.answers_ours` the one answer rule; +35 2026-11-12: the observability PII shapes (2.1733) landed beside A2 — the two causes are the two lines after this one; +207 2026-11-12 A2 (2.1729): `order_unserved.py` born — the order the brief identified opens its row when the model served it with another tool; +368 2026-11-12 E0 (3.201–3.205): the body measures its own loop and names the host — `loop_lag.py` born, honest attribution in the stream/circuit/verdict, the voice process retries once and paces, the merges give way, twin notices ring once; +153 2026-11-12 (2.1727): a correction onto the other row is ONE unit — the corrected act recorded at the door, its door question `correction_kind`, the completion from the card's end state (`correction_undo.complete`, `agenda.correction_owed`); +409 2026-11-12 (2.1724-2.1726): the multi-turn bench's three defects — a send reaches whom he named or asks one «which?» (`send_task_who`), two rows of one title on one day (`currentTime`, `edit.which/unchanged/undo_of`) and a correction onto another row undoes the first, once, through the door (`acts/correction_undo`); the whisperer's name sets as declared data; +3 2026-11-12 (2.1721): the whisperer's default mode follows the deployment (off on a hosted deployment: a shadow call costs a model call and serves nobody yet); +612 V2-889 F2 SHADOW (2.1721, 2.1191): the whisperer between turns — `turn/whisper/` (a deterministic gate over the turn's paid verdicts, a typed slot with no instruction field, a bounded renderer wired nowhere, the off-loop run with stale key/TTL/one in flight), `turn.closed` at the close, the thread decisions kept per trace; +46 2026-11-12 (3.198, 3.200): the dead-voice clock from the first unanswered ask, the TTS prewarm on the session's loop (packages below, each with its cause); +2465 V2-891 (3.190-3.194): the voice in its OWN process, its seam to the body, budgets/priorities per deployment and the shed ladder (packages below, each with its cause); +210 2026-11-12 V2-887 step 8 (3.196/3.197): a question only one door reads is asked AT that door into the turn's brief — `turn/brief_doors.py` (the door table, its own-thread trip merged into the handle, the bounded off-loop waits); +122 V2-889 row 10 (3.189): the ear and the voice each have a REMOTE stand-in (OpenAI) — `stt/__init__` builds the failover adapter and says every switch, `stt/openai_stt.py`, `tts/openai_tts.py`, the stand-in voice keeps his gender; +218 V2-890 F1 (4.493): the activity card's data.py; +5 V2-890 (4.491): the device bridge — its contract bullet and gate pattern in widgets/, its node in the test map; +102 V2-889 F1 (2.889): the cached prefix does not move — the widget catalogue is a fixed shelf and this turn's cards are state (`brief.for_prompt_split`), the state is its own system message (`builder.split_state`), always-offered tools first; +72 V2-888 (3.188): a pause that was a start is not a turn — his resumed voice supersedes a reply (`typed.resumed_since`), the close keeps a superseded reply out of the window (`turn/resume_cut.py`); +41 flow initiator 2026-11-11 (7.7): every flow declares who started it (user/system) at birth and the pulse beat joins no flow; +139 2026-11-11 (2.1710/2.1711/2.1712/4.490): transport billed on the voice room's connected time, client state reports are not activity, an open session is not an active one; +149 2026-11-11 (2.1707): cluster attention flags and their one door; +9 2026-11-11 the infra ratchets paid back (act ids as an Enum, a tie helper moved to `directory.one_per_spelling`, the send start line in one helper); +77 V2-887 (2.1705/2.1706): VAD inline, voice-thread QoS, the watchdog names the machine apart from the engine once per window; the sleeping veil and voice-by-voice (2026-11-11); +81 2026-11-11 (4.487): his own 🔊/⏻ by voice — one `controls` act (`acts/self_controls.py`) for the action map's seeds and the model's `agent_controls`, the tool's catalogue entry, the door and its arms; +37 V2-887 (2.1704, 2.1701): a home card act runs under a sure escalate (`route_by_verdict.stays_home`); a card ref tie counts one thing once (`refs._one_per_spelling`); +10 V2-887 (2.1703): a send the model called in silence is said as a start and named as the act; +9 V2-887 steps 2–9 net (rewriters removed −231; sources line, one row per intent, one person once, sync running); +48 V2-887 step 1 (2.1698): what observability keeps stays readable — tags, tokens, turn record;  +273 2026-11-11 V2-877 #2 (2.1688/2.1689): one question is one ask (a confirmed errand never asked twice, the bind door reads the answer door's refusal, the notice settles) and a shutdown is not a cancellation (the row waits on its worker, the build and its journal kept); +129 2026-11-11 V2-879 O1+O2 (4.482/4.483): `turn/card_act.py` + the `card` route; the ended pool bound to the conversation with a declared grace per end; +204 2026-11-11 V2-878 §5 SHADOW (2.1679/2.1686/2.1687): the screen↔errand arbiter and the deferred choice (`turn/pick_pending.py`) emitted through `thread_event`, nothing he hears or sees changes; +188 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +98 2026-11-11 V2-879 (4.472–4.474): the empty-act funnel and the named card's slot line; +5 2026-11-11: three new excepts say what failed (brief, map, search) and the log masker drops its own; +45 2026-11-11 INI-063 D13 (7.131): the log masker; +453 2026-11-11 V2-878 §1/§2/§4 (the card on the row, one menu, one wait) and V2-877 #9/#12 (`results/category_gate.py`, the search card's own state); +71 2026-11-11 V2-877 #6 (4.471): a video whose owner refuses the embed is never offered — `widgets/youtube/embed_check.py` asks oEmbed for the search hits (fail-open) and feeds the player's blocklist; +14 2026-11-10 V2-875: the location lookups report through the outside-call door and the tagging keeps declared columns whole; +409 2026-11-10 V2-875: permissions the person flips — location into the state (nucleo/where.py, server/device_api.py), the privacy switches (config/privacy.py), what of the events is stored and tagged (observability/persist.py, pii.py, the bus log gate); +100 2026-11-10 V2-869 §5 (7.129): causes by package above; +68 2026-11-10 V2-869 §5 (7.127): causes by package above; +6 2026-11-10 V2-870: the `consent` section of config/v2 — the person's yes to the AI services, asked by the native app before its first turn (App Review 5.1.2(i)); +10 2026-11-10 V2-874 (2.1669): the launch's event says what happened, a join is not an escalation (`pipeline_errands.launch_label`); +4 2026-11-10 V2-874 (2.1668): that held turn says it is still on it, whatever his words share with the errand's title (`mute_backstop(reached_worker=)`); +7 2026-11-10 V2-874 (2.1668): a held turn that reached a live worker is never mute — `wait_lines.owes_a_line`, read by the close's mute backstop; +1 2026-11-10 V2-874 (2.1668): the Hold releases nothing on the stream's closing empty piece (`follow_up_pass.Hold.say`); +20 2026-11-10 V2-874 (2.1667): a live errand carries what he asked — his commissioning sentence on its line in the running-errands block (`live_tasks.asked_line`, bounded by ASKED_MAX), `heard` on `pending_summaries`; +183 2026-11-10 V2-874 (3.186): who wins the commission, in shadow — causes by package above; +24 2026-11-10 V2-873 (3.185): a room only for a registered worker — causes by package above; +43 2026-11-10 V2-873 (4.440/4.411/2.1659/2.1661): causes by package above; +129 2026-11-10 V2-873 (4.440/2.1659/2.884/4.218/2.126): causes by package above; -4 2026-11-10: the agenda mirror's English fallback went (widgets); +1026 2026-11-10 V2-872 F1+F2 (#265-#268): causes by package above — suspend instead of exit and the resume read from the clocks (the idle stop split into its decision and `suspend.py`), presence = connection, one wake instant with deadlines and listeners, overdue jobs out of the report, the email cursor and dedupe before the model, delivery once across processes, the series roll at ring time; the waits split out of the ledger; +2 2026-11-10 V2-872 (edge wake gate): the stream's `wake=1` counted as input (server); +110 2026-11-10 V2-872 W3 (a cheap boot): causes by package above; +85 2026-11-10 V2-872 W1: presence and sleep (idle_stop, screens, the hello); +154 V2-872 W2 2026-11-10: a starved CPU is not a dead worker (causes by package above); +971 V2-836 (7.121-7.125, 4.431, 4.432): the egress tunnel — causes by package above; +359 measured on main before it (V2-575 P3 relay, desktop shell); +1066 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — causes by package above; +66 V2-867 F0+F1 (2026-11-09): the envelope's wait says its true reason, a shed by source released on recovery, admission by measured room one worker at a time; +203 V2-865 second cut (2.1646-2.1649): the live chain, the answer over the echo, his words first, the order after a recall; +249 V2-865 (2.1641-2.1645): the day's episodes in the state, recall's conversation lane, relevance over recency, the kickoff stamp; +139 V2-864 (2.1640): a cover that sounded is never heard twice — the reply's echo of it is cut (`voice/engine/speech/echo_cut.py`); +309 V2-863 (2.1636-2.1639): Flux as the ear (eager end of turn, `stt` turn detection), the brief fired on the preflight, the cover decided before the model, the preemptive tap;  +287 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — `nucleo/chat_refs.py` + its hooks; +1341 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet (`circuit._next_step`), the source can be named; music here/outbox/writes log/set_seq/rev/fetched_at; the typed-line outbox and continuity; a start replaces the one before it); +281 2026-11-08 V2-861 (5.72): a music request plays on the first try — two players, the kind he names, the card searches in the open and names its candidates; +12 2026-11-08 V2-860 (3.173): a failed whole is worded with WHAT was found and WHERE (`music_outcome._found_as`: the act's kind and provider); +4 2026-11-08 V2-860 T4.1 (5.71, 3.173): a whole that could not sound is worded from what was found and why — `music_outcome` offers `open_app` for `needs_app` and names the found object; +17 2026-11-08 V2-860 F3 (2.1634): the worker's level 1 opens with our `search` family (the players are cards), the network is asked first only for what none of ours covers, each card's mission on level 2 (`prompts/catalog.py`, `context._mesh_first_block`); +370 2026-11-08 V2-860 F2 (3.177, 5.71, 2.1633): what can be PLAYED is one door — `search/media.py` ranks his words against every kind's NAME, the music connector plays the whole it names by its uri or says `needs_app` (`play_whole`), the card's search and tap share it, Spotify knows podcasts and marks episodes, a refused card action hands back its declared payload; +37 2026-11-08 V2-860 T1.1 (2.1632): a call to one of our players is not swallowed by a sure escalate — `is_player` reads `acts/media.CARD_OF_TOOL`, the gate lets it through and marks the brief, the Hold says its words; +7 2026-11-07: a catalogue-named card held to the named end state; +19 2026-11-07 (2.1373): a sure «no canvas verb» outranks the word show guard; +282 2026-11-07 (2.1372): every event names its architecture piece — `observability/pieces.py` resolves the emitting module against the map's paths + emitters; +310 2026-11-07 (V2-858 T547/T549): the commitment net files a dated request only when the heart missed it, and the concept hubs fold into one per meaning; +203 2026-11-07 (2.1370): the task row's state as it moves, on the timeline — `task_progress` from every door that moves a row, a delta named by its writer, a snapshot with its harness at birth/open (`circuit/progress.py`); +84 2026-11-06 (4.392): an appointment's notice follows its row — the Google tick fetches without the lock and merges under it (`service.fetch`/`merge`), the asked notice rings on the row written (`_row`), the tick sweeps notices no row carries (`reminders.drop_orphans`); +451 capture gaps 2026-11-06 (5.70, 7.92-7.95): connector, pulse, model_call, mesh and gateway rows on the timeline, the worker search evidence and the provider as a field; +31 2026-11-06 (2.1359): the brief shows the shape the end state takes and what its card declares; +137 (2.1631): a claimed act nobody ran is said undone — the model's calls beside what the turn's doors ran reach `reply.after_acts` as an `unmet` verdict (`nucleo/turn/unserved`, one door, no model after the stream); +20 2026-11-06 (2.1628): the empty-turn completion compares the question reading with the action's, the video card's queue steps declare the item change they attest, the card door reads a producer's own output control off its declared effects; +37 audit 2026-11-06 H1-H3: one reader of his answer to a durable question (yes / no / neither — a no ends a task only when read as a no), Kokoro speaks where it can sound, a missing stand-in is said at boot; +3 V2-856: Kokoro refuses to build where it cannot sound (the TTS stand-in is never mute); +36 V2-857: his no is never retried; +49 V2-857 review: the parked errand's declared answers (+7), the leaving-call arbitration (+18), the non-blocking identity question (+17), the arbiter event module header (+7); +40 V2-857 phase 8 (2.1620/2.1621): the login fallback asks the brief (`nucleo/request/login.py`, a declared question paid every turn) instead of a regex; the stop fallbacks over his words went (`_says_stop`, the settle grammar) and each stop event says what it read (`stop.reading`); +143 V2-857 phase 5 second slice (2.1619): one question per declared slot of a leaving act (`nucleo/workers/exit_slots.py`); -25 V2-857 phase 8 (2.1618): the close's word backstop for an unescalated order went — an errand is opened by the model's call or the brief's sure escalate; +175 V2-857 phase 7: the stream's bounded playbook (`nucleo/events/stream_reply.py`) and the playbook choice in `stream._launch`; +13 V2-857 phase 6: the autoresponder reads the one act door per person; +88 V2-857 phase 3: card gestures and cluster acts wait on a row; +57 2026-11-06 (2.1358): the deliverable sheet declares what an end state reads — the refusal says what the card declares, an instance resolves to its card, the help names runnable modules; +65 V2-857 phase 5 (2.1615): every leaving act through one declared exit door; +17 V2-857 phase 4 (2.1614): consent at the exit, never at an errand's birth from words; +136 V2-857 phase 3 (2.1613): the card's irreversible act is a durable question on its row, two declared answers, one act per answer; +114 V2-857 phase 2 (2.1612): the `subject:` rung of the rules cascade and the doors that pass the person; +189 V2-857 phase 1 (2.1610/2.1611): one vocabulary of events (`nucleo/events/vocabulary`), its readers derived, one `consent` event per act decision; +149 V2-857 P0-1..P0-4: one durable question for parked errands and task matters, one grant vocabulary, one answer per arriving message; +62 V2-852: the turn's reading rides with its task, script-aware sentences (H13), the Flash send rails removed; +8 V2-852: checkpoint 1 read from the task's row and spec, the stand-in's copy gone; +7 V2-852: the yes after the worker ended reads checkpoint 1 from the row (`worker_api_answer._record_for`); +194 2026-11-05 V2-852 audit: routed sends kept, his order over a held row at the worker door, the exit door before every question and on the yes, `read_widget` tool split; +224 2026-11-05: V2-852 M1-M4 (the confirm gate reads the act, a leaving act is a task, a rule said once) and the demo sandbox/identity commits (761b26333, e4a30a787) — causes by package above; +701 V2-854 F4/F5: the doors (T21 portal refusal, alias overlay, WhatsApp retry-once and real cause, acts_asked, the bound answer) and the contacts card's groups — causes beside each package; +1119 V2-854 F0-F3: groups as rows, the one-ranking resolver, contacts in memory (causes beside each package); +403 V2-852 integration (ab, d, ef, c, the Architect's seams): the packages' causes beside each; +1 V2-852 I1 (2.1356): a worker named by its row from birth; +3 V2-852 T15 (3.160): the self watchdog's episode is a band, and the band never restarts the engine; +4 V2-852 T11 seam (2.1355): `task.ended` on the bus; +124 V2-852 T11 (2.1450): one card per task — `acts/card_owner.py`: a task is named by its row, a live task's card is refused to another, an ended one's is taken over, a cancelled task's empty card closes with it; +10 V2-852 T10 (2.1351): `spec.presence_only` at the three births of a row's end state; +19 V2-851 last round: a worker's read of a card that holds his correspondence marks its session's taint (`worker_api_exec._stranger_text`, battery C9); -31 V2-851 last round (own_question, reach_gap, the naming copy and an alias went; the waiting rows moved to the live state); -194 V2-851 trim A (nucleo/request -147, nucleo/events -47: dead mechanisms and one-caller helpers); V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); +619 V2-851 F4 (2.1170-2.1173): events through the one router, rules as subscriptions, the stream worker, task matters to their task (nucleo/events, rules/subscriptions, turn/flow_events) less request/kind.py's regexes; +304 V2-851 F3 (2.1150/2.1151): the worker's isolated config home, its playbook and the two-layer catalogue (the composer itself shrank: the prompts are composed from i18n headlines, the long blocks moved into families); +398 V2-851 F1e (2.1110/2.1111): one asker for the worker and the inline door, the inline row that waits and resumes, the died worker that leaves its place; +732 V2-851 F2b (2.1090-2.1097): the worker's hands and trust boundary — per-session taint, the exit gate, his rules as data, task files/verify, one event per act; V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); -616 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); -386 V2-851 F2 (2.1008/2.160): the refusal correction went — corrected_retry, call_for_refusal, refusal_redirect, parked_refusal, the 🔔 and the note; a refusal is the turn's mouth's one line (card copy in the other language → the generic line), a late one said once out of turn; +67 V2-851 F2 (2.1070/2.1071): one out-of-turn mouth — every line out of a turn through notices.notify with its task_id or notice key (pulse relays, circuit, list report, browser sign-in, op receipts, late reports, widget builds, Architect), shown on the screen he is at, the devices split out (notice_devices.py); -670 V2-851 F1 (2.1050): the honest line, promise_send/errand/backstop and what only they read went; +33 V2-851 F1a (2.1015): a wait for his answer ends at his rule — answer_wait_days (genesis default 7, global row), the pulse settles it cancelled past it and says one line; +70 V2-851 F1a (2.1014): a task that waits is state on its row — ledger.waiting/resumed with what for, since when and the question, the pulse beat writes it, the sweep and a restart keep it waiting; +37 V2-851 F1a (7.91/2.1013): circuit.settle is the one writer of a row's ending — state as well as verdict, the task_state event naming the writer, the ledger/list/mirror writers routed through it; +30 V2-851 F1a (2.1012): a task row carries its wait and its trace — the wait columns, the trace an upsert never blanks, an inline row joined to its turn; +17 V2-850 (2.1008/4.358): a send whose echo lands after the turn is said sent (`circuit.SENT`); the people block names what his chats call a person; +3 V2-850 (2.1010): the which-question he hears names the closest ones (`say_args`); +5 V2-850 (4.358): a contact is named by every name its chats show (record, recipient check); +44 V2-850 (2.1010/4.358): our own «which one?» is a question and his answer is kept (`message.asked_which`); a chat linked by its phone, found by every name it shows (`directory.names`); +98 V2-850 (2.1010/4.358): his word for a recipient, the WhatsApp chat book as people, «which Raquel» answered; +60 V2-846 F6 (12.849): a worker reaches the web only through our two doors — the page-read bridge, `untrusted.fence_tree` (one label for a stranger's JSON answer), the bridge narration; +47 V2-849 (4.356): what the brain reads of the directory comes closest first (people_named by level and his words, the digest's counts, ref_index ordered), the activity window read at most every few seconds; +340 V2-849 (4.353-4.355, 2.1009): who a message reaches and who a name is — a reply to a list number names its person through the card (`recipients_of`), one reading of «he named this recipient», a feed is not a conversation at the ingest door, contacts linked by proof and close by traffic both ways, the directory's levels and closest-first ladder, his answer to «which one?» kept as the person's alias or relation; +119 V2-847 (2.1008): an act that leaves the machine is done only when its echo lands — the `added` clause and its birth baselines (`circuit/baseline.py`, `_snapshot` MOVED in from spec.py), the unconfirmed-send ending of the pulse, `effects.leaves`/`unattestable`, `op_receipt.queued_send`, the three connector notes replaced by the reason they are gone; +302 V2-846 F5 (12.848): a page whose ads live only in its markup — `scrape/dom.py` (a DOM on the stdlib parser, the one selector syntax kept as data) and `scrape/markup.py` (the repeated cards, fields by shape, the amount its currency touches), and the model reading the page text once per read as the last rung; +14 V2-846 (12.845): a read in flight marks the engine's activity clock (an idle stop never cuts it); +12 V2-846: scrape's failures say what failed (an unread script is counted, an unreadable map store is logged); +36 V2-846 (12.845/12.846): candidate pages read at once with the deadline, the rung with more valid records wins, composed titles, the provider's retry and an encoded url; +564 V2-846 F1/F2 (12.845-12.847): reading a page has one door — `scrape/` (fetch ladder, the script-state finder by value shape, the site field map kept as data, one validator, its HTTP face); `extract.py`, `walls.py` and the Bright Data client MOVED in from search/ and widgets/; +9 V2-782 (12.841): every paid search index a family mediated egress carries, its key stood in for (`nucleo/energy/egress.py`, `keys.py`); +72 V2-782 (12.5): one provider table for web search, Tavily a declared provider with its score floor (`search/providers/tavily.py`); +24/+25 V2-845 (7.89): a write a veto kept unrun is no act — `promise_kept.write_kept_unrun`, read by the promise door, `landed` and the turn end; +88 V2-844 F2 audit fixes (2.1005/2.1007): a turn's cut and discard marks (`turn/turn_marks.py`), the whole request only for a cut turn's tail, list parts by identity, conversation only when no flow claims chat, the judge decides a fold into a parked or finished errand; +284 V2-844 F2 (2.1005/2.1006): one door routes every request — `flow_of.route` (conversation, list, join outcomes, begun beside the model call) and its consequence at the portal (`turn/flow_door.py`), the dedup a backstop that warns, the worker's `not_mine`; +118 V2-844 F1a (2.1004): an errand is born in its turn with his whole request — the birth door (`acts/errand_birth.py`), its row born/forgotten/closed (`circuit/ledger.py`), the dispatcher forgetting a folded birth; +299 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`); +64 V2-843 (2.1002): a covered request lands in its errand's sheet, a new hunt's sheet is its reserved errand id, a parked errand takes the words and relaunches nothing, a folded launch gives its sheet to the parked errand or closes it (the rest of its +90 rides inside the slack main left); +449 V2-840 (12.840): breadth judged against the brief's own target, market and sources to discovery, a correction reopens a finished errand; +459 V2-840 H4 (7.87/7.88): every row brings its picture (`widgets/results/media.py`) through one guarded fetch for open-web URLs (`search/public_fetch.py`); +140 V2-838 (12.838): a standing exclusion reaches every sheet (rules row + the door's read + the on-screen payload keys); +223 V2-837 G6/G10 (7.85/7.86): navigation outcome and the sheet door's event, failures said; +362 V2-837 (7.82-7.84): every event says what ran it — one stamp at the gate, one usage shape for every model call, cause/pressure/brief on the record; +53 V2-839 (5.65): a phone with its own Spotify app plays there, else the page and the connector says the app is missing; +124 V2-835 T4 (2.1001): a relaunch keeps its commission's end state (`nucleo/circuit/continuation.py`); +V2-835 T1/N1/T2 (12.835-12.837): exclusions declared, a link is an item, the pool beside the selection (`widgets/results/pool.py`); +197 V2-835 T5 (4.350-4.352): «can a window reach him» asks whether a graphical server answers (nucleo/browser_window, X/Wayland/CGSession/session probes) and the login wait has an end (+66 in widgets above); +1 V2-834 T48: the report-question hold back at the licence, its measurement beside it; +3 V2-834 T45/T46 (S1 audit H13/H18/H7): plain imports for the series' inline __import__ calls; a meeting's bookkeeping read from its manifest; +3 V2-834 T40 (S1 audit H11): the stop's early verdict, its price declared; +23 V2-834 T39 (S1 audit H10): what the turn did is what landed (post_stream_acts._landed); +4 V2-834 T38 (S1 audit H9): the report-question hold reads the operator's threshold, its prose with it; +70 V2-834 T37 (S1 audit H8): what a card shows him is in the brain's reading (the player's state, the picture in front) and served as read (widgets/reading.py, /context moved in with it); +16 V2-834 T36: a meeting is answered as seen (agenda/details.as_seen); +11 V2-834 T35 (2.405): the connectors backstop goes through the one show_panel door, its prose with it; +184 V2-834 S1 (T05-T30): the series' mechanisms (a view's selector, an exact key in his words, an object already named, a searched reply's source, the connectors surface, what the turn did, live work that covers its order, an unspoken refusal, his line before) were paid for by trimming the prose beside them; S1 audit H3 put the prose back (modularity §8: split, never trim) and reply.py split by concern into reply_news; +334 V2-833 F7/F8 (3.175): an unreadable sentence is a STATE of the turn — the `readable` question in the brief, the hold of the reflex words (`follow_up_pass.Hold`), the deliberate pass behind one door (`nucleo/flash/unclear_turn.py`), the model's own call; +20 V2-833 F4 (3.174): the music event moves into the one door that plays, so every route is observed; +5 V2-833 F4a (2.816): the jev key file has one parser, the sandbox lends it from the main checkout; +11 V2-833 F0 fix: a report never breaks the call it describes; +89 V2-833 F3 (3.173): a failed music act is worded from its facts (`nucleo/flash/music_outcome.py`), the lookup's outcome travels; +18 V2-833 F2 (5.65): a song sounds where he asked; a connected catalogue identifies it; +55 V2-833 F1 (3.172): a video lookup is a search — `search/video.py`, two declared providers, their probes (the private scrapes in widgets/connectors went); +151 V2-833 F0: every provider call reports what happened (`connectors/outcome.py`); +20 V2-831 T-02c (3.171): a canvas gesture of his turn is what we just did; +21 V2-831 audit A2b (3.170): one reader of the cards he names to close; +34 V2-832 (audit A13, 3.169): an empty card fills by its declaration — `nucleo/acts/fill.py`, the card-name tables went; +25 V2-831 audit A10b: promise_kept split by concern into promise_repair / promise_errand / promise_send (three module headers; off the oversized list); +23 V2-831 audit A10 (2.936): the memory door is the act only for an order aimed at no card (promise_kept splits next); +8 V2-831 audit A8 (4.322): a row with a link or a picture of its own is kept; +9 V2-831 audit A7 (4.331): a fact keeps its key and is labelled from the pack on every read; +21 V2-831 audit A6b (3.167): the Origin fact written and read through the language packs; +4 V2-831 audit A6 (4.323): every producer states the sheet's owner (docstring of the door); +9 V2-831 audit A5 (2.725): a spec is born with its turn, the ack reads its own turn's end states by that identity; +11 V2-831 audit A4 (2.990): the lock budget is one clock, BUSY/LOCKED read from sqlite's code; +29 V2-831 audit A3 (3.166): a late line belongs to its turn; +67 V2-831 audit A2 (3.165): a close's follow-up questions ride the brief's thread, never the voice loop; +10 V2-831 audit A1 (3.164): the stall clock waits while WE hold the process; +49 PR #154 combined at merge; +3 PR #153 combined at merge; +3 PR #152 combined at merge; +26 V2-831 pass 10 (3.157): voice lag is the audio path only; +136 V2-831 T-31 (3.161): the off-host summary; +164 V2-831 T-28 (3.160): the self watchdog; +7 V2-831 T-19 pass 9 Z1b (4.334): an unmarked old row claims only when synced; +18 V2-831 T-19 pass 9 Z1 (4.334): a claim about the other side's answer needs a source; +22 PR #146 combined at merge; +25 V2-831 T-19 pass 9 (3.159): an order the data already meets is met; +55 V2-831 T-29 (3.158): a settled request ends its errand; +116 V2-831 T-30 (3.157): the voice measures its own lag; +119 V2-831 T-27 (3.156): the worker envelope; +10 V2-831 (4.333): the results digest speaks the instance's language; +7 V2-831 A1 (3.155): hbmesh serve --agent, declared; +2 R3 (3.153) combined at merge; +3 V2-831 T-23b (3.152): a say queued for a turn carries its trace; +26 V2-831 T-26 (2.999): one text from one known source is written inline, from its source; +19 V2-831 T-25 (2.997/2.998): the CLI's fast slot per rung, skeleton first; +10 from T-19 R6c (2.996, escalation_guard.keeps_it_inline asked by every forced escalation); +29 T-19 R7e (3.151, an act of his turn is any card mutation it caused); +24 V2-831 T-23 (2.995): spoken words carry their turn's trace; +16 R16d combined at merge; +33 V2-831 T-22 (2.990): the event record waits out a locked db, batched, loud drops; +1 combined at merge; +38 T-19 R7d (3.151, one door for every route of his words into an errand); +12 V2-831 T-19 R14b (2.980): Claude Code deltas count as liveness; +20 V2-831 T-19 R14 (2.975); +7 T-19 R7c (3.151, «who acted last» counts only his turns' acts, by trace origin); +2 T-19 R4c (2.960) combined at merge; +42 T-19 R13 (2.970, the say awaited on a clock + the in-turn guard); +17 T-19 R12 (2.965, the follow-up delivered with its turn); +27 from T-19 R6b/R10 (2.956/2.957); +9 T-19 R4b (2.950) combined at merge; +102 from T-19 R5b (2.955, follow_up_pass + second passes measured apart in turn_perf); +7 from T-19 R5 (2.935, the op-answer pass measures itself); +1 from T-19 R7/R8 (3.151); +6 from T-19 R3 (2.933, exception naming); +51 from T-19 R2/R6 (2.931/2.932). T-17: +78 over 169731 from #77's declared mechanisms (nodes 2.925-2.930); pay back by the next deletion pass. T-09b deleted 35 dead lines (widget_action_tag, tasks_due, by_memory). +36 from T-02 (3.148/3.149)+31 2026-11-12 A step 6 (3.188): a superseded turn that ACTED is counted (`resume_cut.note_act` + `🧩 turno superado que actuó`), measurement only; +35 2026-11-12: the observability PII shapes (2.1733) landed beside A2 — the two causes are the two lines after this one; +207 2026-11-12 A2 (2.1729): `order_unserved.py` born — the order the brief identified opens its row when the model served it with another tool; +368 2026-11-12 E0 (3.201–3.205): the body measures its own loop and names the host — `loop_lag.py` born, honest attribution in the stream/circuit/verdict, the voice process retries once and paces, the merges give way, twin notices ring once; +153 2026-11-12 (2.1727): a correction onto the other row is ONE unit — the corrected act recorded at the door, its door question `correction_kind`, the completion from the card's end state (`correction_undo.complete`, `agenda.correction_owed`); +409 2026-11-12 (2.1724-2.1726): the multi-turn bench's three defects — a send reaches whom he named or asks one «which?» (`send_task_who`), two rows of one title on one day (`currentTime`, `edit.which/unchanged/undo_of`) and a correction onto another row undoes the first, once, through the door (`acts/correction_undo`); the whisperer's name sets as declared data; +3 2026-11-12 (2.1721): the whisperer's default mode follows the deployment (off on a hosted deployment: a shadow call costs a model call and serves nobody yet); +612 V2-889 F2 SHADOW (2.1721, 2.1191): the whisperer between turns — `turn/whisper/` (a deterministic gate over the turn's paid verdicts, a typed slot with no instruction field, a bounded renderer wired nowhere, the off-loop run with stale key/TTL/one in flight), `turn.closed` at the close, the thread decisions kept per trace; +46 2026-11-12 (3.198, 3.200): the dead-voice clock from the first unanswered ask, the TTS prewarm on the session's loop (packages below, each with its cause); +2465 V2-891 (3.190-3.194): the voice in its OWN process, its seam to the body, budgets/priorities per deployment and the shed ladder (packages below, each with its cause); +210 2026-11-12 V2-887 step 8 (3.196/3.197): a question only one door reads is asked AT that door into the turn's brief — `turn/brief_doors.py` (the door table, its own-thread trip merged into the handle, the bounded off-loop waits); +122 V2-889 row 10 (3.189): the ear and the voice each have a REMOTE stand-in (OpenAI) — `stt/__init__` builds the failover adapter and says every switch, `stt/openai_stt.py`, `tts/openai_tts.py`, the stand-in voice keeps his gender; +218 V2-890 F1 (4.493): the activity card's data.py; +5 V2-890 (4.491): the device bridge — its contract bullet and gate pattern in widgets/, its node in the test map; +102 V2-889 F1 (2.889): the cached prefix does not move — the widget catalogue is a fixed shelf and this turn's cards are state (`brief.for_prompt_split`), the state is its own system message (`builder.split_state`), always-offered tools first; +72 V2-888 (3.188): a pause that was a start is not a turn — his resumed voice supersedes a reply (`typed.resumed_since`), the close keeps a superseded reply out of the window (`turn/resume_cut.py`); +41 flow initiator 2026-11-11 (7.7): every flow declares who started it (user/system) at birth and the pulse beat joins no flow; +139 2026-11-11 (2.1710/2.1711/2.1712/4.490): transport billed on the voice room's connected time, client state reports are not activity, an open session is not an active one; +149 2026-11-11 (2.1707): cluster attention flags and their one door; +9 2026-11-11 the infra ratchets paid back (act ids as an Enum, a tie helper moved to `directory.one_per_spelling`, the send start line in one helper); +77 V2-887 (2.1705/2.1706): VAD inline, voice-thread QoS, the watchdog names the machine apart from the engine once per window; the sleeping veil and voice-by-voice (2026-11-11); +81 2026-11-11 (4.487): his own 🔊/⏻ by voice — one `controls` act (`acts/self_controls.py`) for the action map's seeds and the model's `agent_controls`, the tool's catalogue entry, the door and its arms; +37 V2-887 (2.1704, 2.1701): a home card act runs under a sure escalate (`route_by_verdict.stays_home`); a card ref tie counts one thing once (`refs._one_per_spelling`); +10 V2-887 (2.1703): a send the model called in silence is said as a start and named as the act; +9 V2-887 steps 2–9 net (rewriters removed −231; sources line, one row per intent, one person once, sync running); +48 V2-887 step 1 (2.1698): what observability keeps stays readable — tags, tokens, turn record;  +273 2026-11-11 V2-877 #2 (2.1688/2.1689): one question is one ask (a confirmed errand never asked twice, the bind door reads the answer door's refusal, the notice settles) and a shutdown is not a cancellation (the row waits on its worker, the build and its journal kept); +129 2026-11-11 V2-879 O1+O2 (4.482/4.483): `turn/card_act.py` + the `card` route; the ended pool bound to the conversation with a declared grace per end; +204 2026-11-11 V2-878 §5 SHADOW (2.1679/2.1686/2.1687): the screen↔errand arbiter and the deferred choice (`turn/pick_pending.py`) emitted through `thread_event`, nothing he hears or sees changes; +188 2026-11-11 V2-878 §3 (2.1676–2.1678): the window cut by the day's silence (`dialog.live_slice`), a cut reply kept marked, CJK/Thai bigrams, a judge timeout with an errand open → `undecided` asked on a row; +98 2026-11-11 V2-879 (4.472–4.474): the empty-act funnel and the named card's slot line; +5 2026-11-11: three new excepts say what failed (brief, map, search) and the log masker drops its own; +45 2026-11-11 INI-063 D13 (7.131): the log masker; +453 2026-11-11 V2-878 §1/§2/§4 (the card on the row, one menu, one wait) and V2-877 #9/#12 (`results/category_gate.py`, the search card's own state); +71 2026-11-11 V2-877 #6 (4.471): a video whose owner refuses the embed is never offered — `widgets/youtube/embed_check.py` asks oEmbed for the search hits (fail-open) and feeds the player's blocklist; +14 2026-11-10 V2-875: the location lookups report through the outside-call door and the tagging keeps declared columns whole; +409 2026-11-10 V2-875: permissions the person flips — location into the state (nucleo/where.py, server/device_api.py), the privacy switches (config/privacy.py), what of the events is stored and tagged (observability/persist.py, pii.py, the bus log gate); +100 2026-11-10 V2-869 §5 (7.129): causes by package above; +68 2026-11-10 V2-869 §5 (7.127): causes by package above; +6 2026-11-10 V2-870: the `consent` section of config/v2 — the person's yes to the AI services, asked by the native app before its first turn (App Review 5.1.2(i)); +10 2026-11-10 V2-874 (2.1669): the launch's event says what happened, a join is not an escalation (`pipeline_errands.launch_label`); +4 2026-11-10 V2-874 (2.1668): that held turn says it is still on it, whatever his words share with the errand's title (`mute_backstop(reached_worker=)`); +7 2026-11-10 V2-874 (2.1668): a held turn that reached a live worker is never mute — `wait_lines.owes_a_line`, read by the close's mute backstop; +1 2026-11-10 V2-874 (2.1668): the Hold releases nothing on the stream's closing empty piece (`follow_up_pass.Hold.say`); +20 2026-11-10 V2-874 (2.1667): a live errand carries what he asked — his commissioning sentence on its line in the running-errands block (`live_tasks.asked_line`, bounded by ASKED_MAX), `heard` on `pending_summaries`; +183 2026-11-10 V2-874 (3.186): who wins the commission, in shadow — causes by package above; +24 2026-11-10 V2-873 (3.185): a room only for a registered worker — causes by package above; +43 2026-11-10 V2-873 (4.440/4.411/2.1659/2.1661): causes by package above; +129 2026-11-10 V2-873 (4.440/2.1659/2.884/4.218/2.126): causes by package above; -4 2026-11-10: the agenda mirror's English fallback went (widgets); +1026 2026-11-10 V2-872 F1+F2 (#265-#268): causes by package above — suspend instead of exit and the resume read from the clocks (the idle stop split into its decision and `suspend.py`), presence = connection, one wake instant with deadlines and listeners, overdue jobs out of the report, the email cursor and dedupe before the model, delivery once across processes, the series roll at ring time; the waits split out of the ledger; +2 2026-11-10 V2-872 (edge wake gate): the stream's `wake=1` counted as input (server); +110 2026-11-10 V2-872 W3 (a cheap boot): causes by package above; +85 2026-11-10 V2-872 W1: presence and sleep (idle_stop, screens, the hello); +154 V2-872 W2 2026-11-10: a starved CPU is not a dead worker (causes by package above); +971 V2-836 (7.121-7.125, 4.431, 4.432): the egress tunnel — causes by package above; +359 measured on main before it (V2-575 P3 relay, desktop shell); +1066 2026-11-06 (2.1657/2.1629/3.181/4.371): a send is ONE linear task — causes by package above; +66 V2-867 F0+F1 (2026-11-09): the envelope's wait says its true reason, a shed by source released on recovery, admission by measured room one worker at a time; +203 V2-865 second cut (2.1646-2.1649): the live chain, the answer over the echo, his words first, the order after a recall; +249 V2-865 (2.1641-2.1645): the day's episodes in the state, recall's conversation lane, relevance over recency, the kickoff stamp; +139 V2-864 (2.1640): a cover that sounded is never heard twice — the reply's echo of it is cut (`voice/engine/speech/echo_cut.py`); +309 V2-863 (2.1636-2.1639): Flux as the ear (eager end of turn, `stt` turn detection), the brief fired on the preflight, the cover decided before the model, the preemptive tap;  +287 V2-862 (2.1635/4.412/4.413): an errand's reference box on his chat wall — `nucleo/chat_refs.py` + its hooks; +1341 2026-11-08 (apps principles: a provider is a preference, each app declares a real end state and its next step on unmet (`circuit._next_step`), the source can be named; music here/outbox/writes log/set_seq/rev/fetched_at; the typed-line outbox and continuity; a start replaces the one before it); +281 2026-11-08 V2-861 (5.72): a music request plays on the first try — two players, the kind he names, the card searches in the open and names its candidates; +12 2026-11-08 V2-860 (3.173): a failed whole is worded with WHAT was found and WHERE (`music_outcome._found_as`: the act's kind and provider); +4 2026-11-08 V2-860 T4.1 (5.71, 3.173): a whole that could not sound is worded from what was found and why — `music_outcome` offers `open_app` for `needs_app` and names the found object; +17 2026-11-08 V2-860 F3 (2.1634): the worker's level 1 opens with our `search` family (the players are cards), the network is asked first only for what none of ours covers, each card's mission on level 2 (`prompts/catalog.py`, `context._mesh_first_block`); +370 2026-11-08 V2-860 F2 (3.177, 5.71, 2.1633): what can be PLAYED is one door — `search/media.py` ranks his words against every kind's NAME, the music connector plays the whole it names by its uri or says `needs_app` (`play_whole`), the card's search and tap share it, Spotify knows podcasts and marks episodes, a refused card action hands back its declared payload; +37 2026-11-08 V2-860 T1.1 (2.1632): a call to one of our players is not swallowed by a sure escalate — `is_player` reads `acts/media.CARD_OF_TOOL`, the gate lets it through and marks the brief, the Hold says its words; +7 2026-11-07: a catalogue-named card held to the named end state; +19 2026-11-07 (2.1373): a sure «no canvas verb» outranks the word show guard; +282 2026-11-07 (2.1372): every event names its architecture piece — `observability/pieces.py` resolves the emitting module against the map's paths + emitters; +310 2026-11-07 (V2-858 T547/T549): the commitment net files a dated request only when the heart missed it, and the concept hubs fold into one per meaning; +203 2026-11-07 (2.1370): the task row's state as it moves, on the timeline — `task_progress` from every door that moves a row, a delta named by its writer, a snapshot with its harness at birth/open (`circuit/progress.py`); +84 2026-11-06 (4.392): an appointment's notice follows its row — the Google tick fetches without the lock and merges under it (`service.fetch`/`merge`), the asked notice rings on the row written (`_row`), the tick sweeps notices no row carries (`reminders.drop_orphans`); +451 capture gaps 2026-11-06 (5.70, 7.92-7.95): connector, pulse, model_call, mesh and gateway rows on the timeline, the worker search evidence and the provider as a field; +31 2026-11-06 (2.1359): the brief shows the shape the end state takes and what its card declares; +137 (2.1631): a claimed act nobody ran is said undone — the model's calls beside what the turn's doors ran reach `reply.after_acts` as an `unmet` verdict (`nucleo/turn/unserved`, one door, no model after the stream); +20 2026-11-06 (2.1628): the empty-turn completion compares the question reading with the action's, the video card's queue steps declare the item change they attest, the card door reads a producer's own output control off its declared effects; +37 audit 2026-11-06 H1-H3: one reader of his answer to a durable question (yes / no / neither — a no ends a task only when read as a no), Kokoro speaks where it can sound, a missing stand-in is said at boot; +3 V2-856: Kokoro refuses to build where it cannot sound (the TTS stand-in is never mute); +36 V2-857: his no is never retried; +49 V2-857 review: the parked errand's declared answers (+7), the leaving-call arbitration (+18), the non-blocking identity question (+17), the arbiter event module header (+7); +40 V2-857 phase 8 (2.1620/2.1621): the login fallback asks the brief (`nucleo/request/login.py`, a declared question paid every turn) instead of a regex; the stop fallbacks over his words went (`_says_stop`, the settle grammar) and each stop event says what it read (`stop.reading`); +143 V2-857 phase 5 second slice (2.1619): one question per declared slot of a leaving act (`nucleo/workers/exit_slots.py`); -25 V2-857 phase 8 (2.1618): the close's word backstop for an unescalated order went — an errand is opened by the model's call or the brief's sure escalate; +175 V2-857 phase 7: the stream's bounded playbook (`nucleo/events/stream_reply.py`) and the playbook choice in `stream._launch`; +13 V2-857 phase 6: the autoresponder reads the one act door per person; +88 V2-857 phase 3: card gestures and cluster acts wait on a row; +57 2026-11-06 (2.1358): the deliverable sheet declares what an end state reads — the refusal says what the card declares, an instance resolves to its card, the help names runnable modules; +65 V2-857 phase 5 (2.1615): every leaving act through one declared exit door; +17 V2-857 phase 4 (2.1614): consent at the exit, never at an errand's birth from words; +136 V2-857 phase 3 (2.1613): the card's irreversible act is a durable question on its row, two declared answers, one act per answer; +114 V2-857 phase 2 (2.1612): the `subject:` rung of the rules cascade and the doors that pass the person; +189 V2-857 phase 1 (2.1610/2.1611): one vocabulary of events (`nucleo/events/vocabulary`), its readers derived, one `consent` event per act decision; +149 V2-857 P0-1..P0-4: one durable question for parked errands and task matters, one grant vocabulary, one answer per arriving message; +62 V2-852: the turn's reading rides with its task, script-aware sentences (H13), the Flash send rails removed; +8 V2-852: checkpoint 1 read from the task's row and spec, the stand-in's copy gone; +7 V2-852: the yes after the worker ended reads checkpoint 1 from the row (`worker_api_answer._record_for`); +194 2026-11-05 V2-852 audit: routed sends kept, his order over a held row at the worker door, the exit door before every question and on the yes, `read_widget` tool split; +224 2026-11-05: V2-852 M1-M4 (the confirm gate reads the act, a leaving act is a task, a rule said once) and the demo sandbox/identity commits (761b26333, e4a30a787) — causes by package above; +701 V2-854 F4/F5: the doors (T21 portal refusal, alias overlay, WhatsApp retry-once and real cause, acts_asked, the bound answer) and the contacts card's groups — causes beside each package; +1119 V2-854 F0-F3: groups as rows, the one-ranking resolver, contacts in memory (causes beside each package); +403 V2-852 integration (ab, d, ef, c, the Architect's seams): the packages' causes beside each; +1 V2-852 I1 (2.1356): a worker named by its row from birth; +3 V2-852 T15 (3.160): the self watchdog's episode is a band, and the band never restarts the engine; +4 V2-852 T11 seam (2.1355): `task.ended` on the bus; +124 V2-852 T11 (2.1450): one card per task — `acts/card_owner.py`: a task is named by its row, a live task's card is refused to another, an ended one's is taken over, a cancelled task's empty card closes with it; +10 V2-852 T10 (2.1351): `spec.presence_only` at the three births of a row's end state; +19 V2-851 last round: a worker's read of a card that holds his correspondence marks its session's taint (`worker_api_exec._stranger_text`, battery C9); -31 V2-851 last round (own_question, reach_gap, the naming copy and an alias went; the waiting rows moved to the live state); -194 V2-851 trim A (nucleo/request -147, nucleo/events -47: dead mechanisms and one-caller helpers); V2-851 F3 merged into F4, measured on the merged tree (F2c-F2e and F3's causes on their branches); +619 V2-851 F4 (2.1170-2.1173): events through the one router, rules as subscriptions, the stream worker, task matters to their task (nucleo/events, rules/subscriptions, turn/flow_events) less request/kind.py's regexes; +304 V2-851 F3 (2.1150/2.1151): the worker's isolated config home, its playbook and the two-layer catalogue (the composer itself shrank: the prompts are composed from i18n headlines, the long blocks moved into families); +398 V2-851 F1e (2.1110/2.1111): one asker for the worker and the inline door, the inline row that waits and resumes, the died worker that leaves its place; +732 V2-851 F2b (2.1090-2.1097): the worker's hands and trust boundary — per-session taint, the exit gate, his rules as data, task files/verify, one event per act; V2-851 F1 merged into F2, measured on the merged tree (the durable ask, its binding, the resume by id, the restart's events — causes on the F1 branch); -616 V2-851 F2 (2.1008/K33 at 4.302): the promise repair went — act_repair, turn/promise_repair, call_for_promise(_or_order), the tails after the words, card_commission.after_show, names_an_order/reads_as_order/list_was_named; the pieces the surviving card passes share MOVED to nucleo/acts/card_pass.py; proactive's UI half split out (_paint); -386 V2-851 F2 (2.1008/2.160): the refusal correction went — corrected_retry, call_for_refusal, refusal_redirect, parked_refusal, the 🔔 and the note; a refusal is the turn's mouth's one line (card copy in the other language → the generic line), a late one said once out of turn; +67 V2-851 F2 (2.1070/2.1071): one out-of-turn mouth — every line out of a turn through notices.notify with its task_id or notice key (pulse relays, circuit, list report, browser sign-in, op receipts, late reports, widget builds, Architect), shown on the screen he is at, the devices split out (notice_devices.py); -670 V2-851 F1 (2.1050): the honest line, promise_send/errand/backstop and what only they read went; +33 V2-851 F1a (2.1015): a wait for his answer ends at his rule — answer_wait_days (genesis default 7, global row), the pulse settles it cancelled past it and says one line; +70 V2-851 F1a (2.1014): a task that waits is state on its row — ledger.waiting/resumed with what for, since when and the question, the pulse beat writes it, the sweep and a restart keep it waiting; +37 V2-851 F1a (7.91/2.1013): circuit.settle is the one writer of a row's ending — state as well as verdict, the task_state event naming the writer, the ledger/list/mirror writers routed through it; +30 V2-851 F1a (2.1012): a task row carries its wait and its trace — the wait columns, the trace an upsert never blanks, an inline row joined to its turn; +17 V2-850 (2.1008/4.358): a send whose echo lands after the turn is said sent (`circuit.SENT`); the people block names what his chats call a person; +3 V2-850 (2.1010): the which-question he hears names the closest ones (`say_args`); +5 V2-850 (4.358): a contact is named by every name its chats show (record, recipient check); +44 V2-850 (2.1010/4.358): our own «which one?» is a question and his answer is kept (`message.asked_which`); a chat linked by its phone, found by every name it shows (`directory.names`); +98 V2-850 (2.1010/4.358): his word for a recipient, the WhatsApp chat book as people, «which Raquel» answered; +60 V2-846 F6 (12.849): a worker reaches the web only through our two doors — the page-read bridge, `untrusted.fence_tree` (one label for a stranger's JSON answer), the bridge narration; +47 V2-849 (4.356): what the brain reads of the directory comes closest first (people_named by level and his words, the digest's counts, ref_index ordered), the activity window read at most every few seconds; +340 V2-849 (4.353-4.355, 2.1009): who a message reaches and who a name is — a reply to a list number names its person through the card (`recipients_of`), one reading of «he named this recipient», a feed is not a conversation at the ingest door, contacts linked by proof and close by traffic both ways, the directory's levels and closest-first ladder, his answer to «which one?» kept as the person's alias or relation; +119 V2-847 (2.1008): an act that leaves the machine is done only when its echo lands — the `added` clause and its birth baselines (`circuit/baseline.py`, `_snapshot` MOVED in from spec.py), the unconfirmed-send ending of the pulse, `effects.leaves`/`unattestable`, `op_receipt.queued_send`, the three connector notes replaced by the reason they are gone; +302 V2-846 F5 (12.848): a page whose ads live only in its markup — `scrape/dom.py` (a DOM on the stdlib parser, the one selector syntax kept as data) and `scrape/markup.py` (the repeated cards, fields by shape, the amount its currency touches), and the model reading the page text once per read as the last rung; +14 V2-846 (12.845): a read in flight marks the engine's activity clock (an idle stop never cuts it); +12 V2-846: scrape's failures say what failed (an unread script is counted, an unreadable map store is logged); +36 V2-846 (12.845/12.846): candidate pages read at once with the deadline, the rung with more valid records wins, composed titles, the provider's retry and an encoded url; +564 V2-846 F1/F2 (12.845-12.847): reading a page has one door — `scrape/` (fetch ladder, the script-state finder by value shape, the site field map kept as data, one validator, its HTTP face); `extract.py`, `walls.py` and the Bright Data client MOVED in from search/ and widgets/; +9 V2-782 (12.841): every paid search index a family mediated egress carries, its key stood in for (`nucleo/energy/egress.py`, `keys.py`); +72 V2-782 (12.5): one provider table for web search, Tavily a declared provider with its score floor (`search/providers/tavily.py`); +24/+25 V2-845 (7.89): a write a veto kept unrun is no act — `promise_kept.write_kept_unrun`, read by the promise door, `landed` and the turn end; +88 V2-844 F2 audit fixes (2.1005/2.1007): a turn's cut and discard marks (`turn/turn_marks.py`), the whole request only for a cut turn's tail, list parts by identity, conversation only when no flow claims chat, the judge decides a fold into a parked or finished errand; +284 V2-844 F2 (2.1005/2.1006): one door routes every request — `flow_of.route` (conversation, list, join outcomes, begun beside the model call) and its consequence at the portal (`turn/flow_door.py`), the dedup a backstop that warns, the worker's `not_mine`; +118 V2-844 F1a (2.1004): an errand is born in its turn with his whole request — the birth door (`acts/errand_birth.py`), its row born/forgotten/closed (`circuit/ledger.py`), the dispatcher forgetting a folded birth; +299 V2-844 F0 (2.1003): who would own each surface, measured in shadow at the real doors (`acts/surface_owner.py`); +64 V2-843 (2.1002): a covered request lands in its errand's sheet, a new hunt's sheet is its reserved errand id, a parked errand takes the words and relaunches nothing, a folded launch gives its sheet to the parked errand or closes it (the rest of its +90 rides inside the slack main left); +449 V2-840 (12.840): breadth judged against the brief's own target, market and sources to discovery, a correction reopens a finished errand; +459 V2-840 H4 (7.87/7.88): every row brings its picture (`widgets/results/media.py`) through one guarded fetch for open-web URLs (`search/public_fetch.py`); +140 V2-838 (12.838): a standing exclusion reaches every sheet (rules row + the door's read + the on-screen payload keys); +223 V2-837 G6/G10 (7.85/7.86): navigation outcome and the sheet door's event, failures said; +362 V2-837 (7.82-7.84): every event says what ran it — one stamp at the gate, one usage shape for every model call, cause/pressure/brief on the record; +53 V2-839 (5.65): a phone with its own Spotify app plays there, else the page and the connector says the app is missing; +124 V2-835 T4 (2.1001): a relaunch keeps its commission's end state (`nucleo/circuit/continuation.py`); +V2-835 T1/N1/T2 (12.835-12.837): exclusions declared, a link is an item, the pool beside the selection (`widgets/results/pool.py`); +197 V2-835 T5 (4.350-4.352): «can a window reach him» asks whether a graphical server answers (nucleo/browser_window, X/Wayland/CGSession/session probes) and the login wait has an end (+66 in widgets above); +1 V2-834 T48: the report-question hold back at the licence, its measurement beside it; +3 V2-834 T45/T46 (S1 audit H13/H18/H7): plain imports for the series' inline __import__ calls; a meeting's bookkeeping read from its manifest; +3 V2-834 T40 (S1 audit H11): the stop's early verdict, its price declared; +23 V2-834 T39 (S1 audit H10): what the turn did is what landed (post_stream_acts._landed); +4 V2-834 T38 (S1 audit H9): the report-question hold reads the operator's threshold, its prose with it; +70 V2-834 T37 (S1 audit H8): what a card shows him is in the brain's reading (the player's state, the picture in front) and served as read (widgets/reading.py, /context moved in with it); +16 V2-834 T36: a meeting is answered as seen (agenda/details.as_seen); +11 V2-834 T35 (2.405): the connectors backstop goes through the one show_panel door, its prose with it; +184 V2-834 S1 (T05-T30): the series' mechanisms (a view's selector, an exact key in his words, an object already named, a searched reply's source, the connectors surface, what the turn did, live work that covers its order, an unspoken refusal, his line before) were paid for by trimming the prose beside them; S1 audit H3 put the prose back (modularity §8: split, never trim) and reply.py split by concern into reply_news; +334 V2-833 F7/F8 (3.175): an unreadable sentence is a STATE of the turn — the `readable` question in the brief, the hold of the reflex words (`follow_up_pass.Hold`), the deliberate pass behind one door (`nucleo/flash/unclear_turn.py`), the model's own call; +20 V2-833 F4 (3.174): the music event moves into the one door that plays, so every route is observed; +5 V2-833 F4a (2.816): the jev key file has one parser, the sandbox lends it from the main checkout; +11 V2-833 F0 fix: a report never breaks the call it describes; +89 V2-833 F3 (3.173): a failed music act is worded from its facts (`nucleo/flash/music_outcome.py`), the lookup's outcome travels; +18 V2-833 F2 (5.65): a song sounds where he asked; a connected catalogue identifies it; +55 V2-833 F1 (3.172): a video lookup is a search — `search/video.py`, two declared providers, their probes (the private scrapes in widgets/connectors went); +151 V2-833 F0: every provider call reports what happened (`connectors/outcome.py`); +20 V2-831 T-02c (3.171): a canvas gesture of his turn is what we just did; +21 V2-831 audit A2b (3.170): one reader of the cards he names to close; +34 V2-832 (audit A13, 3.169): an empty card fills by its declaration — `nucleo/acts/fill.py`, the card-name tables went; +25 V2-831 audit A10b: promise_kept split by concern into promise_repair / promise_errand / promise_send (three module headers; off the oversized list); +23 V2-831 audit A10 (2.936): the memory door is the act only for an order aimed at no card (promise_kept splits next); +8 V2-831 audit A8 (4.322): a row with a link or a picture of its own is kept; +9 V2-831 audit A7 (4.331): a fact keeps its key and is labelled from the pack on every read; +21 V2-831 audit A6b (3.167): the Origin fact written and read through the language packs; +4 V2-831 audit A6 (4.323): every producer states the sheet's owner (docstring of the door); +9 V2-831 audit A5 (2.725): a spec is born with its turn, the ack reads its own turn's end states by that identity; +11 V2-831 audit A4 (2.990): the lock budget is one clock, BUSY/LOCKED read from sqlite's code; +29 V2-831 audit A3 (3.166): a late line belongs to its turn; +67 V2-831 audit A2 (3.165): a close's follow-up questions ride the brief's thread, never the voice loop; +10 V2-831 audit A1 (3.164): the stall clock waits while WE hold the process; +49 PR #154 combined at merge; +3 PR #153 combined at merge; +3 PR #152 combined at merge; +26 V2-831 pass 10 (3.157): voice lag is the audio path only; +136 V2-831 T-31 (3.161): the off-host summary; +164 V2-831 T-28 (3.160): the self watchdog; +7 V2-831 T-19 pass 9 Z1b (4.334): an unmarked old row claims only when synced; +18 V2-831 T-19 pass 9 Z1 (4.334): a claim about the other side's answer needs a source; +22 PR #146 combined at merge; +25 V2-831 T-19 pass 9 (3.159): an order the data already meets is met; +55 V2-831 T-29 (3.158): a settled request ends its errand; +116 V2-831 T-30 (3.157): the voice measures its own lag; +119 V2-831 T-27 (3.156): the worker envelope; +10 V2-831 (4.333): the results digest speaks the instance's language; +7 V2-831 A1 (3.155): hbmesh serve --agent, declared; +2 R3 (3.153) combined at merge; +3 V2-831 T-23b (3.152): a say queued for a turn carries its trace; +26 V2-831 T-26 (2.999): one text from one known source is written inline, from its source; +19 V2-831 T-25 (2.997/2.998): the CLI's fast slot per rung, skeleton first; +10 from T-19 R6c (2.996, escalation_guard.keeps_it_inline asked by every forced escalation); +29 T-19 R7e (3.151, an act of his turn is any card mutation it caused); +24 V2-831 T-23 (2.995): spoken words carry their turn's trace; +16 R16d combined at merge; +33 V2-831 T-22 (2.990): the event record waits out a locked db, batched, loud drops; +1 combined at merge; +38 T-19 R7d (3.151, one door for every route of his words into an errand); +12 V2-831 T-19 R14b (2.980): Claude Code deltas count as liveness; +20 V2-831 T-19 R14 (2.975); +7 T-19 R7c (3.151, «who acted last» counts only his turns' acts, by trace origin); +2 T-19 R4c (2.960) combined at merge; +42 T-19 R13 (2.970, the say awaited on a clock + the in-turn guard); +17 T-19 R12 (2.965, the follow-up delivered with its turn); +27 from T-19 R6b/R10 (2.956/2.957); +9 T-19 R4b (2.950) combined at merge; +102 from T-19 R5b (2.955, follow_up_pass + second passes measured apart in turn_perf); +7 from T-19 R5 (2.935, the op-answer pass measures itself); +1 from T-19 R7/R8 (3.151); +6 from T-19 R3 (2.933, exception naming); +51 from T-19 R2/R6 (2.931/2.932). T-17: +78 over 169731 from #77's declared mechanisms (nodes 2.925-2.930); pay back by the next deletion pass. T-09b deleted 35 dead lines (widget_action_tag, tasks_due, by_memory). +36 from T-02 (3.148/3.149)


def _raise(pkg: str, n: int, *, moved_from: str = "") -> None:
    """ONE declaration raises a package AND the total by the same measured `n` (#655 raised two packages and left the
    total, hidden by its slack until the next PR paid it). Code MOVED between packages names where it came from: that
    package goes down and the total stays. `_raise("widgets", 7)   # cause`."""
    global _TOTAL_MAX
    _PACKAGE_CEILINGS[pkg] += n
    if moved_from:
        _PACKAGE_CEILINGS[moved_from] -= n
    else:
        _TOTAL_MAX += n



_TOTAL_MAX += 114   # 2026-11-18 V2-651 F1 (4.584): «Stick to my voice» — the addendum above, same cause
_TOTAL_MAX += 86    # 2026-11-18 V2-937 (3.240): the STT closed until the holder declares its mic — the addendum above
_TOTAL_MAX += 17    # 2026-11-18 V2-938 live on his engine: «yes, delete them» to «all or which?» is the go-ahead; naming back what was offered is all of them
_TOTAL_MAX += 48    # 2026-11-18 V2-938 live on his engine: a group name read by its sound (`leave._sounds`), «all of them» an answer (`every`), the owner asks «all or which?» and keeps the act open
_TOTAL_MAX += 43    # 2026-11-18 V2-938 audit of the messaging acts: a lean cancels nothing until the new order opens, an act's yes answers only its question said last, «which X do you have?» lists every carrier, a group's own name is never a member, the directory's groups only by their own chat id
_TOTAL_MAX += 115   # 2026-11-18 V2-938 his session, second pass: an act's own read and the choice among declared acts (`send/read_act.py`), the messaging card's lean at any confidence
_TOTAL_MAX += 295   # 2026-11-18 V2-938 his whole session (2.1801): the owner takes EVERY act toward a messaging platform (`send/act.py`: a group left or created — the card's refusal and what it found before ONE question, the act and its receipt; his words name what it is about), the send's after in `send/go.py`, a new order while the open one waits for his yes is taken and the first said undone; each Google service declares its import act (`services.imports`); the promise backstop looks before it acts (`card_verdict._owed_on`); his groups are found in his directory too (`leave._directory_groups`)
_TOTAL_MAX += 38    # 2026-11-18 V2-938 audit round 7 (2.1801): no go-ahead after another line of ours, none from a sentence begun before the confirmation (`typed.last_onset`), a second order naming nobody read on its own and queued, a chat only on its own platform
_TOTAL_MAX += 67    # 2026-11-18 V2-938 audit round 6 (2.1801): namesakes told apart by the row he picked, a bare yes after another line of ours is not the message's, his voice before the confirmation played out is a cut, «yes, send it» to our offer is read to him, a reply to someone else while a message is open waits and is said; a message call beside a SURE errand is the errand's
_TOTAL_MAX += 30    # 2026-11-18 V2-938 audit round 5 (2.1801): a changed message drops the heard confirmation at once, a confirmation said while he talks is not heard, a fragment he went on from is not the owner's (`typed.speaking`, the gate's `superseded`), a channel change drops a reply's chat
_TOTAL_MAX += 80    # 2026-11-18 V2-938 audit round 4 (2.1801): a confirmation he spoke over is read again (`send/heard.py`), a cut intake closes its draft, queued messages keep their own clock, a forward through send_to keeps its files, a chat keeps its platform, ids are the owner's only, «answer her» goes to the open chat; the Google line names where each service's data lives
_TOTAL_MAX += 115   # 2026-11-18 V2-938 audit round 3 + his session (2.1801): a confirmation counts only when SAID, a worker's message is the owner's unless a mandate covers it, a reply threads on its message by id, a forward's files checked before asking, a time read from his words; his Google accounts' live state is one line of every turn; the People API base is a seam for a loopback double
_TOTAL_MAX += 160   # 2026-11-18 V2-938 audit round 2 (2.1801): a reply, a forward, a card draft and a time read ONCE into ids when handed over (`deliver.adopt`), the intake in its own module with one lock, a second order queued and said, the send shielded from a cut turn
_TOTAL_MAX += 241   # 2026-11-18 V2-938 audit (2.1801): one sentence at a time per draft, the confirmation verified to carry his text, the channel asked BEFORE it, the act he asked for (reply, forward, later) carried, several messages queued, an unread read that never loses his order
_TOTAL_MAX += 912   # 2026-11-18 V2-938 (2.1801): a message has ONE owner — the new `nucleo/send` package (draft, one read of his words, the people, the owner, its receipt, the turn's and the worker's hand-over, ~880 lines) and its hand-over points; the worker's message steps left the brief
_TOTAL_MAX += 77    # 2026-11-19 support fixes: a held loop names its code (`loop_lag` stack sampler), a closed voice is not a crash, an empty turn is quiet — the addendum above
_TOTAL_MAX += 5     # 2026-11-19: the broker's 404 is an answer, not an outage — the addendum above
_TOTAL_MAX += 6     # 2026-11-19 INI-042 #26: a sent errand WAITS for the reply — the `nucleo/circuit` row above
_TOTAL_MAX += 61    # 2026-11-19: a fact the voice process asks twice is replayed once — the addendum above
_TOTAL_MAX += 44    # 2026-11-19 INI-042 #37: a typed `LOG:` line is a note, never a turn — the addendum above
_TOTAL_MAX += 86    # 2026-11-19 INI-042 #37: a SPOKEN note for support is a note too — the addendum above
_TOTAL_MAX += 119   # 2026-11-19 support fix (3.243): the loop no longer held by a turn's reading — the directory's index memoised by its store's version, the brief's table reading each open card once (`turn/screen_read.py`), the widget folders scanned once per trust window — the addenda above
_TOTAL_MAX += 32    # 2026-11-19 V2-939 (+46 observability) and INI-042 #42 (+1 server), net of the slack the other addenda left
_TOTAL_MAX += 70    # 2026-11-19 INI-042 #44 P-1 (a plain message's follow-up only watches) and P0a (a refused go-ahead names its guard)
_TOTAL_MAX += 2     # 2026-11-19 INI-042 #44 ratchets: three swallowed failures now say what failed (support note, widget scan, contacts index)
_PACKAGE_CEILINGS["nucleo/input"] += 1   # same cause: the support note says when it could not be traced
_PACKAGE_CEILINGS["widgets"] += 1        # same cause: the widget scan and the contacts index say what they could not read
_TOTAL_MAX += 44    # 2026-11-19 INI-042 #47 (3.244): a close-all counts the native surface over the canvas — `screen_doc.panel_over` and the receipt's panel (`bulk_close`, `card_receipt`)
_PACKAGE_CEILINGS["nucleo/flash"] += 35   # same cause
_PACKAGE_CEILINGS["widgets"] += 9         # same cause: `screen_doc.panel_over`
_TOTAL_MAX += 212   # 2026-11-19 INI-042 #34 remains (3.245): three loop stalls moved off the loop — the voice LLM's vendor SDKs warmed at boot in a thread (`server/boot/warm_imports.py`), libtorrent looked up by `find_spec` and imported in a thread, an empty messaging queue in an unchanged store not re-read
_PACKAGE_CEILINGS["server"] += 111        # same cause: `server/boot/warm_imports.py` and its boot call
_PACKAGE_CEILINGS["connectors"] += 86     # same cause: the store's queued-fields index + the drains' guard, the torrent client's off-loop import
_PACKAGE_CEILINGS["widgets"] += 77   # 2026-11-19 support fix (3.246, INI-042 #34): the loop no longer held by a pending send — the follower reads the receipt once per version of the card's store (`store.version`), the namer's lookups built once per version of the contacts store (`widgets/chat_names.py`)
_PACKAGE_CEILINGS["nucleo/request"] += 13   # same cause
_TOTAL_MAX += 98   # 2026-11-19 support fix (3.246, INI-042 #34): the loop no longer held by a pending send — the follower reads the receipt once per version of the card's store (`store.version`), the namer's lookups built once per version of the contacts store (`widgets/chat_names.py`) — the addenda above
_PACKAGE_CEILINGS["widgets"] += 2    # 2026-11-19 INI-042 #34: the owner's flush no longer reads the whole store for an empty mail-order queue (`handle._flush_queues`)
_TOTAL_MAX += 2    # same cause
_TOTAL_MAX += 10   # 2026-11-19 INI-042 G1: listing pending rows reads a widget data module's source before importing it (`pending_work._may_declare`) — musica's import held a cloud loop 1.6 s
_PACKAGE_CEILINGS["voice"] += 1   # 2026-11-19 (operator-authorised): the `send` kind gets its observer family (`voice/observer._CAT`)
_TOTAL_MAX += 1     # the same line
_TOTAL_MAX += 16   # 2026-11-19 INI-042 G1: a loop's first fast-model client is built in a thread (`FastClient._client_ready`/`_build_client`) — built on the loop it held a cloud host's loop 1.0 s at boot
_TOTAL_MAX += 75    # 2026-11-19 cloud speed (iii): the cold-turn attention judge starts on the eager end of turn (`voice/attention_prefire.py`)
_PACKAGE_CEILINGS["voice"] += 70        # same cause: `attention_prefire` (prefire, the reuse by words and frame) and its two calls
_PACKAGE_CEILINGS["nucleo/turn"] += 5   # same cause: the eager brief starts the judge (`brief_turn.fire_early`)
_PACKAGE_CEILINGS["memory"] += 10   # 2026-11-19 INI-042 #34 (3.247): the memory queue applies each write on ONE writer thread and awaits it — the embedding requests of a write no longer hold the event loop (`memory/queue.py`)
_TOTAL_MAX += 9    # same cause
_PACKAGE_CEILINGS["memory"] += 179    # 2026-11-19 INI-042 #34 (3.248): the event loop reads on its own read-only WAL connection (`memory/db.py::_reader`) and the database lock names its holder when somebody waits (`memory/lock_watch.py`, new)
_PACKAGE_CEILINGS["nucleo/pulse"] += 26   # same cause: a stall's event names the threads that were running while the loop was held (`loop_lag._sample_others`)
_PACKAGE_CEILINGS["server"] += 1          # same cause: `GET /api/debug/loop` carries the lock's record
_TOTAL_MAX += 206   # same cause
_TOTAL_MAX += 13    # 2026-11-19 cloud speed (a): with Flux the endpointing is FIXED (a long pause after an untranscribed sentence put every later turn at 3 s); env overrides still win
_TOTAL_MAX += 2     # 2026-11-19 cloud speed (iii) fix: the early verdict is reused when the spoken frame ENDS in the reply (the lead-in is not another frame)
_TOTAL_MAX += 175   # 2026-11-19 send containment (5.77): the ONE exit door of an outbound order — its lane, its count, the hold switch (`connectors/exit.py`)
_PACKAGE_CEILINGS["connectors"] += 176   # same cause
_TOTAL_MAX += 154   # 2026-11-19 send containment (5.77): every order names its lane from the door that took it to the queue (`mensajeria/outbound/lane.py`, a stamp only code makes), and the flush, the autoresponder and an errand's reply leave through the exit door
_PACKAGE_CEILINGS["widgets"] += 99        # same cause: the lane module, the queue, the card's refusals
_PACKAGE_CEILINGS["connectors"] += 28     # same cause: the stamp
_PACKAGE_CEILINGS["nucleo/send"] += 23    # same cause: the owner's lane, said before he is asked
_PACKAGE_CEILINGS["nucleo/errands"] += 4  # same cause: an errand's reply names its lane
_TOTAL_MAX += 24    # 2026-11-19 send containment M1 (5.77): an errand's reply, an invitation and an RSVP ask the exit door first — held is said, nothing leaves (`mandate.deliver`, `agenda/invite`, `agenda/gcal`)
_PACKAGE_CEILINGS["nucleo/errands"] += 12   # same cause: `mandate.deliver` holds the reply as a draft, one line in his language (`_held_line`)
_PACKAGE_CEILINGS["widgets"] += 12          # same cause: `invite.run` asks the door before either rung, the .ics leaves by `exit.leave` (lane invite), `gcal.rsvp_google` asks it
_TOTAL_MAX += 7     # 2026-11-19 send containment M1 (5.77): a worker's act asks the exit door before any question (lane mandate or worker) and passes with its lane stamped (`exit_gate.gate`)
_PACKAGE_CEILINGS["nucleo/workers"] += 7    # same cause
_TOTAL_MAX += 4     # 2026-11-19 send containment (5.77): the messaging acts that always queue are declared data (`"always_leaves": true` on the manifest, `effects.always_leaves`), no longer a word table in `outbound/lane.py`
_PACKAGE_CEILINGS["widgets"] += 5           # same cause
_PACKAGE_CEILINGS["voice"] += 2         # same cause: `attention_prefire.prefired`
_PACKAGE_CEILINGS["voice"] += 13        # same cause: `agent._endpointing_opts(flux)`
_PACKAGE_CEILINGS["conversation"] = 5072   # 2026-11-19 V2-941 (13.1, 13.2): born — the isolated conversation & turn manager's contract (types, envelopes, ports, config, telemetry); grows by one declared piece per commit of the phase; +272 commit 4 (13.19): the Store, in memory and on sqlite; +460 commit 5 (13.3, 13.4): the ear; +312 commit 6 (13.6, 13.7): the inbox; +172 commit 7 (13.10): the ledger; +45 fix: protocol names as enums, no word table in the package; +155 commit 8 (13.11): the composer; +599 commit 9 (13.5, 13.13, 13.14, 13.15): the effect gateway; +265 commit 10 (13.16, X5, the control sweep): the mouth, the reply channel, the focus; +8 the dispatch's status reading is a function, not a table; +834 commit 11 (13.8, 13.9, 13.12, 13.17, 13.18, 13.24): the manager and the package's test doubles; +0 the fence says what failed; +337 commit 12 (13.22): the P3 generator; the memory store copies on write; +1 the fenced count; +184 commit 13 (13.20, 13.21): the replay; the ear's reopen said in the envelope, a fall reset on open; +472 review fixes A (B1-B6, M6, M7, M10): the port guard, the run's exits, the sweep on its own; +1 the run's stops say what happened; +-3 the model stream ends by a sentinel; +122 review fixes B (M1-M5, M8, M9, minors); +1 the replay hands its mouth to the checks; +1 the account of the case; +91 commit 14 (13.23): the P8 fault injector; +114 review 2 (13.27): N1 a final request takes its intervention with it, N2 the sweep ticks the ear, P3 checks I9 per request; +110 review 2 (13.15, 13.9, 13.28): a held act waits for the voice or stays as an entry, a must-tell the model cannot word is said by the last-resort line, the sweep archives what is done; +42 review 2 minors: a gesture is the button producer's, the run closes the model's stream, a repeat by index, P3 on sqlite, the replay acts and hears itself; -237 v3.1 A1: the intervention is the unit (no revisions, no reopen); +55 A2 (13.29): the publication waits for the resumed voice; -74 A3 (13.30): three entries, the line owed by reference
_PACKAGE_CEILINGS["voice"] += 3   # same cause: the seven `conv_*` kinds get their observer family (`voice/observer._CAT`)
_TOTAL_MAX += 5075   # same cause
_PACKAGE_CEILINGS["conversation"] -= 420   # 2026-11-20 V2-941 v3.1 A4+A5: the linear manager and the minimal gateway (focus, holds, handles, delegations and grants gone)
_TOTAL_MAX -= 420    # same cause
_PACKAGE_CEILINGS["conversation"] += 71    # 2026-11-20 V2-941 v3.1 A6b (§1.6 bis E2-E6 + review TA-1..TA-5): the ear's successor at a close with the voice up, the bounded hold before a run starts, the turn's maximum, a stop that cancels what waits
_TOTAL_MAX += 71     # same cause
_PACKAGE_CEILINGS["conversation"] += 97    # 2026-11-20 V2-941 v3.1 A8: P3's generator delivers voice in a real provider's orders (end before the watermark, no fall between pieces, a background with no end) and judges six new properties
_TOTAL_MAX += 97     # same cause
_PACKAGE_CEILINGS["conversation"] += 257   # 2026-11-20 V2-941 v3.1 A6c (§1.6 ter + the review of A6–A8): the sentence-mark grace (a reply that waits for it, the eligibility wait), the hold over every contributing device, a wordless barge-in that resumes our line, a late turn split at what was delivered, P3's frozen design numbers and three actions
_TOTAL_MAX += 257    # same cause
_PACKAGE_CEILINGS["conversation"] += 70    # 2026-11-20 V2-941 v3.1 A6d (review of A6c): P3 judges §1.6 ter from the design's numbers, a line is resumed once and never its resumption, a noise that keeps rising
_TOTAL_MAX += 70     # same cause
_PACKAGE_CEILINGS["conversation"] += 80    # 2026-11-20 V2-941 v3.1 A9 (§1.6 quater): the model's own `complete` on its order sets the grace (reply and no_reply), P3 judges every order against the grace it got
_TOTAL_MAX += 80     # same cause
_PACKAGE_CEILINGS["conversation"] += 63    # 2026-11-20 V2-941 v3.1 A10 (review of A9): the liveness runs from his last piece in the batch, the silent close looks for his voice, the graces' order check, P3 at the product's liveness with a long thought in pieces
_TOTAL_MAX += 63     # same cause
_PACKAGE_CEILINGS["memory"] += 206    # 2026-11-20 V2-941 v3.1 B1: the conversation manager's rows in zaelar.db (conv_rows + conv_meta, schema v12) behind memory.api.conv, and memory.db.exclusive — the package's own sqlite store is deleted
_TOTAL_MAX += 281    # same cause, with the host (nucleo/conversation_host: its store, thread and clock) and its bench
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 243    # 2026-11-20 V2-941 v3.1 B2: the switch (session > account > env, failing closed), one conversation per account, the config from the genome (bounds and order) and the `Prefs` port, the proof of who opened the turns
_PACKAGE_CEILINGS["rules"] += 4      # same: the conversation's prefs become factory rows at scope `voice`
_PACKAGE_CEILINGS["server"] += 11    # same: GET /api/debug/conversation/<session>, read only
_TOTAL_MAX += 267    # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 142    # 2026-11-20 V2-941 v3.1 B3: the Model port over the fast client (the two orders as tools, whose a failure is) and the declarative prefix
_TOTAL_MAX += 142    # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 126    # 2026-11-20 V2-941 v3.1 B4a: the read tools of a switched session (search with no judge, widget, memory, self, catalogue), each class derived
_TOTAL_MAX += 126    # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 172    # 2026-11-20 V2-941 v3.1 B4b: the figures of a tool's output (§1.10 bis), the Memory port over the engine's readers, the Record port to the `conv` record
_TOTAL_MAX += 294    # same cause, with the package's text evidence, derived claims, the owed record and the lost voice (U44)
_PACKAGE_CEILINGS["conversation"] += 82    # 2026-11-20 V2-941 v3.1 B4c (review of B1-B4b): a run reads a window (the store's `view`, `recent`), idle opens no transaction, a derived figure names its operation and operands and a refused value cannot return derived
_PACKAGE_CEILINGS["memory"] += 35          # same: the indexed scan by state, the window query and its reader, the indexes
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 22    # same: the reply's loose figures counted, the store's view
_PACKAGE_CEILINGS["rules"] += 18           # same: the conversation's preferences only for an account with the manager switched on
_TOTAL_MAX += 179    # same cause, with the conversation's preferences only for a switched account (rules)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 264    # 2026-11-20 V2-941 v3.1 B5 (+47 opening off the loop): the funnel (typed lines and their guards, a waiter for the text channel), the boot with the engine's ports, the observer relay, the wall half of the mouth, the switch decided once per session
_PACKAGE_CEILINGS["nucleo/cli"] += 3       # same: the text channel's divert, behind the switch
_PACKAGE_CEILINGS["voice"] += 15           # same: the old reply's net and the data channel's divert, behind the switch
_TOTAL_MAX += 283    # same cause
_PACKAGE_CEILINGS["nucleo/pulse"] += 83     # 2026-11-20 V2-941 v3.1 B6: a notice CLAIMED for the manager's voice (`notice_claim.py`: claim, spoken, release, expired claims back on the retry pulse)
_PACKAGE_CEILINGS["memory"] += 22           # same: the notices store's conditional move, the claimed rows and the expired claims
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 63    # same: the Owed port over the notices ledger, wired in the boot
_TOTAL_MAX += 168    # same cause
_PACKAGE_CEILINGS["conversation"] += 1    # 2026-11-20 V2-941 v3.1 B7: a read's event carries its arguments, bounded (what the live passes judge the route by)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 9    # same: the text channel's answer carries its reads, the refused ones and its trace
_PACKAGE_CEILINGS["server"] += 4          # same: the proof endpoint reads `me`, this installation's account
_TOTAL_MAX += 14     # same cause
_PACKAGE_CEILINGS["conversation"] += 43    # 2026-11-20 V2-941 v3.1 B7b (the first live smoke): never silence on an unmatched figure (the `Words` port), never a text with no order, facts in the input labels, each close's stages, per-port budgets, a read's purpose
_PACKAGE_CEILINGS["memory"] += 11          # same: a sandbox's reset of one account's conversation rows
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 52    # same: who is who, what each read is for and the acts held in the prefix; the pack's words; the reset
_PACKAGE_CEILINGS["server"] += 23          # same: the sandbox's reset endpoint, refused on a real engine
_TOTAL_MAX += 129    # same cause
_PACKAGE_CEILINGS["conversation"] += 37    # 2026-11-20 V2-941 v3.1 B7c (the tester's live passes): an earlier session marked with its age; never silence after text with no order or at the step cap
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5    # same: INPUT declared as now, STATE's notes in another language; the pack's variants
_TOTAL_MAX += 42     # same cause
_PACKAGE_CEILINGS["conversation"] += 21    # 2026-11-20 V2-941 v3.1 B8a: `LinkGap` — a hole the line declared ends what the ear was hearing incomplete
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 73    # same: the ear's facts on the body, each seq applied once, in order (`ear_in.py`)
_PACKAGE_CEILINGS["voice"] += 143          # same: the provider's messages as the ear's facts on one wall clock (`ear_feed.py`), the ear's lossless lane in the body link with its declared gap
_TOTAL_MAX += 237    # same cause
_PACKAGE_CEILINGS["memory"] += 26          # 2026-11-20 V2-941 v3.1 B7d (the tester's live passes): a sandbox's reset forgets what the cases wrote (`forgetting.high_water`/`forget_after`) and fences the lease so no id names two conversations
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 63    # same: the reset in one place (`sandbox.py`); a provider's cut mid-body with nothing yielded re-sent whole; the orders and `complete` declared
_PACKAGE_CEILINGS["observability"] += 6    # same: a flow read by an id is its newest rows from `since` on
_TOTAL_MAX += 89     # same cause
_PACKAGE_CEILINGS["conversation"] += 20    # 2026-11-20 V2-941 v3.1 B7e: a failed run of typed entries answered in place with the language's line (`run._say_failed`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 8    # same: a derived claim's operation and operands required by the order's schema
_TOTAL_MAX += 28     # same cause
_PACKAGE_CEILINGS["voice"] += 228          # 2026-11-20 V2-941 v3.1 B8b: the voice session of the manager — every provider message to the ear first, the ear's own edges (E1) and our playback (`ear_tap.py`), the manual session asked of the body first (`child_session._conv`), the old turn's door answering nothing in it
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 65    # same: what the voice process built is the session's decision; the voice live for the owed lines; the holder's device (`voice_session.py`, `entry.device`)
_PACKAGE_CEILINGS["server"] += 8           # same: the voice process asks before it builds (`/api/voice/child/conv`)
_TOTAL_MAX += 307    # same cause
_PACKAGE_CEILINGS["conversation"] += 44    # 2026-11-20 V2-941 v3.1 B7f (the personas' runs): a refused figure restated, the honest line never twice in a row, each refusal recorded with the evidence's nearest figures (`claims.detail`), a text's figure whatever its sign, a reply after a refused act flagged
_TOTAL_MAX += 44     # same cause
_PACKAGE_CEILINGS["conversation"] += 121   # 2026-11-20 V2-941 v3.1 B7g (the audit of B4c–B7e): never silence made structural — a stalled run owes its line, a mouth that raises owes it; distinct operands; a figure as a person says it; an order as text and a no_reply after a refused act repaired; where a line came from (`says.origin`)
_PACKAGE_CEILINGS["nucleo/cli"] += 3       # same: a typed line the conversation could not take goes the old way
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 41    # same: the opener tries again with an alert, then hands each waiting line back to its door
_TOTAL_MAX += 165    # same cause, and the opener's retry and fallback (`entry._open`, `_give_up`)
_PACKAGE_CEILINGS["conversation"] += 30    # 2026-11-20 V2-941 v3.1 B7h (the audit's minors): P3 with the host's fixed lines and «never silence»; a stalled request with no run owed its line; a parked line waits the grace of the model's last reading
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 32    # same: the sandbox's two marks and its order (close, drain, the rest), its notices forgotten; English when the pack lacks a line; a proof counter counted on the conversation's side
_PACKAGE_CEILINGS["memory"] += 13          # same: the notices since a mark, forgotten in a sandbox only (`notices_store.high_water`/`forget_after`)
_PACKAGE_CEILINGS["voice"] += 12           # same: his wake phrase to the manager, counted apart (`agent_events._wake_reply`)
_PACKAGE_CEILINGS["nucleo/pulse"] += 4     # same: the retry reads expired claims only with the manager's host loaded
_PACKAGE_CEILINGS["nucleo/cli"] += 1       # same: only the text channel's door diverts (`run_turn(door=)`)
_PACKAGE_CEILINGS["server"] += 1           # same: the reset closes before the queue drains
_TOTAL_MAX += 151      # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 39   # same (13.90): the voice mouth's public `passage` — a card reading aloud says one passage at a time through the door our lines use, never over his voice, fed to the echo guard
_TOTAL_MAX += 46       # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 82    # 2026-11-20 V2-941 v3.1 B9: the mouth's voice half — a line said on the voice with its say_id, what sounded read back as its acks, a stop by the same door (`voice_mouth.py`, `entry.ack`)
_PACKAGE_CEILINGS["voice"] += 64           # same: `/voice/say` with `cut` and `spoken_chars`; the local cut rule in a manual session (`ear_tap.VadEdges._barge`)
_PACKAGE_CEILINGS["observability"] += 1    # same: a flow read from its start, or newest first (`order`)
_TOTAL_MAX += 147    # same cause
_PACKAGE_CEILINGS["voice"] += 75           # 2026-11-20 V2-941 v3.1 B8c (the 3b voice smoke): the ear taps the titular inside the fallback adapter, fails open, declares a gap when the titular falls and hears the stand-in's finals until it is back (`ear_tap.titular`, `Tap.titular_available`, `Tap.final_transcript`)
_TOTAL_MAX += 75     # same cause
_PACKAGE_CEILINGS["conversation"] += 25    # 2026-11-20 V2-941 v3.1 B8d (the audit of B7f–B9): a figure said rounded at most 5 % away, a percent only when said, a structured value exact (TH-4, `Evidence.percents`); an owed line whose mouth raises back to its ledger
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 94    # same: the ear's own turn number by boot and epoch, a new boot a gap (TH-1); the old way at every door when the conversation never opens, his voice told once (TH-2); a text's percents (`figures.percents`)
_PACKAGE_CEILINGS["voice"] += 35           # same: a stream's epoch and the gap of the one before; the mic closed clears and never commits, a commit counted where it happens (TH-3); the slow body said
_TOTAL_MAX += 154    # same cause
_PACKAGE_CEILINGS["conversation"] += 2     # 2026-11-20 V2-941 v3.1 B7i (the corpus's latency): the prompt carries its batch's channel; the collect window at 0
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 14    # same: each channel's length as data in the prefix, and its generous `max_tokens`
_TOTAL_MAX += 16     # same cause
_PACKAGE_CEILINGS["conversation"] += 15    # 2026-11-20 V2-941 v3.1 B8e (the 3b smoke): a voice with no words is a discard, never an entry; a batch with nothing said runs no model; P3 says no prompt carries an empty item
_PACKAGE_CEILINGS["voice"] += 3            # same: the epochs are the voice process's, one per stream of any session
_TOTAL_MAX += 18     # same cause
_PACKAGE_CEILINGS["conversation"] += 9     # 2026-11-20 V2-941 v3.1 B7j (the corpus's R15): a fixed line chosen by the language of the words it answers (`run._line`, `Words.line(near=)`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 45    # same: STATE, widgets and tasks as facts with plain labels, never the old turn's composed prose; the pack of his words' language
_TOTAL_MAX += 54     # same cause
_PACKAGE_CEILINGS["conversation"] += 15    # 2026-11-20 V2-941 v3.1 B8f (the 3b smoke): a no_reply after reading for his words is asked once for a reply, counted
_PACKAGE_CEILINGS["voice"] += 4            # same: a voice proved his by the local cut rule is sent again as his, so a wordless barge-in gives the line back
_TOTAL_MAX += 19     # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 25    # 2026-11-20 V2-941: the manager for his TEXT only — the typed doors by it, the voice on the old path (`switch.TEXT`, `typed_on`)
_TOTAL_MAX += 25     # same cause
_PACKAGE_CEILINGS["conversation"] += 14    # 2026-11-20 V2-941 v3.1 B7k (the final text suite): a failed run says its line before its request closes; a provider deadline with nothing from the model goes once to the stand-in (`ports.RELAY`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 27    # same: the text door waits for the end of a run the liveness closed (`entry._closed`), the model port asks the routing for the stand-in
_TOTAL_MAX += 41     # same cause
_PACKAGE_CEILINGS["conversation"] += 20    # 2026-11-20 V2-941 v3.1 B8g (the audit of B8c–B8e): a voice that lasted and was lost is told; an empty reply never published; a gap with nothing open said once
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 24    # same: an answer cut by its ceiling is a failure, the ceiling leaves room for the order; his voice lost ends the manual session
_PACKAGE_CEILINGS["voice"] += 48           # same: the main stream behind the adapter (recovery streams never heard), a reconnect inside a stream, the provider gone quiet while his voice is up
_TOTAL_MAX += 92     # same cause

_PACKAGE_CEILINGS["conversation"] += 23    # 2026-11-20 V2-941 v3.1 B7l (the B7k text re-run): a step with no order asked for it once, a run never ends with his request open (`unended`), a typed no_reply asked once, «I lost that» closes recovered
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 35    # same: the dropped orders named, a disposable engine's knobs to drive the relay live, the manager's stop reaching the old voice
_PACKAGE_CEILINGS["voice"] += 19           # same (the audit's TJ-1): with the manager for text only, a typed line cuts the old voice first
_TOTAL_MAX += 77     # same cause
_PACKAGE_CEILINGS["conversation"] += 11    # 2026-11-20 V2-941 v3.1 B7l (live): NOW is his local time with its zone — the `Clock` port's optional `zone`, written with its name and offset
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 8     # same: the host's clock reads the local zone at an instant
_TOTAL_MAX += 19     # same cause
_PACKAGE_CEILINGS["conversation"] += 89    # 2026-11-20 V2-941 v3.1 B7l (the final personas, the operator's D1/D2): a figure rests on his own words, an earlier read still valid, two reads at once, a scale; a run reads within its budget (`max_reads`, `read_wall_ms`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6     # same: the host's reader of figures handed to the conversation (`boot.readers`)
_TOTAL_MAX += 95     # same cause
_PACKAGE_CEILINGS["conversation"] += 34    # 2026-11-20 V2-941 v3.1 B7l («¿Y en avión?», the tester's observability gap): a derived result said rounded, the honest line's second wording, who answered on model_done and the close, what the model saw on `input` and `prompt`
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 64    # same: a duration read in every unit, its unit names from the language packs (`figures.durations`)
_TOTAL_MAX += 98     # same cause, with the packs' two new fields (`unverified_fact_alt`, `duration_units`)
_PACKAGE_CEILINGS["conversation"] += 24    # 2026-11-20 V2-941 v3.1 B7l (the audit of B7j–B8g, minor 4): a voice's first word written down, a successor that never spoke not owed on restart
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 13    # same, minors 1, 3, 5: the voice question for an undecided session, the account's «text» over a bare room flag, the notice after the voice ends
_PACKAGE_CEILINGS["voice"] += 5            # same, minor 7: our own echo at our line's start never sent again as his
_TOTAL_MAX += 42     # same cause
_PACKAGE_CEILINGS["conversation"] += 3     # 2026-11-20 V2-941 v3.1 B7l (mix-02): a derived figure may be a product, and cite his entry with no digit
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1     # same (es-11): ACTS says a held act is never done, promised or said as done
_TOTAL_MAX += 4      # same cause
_PACKAGE_CEILINGS["conversation"] += 25    # 2026-11-20 V2-941 v3.1 B10: the guards in front of the ear — a device's own phrase as voice (`LocalPhrase`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 135   # same: the guards (mic, echo, attention) as discards before the end, his stop as a control from its door, the switch turned off retires the conversation (`guards.py`, `controls.py`)
_PACKAGE_CEILINGS["voice"] += 5            # same: a body-link batch keeps room for the other events; the wake phrase as his phrase
_TOTAL_MAX += 165    # same cause
_PACKAGE_CEILINGS["conversation"] += 72    # 2026-11-20 V2-941 v3.1 B10b (the voice pass and the B7l–B10 audit): the ear asks the host's guards at every close and gives set-aside words back; a derived figure cites every evidence its operands are in, never read in a scale; half a thought is answered «I'm listening»; a stop is never a lost voice
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 89    # same: a stop is a control and never a line; echo by timing and containment over our last lines; the body's attention fed from the ear lane; the ambient tail reclaimed
_PACKAGE_CEILINGS["voice"] += 61           # same: an echo never cuts our line (`voice/echo_text.py`), a clean stream declares no gap, the agent's name is a key term of the provider
_TOTAL_MAX += 222    # same cause, with the packs' `listening`
_PACKAGE_CEILINGS["conversation"] += 5     # 2026-11-20 V2-941 v3.1 TK-3 lever: a derived result rounded to two significant digits at least (`DERIVED_MIN_SIG`)
_TOTAL_MAX += 5      # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3     # 2026-11-20 V2-941 v3.1 TK-1b: our answer re-anchors his attention window as it starts
_TOTAL_MAX += 3      # same cause
_PACKAGE_CEILINGS["conversation"] += 6     # 2026-11-20 V2-941 v3.1: the ear keeps only part of his words when the guards say so (a stop said with a question)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 43    # same: a stop read per sentence — the stop a control, the rest his line; a question back on our statement is never its echo
_TOTAL_MAX += 49     # same cause
_PACKAGE_CEILINGS["conversation"] += 7     # 2026-11-20 V2-941 v3.1 (the voice gate on 3ac67f2cc): a stop never gives a cut line back; the ambient tail's window is a threshold
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 12    # same: only what he said right before the name, in the same breath, comes back
_TOTAL_MAX += 19     # same cause, with the packs' `stop_keyterms`
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6     # 2026-11-20 V2-941: the host's twelve word tables paid as declared data — the reader of `declared.json`
_TOTAL_MAX += 6      # same cause
_PACKAGE_CEILINGS["voice"] += 40           # 2026-11-20 V2-941 v3.1 (the voice gate on 4d4fc3163): the device declares its echo cancellation (`mic_input.set_aec`), the local cut rule cuts wordless only with it on and compares his words with what was SENT (a word cut short included)
_PACKAGE_CEILINGS["server"] += 1           # same: the session lock carries the device's echo cancellation
_TOTAL_MAX += 41     # same cause
_PACKAGE_CEILINGS["conversation"] += 20    # 2026-11-20 V2-941 v3.1 (the voice pass on 1800c4bcc): a barge-in that cut our reply and ended silent is a fact in the window, never his words; a no_reply to his voice that did not cut us is asked once
_TOTAL_MAX += 20     # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 30    # 2026-11-20 V2-941 v3.1 (the operator's live test): a wake phrase of words the paid ear brought is never answered twice (`controls.local_phrase`, `ear_in.heard_lately`)
_TOTAL_MAX += 30     # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 34    # 2026-11-20 V2-941 (INI-042 #48): his spoken line is written once, as the old turn wrote it (`wall_lines`)
_PACKAGE_CEILINGS["conversation"] += 2                 # same cause: the accepted utterance carries his words
_PACKAGE_CEILINGS["voice"] += 3                        # same cause: the provider's final writes nothing in a session of the manager
_TOTAL_MAX += 39     # same cause
_PACKAGE_CEILINGS["memory"] += 16    # 2026-11-20 V2-941 (the F0 gate's boundary red): the facade's `drain` and `database`, so the conversation's store and a sandbox's reset no longer reach into `memory.db` / `memory.queue`
_TOTAL_MAX += 10     # same cause, less the two callers' own lines
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 19    # 2026-11-20 V2-941 (plan v3.2 C18): the old turn's brief is never paid while the manager holds the voice — `switch.holds_the_voice` read without loading the host, `legacy_call` counted on the proof (`legacy_jev_calls`)
_PACKAGE_CEILINGS["nucleo/turn"] += 2                  # same cause: the old turn's brief counts itself in that state
_PACKAGE_CEILINGS["voice"] += 1                        # same cause: the eager end of turn fires nothing in that state
_TOTAL_MAX += 9      # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 28    # 2026-11-20 V2-941 (plan v3.2 C2/C4/C5): our lines with the old turn's rows — owed when said, the line's trace the voice's from its start, the row at its end with what sounded (`WallMouth._sounded`)
_TOTAL_MAX += 29     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 29    # 2026-11-20 V2-941 (plan v3.2 C8–C10): the enrolled voice is a guard (`voice_lock`), a voice entry closed with no reply gives the window back (`guards.listen`), a cold turn says why the conversation began
_PACKAGE_CEILINGS["voice"] += 10                       # same cause: `voice_lock.admit_now`, the no-grace admit for a judge after the close
_PACKAGE_CEILINGS["conversation"] += 1                 # same cause: a silent end says whether his barge-in cut us
_TOTAL_MAX += 40     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 115   # 2026-11-20 V2-941 (plan v3.2 C16): a declared new mechanism — the turn as a unit for the Master and the viewer (`turns.py`: a `trace` «turno» per entry, `flow end` at its request's close, `merge` when absorbed, its id on our rows and on the voice's `bot_speech`)
_TOTAL_MAX += 115    # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 35    # 2026-11-20 V2-941 (the review of C2–C17): a line that never started claims nothing, a notice keeps its 🔔 card, a failed run ends its turn not ok, the run's turn chosen when it starts, a turn opened in a context of its own
_PACKAGE_CEILINGS["nucleo/pulse"] += 8                 # same cause: `notice_claim.paint`, a claimed notice's card when it sounds
_PACKAGE_CEILINGS["voice"] += 5                        # same cause: `proactive.paint`, the primitive's UI half alone
_TOTAL_MAX += 52     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 146   # 2026-11-20 V2-941 INI-042 #49 (the wall plan's commit 2/5): a declared new mechanism — the chat wall's actions with ids from a session of the manager (`wall.py`: his spoken line live then final, his typed line by its screen's `cid`, our line as it sounded)
_PACKAGE_CEILINGS["server"] += 1                       # same cause: `POST /api/chat` carries the screen's `cid`
_PACKAGE_CEILINGS["voice"] += 2                        # same cause: the typed door hands the `cid` on; a live wall update is never stored (W-1)
_TOTAL_MAX += 151    # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 103               # 2026-11-20 V2-941 (plan v3.2 §3, commit 1; +15 the split that keeps `run.py` under 800: `manager/stop.py`): a stop is a system action the model chooses — four orders and their scopes (`commands.Stop`), the first-order rule, the `stopped` close and its fixed line, the host's `Stops` port, a failed barge-in's line on the screen only
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3   # same day: `turns.NOT_OK` reads the package's own close labels — no word table (it had become the 504th)
_TOTAL_MAX += 105    # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5     # 2026-11-20 V2-941 (plan v3.2 §3, commit 2): the host's hands for a stop the model chose (`stops.py`, +62) and the four stops offered, less every reader of a stop in his words (`split_stop`, `orders_stop`, `ear_in._stopped`, the typed split, the stop branch of `for_ear`)
_TOTAL_MAX += 5      # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 180               # 2026-11-20 V2-941 (plan v3.2 §4, R3, commit 3): a declared new mechanism — our voice never starts while his voice is open (`manager/hold.py`: one predicate, a ready reply parked and never redone, the chunk he adds run with it in view, the two exits, the sweep and the owed lines held by it; the grace-parked reply moved beside it to keep `run.py` under 800)
_TOTAL_MAX += 180    # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 18                # 2026-11-20 V2-941 (plan v3.2 §4, R3, commit 4): a piece cut by its length with his voice still up waits for the next one (`mailbox._chained`), and at the monologue's ceiling the batch runs and its reply goes to the wall
_TOTAL_MAX += 18     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 14    # 2026-11-20 V2-941 (the wall review's W2-1): our line names every line of his it answers, by its id on the wall (a typed one's `cid`)
_TOTAL_MAX += 14     # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 8                 # 2026-11-20 V2-941 (the stop review, P-1/P-5): a no_reply is no order that spends the stop; a batch that cut our voice owes its line on the screen only
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 4     # same cause: the prefix's ceiling says why it is 650; a line owed on the screen only is never claimed for the voice
_TOTAL_MAX += 12     # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 35                # 2026-11-20 V2-941 (the R3 review, R3-A/B/C): `no_reply` says whether a chunk was not his, his words start the count again (`hold.his`), a stop drops the reply that waits (`hold.drop`), a monologue's reply goes by the usual rule at publication
_TOTAL_MAX += 35     # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 9                 # 2026-11-20 V2-941 (the R3 review, E6): a voice the host judged another person's holds nothing — one reader, `foreign_voice`, inside the one predicate (`hold.open_on`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 9     # same cause: the host's reader (`guards.foreign_voice`), on the holder only
_PACKAGE_CEILINGS["voice"] += 10                       # same cause: the enrolled voice's verdicts read without consuming them (`voice_lock.judged_other`)
_TOTAL_MAX += 29     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 48    # 2026-11-20 V2-941 + INI-042 #49 (the wall plan commits 3-4/5, the review's F3-1/F3-2 and minors): his spoken line pending until accepted, a successor without its predecessor's words, the open lines swept when the session leaves the manager (`wall.sweep`), the old wall's events of a session of the manager marked `conv`
_PACKAGE_CEILINGS["voice"] += 13                       # same cause: the replayed provider words, a typed line's announcement (with its `cid`) and the manager's notice card, marked
_TOTAL_MAX += 57     # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 27                # 2026-11-20 V2-941 (the operator's rule: what was never pronounced does not exist): the record is owed when our line ends, with what sounded (`record.heard`); a line of unknown sound is not in the input
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 8     # same cause: his line appended at his onset, ours started with nothing heard
_TOTAL_MAX += 35     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 15    # 2026-11-20 V2-941 (his live session; +5 measured together with 5b46bf059's style line): one heard number on the wall and the transcript (`heard_words`), and the echo guard reads a finished line by the tail of what sounded
_TOTAL_MAX += 12     # same cause, measured (the package `conversation` shrank by 3)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 26    # 2026-11-20 40f983eba (flows: one order is one flow — an accepted ear intervention folds into its turn, a discarded one ends and is counted), measured: its landing raised no ceiling
_PACKAGE_CEILINGS["observability"] += 5               # same cause (40f983eba): the flows' fold
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 49    # 2026-11-20 V2-941 (security and his live session): the vault gate at the manager's one door for his words (`guards.vault`, voice and typed), owed its line through the ledger
_PACKAGE_CEILINGS["conversation"] += 4                 # same batch: the ear's discard that keeps only the host's text (`DISCARD`), and a stall measured from when an intervention OPENED
_PACKAGE_CEILINGS["nucleo/turn"] += 4                  # same batch: the vault gate callable off a loop (`inspect_now`), one body for both
_PACKAGE_CEILINGS["voice"] += 1                        # same batch: a closed attention window names no mode (E-5)
_TOTAL_MAX += 92     # same causes, measured
_PACKAGE_CEILINGS["conversation"] += 47    # 2026-11-20 INI-078 F2 step 1: the gateway's third branch (a local act reserved once, sent by dispatch, a leaving one held), a run's act told where it stands, the read budget counting reads only; P3's I8 for F2
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 266   # same: the local acts carried to their existing doors (`acts.py`: canvas.apply, the panel event, the widget resolved against the catalogue) as declared data, and the state the old turn read (row 16: catalogue, on screen, connectors, draft, done, browser, days)
_TOTAL_MAX += 313    # same causes, measured
_PACKAGE_CEILINGS["server"] += 1    # 2026-11-20 (cee21eae0): the chat column and how each app sits reach the timeline — one line the commit did not declare
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 69   # 2026-11-20 INI-078 F2 step 1, the composition: every run carries what is open, the widget in front and an index; the rest is read by topic (`read_state`, `state_topics`) or by `read_widget` with its actions; a panel tab only among the declared ones
_TOTAL_MAX += 68     # same causes, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 96   # 2026-11-20 INI-078 F2 step 2: ONE generic widget_action (D-2) — a widget's declared action checked against its manifest, through the data-op door on the engine's loop, by its declared mode (a confirm asks on its row), its card brought when its output lives there; a message or a leaving act held
_TOTAL_MAX += 96     # same causes, measured
_PACKAGE_CEILINGS["conversation"] += 34    # 2026-11-20 INI-078 F2 step 3 (plan §3): the `Route` port — his words to what is open offered to the host's doors before any model, a take said and closed with no model paid
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 137  # same: his errands as declared acts to their one doors (`acts_tasks.py`: the errand gateway, resume among the declared pending rows, reopen, the one cancel door, unschedule, sign in), the switchboard as the `Route` (`routing.py`), the pending rows' ids in TASKS, what an act covers out of the held list
_TOTAL_MAX += 173    # same causes, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 43   # 2026-11-20 INI-078 F2 step 4: a message to its ONE owner — the model's send act and a widget's message act handed to `send.owner.intake` with his words, an open draft read first in the `Route`; the switch accepts every write held but the lanes it carries (`sends_by`)
_PACKAGE_CEILINGS["connectors"] += 5     # same: the exit switch's `all,-owner` — every lane held but those named with a minus (a lane added later stays held)
_TOTAL_MAX += 49     # same causes, measured
_PACKAGE_CEILINGS["conversation"] += 3     # 2026-11-20 INI-078 F2 step 5: the record's pair says how his words came (`channel`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 32   # same: his words of an answered batch filed by the memory agent (C14b), a note for support as an act of its own
_PACKAGE_CEILINGS["nucleo/input"] += 9     # same: `support_note.spoken`, the note the manager's model judged his words to be
_TOTAL_MAX += 44     # same causes, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 124  # 2026-11-20 INI-078 F2 step 6: the agent itself by its own doors (`acts_self.py`: rename, attention, his rules, its controls), the prefix built again when they change, STYLE from one source (`prefix.style_line`); the widget door split to `acts_widget.py` (acts.py was past 300)
_TOTAL_MAX += 124    # same causes, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 93   # 2026-11-20 INI-078 F2 step 7: a widget's life and pictures by their own doors (`acts_life.py`: a build as a code errand, delete/restore asked on their row, aliases, the images viewer)
_TOTAL_MAX += 151      # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 39   # same (13.90): the voice mouth's public `passage` — a card reading aloud says one passage at a time through the door our lines use, never over his voice, fed to the echo guard
_TOTAL_MAX += 46       # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 233  # 2026-11-20 INI-078 F2 step 7c (row 28): his network by its own doors (`acts_network.py`: a cluster joined after his yes on its row, a cluster message by the bridge's tag door said as sent or asked, a collaboration's goal, his friends' agents by name — the A2A bodies MOVED here from `nucleo/flash/tools_a2a.py`) and the `network` topic of read_state
_PACKAGE_CEILINGS["connectors"] += 2     # same: `meshkore.dispatch_tag` returns the bridge's answer (the text that left)
_PACKAGE_CEILINGS["nucleo/flash"] -= 74  # same: `tools_a2a.run` delegates to the manager's network door (the bodies moved)
_TOTAL_MAX += 161    # same causes, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 28  # 2026-11-20 INI-078 F2 step 7c (row 13): the listings hunt as a task act (`acts_tasks._listings`): his words to `search_listing.hunt` on the engine's loop, the fact and the rows with their evidence back to the model
_PACKAGE_CEILINGS["nucleo/acts"] += 13   # same: `search_listing.hunt`, the hunt with no face both channels run (`listings` keeps the old turn's face on top of it)
_TOTAL_MAX += 46     # same causes, measured
_PACKAGE_CEILINGS["nucleo/self"] += 63   # 2026-11-20 INI-078 F2 step 7c (row 10): the first-run presentation's one home for both turn paths (`nucleo/self/presentation.py`: said, its words, owed, settled by a reply that names the agent) — MOVED out of `nucleo/turn/prompt/packs/presentation.py`
_PACKAGE_CEILINGS["nucleo/turn"] -= 28   # same: the old pack reads the presentation from its new home
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 18  # same: the manager carries it as a PRESENT block while owed and settles it at the batch's record
_TOTAL_MAX += 53     # same causes, measured
_PACKAGE_CEILINGS["conversation"] += 11  # 2026-11-20 INI-078 F2 step 7b (V2-942 A2): the `Shortcut` port — a phrase the host knows verbatim, offered before the open doors, the run ending with origin `actionmap`
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 104  # same (+1: a silent handler of record.py says what failed): the action map as the manager's shortcut (`shortcut.py`: its exact lookup and act on the engine's loop, the act's receipt or a short ack) and its learning from the manager's runs (one declared canvas act, accepted, nothing read → a candidate)
_PACKAGE_CEILINGS["nucleo/actionmap"] += 8  # same (V2-942 T8): `watch.candidate`, one door for a candidate from either turn path, with its origin
_TOTAL_MAX += 123    # same causes, measured
_PACKAGE_CEILINGS["nucleo/events"] += 5   # 2026-11-20 INI-078 F2 7c (review): a message into a cluster and one to a contact's agent are leaving types of the one vocabulary (`cluster.send`, `a2a.message`), so the manager's gateway holds them while only the owner's lane is let go
_TOTAL_MAX += 5      # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 43  # 2026-11-21 INI-078 F2 F5: start_task's kind, class and surface with their choices read from their owners (`acts._owned_choices`), the errand's context at the model's word with his words (`acts_tasks.errand_context`), a build as a sure order
_PACKAGE_CEILINGS["nucleo/request"] += 5    # same: `kind.SURE`, the manager's build act read as his sure order (C4)
_PACKAGE_CEILINGS["nucleo/workers"] += 13   # same: the worker's first step from the errand's own `first_act` (`first_act._declared`, split out of `identified`)
_TOTAL_MAX += 61     # same causes, measured
# 2026-11-21 INI-078 F2 step 8, T1 (the leaves of the old turn MOVED to their owners, each leaving a one-commit shim
# that IS the new module): text_norm → nucleo/, negation → actionmap/, clarifying → acts/, segmenter → input/,
# site_catalog → routes/, spoken_lang → i18n/, refusal_line → request/. Moved lines, not new ones.
_PACKAGE_CEILINGS["nucleo (top)"] += 47
_PACKAGE_CEILINGS["nucleo/actionmap"] += 35
_PACKAGE_CEILINGS["nucleo/acts"] += 94
_PACKAGE_CEILINGS["nucleo/input"] += 337
_PACKAGE_CEILINGS["nucleo/request"] += 115
_PACKAGE_CEILINGS["nucleo/routes"] += 357
_PACKAGE_CEILINGS["nucleo/flash"] -= 1024
_TOTAL_MAX -= 39     # measured after the move (the shims replace the moved bodies)
# 2026-11-21 INI-078 F2 step 8: the confirm gate of a widget's act MOVED out of the voice providers to the widgets
# (`widgets/confirm_gate.py`): importing it no longer loads the old voice provider, and the conversation host reaches
# it without reaching the motor's internals. A one-commit shim stays at the old name.
_PACKAGE_CEILINGS["widgets"] += 330
_PACKAGE_CEILINGS["voice/engine/llm"] -= 335
_TOTAL_MAX += 7      # same: the shim, measured
_PACKAGE_CEILINGS["conversation"] += 14   # 2026-11-21: his words before any model split out of `conversation/manager/run.py` (`before_model.py`, its header and imports): run.py was over 800 lines
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1   # same day: the host's DOORS and TOPICS keyed by their functions' names, its own silences declared data (`own_silences`) — five word tables paid
_TOTAL_MAX += 15     # same causes, measured
# 2026-11-21 INI-078 F2 step 8, T2 (events, memory, state MOVED to their owners, one-commit shims at the old names):
# turn.flow_events → events/route, turn.thread_event → request/, flash.served_writes → circuit/, flash.presence → self/,
# flash.memory_cache → memory/state_cache, turn.vault_gate → memory/vault/gate. Moved lines, not new ones.
_PACKAGE_CEILINGS["memory"] += 418
_PACKAGE_CEILINGS["nucleo/circuit"] += 42
_PACKAGE_CEILINGS["nucleo/events"] += 83
_PACKAGE_CEILINGS["nucleo/request"] += 114
_PACKAGE_CEILINGS["nucleo/self"] += 80
_PACKAGE_CEILINGS["nucleo/flash"] -= 323
_PACKAGE_CEILINGS["nucleo/turn"] -= 372
_TOTAL_MAX += 42     # measured after the move (the shims' lines)
# 2026-11-21 INI-078 F2 step 8, T3 (the conversation's pieces MOVED to their owners): flash.titular_watch → llm/,
# flash.row_ask → widgets/results/, turn.launches → errands/, turn.turn_marks merged into nucleo/turn_marks.py,
# kickoff's note into i18n/kickoff.py, and `sanitize_reply` out of flash.dialog to `voice/reply_text.py` (what the
# cluster's composer reads). Moved lines; nucleo/acts +2 is two imports split by the move.
_PACKAGE_CEILINGS["nucleo (top)"] += 58
_PACKAGE_CEILINGS["nucleo/acts"] += 2
_PACKAGE_CEILINGS["nucleo/errands"] += 50
_PACKAGE_CEILINGS["nucleo/llm"] += 176
_PACKAGE_CEILINGS["voice"] += 60
_PACKAGE_CEILINGS["widgets"] += 84
_PACKAGE_CEILINGS["nucleo/flash"] -= 302
_PACKAGE_CEILINGS["nucleo/turn"] -= 107
_TOTAL_MAX += 22     # measured after the move (the shims' lines and the reply text's new header)
# 2026-11-21 INI-078 F2 step 8, T4 (the widget readers and what was prompt MOVED to their owners): flash.widget_read →
# widgets/read.py, prompt.catalogs → nucleo/self/catalogs.py, prompt.live_browser / live_browser_nav / live_sheet →
# widgets/navegador/live_lines, live_nav, live_sheet, prompt.live_record → nucleo/done_lines.py, and live_state's three
# readers of the screen → nucleo/surfaces.py. Moved lines.
_PACKAGE_CEILINGS["nucleo (top)"] += 221
_PACKAGE_CEILINGS["nucleo/self"] += 189
_PACKAGE_CEILINGS["widgets"] += 951
_PACKAGE_CEILINGS["nucleo/flash"] -= 281
_PACKAGE_CEILINGS["nucleo/turn"] -= 1031
_TOTAL_MAX += 49     # measured after the move (the shims' lines)
_PACKAGE_CEILINGS["conversation"] += 107   # 2026-11-21 E7d-1 (R-2): a declared new mechanism — an EVENT of the world enters the inbox with its source's authority (`EventBody`, producer `event:`, its policy row), runs alone by the host's `Events` port and never the model (`manager/events.py`), his words first
_TOTAL_MAX += 107    # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 93   # 2026-11-21 E7d-2 (R-2): the door of the world's events into the manager (`events_in.py`: a routed event handed over as an EVENT, its route kept by id, the `Events` port obeying it on the engine's loop, the old way when the conversation cannot open)
_PACKAGE_CEILINGS["nucleo/events"] += 11   # same: the pump's route obeyed by ONE body (`pump.obey`), the manager's door or the pump itself
_TOTAL_MAX += 104    # same causes, measured
_PACKAGE_CEILINGS["connectors"] += 82   # 2026-11-21 E7d-3 (R-2): a declared new mechanism — the cluster's own composer (`meshkore/compose.py`: its system as language data, one relayed call, only the errand its permission grants, the reply made sayable), replacing the old FlashBrain's cluster turn
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 68   # same (+1 an unreadable switch is logged): an event whose source hands in its own work runs it through the manager, started there and answered back (`events_in.run_as_event`)
_TOTAL_MAX += 150    # same causes, measured
_PACKAGE_CEILINGS["memory"] += 48   # 2026-11-21 E7d-4 (R-4): a declared new mechanism — forgetting by id, soft and undoable, and one valid pill by id (`api/forgetting.forget_ids`, `unforget_ids`, `pill`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 46   # same: the two memory acts by their own door (`acts_memory.py`: forget by id, correct through the one writer)
_TOTAL_MAX += 94     # same causes, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 82   # 2026-11-21 E7d-5 (R-1): a flow is a turn with a real step — the turn's flow end with the conversation's family, its real steps and the tasks it opened (declared `task_acts`), the acts run in their turn's trace (`turns.current`, `HostTools.call`), an event's run with a trace of its own and a flow only when it did something
_PACKAGE_CEILINGS["conversation"] += 5   # same: a close counts the run's real steps, never its repair steps (`run._real`)
_TOTAL_MAX += 86     # same causes, measured
_PACKAGE_CEILINGS["observability"] += 40   # 2026-11-21 E7d-6 (R-1): ONE definition of a session's counters (`flows.counts`: turns, flows with a real step, tasks, events, discards apart, folded flows nowhere) read by the session, the session list and the API, and the flows that stand (`flows.standing`)
_TOTAL_MAX += 40     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 12   # 2026-11-21 E7d-7 (R-3): the model answers a process by `task_answer` through the one delivery door, and the host's Route no longer routes a process before the model (the switchboard's call went)
_TOTAL_MAX += 12     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 29   # 2026-11-21 C1 (his live session): the send owner hears what of our line sounded (`routing.ours_heard`, from the mouth's end of a line) and reads his answer against our last line and his sentences before (`routing._his`)
_TOTAL_MAX += 29     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 29   # 2026-11-21 C4 (his live session): a widget act's receipt carries the card's answer, bounded, and why it was refused (`acts_widget.receipt`)
_PACKAGE_CEILINGS["conversation"] += 4   # same: a run at its step cap after an act landed says part was done (`lost_after_acts`), never «I lost that»
_TOTAL_MAX += 33     # same causes, measured
_PACKAGE_CEILINGS["nucleo/send"] += 17   # 2026-11-21 C3 (his live session): a confirmation he already heard is answered short and asked again, never read whole (`owner._still_asked`, its fact `send_still_asked`)
_PACKAGE_CEILINGS["nucleo (top)"] += 34   # same: ONE style line for the prefix and every worded line (`style_policy.line`, read by `wording._styled`)
_TOTAL_MAX += 45     # same causes, measured (the prefix's own style line moved out: -6)
_PACKAGE_CEILINGS["conversation"] += 15   # 2026-11-21 C6 (his live session): an act's claimed event carries its arguments and its receipt the door's status and answer, bounded (`outbox._shown`, `dispatch._shown`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1   # same: the send owner reads his words in the turn's trace (`HostRoute.take`)
_TOTAL_MAX += 22     # same causes, measured
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 2   # 2026-11-21 C7 (his live session): the distiller discards what he says about the assistant — its own instructions, the one place that decides what a turn leaves in memory
_TOTAL_MAX += 2      # same cause, measured
# 2026-11-21 INI-078 F2 step 8, T6–T8 (only the moves that LOWER the old-turn import count, 262 → 216; one-commit shims
# at the old names): turn.named_errand → errands/named, turn.task_recall → errands/, and to nucleo/acts/ flash's
# canvas_visibility (→ visibility), canvas_license (→ show_license), show_target, bulk_close, frontend, data_ops,
# payload_fill, redo_decision (→ redo), repair_grounding, direct_action. Moved lines; +5 elsewhere are imports split.
_PACKAGE_CEILINGS["nucleo/acts"] += 3127
_PACKAGE_CEILINGS["nucleo/errands"] += 465
_PACKAGE_CEILINGS["nucleo/request"] += 3
_PACKAGE_CEILINGS["nucleo/workers"] += 1
_PACKAGE_CEILINGS["voice/engine/llm"] += 1
_PACKAGE_CEILINGS["nucleo/flash"] -= 3038
_PACKAGE_CEILINGS["nucleo/turn"] -= 450
_TOTAL_MAX += 109    # measured after the move (the shims' lines and the split imports)
_PACKAGE_CEILINGS["conversation"] += 9   # 2026-11-21 C1 b (his live session): a door with its own dialogue is said as is — `ToolSpec.says`, the run's `door_line`, published with origin door and no second model call
_TOTAL_MAX += 8      # same cause, measured (the brief cut before it was net -1)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 24   # 2026-11-21 C4 review: an act's receipt has a TOTAL cap — its answer's fields first, the rest after, `…` counting what was cut, its why whole (`acts_widget.receipt`)
_TOTAL_MAX += 24     # same cause, measured
_PACKAGE_CEILINGS["nucleo (top)"] += 4   # 2026-11-21 C3 review: what a fact asks to say whole beats the style line (`wording.WHOLE`) — a style against repeating text sent nearly every confirmation to its one fixed line
_TOTAL_MAX += 4      # same cause, measured
# 2026-11-21 memory's boundary, after the old turn's batch T2: the vault gate moved into the vault imported a brain
# (`nucleo.acts.memory`) — the vault's spoken half moves to its owner (`memory/vault/spoken.py`, a one-commit shim at
# the old name), and the state cache is read through the facade (`memory.api.state_cache`)
_PACKAGE_CEILINGS["memory"] += 145
_PACKAGE_CEILINGS["nucleo/acts"] -= 138
_TOTAL_MAX += 7      # measured (the shim and the facade's lines)
# 2026-11-21 C2 A1 (the operator's decision P-2: one draft, its owner's): composing a message is declared once — a
# LOCAL direction and an `owner` in the event vocabulary, two composition types, `effects.event_of/acts_of` where a
# manifest meets it, `send.turn.composes` reading it by type (no widget's or action's name)
_PACKAGE_CEILINGS["nucleo/events"] += 12
_PACKAGE_CEILINGS["nucleo/send"] += 13
_PACKAGE_CEILINGS["widgets"] += 14
_TOTAL_MAX += 39     # measured (the manifest's three `event` fields are not counted as code)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6   # 2026-11-21 C2 C: with the owner's draft open, the model's composition is refused at the widget door (`acts_widget.OWNERS`)
_TOTAL_MAX += 7      # same cause, measured
_PACKAGE_CEILINGS["nucleo/send"] += 149   # 2026-11-21 C2 A2 (P-2, one draft): the owner's draft is the one in its card — `send/card.py` paints and takes it away through the card's own acts, read by type; a draft's ONE end point with its listeners (`draft._ended`, idle and replaced included)
_TOTAL_MAX += 149    # same cause, measured
# 2026-11-21 C2 A3: his hand on the open draft's box is the owner's — a registry of claimants by the owner its event type
# declares (`widgets/owners.py`, asked by the one funnel), the owner's claimant (`send/card.claim`), the box keyed by its
# chat when it is known and named exactly when discarded (mensajeria)
_PACKAGE_CEILINGS["nucleo/send"] += 37
_PACKAGE_CEILINGS["widgets"] += 31
_TOTAL_MAX += 68     # measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # 2026-11-21 C2 A4: with no draft open, the model's message to write opens the owner's draft instead of the card's box
_TOTAL_MAX += 2      # same cause, measured
# 2026-11-21 C2 P3 (the operator's decision P-3: the send seen whole, like a worker's playbook): its steps declared
# (`send/steps.json`, read by `send/steps.py`), every step the owner emits in its order's trace with a worker-shaped
# `task` card (`runner: send`), a later turn the owner takes folded into that flow (`routing.HostRoute.take`)
_PACKAGE_CEILINGS["nucleo/send"] += 80
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3
_TOTAL_MAX += 83     # measured
_PACKAGE_CEILINGS["conversation"] += 8   # 2026-11-21 C1 b review: the RESULT says a door's line (`says: door`), the line ends the run in `before_model.door` (out of run.py, at its 800 lines) and the calls of the same answer it never ran are named (`door_skipped`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # same: the send owner's line marked in `routing.send`
_TOTAL_MAX += 10     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 12   # 2026-11-21 C4 review: a receipt's field that does not fit is SHRUNK, never dropped — fewer items, shorter texts, a level deeper, then its JSON cut to the room (`acts_widget._fit`)
_TOTAL_MAX += 12     # same cause, measured
_PACKAGE_CEILINGS["nucleo/send"] += 3   # 2026-11-21 C2 P3 review: a send's card ends failed only when it FAILED — dropped, idle or replaced end ok with their outcome, «unconfirmed» says no ok
_TOTAL_MAX += 3      # same cause, measured
_PACKAGE_CEILINGS["nucleo/send"] += 2   # 2026-11-21 C2 A4 review: a message to write reaches the owner with its act — a message, never another act — and the message it names (`n`/`messageId`, no person) is read as the one it answers
_TOTAL_MAX += 2      # same cause, measured
_PACKAGE_CEILINGS["nucleo/send"] += 9   # 2026-11-21 C2 A2 review: a text he had begun in the box is never written over in silence — the card says what it replaced, the owner says so (`card._painted`, `send_box_had`)
_PACKAGE_CEILINGS["widgets"] += 1        # same: `drafts.write` answers what it replaced
_TOTAL_MAX += 10     # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 7   # 2026-11-21 C1 b review: what the stream does after a door's line is read in its own try — a provider late after the act never fails the answered run (`before_model.door`)
_TOTAL_MAX += 7      # same cause, measured
# 2026-11-21 C2 A3/A2 review: his Send is adopted with the card's RESULT — `owners.settle`, read after the act, so a send
# the card held leaves the draft open with his text — and a text of his the paint replaced is said first in the owner's
# next question (`card.lead`), never a line of its own
_PACKAGE_CEILINGS["nucleo/send"] += 42
_PACKAGE_CEILINGS["widgets"] += 16
_TOTAL_MAX += 58     # measured
_PACKAGE_CEILINGS["conversation"] += 7   # 2026-11-21 C1 b review: the look at a stream after a door's line is short (`before_model.DRAIN_S`): a provider that hangs never holds his next sentence
_TOTAL_MAX += 6      # same cause, measured
# 2026-11-21 C2 A3 review: with his hand's lane held, the card's read-only veto answers his Send at once (`card_send`,
# `lane.early(sends=…)`), a held send of a draft settles the order its ref names (`actions/send._held`), and what the
# owner says first is worded in front of a fixed confirmation too (`ask._led`)
_PACKAGE_CEILINGS["nucleo/send"] += 10
_PACKAGE_CEILINGS["widgets"] += 21
_TOTAL_MAX += 32     # measured
_TOTAL_MAX -= 221    # 2026-11-21 INI-078 F2, the unplug: the manager is the only path — the switch's modes, the fall back,
# the old turn's door in the voice and text entries and the old voice provider's build at a session's start went, measured
_TOTAL_MAX += 21     # same cause, with the typed door's report of the acts its run submitted and their receipts (`entry`)
_PACKAGE_CEILINGS["nucleo/send"] += 2   # 2026-11-21 word tables at their ceiling: the owner paints at any step of an open draft, the same (whom, text) twice paints nothing (`card._shown`) — its step labels were a table
_TOTAL_MAX += 4      # same, with the receipt's answer fields read from `declared.json` (`receipt_answer`) instead of a table
_TOTAL_MAX += 13     # 2026-11-21 INI-078 F2: the embedded voice is refused — said on his screen, the voice process built as always (`child_process.factory`, `asked_embedded`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 27   # 2026-11-21 INI-078 Q-7: there are no task lists — a live list a restart finds is archived with its steps, one pill (`ledger.lists_retired`); the list executor and its doors go
_TOTAL_MAX -= 916    # 2026-11-21 INI-078 Q-7: the list executor (`nucleo/batch`) is deleted, measured
_PACKAGE_CEILINGS["nucleo/dispatch"] += 6   # 2026-11-21 INI-078 Q-7 (step 1c): several things asked at once are several tasks — the dedup never folds a call into a sibling of the same run, live or parked (`_live_errands(but_run)`)
_TOTAL_MAX += 49     # step 1c measured with step 2 on top: the run carried to the dedup, the line cut said (`line_cut.py`)
_PACKAGE_CEILINGS["memory"] += 66   # 2026-11-21 INI-078 orchestrator step 2: the queue's columns (v13) and its three store doors — one insert, one atomic archive, the queue in order (`tasks_store.queue_*`)
_TOTAL_MAX += 184    # same cause, with `nucleo/queue` — the queue's one writer: the signals, their jump table, add and the view
_PACKAGE_CEILINGS["memory"] += 15   # 2026-11-21 INI-078 segregation: every task of the queue has its short number (#7), one per install and never reused — given with its row in one transaction (`tasks_store.queue_insert`, `sys_kv[tasks.next_num]`)
_PACKAGE_CEILINGS["nucleo/queue"] += 2   # same cause: the number rides the row and its events
_PACKAGE_CEILINGS["nucleo/queue"] += 5   # 2026-11-21 review of step 2: urgent is ONE rule (`URGENT`, `_head`) and the lock is reentrant
_PACKAGE_CEILINGS["memory"] += 1    # 2026-11-21 review: the task number's counter says a factory reset starts it again at 1
_PACKAGE_CEILINGS["nucleo/queue"] += 201   # 2026-11-21 INI-078 step 3+4: the lanes (one task at a time per owner, its turn given by the beat, a waiter woken when its task leaves) and the boot that takes the queue's tasks back
_PACKAGE_CEILINGS["nucleo/circuit"] += 13  # same step: his commission is born a task of the queue (`ledger.opened` → `queue.add`), its state its lane's
_PACKAGE_CEILINGS["nucleo/pulse"] += 11    # same step: the beat starts the queue's next task; rehydration leaves the queue's tasks to it
_PACKAGE_CEILINGS["memory"] += 10          # same step: a row born before it was a task is adopted by the queue in the same transaction
_TOTAL_MAX += 197    # same step, measured: the semaphore, `max_parallel` and its settings row went (−), the lanes came (+)
_PACKAGE_CEILINGS["nucleo/whisper"] = 554   # 2026-11-21 INI-078 L1 / V2-942 W1: the whisperer moves out of the old turn, OFF and with no subscriber
_PACKAGE_CEILINGS["nucleo/turn"] = 8251     # same move; the old turn only falls from here
# 2026-11-21 INI-078 L1 B2: what something live reaches in the old turn MOVES to its owner (`self/identity`, `matching.same_errand`,
# `errands/{named.ask_of, open_flows, first_rows_notice}`, `results/asked_facts`, `pulse/say_soon`); the old copies stay one
# commit, for the engine that imports lazily, and go with the old turn (B7) — these ceilings fall back with it
_PACKAGE_CEILINGS["nucleo (top)"] = 9301
_PACKAGE_CEILINGS["nucleo/errands"] = 3321
_PACKAGE_CEILINGS["nucleo/pulse"] = 5468
_PACKAGE_CEILINGS["nucleo/self"] = 815
_PACKAGE_CEILINGS["widgets"] = 49116
_TOTAL_MAX += 154
_PACKAGE_CEILINGS["nucleo/queue"] += 64    # 2026-11-21 INI-078 steps 3-4: an ended task leaves the queue for ONE pill (`_remember`), the old writers reach it as signals (`wrote`), a waiter finds its task gone or waiting; the list migration moved here from the ledger
_PACKAGE_CEILINGS["nucleo/circuit"] += 23  # same step: the ledger's and the waits' writers send a task of the queue its signals; `settle` ends one by archiving it
_PACKAGE_CEILINGS["nucleo/errands"] += 19  # same step: a reference finds a task that left the queue by its pill (`task_recall.candidates`)
_PACKAGE_CEILINGS["nucleo/workers"] += 13  # same step: the workers' writers as signals; the one done line keyed by its row, shaped by the genome's rule
_PACKAGE_CEILINGS["memory"] += 42          # same step: a generic write never touches a task of the queue (`queue_patch` is its door); the pills of the tasks that left, read by words (`task_pills`)
_PACKAGE_CEILINGS["observability"] += 1    # 2026-11-21: a flow's own `end` marker is not a family it went through
_TOTAL_MAX += 167    # same steps, measured (the «done» tab of the processes column went)
# 2026-11-21 INI-078 L1 B3: the same from nucleo/flash — images, op_receipt, op_pending, worker_note_relay and close_words to
# acts, resume and web_login to request, the dictated rule's door to `rules/spoken`, errand_sheet to the browser widget and
# a card's name in his language to `widgets/names`; the old copies go with the old turn (B7)
_PACKAGE_CEILINGS["nucleo/acts"] += 744
_PACKAGE_CEILINGS["nucleo/request"] += 112
_PACKAGE_CEILINGS["rules"] += 72
_PACKAGE_CEILINGS["widgets"] += 245
_TOTAL_MAX += 1191
_TOTAL_MAX -= 481   # 2026-11-21 INI-078 L1 B4: the old brief's readings cut where the kept code read them; send/gate goes
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 85   # 2026-11-21 INI-078, the chat wall of one writer: the engine writes the lines the page's old-path writer drew (`wall_notes.py`: a notice's 🔔 line, the record line, an errand's reference box), the last line it wrote kept for the notice's check (`wall.last_line`)
_PACKAGE_CEILINGS["nucleo (top)"] += 2                # same cause, measured on the rebased tree: an errand's box written by its writer (`chat_refs._emit`)
_TOTAL_MAX += 155    # same cause, measured on the rebased tree: the three writers, their calls from two emitters (the client's old-path writer and its branches went, −578 lines of JS)
_PACKAGE_CEILINGS["nucleo/circuit"] += 2   # same cause: the answered question's record line written by its writer (`ask_trace.resolved`)
_TOTAL_MAX += 2      # same cause: that record line's call (the drained notice's line rides an import merged in `notices.py`)
_TOTAL_MAX += 46     # S1 + S2, measured: the record and its auditor's reader (`nucleo/audit/route.py`) came, the fold in the dispatcher (`_fold_into`, `_absorb_into`, the dedup's events) went
_PACKAGE_CEILINGS["memory"] += 18          # 2026-11-21 review of step 3+4: a generic write that meets a task of the queue is refused OUT LOUD, naming its writer (`tasks_store._refused`)
_PACKAGE_CEILINGS["nucleo/queue"] += 14    # same review: a second session for a waiting task leaves; the pill is written outside the lock (`_apply`)
_TOTAL_MAX += 33     # same review, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 121  # 2026-11-21 INI-078 segregation S1: every decided batch leaves ONE `route` record (`route.py`: what the decider saw and chose, wired to the ports), measured
_TOTAL_MAX -= 1448   # 2026-11-21 INI-078 L1 B5: the embedded voice session, the filler and the prewarm of the old voice node go; the typed line has one door
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 146  # 2026-11-21 INI-078 segregation S3: OPEN, his tasks by #number (`open_block.py`), and the acts by number (`task_say`, `task_priority`, `task_move`, `stop_task`); a widget's held row resumes through its own act
_PACKAGE_CEILINGS["nucleo/queue"] += 7     # same: the queue in its one order, for both views (`ordered`)
_TOTAL_MAX += 101    # same, measured: the old TASKS composition and the task rows of `pending_work` went
_PACKAGE_CEILINGS["nucleo/send"] += 66     # 2026-11-21 INI-078 step 6 + S4: a message is a task of the send lane (`row.py`: its row, its draft in `progress`, back after a restart) and the model's acts on it by #number (`by_number.py`); the RAM queue and the pre-model read went
_PACKAGE_CEILINGS["nucleo/queue"] += 3     # same: the boot brings the open draft back from its row
_TOTAL_MAX += 282    # same, measured (and OPEN says what it could not read)
_PACKAGE_CEILINGS["nucleo/audit"] += 46    # 2026-11-21 INI-078 S1 review: the auditor's reader gives each decision the signals that followed it (`hints`: undone, redrafted, stopped soon, a number not open, refused)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 11  # same: the `route` record holds the DRAFT the model read, an act the gateway refused (`refused:<reason>`) and why a door failed
_TOTAL_MAX += 57     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 1   # 2026-11-21 INI-078 S3 review: his column keeps his errands with people (their mirror rows) after the queue's tasks
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1   # 2026-11-21 INI-078 L1 B6: `wall_notes` says why the open cards were not read instead of a silent `return False`

# 2026-11-21 INI-078 L1 B6+B7: the old turn deleted (nucleo/turn, nucleo/flash, the old voice node, the dead acts, the
# play, the old switchboard route) — every package measured again and held at what landed
_PACKAGE_CEILINGS["config"] = 2344
_PACKAGE_CEILINGS["nucleo (top)"] = 8932
_PACKAGE_CEILINGS["nucleo/actionmap"] = 711
_PACKAGE_CEILINGS["nucleo/acts"] = 3665
_PACKAGE_CEILINGS["nucleo/circuit"] = 4438
_PACKAGE_CEILINGS["nucleo/cli"] = 3306
_PACKAGE_CEILINGS.pop("nucleo/context_packs", None)
_PACKAGE_CEILINGS["nucleo/daemon_egress"] = 739
_PACKAGE_CEILINGS["nucleo/dispatch"] = 2678
_PACKAGE_CEILINGS["nucleo/energy"] = 2092
_PACKAGE_CEILINGS["nucleo/errands"] = 3248
_PACKAGE_CEILINGS.pop("nucleo/flash", None)
_PACKAGE_CEILINGS["nucleo/input"] = 555
_PACKAGE_CEILINGS["nucleo/llm"] = 2296
_PACKAGE_CEILINGS.pop("nucleo/play", None)
_PACKAGE_CEILINGS["nucleo/request"] = 2605
_PACKAGE_CEILINGS["nucleo/send"] = 2475
_PACKAGE_CEILINGS.pop("nucleo/susurro", None)
_PACKAGE_CEILINGS["nucleo/switchboard"] = 385
_PACKAGE_CEILINGS.pop("nucleo/turn", None)
_PACKAGE_CEILINGS["nucleo/workers"] = 10838
_PACKAGE_CEILINGS.pop("nucleo/workflows", None)
_PACKAGE_CEILINGS["rules"] = 1559
_PACKAGE_CEILINGS["server"] = 7241
_PACKAGE_CEILINGS["voice"] = 13384
_PACKAGE_CEILINGS.pop("voice/engine/llm", None)
_PACKAGE_CEILINGS["widgets"] = 49269
_PACKAGE_CEILINGS["nucleo/jev"] = 839   # +1 (+2 for `jev.VETO`, the confidence a verdict refuses at, read where `turn.verdicts` read it, −1 for an unused import)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3   # the life door hands the act's reservation to the picture viewer's mount (`turn:<effect>`), the arbiter's provenance
_TOTAL_MAX = 196157
_PACKAGE_CEILINGS["nucleo/queue"] += 34    # 2026-11-21 INI-078 #5 (a): an open task lives until its own time (`lives_until`, `lives_for`, `expired`, `next_expiry`); an ended one is archived in place
_PACKAGE_CEILINGS["nucleo/pulse"] += 11    # same: the pulse wakes for a task's end of life and says it once
_PACKAGE_CEILINGS["nucleo/send"] += 2      # same: a draft's task is the open one (an archived row is no draft)
_TOTAL_MAX += 9      # same, measured (the pills' reader `task_pills` went: the archived row is found by the search)
_PACKAGE_CEILINGS["nucleo/workers"] += 9   # 2026-11-21 INI-078 L1 B9: `claude_map`, `claude_start` and `session_events` import their package module last, so importing the part first no longer hits the half-built cycle
_TOTAL_MAX += 3     # same, measured (the import moves, net of the B9 comment and test edits)
_PACKAGE_CEILINGS["nucleo/queue"] += 25    # 2026-11-21 INI-078 #5 (b): a task that ended a moment ago is listed (`recent`, its window a rule) and reopened at the head of its lane (`reopen`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 28  # same: his words reopen the SAME task by the one continuation door (`reopen.on_words`, `_relaunch` shared with a criteria change); the ledger's continuation reopens an archived task of the queue
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 29  # same: OPEN lists the tasks that ended a moment ago; `task_say` on one reopens it
_TOTAL_MAX += 82     # same, measured
_PACKAGE_CEILINGS["conversation"] += 3   # 2026-11-21 INI-078: the run's last step refuses every call with the reason to answer now (`STEPS_DONE`), as the reads' budget does
_PACKAGE_CEILINGS["widgets"] += 4        # 2026-11-21 contacts f7f375eab (a linked Google account read like every other source), landed without its delta; recorded here
_PACKAGE_CEILINGS["conversation"] += 143  # 2026-11-21 V2-943: the cover line at a tool's seam, ARRIVED settled by the answer, the run cut where it waits (`cut_waiting`, `effect_open`) — landed without its delta; recorded here
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 174  # same: `cover.cover_line` (Jev over the pack's catalog), `Owed.arrived`, the widgets index naming the acts that leave, a group act handed to the send owner
_TOTAL_MAX += 283    # same two, plus the group members by phone and their failure said by WHO (connectors), measured
_PACKAGE_CEILINGS["conversation"] += 30   # 2026-11-21: `run.py` back under its 800-line file ceiling — the cover to `manager/cover.py`, the cut to `stop.cut`, his words' evidence to `claims` (their module headers)
_TOTAL_MAX += 30     # same, measured
_PACKAGE_CEILINGS["widgets"] += 70       # 2026-11-21: who is in one of his groups — `add_to_group` / `remove_from_group`, one handler beside `create_group`, its people by the same search
_PACKAGE_CEILINGS["connectors"] += 42    # same: the bridge's `/group/participants` by `phoneJid`, WhatsApp's and Telegram's members op on the group queue's drain
_PACKAGE_CEILINGS["nucleo/events"] += 4  # same: its declared event type, `messaging.group_members`
_TOTAL_MAX += 125    # same, measured
_PACKAGE_CEILINGS["conversation"] += 94   # 2026-11-21: nothing stays in OPEN for ever — the clock's turn sweeps the reservations (`dispatch.sweep`: withdrawn, a door's receipt, `unresolved` past `effect_unknown_ms`, owed once), an effect names its act, a stop is a fact in the window
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5   # same: the host's `Tools.receipt` (a card brought under the reservation), «we don't know whether X went through» worded from the pack
_TOTAL_MAX += 113    # same, measured
_TOTAL_MAX += 8      # same two, measured
_PACKAGE_CEILINGS["nucleo/self"] += 16     # 2026-11-21 the connectors block names every built connector, connected or not (`catalogs.built_line`, node 7.137)
_PACKAGE_CEILINGS["widgets"] += 8          # same day: ONE widgets index with every offered action, read by both catalogues (`brief.index`, node 7.136)
_TOTAL_MAX += 31     # same, measured (net of the state block's per-widget lines, which went)
_PACKAGE_CEILINGS["conversation"] += 2    # 2026-11-22: an entry a stop closed keeps its words, marked as answered then (`compose.STOPPED_THEN`)
_TOTAL_MAX += 2      # 2026-11-22: an entry a stop closed keeps its words, marked as answered then (`compose.STOPPED_THEN`) — measured
_PACKAGE_CEILINGS["widgets"] += 168      # 2026-11-22: the messaging GROUP screen — one platform-agnostic group model (`mensajeria/groups.py`: members, messages, files, its tab), `open {tab}`, members asked through the chat list's own queue, and the card's read names the chats of his real list (`chatlist.answer`)
_PACKAGE_CEILINGS["connectors"] += 62    # same: one chat's info answer on `connector.chats` (`chat_id`, never moving the cursor), WhatsApp's `/chat/:id` members and Telegram's `iter_participants` on the chat-list drain
_TOTAL_MAX += 230    # same, measured
_TOTAL_MAX -= 513    # 2026-11-22: the word readers of `nucleo/danger.py` went; the parked question is worded by the class — measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 57   # 2026-11-22 C5 K1: the canvas door takes what only the phrase shortcut did — `close_widget` with `widget: "all"` (the one bulk close and its receipt) and the live-work guard (`acts_canvas.py`); the shortcut's deletion gives it back
_TOTAL_MAX += 56     # same, measured
# 2026-11-22 C5 K3: the phrase table that acted before the model is gone — `nucleo/actionmap/`, the manager's shortcut
# and its port, its store and table DDL, the genome's `alias` gene and its absorption; every ceiling it moved goes down
del _PACKAGE_CEILINGS["nucleo/actionmap"]
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 103
_PACKAGE_CEILINGS["memory"] -= 171
_PACKAGE_CEILINGS["genome"] -= 84
_PACKAGE_CEILINGS["nucleo/self"] -= 33
_PACKAGE_CEILINGS["server"] -= 13
_PACKAGE_CEILINGS["conversation"] -= 10
_PACKAGE_CEILINGS["voice"] -= 10
_PACKAGE_CEILINGS["config"] -= 6
_PACKAGE_CEILINGS["nucleo (top)"] -= 6
_PACKAGE_CEILINGS["nucleo/routes"] -= 2
_PACKAGE_CEILINGS["nucleo/acts"] -= 1
_TOTAL_MAX -= 1150   # same, measured
_PACKAGE_CEILINGS["nucleo/acts"] += 6   # 2026-11-22 C5 audit: a bulk close takes `keep` (cards with live work behind them are never closed) and gives its own record once (`bulk_close.take_last`)

_PACKAGE_CEILINGS["config"] += 43   # 2026-11-24 INI-042 #54: his time zone, one source — the screen says it, `settings.note_zone` keeps it and sets it on the process
_PACKAGE_CEILINGS["server"] += 3    # same: `/events?tz=` hands the screen's zone to it
_TOTAL_MAX += 47     # same, measured
_TOTAL_MAX += 3      # 2026-11-24 R2 (voz a tope): an entry that makes no sense is asked about, never answered with our last line again — the prefix rule and its token ceiling
_TOTAL_MAX += 3      # 2026-11-24 d3bd436b2 (node 4.622): the interim's lag timed on the engine side — measured, it landed over the ceiling
_PACKAGE_CEILINGS["conversation"] += 21   # 2026-11-24: a failed run and what he is told split out of `conversation/manager/run.py` (`failed.py`, its header and imports): run.py was over 800 lines
_TOTAL_MAX += 23     # same, measured
_PACKAGE_CEILINGS["widgets"] += 303      # 2026-11-28 V2-952 (4.702): the video widget's calm feed — `youtube/home_feed.py` (one bounded refresh over the per-channel cache for his and the account's channels, the related channels his channels feature, the watched state), its faces (`js/faces.js`, `js/watched.js`, `js/style_feed.js`) and the «hace 1 m» month parse; the old catalogue shelves went
_PACKAGE_CEILINGS["connectors"] += 18    # same: the account says WHICH channels it subscribes to (`video/service.subscriptions`), its uploads ride the widget's cache
_TOTAL_MAX += 321    # same, measured
_PACKAGE_CEILINGS["nucleo/request"] += 14    # 2026-12-04 INI-042 E1 (node 2.1898): words that are not his yes to a one-step act of ours are delivered as not confirmed — `consent_ask.unconfirmed`, the structural rule (no reader stood behind an inline row: its question was said again turn after turn)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 8    # same: `task_say` hands them over as the declared no and returns the act that did not run (`not_done`), never the question
_TOTAL_MAX += 23     # same, measured
_PACKAGE_CEILINGS["memory"] += 394    # 2026-12-07 INI-084 step 1 (node 2.1920): an entry knows its day and its people — the zone-free wall/instant interval (`intervals.py`), edge types declared by their owner and walked only when declared, relations replaced on sync and carried on supersede (`edges.py`), `recall(who=, on=)` with the day bound in SQL and a series asked of its piece (`api/relations.py`), schema v16 and its unhang; a day it cannot read is said (`intervals.day_of`); `who=` bound by the day in SQL and any cut said with its count (R1); what v16 deletes is kept in `edges_v16_about` with its restore (`RESTORE_V16`, R3)
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 181    # same: the one sync places each declared entry — its interval, its people through the directory's own verdict, the series hook with a time budget (`record_relations.py`), two phases in `records.sync`, the people an entry names before the entries naming them
_TOTAL_MAX += 707    # same, measured (+ agenda `record.occurs`, contactos `record.resolve`, `widgets/mint.py`, the recall tool's who/on)

_TOTAL_MAX += 40     # 2026-12-07 INI-084 D2 (node 2.1921): an attendee given as an address is the row that carries it — the directory's account keys read by `contactos/record.resolve`
_raise("nucleo (top)", 155)    # 2026-12-09 runtime off `.meshkore/` (node 7.162): the one resolver of what a running engine owns — `credentials_dir`/`logs_dir`/`runtime_dir` and the copy-forward of an older install's tokens (`legacy_adoption`: locked, atomic, deletable)
_raise("nucleo/jev", 1)    # same: the key file read through the resolver
_raise("search", 1)    # same
_raise("voice", 5)    # same: its log and pid folders through the resolver

_raise("nucleo/pulse", 4)    # 2026-12-09 V2-962 R6: the diary is rotated where it lives (`_dir_of`)

_raise("widgets", 149)    # 2026-12-09 INI-090 S5 (node 13.271): a pick meets the request's condition or none acts — `rows.pick` (the generic resolver, a number compared as a number, a dotted collection key), the funnel's pick door (`server_api._picked`), the video card's receipt rows with their fields and its fetching acts' condition
_raise("search", 51)    # same: the video door's rows carry an ISO `published_on` read from the provider's own stamp (`published_on`, `duration_s`, `with_fields`) and a music candidate its year, album and length
_raise("nucleo/circuit", 23)    # same: the pick's end state checks the condition on the row the card reports it acts on (`spec._picked`, `baseline.hits` `acted`)
_raise("nucleo/energy", 76)    # a declared new mechanism: ONE row per provider host (`providers.py`), which three host tables and three reasoning rules (keys, egress, model_spec, the voice and judge paths) now read; the tables it replaced shrank in `nucleo/energy` and `nucleo/llm`
_raise("nucleo/energy", 7)    # same mechanism: inference.net's provider row, its egress upstream and its price (the voice brain titular)
_raise("widgets", 73)    # 2026-12-15 V2-952: stable stream identities and subscription adapters for library and download catalogues.
_raise("widgets", 95)    # 2026-12-15 V2-952: merge account subscriptions by ID and resolve spoken references in the visible collection.


_TOTAL_MAX -= 360  # Retired independent question and retry paths.


_raise("nucleo/queue", 196)  # Durable playbook handoff, receipt and orphan recovery for explicit priority.
_raise("nucleo/workers", 29)  # Reap and account for a checkpointed worker across repeated cancellation.
_PACKAGE_CEILINGS["nucleo/workers"] -= 3  # Existing room.
_raise("nucleo/cli", 4)  # Carry the verified cursor and guard the bridge while the owner yields.
_PACKAGE_CEILINGS["nucleo/cli"] -= 4  # Existing room.
_raise("nucleo/dispatch", 1)  # Register one carrier for the current cursor before opening the task.
_PACKAGE_CEILINGS["nucleo/dispatch"] -= 53  # Existing room.


def test_the_total_only_shrinks():
    total = sum(_package_totals().values())
    assert total <= _TOTAL_MAX, f"the product grew to {total} lines (ceiling {_TOTAL_MAX}) — raise it only for a declared new mechanism, cause beside it (modularity §8), or split the code"
    assert _TOTAL_MAX - total <= 200, f"the total ceiling is slack ({_TOTAL_MAX} over {total}): lower it to what landed"


#: The bare package raises written before `_raise` existed (2026-12-07): this count may only fall. A new one is
#: `_raise(pkg, n)`, so a package's raise is never left out of the total again.
BARE_PACKAGE_RAISES = 948
#: The bare total raises written before `_raise` existed: this count may only fall too. A raise of the total that
#: names no package is slack that hides a package raise left out of it.
BARE_TOTAL_RAISES = 594


def _bare_package_raises(src: str) -> int:
    return len(re.findall(r'(?m)^_PACKAGE_CEILINGS\[[^\]]+\] \+= ', src.split("def _raise(", 1)[1]))


def _bare_total_raises(src: str) -> int:
    return len(re.findall(r'(?m)^_TOTAL_MAX \+= ', src.split("def _raise(", 1)[1]))


def test_a_package_raise_raises_the_total():
    got = _bare_package_raises(Path(__file__).read_text(encoding="utf-8"))
    assert got <= BARE_PACKAGE_RAISES, (f"{got - BARE_PACKAGE_RAISES} package ceiling(s) raised with a bare `+=`: "
                                        "declare with `_raise(pkg, n)`, which raises the total by the same n")
    got = _bare_total_raises(Path(__file__).read_text(encoding="utf-8"))
    assert got <= BARE_TOTAL_RAISES, (f"{got - BARE_TOTAL_RAISES} bare `_TOTAL_MAX +=` line(s): raise the package "
                                      "that grew with `_raise(pkg, n)`, which raises the total by the same n")


def test_disarm_a_bare_raise_is_counted():
    src = Path(__file__).read_text(encoding="utf-8")
    assert _bare_package_raises(src + '\n_PACKAGE_CEILINGS["widgets"] += 1\n') == _bare_package_raises(src) + 1
    assert _bare_package_raises(src + '\n_raise("widgets", 1)\n') == _bare_package_raises(src)
    assert _bare_total_raises(src + '\n_TOTAL_MAX += 1\n') == _bare_total_raises(src) + 1
    assert _bare_total_raises(src + '\n_raise("widgets", 1)\n') == _bare_total_raises(src)
    global _TOTAL_MAX
    before = (_TOTAL_MAX, _PACKAGE_CEILINGS["widgets"], _PACKAGE_CEILINGS["memory"])
    try:
        _raise("widgets", 3)
        _raise("memory", 2, moved_from="widgets")
        assert (_TOTAL_MAX, _PACKAGE_CEILINGS["widgets"], _PACKAGE_CEILINGS["memory"]) == (
            before[0] + 3, before[1] + 1, before[2] + 2)
    finally:
        _TOTAL_MAX, _PACKAGE_CEILINGS["widgets"], _PACKAGE_CEILINGS["memory"] = before


def test_a_package_only_shrinks():
    totals = _package_totals()
    over = [f"{pkg}: {n} > {_PACKAGE_CEILINGS[pkg]}" for pkg, n in sorted(totals.items())
            if pkg in _PACKAGE_CEILINGS and n > _PACKAGE_CEILINGS[pkg]]
    born = sorted(set(totals) - set(_PACKAGE_CEILINGS))
    assert not over, "a package GREW — raise its ceiling only for a declared new mechanism, cause beside it (modularity §8), or split it:\n  " + "\n  ".join(over)
    assert not born, f"a new package bucket has no ceiling yet — write its number in _PACKAGE_CEILINGS: {born}"


def test_a_new_nucleo_file_is_born_small():
    over, shrunk = [], []
    for rel, p in _engine_py_files():
        if not rel.startswith("nucleo/"):
            continue
        n = _loc(p)
        if rel in _NUCLEO_GRANDFATHERED:
            if n <= _NUCLEO_NEW_FILE_MAX:
                shrunk.append(rel)
        elif n > _NUCLEO_NEW_FILE_MAX:
            over.append(f"{rel}: {n} LOC")
    missing = sorted(f for f in _NUCLEO_GRANDFATHERED if not (ENGINE / f).exists())
    assert not over, (f"a nucleo file is over {_NUCLEO_NEW_FILE_MAX} lines — split it by concern:\n  "
                      + "\n  ".join(over))
    assert not shrunk and not missing, (
        "a grandfathered file is now under the line or gone — take it off _NUCLEO_GRANDFATHERED: "
        f"{shrunk + missing}")
_PACKAGE_CEILINGS["widgets"] += 32       # 2026-11-22 CRIT-T2e: who runs an action is read from its manifest — `classify` reads `external.send` (`effects.spec_leaves`, one reader with `effects.of`) and `actions.friction` for whoever runs it
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 9   # same: `widget_action` opens a task's act through the one errand door (`acts_widget._task`, `first_act` with the call's fields)
_PACKAGE_CEILINGS["nucleo/cli"] += 19    # same: a worker runs a task's act by THIS call's friction (`worker_policy._task_act`); an escalation that stays here stays refused
_PACKAGE_CEILINGS["nucleo/acts"] += 4    # same: `action_mode_now(runner=False)`, the friction of one call whoever runs it
_PACKAGE_CEILINGS["nucleo/events"] += 1  # same: the group types are no longer the message owner's, and a group created asks (sensitive)
_PACKAGE_CEILINGS["nucleo/send"] -= 253  # 2026-11-22 CRIT-T2e: the message owner holds a MESSAGE only — `send/act.py` and `send/read_act.py` deleted (a group act is a task)
_TOTAL_MAX -= 253    # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 9   # 2026-11-22 CRIT-T2e: the prefix's held list derives what a widget's door opens as a task (`prefix._widget_tasks`): measured in the sandbox, the model said «I can't» for a group
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 25  # 2026-11-22 CRIT-T2e: the act already waiting for his answer takes his words, never a second task (`acts_widget.waiting_on`); a first act only when its worker runs it
_PACKAGE_CEILINGS["nucleo/workers"] += 32  # same: the exit door asks the act's real lane before any question (`exit_risk._lanes_of`) and never runs an act whose end state already holds (`exit_risk._done_already`)
_PACKAGE_CEILINGS["nucleo/workers"] += 2  # 2026-11-22: the exit question retains the act as it will run, its lane stamped (an unstamped one was held `unlabelled`)
_PACKAGE_CEILINGS["nucleo/workers"] += 1  # 2026-11-22: `Exit.on_yes` — the call his yes to that question runs, lane stamped (what he is asked stays unstamped, node 5.77)
_PACKAGE_CEILINGS["nucleo/queue"] += 1     # 2026-11-22: a wait his yes answered by running its act RUNS (`follow`), so its receipt ends it
_PACKAGE_CEILINGS["nucleo/circuit"] += 1   # same: `waits.resumed(followed=True)`
_PACKAGE_CEILINGS["nucleo/workers"] += 1   # same day: an act whose end state already holds leaves THAT end state on the row (never a goal the circuit relaunches)
_PACKAGE_CEILINGS["nucleo/workers"] += 5   # 2026-11-22 audit: «already done» only when the row holding it was written by THIS act (the act's identity on durable rows)
_PACKAGE_CEILINGS["nucleo/circuit"] += 2   # same: a followed row lives as long as its receipt is waited for (`lives_until`), so `queue.expired` ends it if nothing does
_PACKAGE_CEILINGS["nucleo/workers"] += 48  # 2026-11-22 audit NO-GO: «already done» read off DURABLE rows only — this row's end state (`exit_risk.taken`, survives a restart) and another request's (`exit_risk.elsewhere`); the act's identity moved here from `send_receipt`
_PACKAGE_CEILINGS["nucleo/circuit"] += 17  # same: a task whose `first_act` declares `done_when` ends by THAT (`spec.born`/`_first_act_end`), never by a goal written over it
_TOTAL_MAX += 36    # 2026-11-22 audit NO-GO: «already done» from durable rows, the relaunch that clears a follow, the first act's declared end state — measured (net of the in-memory registry removed)
_PACKAGE_CEILINGS["nucleo/workers"] += 3     # 2026-11-22 audit: the row names the ACT it took out (`exit_risk.taken`), and another task's act taken out is not run again (`exit_risk.elsewhere`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 1     # same: the row's end state keeps its card, its action and the act's identity
_PACKAGE_CEILINGS["nucleo/queue"] += 5       # same: at boot a followed row is followed again from its end state (`send_receipt.follow_again`)
_PACKAGE_CEILINGS["nucleo/request"] -= 44    # measured: the act's identity and the «already done» readers left `send_receipt` for `exit_risk`
_TOTAL_MAX += 23     # same causes, measured
_PACKAGE_CEILINGS["nucleo/workers"] += 25  # 2026-11-22 audit: another task's act blocks only while it follows its receipt or once it ended met (`exit_risk.elsewhere`), named by its #n; the refusal and that task's own ending in ONE reader (`exit_risk._taken_out`)
_PACKAGE_CEILINGS["nucleo/request"] += 4   # same: the row's end state keeps the act's call and its order's ref, so a restart follows the right receipt
_PACKAGE_CEILINGS["nucleo/cli"] += 2       # same: the exit door's question declares its two answers (`consent_ask.yes_no`), as every yes/no question
_TOTAL_MAX += 31     # same causes, measured
_PACKAGE_CEILINGS["nucleo/send"] -= 119      # 2026-11-22: measured after the act graft left (2105)
_PACKAGE_CEILINGS["nucleo/circuit"] += 15    # same day: ONE writing of «its receipt is followed» (`waits.following`), also for an act his order released (`waits.follows`)
_PACKAGE_CEILINGS["nucleo/request"] += 2     # same
_PACKAGE_CEILINGS["nucleo/workers"] += 1     # same: the dead verdict check went, its docstring says what it reads
_TOTAL_MAX += 17     # same causes, measured
# 2026-11-22 C6: the two in-memory registries of open questions went (`dispatch/confirm._PENDING_CONFIRM`,
# `widgets/confirm._PENDING`), their TTLs and the expiry queue with them — every reader asks the question's row
_PACKAGE_CEILINGS["nucleo/dispatch"] -= 20
_PACKAGE_CEILINGS["nucleo/pulse"] -= 19
_PACKAGE_CEILINGS["widgets"] -= 12
_TOTAL_MAX -= 51     # same, measured
# 2026-11-22 C6 (2): the readers nobody called went — the task gate's line, pick and resolve, the card gate's line,
# early answer and resolve, and the two buttons' unreachable fallbacks (`answer_row` answers every row)
_PACKAGE_CEILINGS["nucleo/dispatch"] -= 162
_PACKAGE_CEILINGS["widgets"] -= 128
_PACKAGE_CEILINGS["connectors"] -= 14
_TOTAL_MAX -= 302    # same, measured (net of `tasks_where(waiting_for=)`, +3 in memory: a question never hides behind a LIMIT)
_PACKAGE_CEILINGS["widgets"] += 26       # 2026-11-22 (4.619): an act that declares `fills` is refused before it runs when none comes (`empty_act.run`); the timer refuses a set of no time; an action's `hint` beside its name (`brief._offered_action_names(hints=True)`)
_TOTAL_MAX += 26     # same cause, measured
_PACKAGE_CEILINGS["widgets"] += 2        # 2026-11-22: a start with nothing left says so instead of «ok» (`timer.start`)
_TOTAL_MAX += 2      # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 167   # 2026-11-22 (13.134): the Route's first stage, FlashBrain.Shortcut — a verbatim phrase is the declared FAST call the model would make, gated by its manifest and the screen (`shortcut.py`)
_PACKAGE_CEILINGS["conversation"] += 48   # same: the manager runs that call through its own gateway and doors (`before_model._shortcut`, the port's `shortcut`)
_TOTAL_MAX += 220    # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 25   # 2026-11-22 (13.181): the host's stop runs a widget's declared stop and counts what it ended; a close never hides a running countdown
_PACKAGE_CEILINGS["conversation"] += 20   # same: a stop that ended nothing goes back to the model (`nothing_to_stop`), the voice lane says whether it cut a line
_PACKAGE_CEILINGS["widgets"] += 19        # same: the one reader of a declared stop (`state_render.stops_now`) and FRONT naming it
_TOTAL_MAX += 64     # same cause, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 9    # 2026-11-22 (13.134, audit): a bare stop is a whole stop PHRASE, never its single words («be up» is not a stop)
_TOTAL_MAX += 9      # same cause, measured
# 2026-11-22 INI-078 C7: an errand with a third party is a task of the ONE queue (`owner='errand'`): the `errands` table,
# `memory/errands_store.py`, the board's mirror (`ledger.errand_mirrored`/`errand_uid`) and the errand's own expiry sweep
# went; its conversations are `task_threads` rows; the pulse's one expiry (`workers.lives_over`) says an owner's
# `ON_EXPIRY` line; `memory/migrate_errands.py` moves a v14 database in (goes with the `*_v14` tables next release)
_PACKAGE_CEILINGS["nucleo/circuit"] -= 56
_PACKAGE_CEILINGS["nucleo/errands"] -= 23
_PACKAGE_CEILINGS["nucleo/pulse"] += 7     # same: the errand's «time is over» line moved here from `errands/watch` (one sweep)
_PACKAGE_CEILINGS["memory"] += 7          # same: the v14→v15 move (`migrate_errands`, temporary, with its downgrade note) net of `errands_store`
_TOTAL_MAX -= 30     # same, measured
# 2026-11-22 CRIT-C13 (2.1826, replayed from his engine): a yes the model claims is HIS words read as one — the one
# go-ahead reading generalised to any row's open question (`switchboard/act.read_his_go_ahead(answer=)`, `_read`, `_said_go_ahead`, checked in `deliver`),
# and `task_say` delivering his batch, never the model's `text`, refusing `not_his_yes` with the question kept
_PACKAGE_CEILINGS["nucleo/switchboard"] += 40    # (+2 the Auditor's GO fixes: a session with no row is read, the slot merged)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3
_TOTAL_MAX += 50     # same cause, measured
_PACKAGE_CEILINGS["memory"] += 7          # 2026-11-22 C7 audit: after a downgrade the recreated `errands` is EMPTIED once moved (its rows join `*_v14`), so an old row never comes back over a closed task
_TOTAL_MAX += 7      # same, measured
# 2026-11-22 (13.4, 13.5, his session on a lossy line): the ear's stall is a message that stopped ARRIVING, never the
# watermark's audio time against its clock, and not under his voice (`arbiter._judge`, `beat_ms`); an act rests on his
# whole entries and skips a cut one he went on from — one predicate for the act and the publication (`authority.whole`)
_PACKAGE_CEILINGS["conversation"] += 12
_TOTAL_MAX += 12     # same cause, measured
# 2026-11-22 (13.92): a titular STT slow but alive never fails on its own — past `SLOW_GAPS` provider-quiet gaps in a
# minute the tap fails its running stream (`ear_tap._unless_given_up`) and the existing FallbackAdapter switches
_PACKAGE_CEILINGS["voice"] += 32
_TOTAL_MAX += 33     # same cause, measured (+1 the ear's line count re-measured with it)
# 2026-11-22 (screen-scoped tools, 7.136): an action may be declared `on` the screens its widget reports — the ONE
# reader of what is offered splits them (`brief._offered_action_names(screen=…)`, `offered_by_screen`): the index the
# globals, the widget in front its reported screen's too (`memory_read.reported_screen`), `read_widget` all of them by
# screen; the chat list's kind filter became `show_view {kind}` (mensajeria), `replan`/`auth_done` declared, the agenda's
# week/month `anchor`, the music card's `collection` face; and an `unsealed` refusal says what it means (`outbox.WHY`)
_PACKAGE_CEILINGS["widgets"] += 86
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 20
_PACKAGE_CEILINGS["conversation"] += 7
_TOTAL_MAX += 113    # same cause, measured
# 2026-11-22 INI-078 item 4 (4.150, 4.584): the speaker classifier is an embedding measured on his room — the
# threshold is read from three labelled sessions by the piece that owns the verdicts (`voice_lock.calibrate`, its
# reader of the session log and `python -m voice.voice_lock calibrate`), and the client-log route keeps its fields
_PACKAGE_CEILINGS["voice"] += 91
_PACKAGE_CEILINGS["server"] += 1
_TOTAL_MAX += 92     # same cause, measured
# 2026-11-22 (audit contacts-and-steps §2a): `widget_action` resolves a name in an id key to its row once, for every
# widget (`refs.resolve_ids` at the end of `acts_widget._widget_target`), and none or several come back as candidates
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3
# 2026-11-22 (audit contacts-and-steps §3, operator): the Contacts card's name is titular — ONE reader says who sent a
# message or holds a chat (`chat_names.name_of`/`sender_of`), and every reader that names one to him or to the model
# goes through it (the spoken notice, the inbox read, the chat list, peek, answers, fetch, events, held drafts, a send)
_PACKAGE_CEILINGS["widgets"] += 36
_PACKAGE_CEILINGS["connectors"] += 1
_PACKAGE_CEILINGS["nucleo/send"] += 1
_TOTAL_MAX += 42     # same cause, measured
# 2026-11-22 (audit contacts-and-steps §2b, operator): a run at its step cap hands the rest to a TASK through the
# host's own `start_task` (`Config.cap_task`, `stop.hand_over`: his words and every step with its outcome) and he hears
# the line of a long piece of work; `lost_after_acts` («I ran out of steps») left the packs and `_say_lost`
_PACKAGE_CEILINGS["conversation"] += 23
_TOTAL_MAX += 23     # same cause, measured
# 2026-11-22 (CRIT-C16, operator: «a task is never started in two places»): WORK (`widgets/actions.is_work`: ESCALATE
# and not a message) is named to the manager without fields, marked `(task)` (`brief._offered_action_names`); the cap's
# hand-over carries his words and only the done acts (`stop._done`). `_first_act_end`, `acts_widget.waiting_on` and the
# `first_act` payload left nucleo (measured below in its own ceiling, which only shrinks)
_PACKAGE_CEILINGS["conversation"] += 11
_PACKAGE_CEILINGS["widgets"] += 19
# 2026-11-22 stabilisation audit: the old turn's dead code leaves — the old prompt's widget block and its progressive
# selection, the attention judge and its content gate, the old interrupt grammar, the kickoff greeting, the typed-line
# lane into LiveKit, the prompt capture, the word fills, Jev's async brief, the legacy proof counters; measured
_PACKAGE_CEILINGS["voice"] -= 776
_PACKAGE_CEILINGS["widgets"] -= 434
_PACKAGE_CEILINGS["nucleo/acts"] -= 242
_PACKAGE_CEILINGS["nucleo/jev"] -= 78
_PACKAGE_CEILINGS["nucleo/input"] -= 44
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 18
_PACKAGE_CEILINGS["nucleo/request"] -= 25
_PACKAGE_CEILINGS["nucleo/dispatch"] -= 1
_PACKAGE_CEILINGS["nucleo/memory_agent"] -= 13
_PACKAGE_CEILINGS["server"] -= 4
_TOTAL_MAX -= 1635
# 2026-11-22 stabilisation audit, step 2: the old turn's files leave — the whisperer, the progressive selection, the old
# voice prompt and client, the preemptive tap, the attention judge and its prefire, two unread act modules; measured
del _PACKAGE_CEILINGS["nucleo/whisper"]
_PACKAGE_CEILINGS["voice"] -= 378
_PACKAGE_CEILINGS["widgets"] -= 140
_PACKAGE_CEILINGS["nucleo/acts"] -= 67
_TOTAL_MAX -= 1139
# 2026-11-22 (CRIT-T2b rewritten, operator: «two paths only»): the message owner `nucleo/send` is gone; a message is a
# worker's task. What it guarded that the worker path keeps, in the pieces that already carry it: a yes begun before
# its question was asked answers nothing (`switchboard/act.began_before`, the asker's time in `circuit/asked_last`),
# and the old message lane's open rows end at boot (`queue/boot`)
_PACKAGE_CEILINGS["nucleo/switchboard"] += 17
_PACKAGE_CEILINGS["nucleo/circuit"] += 4
_PACKAGE_CEILINGS["nucleo/queue"] += 4
# 2026-11-22 (CRIT-T2b, second step): the message owner's package `nucleo/send` deleted, measured
_PACKAGE_CEILINGS.pop("nucleo/send", None)
_TOTAL_MAX -= 2276
# 2026-11-22 (operator: two workers at once, at most one on a site): the queue's lanes read a declared width
# (`lane_width`, `browser_width` in config/resources.default.json) instead of «one at a time»
_PACKAGE_CEILINGS["nucleo/queue"] += 27
_TOTAL_MAX += 27
# 2026-11-22 (operator: the yes guards at the one door, for every question): the mouth notes each line of ours that
# sounded (`asked_last.ours`) and `act.not_his_answer` reads it — not heard, begun before it, another line after
_PACKAGE_CEILINGS["nucleo/circuit"] += 19
_PACKAGE_CEILINGS["nucleo/switchboard"] += 4
_TOTAL_MAX += 41
# 2026-11-22 (Auditor's review of the yes guards): a question whose time is unknown is the read's to decide, a refused
# yes notes the question again (`asked_last.again`), only another QUESTION of ours after it takes the yes away
_PACKAGE_CEILINGS["nucleo/circuit"] += 11
_PACKAGE_CEILINGS["nucleo/switchboard"] += 3
# 2026-11-22 (Architect, the frontier's review): a manifest that declares `direct` nowhere is read by the old rule and
# said (`actions.declares_direct`, `_legacy`), and the one-off migration that marks it (`widgets/mark_direct.py`)
_PACKAGE_CEILINGS["widgets"] += 24
_TOTAL_MAX += 24
_PACKAGE_CEILINGS["nucleo/circuit"] += 3   # 2026-11-22: a question the asker puts on his screen is read there (yes guards)
# 2026-11-22 (Architect: the send's two findings): a `send_to` is resolved as the send will read it before he is asked
# (`send.would_refuse`: a channel down or several people), and its question names the person and the channel
# (`send.confirm_values` → `exit_risk.ready_question`)
_PACKAGE_CEILINGS["widgets"] += 13
_TOTAL_MAX += 16
_PACKAGE_CEILINGS["nucleo/circuit"] += 5   # 2026-11-22 (Auditor): a line carries the ask it voices or shows, one question
_TOTAL_MAX -= 284   # 2026-11-23 (operator): ZAELAR_HOLD_OUTBOUND retired — no variable decides whether the agent works; the errand reply is a worker task, the autoresponder and the bounded stream turn are gone
_TOTAL_MAX += 34    # 2026-11-23 (Auditor): a mandate covers only the conversation it is bound to (`mandate.reaches`, its `chats`)
_PACKAGE_CEILINGS["nucleo/errands"] += 30   # same cause
_TOTAL_MAX += 95    # 2026-11-23 (Architect): an errand's worker books and calls off its own meeting through the agenda's own add_meeting/cancel_meeting (`book.meeting_act`, the errand read off the task's row)
_PACKAGE_CEILINGS["nucleo/errands"] += 82  # same cause
_PACKAGE_CEILINGS["nucleo/cli"] += 3        # same cause: the worker bridge names the errand its task is (`book.acting_for`)
_TOTAL_MAX -= 1024  # 2026-11-23 (operator): the modules the retired roads used go after the restart — errands/wake, errands/party, events/stream_reply, mensajeria/autorespond
_PACKAGE_CEILINGS["nucleo/cli"] += 6        # 2026-11-23: the card act a worker runs as its task moves out of `_exec_allow` (`_card_act`), so that function shrinks
_TOTAL_MAX += 22    # 2026-11-23 (operator, v3.177): the time every turn shows (NOW) is evidence of the turn, like his words, in the ways it is said
_TOTAL_MAX += 4      # 2026-11-23: Spotify's devices report says each listed device's type and flags — why a start missed his phone
_TOTAL_MAX += 23    # 2026-11-23 (operator): a report the agent writes with him lands in his feedback list — `feedback_api.from_agent`, the form's door, from the note act
_PACKAGE_CEILINGS["server"] += 18          # same cause: `from_agent`
_PACKAGE_CEILINGS["nucleo/input"] += 4     # same cause: `support_note.spoken` sends it and returns the door's receipt
_TOTAL_MAX += 29    # 2026-11-23 (Architect): the same report said again is sent once (`support_note._LAST`, words compared), and the Master sees the row as the agent's (the bundle's marker)
_PACKAGE_CEILINGS["nucleo/input"] += 22    # same cause: `support_note._words`, the window and the share
_PACKAGE_CEILINGS["server"] += 5           # same cause: `from_agent` marks the bundle `origin: agent` with its session
_TOTAL_MAX += 7     # 2026-11-24 (search plan, step 0b): a start the card answers as already sounding owes no change (`spec.landed` reads `noop`), and a declared next step without the «{key}» it needs does not run
_PACKAGE_CEILINGS["nucleo/circuit"] += 5   # same cause
_TOTAL_MAX += 14    # 2026-11-24 (search plan, step 0b, auditor's correction): a `noop` start owes its field PRESENT, read from the surface's report (`spec._now_present`), never met on the card's stored state
_PACKAGE_CEILINGS["nucleo/circuit"] += 14  # same cause
_TOTAL_MAX += 4     # 2026-11-24 (search plan, step 2 · L7): the worker's widget card carries each action's hint and done_when and the widget's worker_guide
_TOTAL_MAX += 136   # 2026-11-24 (his yes to the group, lost): the same question asked again is the open one (`asker.same_question`), a consent question declares its yes/no and a field only when it asks for words (`reply`), a parked session keeps its story on its row and his answer is a line of it (`process_view.keep/add_line`), the screen reports each box it draws (`ui_box`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 28  # same cause: `asker.same_question` + the `reply` it carries, the record line from the pack into the task's story
_PACKAGE_CEILINGS["nucleo/cli"] += 4       # same cause: the worker's ask takes the open question's id when it asks the same again
_PACKAGE_CEILINGS["server"] += 5           # same cause: `/api/ui-event` takes the `ui_box` kind and its fields
_TOTAL_MAX += 2     # 2026-11-24 (audit of the yes/no question): every caller of `asker.ask` binds the id it returns (`mesh_jobs.ask`, `dispatch.confirm._ask`)
_TOTAL_MAX += 20    # 2026-11-24 (his typed «sí» to a card never said): a painted card stays one of the question's tellings after `again` (`asked_last.said_since`), and an utterance that began and ended before the question is not his answer's sentence (`act.not_his_answer`, `typed.last_end`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 12  # same cause
_PACKAGE_CEILINGS["nucleo/input"] += 5     # same cause
_PACKAGE_CEILINGS["nucleo/switchboard"] += 3  # same cause
_TOTAL_MAX += 18    # 2026-11-25 (FD-0 P1): a `direct` action asked as a task is handed back with its fields, no task opened (`acts_tasks.direct_instead`, C16's mirror)
_TOTAL_MAX += 30    # 2026-11-24 INI-042 #53 (4.621): the video card's controls read the player's own events, never the order, and a play act's answer carries the player's word (`youtube/helpers._heard`)
_TOTAL_MAX += 29    # 2026-11-24 (3.250): the voice process keeps ONE live room — a session starting for another job shuts the live one down on its own loop (`child_session.take`), and the body tells a replaced job in the same room by its job id (`remote_session._of`)
_PACKAGE_CEILINGS["voice"] += 25  # same cause
_TOTAL_MAX += 33    # 2026-11-24 (3.251): a recycle over the voice's memory ceiling is taken at the session's end — the body's last room closing checks it at once (`voice_recycle.session_ended`), a resume with it pending recycles through the rooms' cure (`voice_rooms.after_resume`)
_PACKAGE_CEILINGS["nucleo/pulse"] += 26  # same cause
_PACKAGE_CEILINGS["voice"] += 3          # same cause
_TOTAL_MAX += 25    # 2026-11-24 (3.253): each turn the ear closes is measured with its input — the provider's end-of-turn confidence, how far the final moved from the interim, and the mic/rate/route the device declares (`ear_tap.turn_measure`, `child_session.input_of`)
_PACKAGE_CEILINGS["voice"] += 25  # same cause
_TOTAL_MAX += 16    # 2026-11-24 (3.250, 3.253): a job replaced while its session starts is never announced (`child_session.announce`), a failed shutdown of the replaced room and a failed turn measure never fail the live session nor his end of turn
_TOTAL_MAX += 7     # 2026-11-24 voice R7 (13.90): the holder's heartbeat hands its speaker verdict to the mouth's voice half (`server/livekit_api.py` +6) and `unverified` is never heard (`conversation/mouth/say.py` +1)
_PACKAGE_CEILINGS["server"] += 6        # same cause
_PACKAGE_CEILINGS["conversation"] += 1  # same cause
_TOTAL_MAX += 70    # 2026-11-24 (13.187): a sentence the mic cuts is one turn — the device's capture pause held in the voice process (`ear_tap.Tap.capture`, only the provider's end) and waited for by the ear (`CapturePause`, the capture's patience on the cap and the stall)
_PACKAGE_CEILINGS["voice"] += 60          # same cause (+44), and +16 the V1 guards (babe409ce) left unraised
_PACKAGE_CEILINGS["conversation"] += 24   # same cause
_TOTAL_MAX += 30    # 2026-11-24 (4.623): a short turn in another language than the account's is dropped at the voice-lock door (`voice_lock.off_language`), judged by the words the language packs carry (`i18n.packs.vocabulary`)
_PACKAGE_CEILINGS["voice"] += 29  # same cause
_TOTAL_MAX += 5     # 2026-11-24 (13.105): his time zone is written only by his own screen — a harness tag or a program-driven browser never moves it (`settings.note_zone(client=, automated=)`)
_PACKAGE_CEILINGS["config"] += 4  # same cause
_PACKAGE_CEILINGS["server"] += 1  # same cause (`/events` takes `client`/`auto`)
_TOTAL_MAX += 27    # 2026-11-24 7afba644c (13.90), recorded after it landed: the rest of its growth, the mouth's voice half reads the speaker verdict and ends a line over a silent speaker unverified (`nucleo/conversation_host/voice_mouth.py` +27)
_TOTAL_MAX += 4     # 2026-11-24 voice R7 fix (13.90): the speaker's verdict is an annotation on a line's end (`SayEnded.speaker`, kept on the row and the event), never a reason to forget what was said
_PACKAGE_CEILINGS["conversation"] += 4  # same cause
_TOTAL_MAX += 20    # 2026-11-24 (13.187): the capture back first, his words after — both processes give his words a grace once it is back (`ear_tap` back_until/_release, the ear's `pause_until`)
_PACKAGE_CEILINGS["voice"] += 16          # same cause
_PACKAGE_CEILINGS["conversation"] += 4    # same cause
_TOTAL_MAX += 2     # 2026-11-24 (3.251): a voice with an owner (`screens.holder`) is not recycled over its ceiling between two rooms
_PACKAGE_CEILINGS["nucleo/pulse"] += 3    # same cause
_TOTAL_MAX += 107   # 2026-11-24 prompt composer F2 (13.188), a declared mechanism (docs/modules/zaelar-prompt-composer.md): the prompt as ordered layers every client builds from (`PromptParts.layers`), the HIM layer under its own budget with its snapshot in the manager's store (`composer/snapshot.py`) and the run's `composed` event
_PACKAGE_CEILINGS["conversation"] += 80   # same cause
_PACKAGE_CEILINGS["memory"] += 10         # same cause: `slots.operator_fields`, `tastes` through the facade
_TOTAL_MAX += 8     # 2026-11-24 prompt composer F2 review (13.188): a read of HIM that raises takes neither the run nor the tail's blocks (`MemoryRead.him` → None, `_memory` gathers with `return_exceptions`)
_PACKAGE_CEILINGS["conversation"] += 3    # same cause
_TOTAL_MAX += 194   # 2026-11-24 prompt composer F3 (13.189), a declared mechanism (docs/modules/zaelar-prompt-composer.md): TIMELINE replaces the window of the last turns — the fold by marks and by session as a pure function of the composer (`composer/timeline.py`, the day ledger's cut over the manager's own turns), its snapshot, and the host's lines of what ended (`MemoryRead.ended`: a task as history, an act on his data by its declared effect)
_PACKAGE_CEILINGS["conversation"] += 152  # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 33   # same cause: `memory_read._ended`, `open_block.did`
_PACKAGE_CEILINGS["memory"] += 1          # same cause: `ERRAND_KINDS` through the facade
_TOTAL_MAX += 3     # 2026-11-24 prompt composer F3 (13.189): an act on what plays (an `output.*` effect, a pause) is no line of his day
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 4   # same cause
_TOTAL_MAX += 25    # 2026-11-24 (4.624): an agenda act is done only when its write reads back — its own fields lead the answer (`agenda.data.answer`), a task act answers its list as saved (`agenda.tasklists.read_back`)
_TOTAL_MAX += 21    # 2026-11-24 prompt composer F3 review (13.189): his entries read by their kind since the day began (`recent(…, kinds, since_ms)` in the three stores), a fold by the number of literal turns, an episode leaves the fold before a task, only a task leaves as reopened, no fold blind; a concept node is no salient fact
_PACKAGE_CEILINGS["conversation"] += 14   # same cause
_PACKAGE_CEILINGS["memory"] += 6          # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1   # same cause
_TOTAL_MAX += 29    # 2026-11-24 (13.190): the text channel's `ingest: false` honoured with the manager — its door marks the line before it enters (`record.unfile`) and the host's record files nothing of the pair that carries it
_PACKAGE_CEILINGS["nucleo/cli"] += 3      # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 26   # same cause
_TOTAL_MAX += 30    # 2026-11-24 prompt composer F3, the operator's decision (13.189): what the engine put in TIMELINE and HIM from its own stores is evidence for a figure (`timeline.evidence`, `claims.his_words`, a clock time in its spoken forms as NOW's), never a reply of ours
_PACKAGE_CEILINGS["conversation"] += 30   # same cause
_TOTAL_MAX += 31    # 2026-11-24 the operator's decision (13.189): the numbers gate is a shadow by default (`claims_block`, `claims.annotate`: an unsourced figure goes out as written and is said on `claims_unsourced`), the episode line keeps what it quotes of each side apart, each evidence source counted
_PACKAGE_CEILINGS["conversation"] += 31   # same cause
_TOTAL_MAX += 8     # 2026-11-25: `run._steps` split by what it does (modularity §8, it was 127 lines past its 120): the prompt it builds is `_prompt` — its header, docstring and the hand-over
_PACKAGE_CEILINGS["conversation"] += 8    # same cause
_TOTAL_MAX += 176   # 2026-11-24 prompt composer F4 (13.191), a declared mechanism (docs/modules/zaelar-prompt-composer.md): the memory's ONE recall door (`memory/api/recall.py`, by where and when, `as_of` for a slot, his words apart from ours), the literal dialogue whole for `dialogue_days` with a vector in its own lane (`retriever.LANE_DIALOGUE`), a pill keeps its turn, an embedding wait per caller; the workers' route and the manager's `recall` read through it
_PACKAGE_CEILINGS["memory"] += 145        # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 31   # same cause
_PACKAGE_CEILINGS["conversation"] += 7    # same cause
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 3         # same cause
_TOTAL_MAX += 26    # 2026-11-25 prompt composer F4 review (13.191): the window in his zone, a past window read inside itself (`conversation(until=…)`), what others wrote only when asked (`where: own`), a lane's filter before its cut and the tasks by window
_PACKAGE_CEILINGS["memory"] += 22         # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3    # same cause
_PACKAGE_CEILINGS["conversation"] += 1    # same cause
_TOTAL_MAX += 32    # 2026-11-25 prompt composer F4 close (13.191): a conversation window never comes back empty — a query that matched nothing there returns the window, and a window too big for its turns returns its episodes (`recall._episodes` over `day_ledger(since, until)`, `history.turn_count`)
_PACKAGE_CEILINGS["memory"] += 32         # same cause
_TOTAL_MAX += 4     # 2026-11-25 swallowed-failure ratchet: five handlers of 11-24 that exited in silence now say what failed (`settings._valid_zone`, `switchboard.not_his_yes`, the heartbeat's speaker, the ear tap's timer, `voice_lock.calibration_rows`)
_PACKAGE_CEILINGS["config"] += 1          # same cause
_PACKAGE_CEILINGS["voice"] += 2           # same cause
_TOTAL_MAX += 218   # 2026-11-25 prompt composer F5 (13.192): FOCUS — what his memory holds about his last exchange, read by the engine through the memory's one door and put last in the tail (`conversation/manager/focus.py`: the query, the lexical read while he speaks, the read waited `focus_ms` at his close, the floor and what is not said twice); the ear's `tentative`; the retriever's relevance apart from its score (`similarity`, `lexical_share` over the FTS channel's own terms), scored against his words now while the last exchange searches (`score_with`, one embedding call, `channels.vectors_of`), and a named embedding budget held with any embedder
_PACKAGE_CEILINGS["conversation"] += 171  # same cause
_PACKAGE_CEILINGS["memory"] += 46         # same cause
_TOTAL_MAX += 21    # 2026-11-25 prompt composer F5 on his engine: FOCUS came late on every turn — the door read two lanes and each paid its own embedding of the same query; a real backend's answer is now kept a moment (`embeddings._recent`), and FOCUS's embedding leaves the lanes their share of `focus_ms` (`focus.LANES_MS`)
_PACKAGE_CEILINGS["memory"] += 17         # same cause
_PACKAGE_CEILINGS["conversation"] += 4    # same cause
_TOTAL_MAX += 8     # 2026-11-25 prompt composer F5 on his engine, second pass: an embedding that missed its budget in the door's first lane was asked again by the second, and the read came late; the call in flight is now the one waited for, and once it missed the next lane only looks whether it arrived (`retriever._IN_FLIGHT`)
_PACKAGE_CEILINGS["memory"] += 8          # same cause
_TOTAL_MAX += 15    # 2026-11-25 prompt composer F5, the wait at his close (13.192): FOCUS starts beside the run's other reads and is waited for until they are done, then only for what is left of `focus_ms` (`focus.ask`/`take`) — measured on his engine, those reads take 213–389 ms and a cap counted from the start lost half the turns
_PACKAGE_CEILINGS["conversation"] += 15   # same cause
_TOTAL_MAX += 65    # 2026-11-25 F-A «nothing done without checking it» (2.1834): an act's receipt waits for its effect to be read back — `circuit.confirm` and the genesis switch `receipt_waits`, the screens' one alarm (`screen_orders.spoke/heard/wait`, rung by `state.report`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 31  # same cause
_TOTAL_MAX += 14    # 2026-11-25 prompt composer F5, no wait at all (13.192, the operator's priority: a quick voice): at his close FOCUS takes what it has when the run's other reads are done — the whole read, else the lexical one — and a whole read that comes later goes into the next turn (`focus.take`, `Conversation.focus_late`); `focus_ms` 0 from the factory
_PACKAGE_CEILINGS["conversation"] += 14   # same cause
_TOTAL_MAX += 22    # 2026-11-25 FOCUS travels off (13.192): the `focus` preference, false from the factory, read by `focus.early`/`ask` (`focus.on`) — off, nothing is read and the prompt is the one without it; the early read is wrapped so nothing it does reaches `Conversation.hear`
_PACKAGE_CEILINGS["conversation"] += 22   # same cause
_TOTAL_MAX += 87    # 2026-11-25 the operator's decision on invented figures (13.193): with the numbers gate in shadow, a declared figure whose value is in no source and an undeclared identifier no source holds get one round to be read, then only their sentence leaves (`claims.unsourced`/`cut`, the round in `run._command`); the host reads identifiers and sentences (`figures.identifiers`/`sentences`, `Words.sentences`) and text evidence keeps its identifiers
_PACKAGE_CEILINGS["conversation"] += 50   # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 37  # same cause
_TOTAL_MAX += 33    # 2026-11-25 F-A (2.1835): every widget action's receipt carries `done` — `circuit.receipt_done` over the end state the data-op door opened (`dispatch_and_report(spec_box=)`), `acts_widget._begun` for an act that asks first or opens a task
_PACKAGE_CEILINGS["nucleo/circuit"] += 14  # same cause, and an ending the door already wrote is the receipt (`confirm`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 15  # same cause, and a card's own `done` count kept as `card_done`
_TOTAL_MAX += 83    # 2026-11-25 F-A (2.1836): every manager act's receipt carries `done` — a canvas order is the screens' answer to its seq (`canvas.apply_seq`, `circuit.order_done`, a close of all its worst), the panel's order in the same ledger, each act's declared end state read by `acts._with_done`, an unknown ending reconciled by the screens' answer
_PACKAGE_CEILINGS["nucleo/circuit"] += 19  # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 57  # same cause, and his controls answer their act as `act` (`done` is the verdict)
_TOTAL_MAX += 50    # 2026-11-25 D11 review (13.193): a range is no identifier («1936-1939»: one dash between two numbers, `figures._a_range`); a phone is read however it is written — its own run of groups joined by a space, a point, a dash, a parenthesis, never a number written as one nor a date (`figures.identifiers`/`_a_number`/`_a_date`); a prefix or not, one holding the other is his; two preferences, identifiers on and declared figures off; a declared one said as a person says it (`_value_in`); the cut says how many sentences it took
_PACKAGE_CEILINGS["conversation"] += 7    # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 43  # same cause
_TOTAL_MAX += 13    # 2026-11-25 F-A (13.84): the prompt's ORDERS line says an act by the verdict its receipt carries (`done`), behind `circuit.receipt_waits` (`prefix._said_done`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 13  # same cause
_TOTAL_MAX += 10    # 2026-11-25 F-A (2.1836): the panel's and his controls' orders carry a seq the asking screen answers (`canvas._issue` by kind, `self_controls.apply_seq`, `acts_self` reads `circuit.order_done`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1  # same cause
_TOTAL_MAX += 13    # 2026-11-25 F-A (2.1835): a read whose answer is the product declares its door as its truth on the widget path (`acts_widget._done`, the row's ending `met` in `data_ops`) — only a read may (T2)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 11  # same cause
_TOTAL_MAX += 5     # 2026-11-25 F-A (2.1835): the door is an end state only ALONE — one predicate (`spec.door_only`) read by the receipt, the row's ending and T2
_PACKAGE_CEILINGS["nucleo/circuit"] += 6   # same cause
_TOTAL_MAX += 6     # 2026-11-25 F-A (13.148): the receipt event carries the act's verdict (`done`, `why`) whole beside its cut result — the ◷ and the Master read it (`gateway.dispatch._verdict`)
_PACKAGE_CEILINGS["conversation"] += 6    # same cause
_TOTAL_MAX += 19    # 2026-11-25 F-A live pass (an unmet shortcut's act and receipt are the model's first step, `Running.inherited`): an act's own line is spoken as is only when its receipt reads its effect back (`done: met`, `run.met`) — the shortcut before the model and the door's own line fall to the model otherwise; the effect's row keeps its verdict when it settles and a repeat is told it (`Gateway.standing`)
_PACKAGE_CEILINGS["conversation"] += 19   # same cause
_TOTAL_MAX += 13    # 2026-11-25 the function ceiling: `run._command` split by what it does — the figures with no source read or cut is `claims.read_or_cut`, beside what it reads (its own signature, docstring and imports), no behaviour changed
_PACKAGE_CEILINGS["conversation"] += 13   # same cause
_TOTAL_MAX += 15    # 2026-11-25 F-A (2.1835): an act whose end state is read on the screen brings its closed card and its clock starts when the screen confirms the show (`spec.reads_screen`, `acts_widget._mount`/`_done`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 7   # same cause
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 7  # same cause, and a card refused the screen is unmet at once
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6  # same cause
_TOTAL_MAX += 10    # 2026-11-25 F-A (13.148): only a verdict of the host's vocabulary reaches the receipt event's `done` — handed to the gateway as data (`Config.verdicts`, set by the host from `circuit.verdict`)
_PACKAGE_CEILINGS["conversation"] += 8    # same cause, its two readers (the event, the repeat)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2  # same cause
_TOTAL_MAX += 11    # 2026-11-25 F-A (2.1836): an act not read back met carries no line of its own — its door's `say` goes, the screen's `why` (refused) comes (`acts._unsaid`, `circuit.order_done`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5  # same cause
_TOTAL_MAX += 205   # 2026-11-25 widget protocol, pilot commit 1 (4.625, 4.626), a declared new mechanism (plan «widgets-protocolo-y-estado» §6): the ONE format every card declares its targets, collections and acts in (`widgets/validator_protocol.py`, each handler's class derived from its coverage), and the worker's manifest copy without the block (`worker_api_exec._without_protocol`) so level 0 reads as before
_PACKAGE_CEILINGS["nucleo/cli"] += 6       # same cause
_TOTAL_MAX += 52    # 2026-11-25 widget protocol, mensajeria pass step e (4.627): the card resolves a chat's name itself, precisely — a whole name over the chats it is part of, whole words over pieces, several names asked back by name (`views/thread._tiers`, `_chats_named`, `_one_named`, `actions/open.several`)
_PACKAGE_CEILINGS["widgets"] += 16        # same cause
_PACKAGE_CEILINGS["widgets"] += 34        # 2026-11-25 widget protocol, pilot commit 1 (4.625): the format's validator (`widgets/validator_protocol.py`) had fit in the package's headroom, which the screens' one alarm (2.1834) then took
_TOTAL_MAX += 19    # 2026-11-25 widget protocol, agenda's pass (4.625): a card whose screens are its views (`report.view`) names that field as its screen (`validator_protocol.screen_field`), and a section's `{placeholder}` reaches each of its values
_PACKAGE_CEILINGS["widgets"] += 19        # same cause
_TOTAL_MAX += 2     # 2026-11-25 widget protocol, contactos' pass (4.625): a target says which payload fields narrow where it goes (`with`: a list's filter)
_PACKAGE_CEILINGS["widgets"] += 2         # same cause
_TOTAL_MAX += 5     # 2026-11-25 mensajeria (4.251): an open conversation stays open until he leaves it — only one that is nowhere any more (not held, not listed) closes by itself
_PACKAGE_CEILINGS["widgets"] += 5         # same cause
_TOTAL_MAX += 33    # 2026-11-25 mensajeria (4.628): a number names the row of the list he sees — the platform list's shown rows (`chatlist.shown`, as the card draws them) read by `open`, `readchat` and `hide` through one reader (`actions/open.row_at`)
_PACKAGE_CEILINGS["widgets"] += 33        # same cause
_TOTAL_MAX += 36    # 2026-11-25 widget protocol, the format before Group 2 (4.625): an item target names the card's own function that resolves it (`resolver`, the generic scorer only as debt), several handlers in one target only on disjoint screens, no special `tabs` key
_PACKAGE_CEILINGS["widgets"] += 36        # same cause
_TOTAL_MAX += 26    # 2026-11-25 mensajeria (4.628): `readchat` and `hide`, writes in his real app by number, say which chat before the owner runs them and after, and refuse a row the list he sees does not have (`answers._by_number`, `groups.hide_target`, `open.no_row`)
_PACKAGE_CEILINGS["widgets"] += 26        # same cause
_TOTAL_MAX += 5     # 2026-11-25 widget protocol: the format's vocabulary moved out of seven word tables into declared data (`widgets/protocol_schema.json`) — pays the doctrine ratchet (`test_words_never_fix_a_case`) with five lines that read it
_PACKAGE_CEILINGS["widgets"] += 5         # same cause
_TOTAL_MAX += 6     # 2026-11-25 swallowed-failure ratchet: the list's row that is not a number and a protocol resolver that does not import now say what failed (`mensajeria/actions/open.row_at`, `validator_protocol.resolver_of`)
_PACKAGE_CEILINGS["widgets"] += 6         # same cause
_TOTAL_MAX += 30    # 2026-11-25 mensajeria (4.628): every write by number in his apps refuses a row the list does not have — naming only that row and asking which, before the owner runs it and when it runs (`open.no_row`, `answers._message_by_number`, `_no_message`; read/dismiss refused instead of a silent no-op)
_PACKAGE_CEILINGS["widgets"] += 30        # same cause
_TOTAL_MAX += 28    # 2026-11-25 D3 (2.1834, the end-state guard): no offered act may end «It is done.» unchecked — the build gate refuses an action with no end state (`validator_actions._validate_end_states`, the generator's contract line), `undeclared` is left to a worker's task whose product is words
_PACKAGE_CEILINGS["widgets"] += 27        # same cause
_PACKAGE_CEILINGS["nucleo/circuit"] += 2  # same cause
_TOTAL_MAX += 26    # 2026-11-25 (13.194, operator's yes): a refusal that asks him WHICH holds the answer's acts until his next words — the gateway's one hold takes a reason (`outbox.PERSON_SPEAKING`/`ASKED_WHICH`), the run sets it on a result marked `asks: which` (`contract.ASKS_WHICH`, carried by the selector gate, the host's id resolver and his messages by a number not on his list), the voice end lifts only its own
_PACKAGE_CEILINGS["conversation"] += 14    # same cause, and the act tried before the model drops its hold with its refusal (`before_model._shortcut`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3   # same cause
_PACKAGE_CEILINGS["widgets"] += 9         # same cause
_TOTAL_MAX += 9     # 2026-11-25 mensajeria (4.251): a kind of the chat list is named by the words its manifest declares for it — `show_view {kind}` carries each value with its aliases and the card resolves them through `widgets.enums` (`chatlist._declared_kind`); «chats» for the whole list was refused over vocabulary
_PACKAGE_CEILINGS["widgets"] += 9         # same cause
_TOTAL_MAX += 15    # 2026-11-25 OPEN (13.167): a running task is listed from its live session — its step, its phase and its worker's own last line of progress (`open_block._live`); the row's progress is written on the pulse's beat, and the model said «still looking» over a step already done
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 15   # same cause
_TOTAL_MAX += 20    # 2026-11-25 mensajeria (4.251): a chat an order of his created says so — the connector's echo marks its row `created`, the kind's answer and every read of the card name the newest of them with when, in his zone («which group did I create yesterday?» names none)
_PACKAGE_CEILINGS["widgets"] += 20        # same cause
# 2026-11-25 (2.1826, operator's order): his words reach a task unread and its worker drives it — the readers of his yes
# outside the answer door are gone (the go-ahead judge and its two moments, the early-yes and written-text slots, the
# «did he hear it» guard, the pick the model made for a task); every ceiling they held goes down
_PACKAGE_CEILINGS["nucleo/switchboard"] -= 194
_PACKAGE_CEILINGS["nucleo/circuit"] -= 85
_PACKAGE_CEILINGS["nucleo/workers"] -= 19
_PACKAGE_CEILINGS["nucleo/request"] -= 13
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 6
_PACKAGE_CEILINGS["nucleo/pulse"] -= 3
_PACKAGE_CEILINGS["nucleo/cli"] += 22    # same cause: the answer door's own bounds — a declared answer decides only the last question he was told, inside its row's deadline, and a consent question no worker stands behind stays open (`worker_api_answer.refusal`, `decision`); the relay's durable `said` mark (`worker_api_asks.ask_said`)
_TOTAL_MAX -= 289    # same, measured
_PACKAGE_CEILINGS["conversation"] += 30   # 2026-11-25 (13.186, same order): an answer whose acts only handed his words on is the cover line alone — said at the tool's seam, or as the reply when it did not sound — never the model's words about a task it did not read (`cover.handed`, the receipt's `says: cover`); a receipt whose verdict is `started` is no unstarted promise
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # same cause: `task_say`'s receipt carries the mark and keeps it
_TOTAL_MAX += 32     # same, measured
_PACKAGE_CEILINGS["nucleo/cli"] += 14    # 2026-11-25 (2.1826, same order): ONE question per row — a question of the worker's own inherits the act the row's question before it retained and he never decided (`worker_api_asks._held_undecided`), so his yes to it runs that act with no third question
_TOTAL_MAX += 14     # same, measured
_PACKAGE_CEILINGS["nucleo/request"] += 2    # 2026-11-25 (2.1803, same order): an order with its own outbox row is read off THAT row alone — its `ref` found however many doors wrapped the card's answer, its end state the row itself (`send_receipt._own_row`); the clause by name only for an act with none
_PACKAGE_CEILINGS["nucleo/workers"] += 1    # same: the exit question of a call with no text of its own reads the text its card says it will send
_PACKAGE_CEILINGS["widgets"] += 5           # same: the messaging card says which draft a `send_draft` names — to whom, how, its text (`confirm_values`)
_TOTAL_MAX += 8      # same, measured
_PACKAGE_CEILINGS["nucleo/pulse"] -= 43      # 2026-11-25 (2.1813, same order): nothing is spoken for an errand that has not started — the pulse's «not started yet» line, its doubling clock and its three facts went; its row says it waits
_PACKAGE_CEILINGS["nucleo/switchboard"] -= 3
_PACKAGE_CEILINGS["nucleo (top)"] -= 6
_TOTAL_MAX -= 52     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 27    # 2026-11-25 (2.1015, same order): a wait for his answer ends at his rule FOR THE ACT its question holds — the one period reader over that act's path (`waits.answer_wait_s(cls)`), the act's event type kept on the question when it is asked (`asker.event_of`), a wait rewritten keeps its deadline; a messaging act's question waits ten minutes (genesis `tasks.answer_wait_days`, generation 8)
_PACKAGE_CEILINGS["nucleo/pulse"] += 1       # same: a wait shorter than a day is said in minutes
_PACKAGE_CEILINGS["rules"] += 1              # same: a `tasks` knob declared per scope is one factory row per scope
_TOTAL_MAX += 29     # same, measured
_PACKAGE_CEILINGS["nucleo/switchboard"] += 8         # 2026-11-25 (2.1826, the operator's clarification): whoever drives the act reads the answer to its question — the manager's `is: yes|no` counts only on an inline row (its own one-step question), delivered as that declared answer; on a worker's row it is ignored (`act.deliver`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 4   # same cause: `_say` hands the pick on and gives a question that stayed open back with its two answers
_TOTAL_MAX += 16     # same, measured (+5: the read fails soft)
_PACKAGE_CEILINGS["nucleo/workers"] += 54    # 2026-11-25 (2.1809, the operator's clarification): the confirmation is a step with an order — HIS rule for the type and channel first (`exit_risk.his_rule`: allow runs it, never refuses), then a sentence of his the call cites, checked with no model against what the engine recorded as his on that row (`exit_risk.his_own_words`, `confirmed_by`), else one question
_PACKAGE_CEILINGS["nucleo/circuit"] += 18    # same cause: his answers stay on the row (`ask_trace.keep_answer`), one of the three places his words are read from
_PACKAGE_CEILINGS["nucleo/cli"] += 1         # same: `confirm_send` asks that same reader
_TOTAL_MAX += 73     # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 16   # 2026-11-25 (2.1826, the operator's clarification): «yes to all» — `task_say` takes several tasks, or every one waiting on a question (`all`): the same act with more than one destination (`acts_tasks._say` over `_say_one`)
_TOTAL_MAX += 19     # same, measured (with the cancel ending its outbox row)
_PACKAGE_CEILINGS["nucleo/circuit"] += 7     # 2026-11-25 (13.170, same order): a task that ended comes back as what it was — its row read like a resumption (`worker_api_resume.context_for`: its playbook), his words kept on the row, and the call its question held and he never decided in what the worker reads (`reopen.on_words`)
_TOTAL_MAX += 7      # same, measured
_PACKAGE_CEILINGS["nucleo/cli"] -= 1     # 2026-11-25 (2.1826, the review): a question holds only the act it was asked for — the inheritance went, `_held_undecided` stays as the reader a task that comes back uses
_TOTAL_MAX -= 1      # same, measured
_PACKAGE_CEILINGS["nucleo/cli"] += 1     # 2026-11-25 (2.1809, the review): a leaving act's identity carries the text that will leave, read before the act runs (`send_receipt._terms`) — two drafts to one chat are two acts
_TOTAL_MAX += 1      # same, measured
_PACKAGE_CEILINGS["nucleo/switchboard"] -= 53    # 2026-11-25 (the review): what nobody read went — his «start it anyway» for a held worker (`held.start_now`, `forced`, the gate's branch for it), the switchboard's own line (`act._line`) and four facts with no reader, with their lines in both languages
_PACKAGE_CEILINGS["nucleo/workers"] -= 6
_PACKAGE_CEILINGS["nucleo (top)"] -= 6
_TOTAL_MAX -= 66     # same, measured
_PACKAGE_CEILINGS["memory"] += 10                     # 2026-11-25 (13.170, the review): a number names its row for good — the store's read by number (`tasks_store.task_by_num`), so his words reach a task that ended hours ago by the `#n` TIMELINE gives it
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1    # same: `acts_tasks.numbered` resolves by it
_TOTAL_MAX += 16     # same, measured (+5: the read fails soft)
_PACKAGE_CEILINGS["nucleo/cli"] += 1     # 2026-11-25 (2.1809, the review): the worker's command takes the exit door's own field (`confirmed_by`) beside the fields its act declares
_TOTAL_MAX += 1      # same, measured
_PACKAGE_CEILINGS["nucleo (top)"] -= 10      # 2026-11-25 (the review, second pass): the moments of a leaving act nobody said went (`preparing`, `going`, `no` of `wording.LINES`, their facts and their lines in both languages), and the close reason of a clarification no door gives (`clarify_end.MOVED_ON`)
_PACKAGE_CEILINGS["nucleo/request"] -= 2
_TOTAL_MAX -= 12     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 2     # 2026-11-25 (5.77, live pass): a row whose send is followed is ended by its receipt alone — the session's own end leaves it (`ledger.closed`)
_TOTAL_MAX += 2      # same, measured
_PACKAGE_CEILINGS["nucleo/cli"] += 7     # 2026-11-25 (live pass): what the worker's command prints is what the worker reads — the engine modules it loads log nothing into it (`widget._quiet`), and a verb asked for help prints the usage
_TOTAL_MAX += 7      # same, measured
_PACKAGE_CEILINGS["widgets"] += 18       # 2026-11-25 (2.1809, live pass): an order to a person is named when it is ACCEPTED — the messaging card's read-only answer carries its `ref` (`answers._named`, for send_to · forward · reply · send_draft) and the backed route queues it to the owner under that name (`server_api._route_backed`), so the `ref` the caller follows is the outbox row's own
_TOTAL_MAX += 18     # same, measured
_PACKAGE_CEILINGS["widgets"] += 13       # 2026-11-25 (2.1809, the review): the name of an accepted order reaches its owner in the route's OWN field (`contract.ORDER_REF`, read by `outbound.ref_for`) — never the payload's `ref`, which the messaging card reads as its composer's Send — and the group acts are named the same way
_TOTAL_MAX += 15     # same, measured (and «spec met» said once per entry, never at every re-read)
_PACKAGE_CEILINGS["nucleo/circuit"] += 2              # 2026-11-25 (13.170, live pass): a task that comes back is told the confirmation step in the one wording its method has (`worker_brief.confirm_step`), and reopening by his words is acknowledged like any hand-over (`says: cover`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1    # same cause
_PACKAGE_CEILINGS["conversation"] += 1                # 2026-11-25 (13.171, live pass): an answer that only handed his words on always has its acknowledgement — a choice that came late is asked again (`cover.handed`)
_TOTAL_MAX += 4      # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 26             # 2026-11-25 (2.1839, circuit C03, operator's yes): a later order of his on the same card, in another turn, relieves an earlier one still owed — its declared next step never runs (`circuit._relieved`, `served_writes.ordered_since`, the step marked `served_writes.STEP`)
_TOTAL_MAX += 21     # same, measured (+2 in widgets/producers: a stop's suspension is noted as his write)
_TOTAL_MAX += 4      # 2026-11-25 (plan estado-UI S1, circuit C03): with no screen reporting the page player, what sounds here is unknown, never «silent» (`musica.now_playing._here`)
_PACKAGE_CEILINGS["widgets"] += 49          # 2026-11-25 (5.78): the last step every send shares never queues the same message twice — the same files, or the same words, to the same chat inside the card's own window (`prefs.same_send_s`, a rule with readers) answer with the first order's ref (`outbound.queue._same`, generalising the same-files guard), and the order that was not queued takes that order's outcome on its own outbox row (`sent.outbox_same`); what he types — the card's box, the draft screen's Send — is his to repeat (`typed`)
_TOTAL_MAX += 48     # same, measured
_PACKAGE_CEILINGS["widgets"] += 73          # 2026-11-25 (5.79, operator: a message that left twice could not be taken back): the messaging card's `unsend` — the message of OURS a call names, found by the card (`actions/fetch.unsent`: the last one we sent in that chat, or the one carrying his words, by its connector's real id), queued as an order to its connector with its outbox row as receipt; the gone echo that names a message takes it out of the conversation (`owner/apply`)
_TOTAL_MAX += 120    # same, measured: +73 here, +45 in `connectors` (the bridge client's `delete_message`, the WhatsApp drain of `msg.trash`, `store.drop_message`, the gone echo's `message_id`), +2 the event type `messaging.unsend`
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 7   # 2026-11-25 (2.1353): a question his words already reached is never said after — a line claimed for the voice is read against its question just before it would sound (`owed._answered` → `notice_ask.closed_answered`)
_PACKAGE_CEILINGS["nucleo/cli"] += 2                 # same: a cached question whose row no longer waits on it is not one to relay (`pending_asks` → `asker.row_waits`)
_PACKAGE_CEILINGS["nucleo/pulse"] += 2               # same: the relay delivers its line only if the question is still open once it is worded
_TOTAL_MAX += 16     # same, measured (+5: the read fails soft)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 4   # 2026-11-25 (13.185): a task is born in ONE place — the widget door answers that a work action is a task and starts nothing (`acts_widget._is_task`), and the task door names a first act only when its worker may run it (`acts_tasks._worker_may`)
_TOTAL_MAX += 4      # same, measured
_PACKAGE_CEILINGS["nucleo (top)"] -= 488             # 2026-11-25: the manager's resume act is gone — `pending_work` only lists what a widget holds (and its facts); lowered to what landed
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 22  # same: `acts_tasks._resume` and `_apply_widget_data` deleted
_PACKAGE_CEILINGS["nucleo/request"] -= 43            # same: `request/resume.py` deleted
_PACKAGE_CEILINGS["widgets"] -= 3                    # same: the messaging card's held row names no act
_TOTAL_MAX -= 148    # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 51  # 2026-11-25: writing into a cluster or to a friend's agent is no tool of the manager's (`acts_network._send`, the message branch of `a2a_run` and its verdict deleted): it leaves, so it is a task's
_PACKAGE_CEILINGS["nucleo/acts"] -= 94               # same (`errand._ARM_TARGET`), lowered to what landed
_TOTAL_MAX -= 52     # same, measured
_PACKAGE_CEILINGS["nucleo/workers"] += 17   # 2026-11-25 (2.612): ONE source of the worker door's question — an act in his name on somebody he never named is a rule of the exit door itself (`exit_gate._for_him`), read once, and his yes to it is not asked again when the retained act crosses the door to run
_PACKAGE_CEILINGS["nucleo/cli"] -= 3        # same: `worker_api.worker_act` reads the door's question and nothing beside it
_TOTAL_MAX += 14     # same, measured
_TOTAL_MAX += 1      # 2026-11-25: measured after this branch met the same day's commits on main (their sum is one line over the two ceilings added apart)
_PACKAGE_CEILINGS["nucleo/circuit"] += 5              # 2026-11-25 (2.1839, the Advisor's two notes): only an order that starts or stops the card's output relieves (its producer's `produce`/`suspend`), and it relieves an unreadable order too
_TOTAL_MAX += 5      # same, measured
_PACKAGE_CEILINGS["widgets"] += 19       # 2026-11-25 (plan estado-UI N4, 4.629): what sounds is what a screen REPORTS — `producers.producing` reads the report's stop fields (`state_render.sounding`), and the store only where no screen knows
_TOTAL_MAX += 19     # same, measured
_PACKAGE_CEILINGS["nucleo/cli"] += 11    # 2026-11-25 (plan estado-UI S2, 4.630): a worker's `read_widget` reads a widget as the manager's does (`memory_read.widget_facts`: state line, digest, actions by screen, fields) — the whole manifest (34 KB) only with `full: true`
_TOTAL_MAX += 16     # same, measured (+5: the read fails soft)
_PACKAGE_CEILINGS["nucleo/workers"] += 12    # 2026-11-25 (plan estado-UI S3, 2.1772): the worker's brief carries the state line of the card its first act names — the manager's own (`state_now._clause` → `state_render.clause`)
_TOTAL_MAX += 12     # same, measured
_PACKAGE_CEILINGS["widgets"] += 51       # 2026-11-26 (plan estado-UI N2): ONE reader of what a screen shows — `screen_doc.canvas` (its document: open by layer, front, full screen, out of view, panel), `elsewhere`, the only open screen when no turn names one, and a close on the document drops the app's report; every reader of the canvas reads it and the legacy copies (`memory.state` open_widgets/max/min/front_reported, `_last_inst`, `_adopt`) are gone
_TOTAL_MAX -= 63     # same, measured: the copies and their readers weigh more than the reader that replaces them
_PACKAGE_CEILINGS["widgets"] += 146      # 2026-11-26 (plan estado-UI N1, V1, V2, 4.632): SCREEN is the state of his screens and of every widget, seen or not — `state_render.screen` (a line per open screen, a state line per widget open or with live work), the line generalised (`_surfaces`: one flag of how it is seen, what no screen confirms said as ORDERED by `ordered`/`facts`, never «unreported»), `stops_now` over the order too, `screen_doc.devs`; the timer's phase by the clock and the players' ordered `playing` in their `facts`
_PACKAGE_CEILINGS["nucleo/workers"] += 12    # same: the worker's `act state` carries the same text (`state_now.screen`)
_TOTAL_MAX += 117    # same, measured (the conversation's dead `screen` of NOW and the old SCREEN/FRONT readers went)
_PACKAGE_CEILINGS["widgets"] += 2        # 2026-11-26 (plan estado-UI N1, the review): «at rest» is a screen's word — a surface nobody reported, with nothing ordered, is `?`
_TOTAL_MAX += 2      # same, measured
_PACKAGE_CEILINGS["widgets"] += 70       # 2026-11-26 (plan estado-UI N1, the review's point 2): what is loaded is read with no screen — `facts(order, report, store)` for mensajeria, imagenes, documento and agenda, youtube's title an order, and a store parsed once per version of its file (`state_render._stored`)
_TOTAL_MAX += 70     # same, measured
_PACKAGE_CEILINGS["widgets"] += 29       # 2026-11-26 (plan estado-UI X8): an event moved in Google moves its notice — `reminders.move_with` (the old one cancelled, the new one at the same lead) and the sync hands it the moved rows
_PACKAGE_CEILINGS["connectors"] += 4     # same: `calendar.service.merge` hands back the notice of a row whose day or hour changed instead of carrying it over
_TOTAL_MAX += 27     # same, measured (with the worker's read of a widget carrying its state line once)
_PACKAGE_CEILINGS["widgets"] += 31       # 2026-11-26 (plan estado-UI X1): Spotify is read while someone looks — the music card's declared tick (`now_playing.tick`, stored only when it changed) and its line from that reading (`sound.facts`), never the page's stale song (`ordered(derived_only=…)`)
_TOTAL_MAX += 31     # same, measured
_PACKAGE_CEILINGS["widgets"] += 3        # 2026-11-26 (plan estado-UI X1, the review): what another person of the account plays on their device is never kept (`now_playing.tick`, the card's own rule)
_TOTAL_MAX += 3      # same, measured
_PACKAGE_CEILINGS["conversation"] += 66   # 2026-11-26 (node 13.195): a declared new mechanism — a thought said in pieces is one turn: his voice going on with words chains the batch (`Inbox._chained`, `chains`), an act that went out seals its run (`dispatch.went`), one gate before a line or a further act of a sealed run (`hold.floor_his`, `speaking`, `answered_by_model`), the not-his clock from his last words, a repeated empty stop closed in silence
_TOTAL_MAX += 74     # same, measured
_PACKAGE_CEILINGS["widgets"] += 4        # 2026-11-26 (4.470): the search shows what was found NUMBERED, the same rows the agent reads and `play_result` picks from (`foundPanel`), and a picked song plays by its title and its artist with the songs found after it as its queue
_TOTAL_MAX += 4      # same, measured
_PACKAGE_CEILINGS["widgets"] += 3        # 2026-11-26 (4.470): the phone's mini-player at the card's foot while something sounds (`controls.miniBar`), and a found row picked by its number, uri, name or owner
_PACKAGE_CEILINGS["conversation"] += 10   # 2026-11-26 (13.196): what he asked to hear is not talked over — an act's receipt says `sound` and the reply of that run is written, never spoken; a waiting reply never goes out between a batch leaving the inbox and its run
_TOTAL_MAX += 17     # same, measured
_PACKAGE_CEILINGS["widgets"] += 6        # 2026-11-26 (2.269): «next» right after a video picked from what was found goes to the row found after it (`_a_next`)
_TOTAL_MAX += 6      # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 19   # 2026-11-26 (2.1835): a declared new mechanism — an act over a state that was already so says `already` in its receipt (`circuit.already_so`, read before the act): asked to pause what is paused, the answer is that it was
_PACKAGE_CEILINGS["widgets"] += 15       # 2026-11-26 (2.137): a read of the messaging card waits a bounded time for the real mailbox (`views/archive._fill_within`); the ask goes on behind it and indexes for the next read
_TOTAL_MAX += 36     # same, measured
_PACKAGE_CEILINGS["conversation"] += 14   # 2026-11-26 (13.195): a declared new mechanism, measuring first — a voice with no word that the provider heard whole is said (`heard_empty`, `empty_margin_ms`); the discard there is behind `empty_discard`, off until measured
_TOTAL_MAX += 15     # same, measured
_PACKAGE_CEILINGS["widgets"] += 33       # 2026-11-26 (4.634): the messaging card follows the platforms — reading it or asking about messages asks each connected platform's chat list again (`chatlist.refresh`), and the inbox is ordered by last activity (`views/chats._group_chats`)
_PACKAGE_CEILINGS["connectors"] += 30    # same (4.634): a platform's absolute unread counter retires pending messages read elsewhere (`store/sync._follow_unread`); an unknown WhatsApp counter stays unknown (`directory._count`)
_TOTAL_MAX += 63     # same, measured
_PACKAGE_CEILINGS["conversation"] += 2   # 2026-11-26 (13.107): only a line his voice JUST cut is a line a stop cuts (`Speaker.stop`, within `resume_cut_within_ms`) — an old one made a stop of nothing stand and the order close in silence
_TOTAL_MAX += 10     # same, measured — with the stream clock that moves its origin back when a message maps past its arrival (`ear_feed.StreamClock`) and «stop all» with nothing running answered as a fact
_PACKAGE_CEILINGS["widgets"] += 49       # 2026-11-26 (4.635): a held draft is dropped by ONE offered act (`discard_draft`, named by whom it goes to, `held.to_discard`), read back from the card's `held` rows, and `cancel_send` over a draft is refused before the owner's queue (`answers._held_row`)
_TOTAL_MAX += 49     # same, measured
_PACKAGE_CEILINGS["widgets"] += 3        # 2026-11-26 (4.642): a music search row picked by its number under its obvious names (`index`, `position`, `number`) through the same resolver (`musica/browse.a_play_result`)
_TOTAL_MAX += 3      # same, measured
_PACKAGE_CEILINGS["widgets"] += 77       # 2026-11-26 (4.643, 4.644): the chat lists follow the platforms on the messaging owner's own beat, on the engine's own clock (`owner._follow_lists`, `chatlist.paced_answer`), and an edit Google did not take is owed and offered again (`agenda/mirror.patch_google` moved out of `gcal.py`, `patchPending` in `repush`)
_TOTAL_MAX += 77     # same, measured
_PACKAGE_CEILINGS["widgets"] += 106      # 2026-11-26 (4.644, 4.643): an outside call Google or Telegram refused waits (the review: the writes go on while the read waits, a reconnect clears it, no answer is a short fixed retry, an edit Google did not take is said through `mirror_offer`) — a row or the calendar read waits a next try that doubles to an hour (`agenda/mirror.due`/`hold`/`settle`, honouring `Retry-After`), a 404/410 on an edit settles it, and the chat list's beat asks once an idle period (longer after an error, `chatlist._window_s`)
_PACKAGE_CEILINGS["connectors"] += 16    # same cause: a Google Calendar refusal carries its status and `Retry-After` (`google_calendar._refused`), and a read where every calendar was refused is a refusal (`service.fetch`)
_TOTAL_MAX += 122    # same, measured
_PACKAGE_CEILINGS["widgets"] += 29       # 2026-11-26 (V2-950 F, 4.645–4.647): the agenda's writers read «what» and «when» in one shape — their declared `text_field` and `series.normalize` reading `when` for a writer that declares it (`data._declares`) —, each of its actions carries a hint, and a named list counts its rows (`sweep.radius`)
_TOTAL_MAX += 29     # same, measured
_PACKAGE_CEILINGS["widgets"] += 3        # 2026-11-26 (4.660, V2-950 F D3): an act that declares `done_when_unreadable` keeps its handler's answer over an unchanged view — a view that cannot see the effect cannot deny it (`empty_act.run`)
_TOTAL_MAX += 3      # same, measured
_PACKAGE_CEILINGS["conversation"] += 25   # 2026-11-26 (13.200, V2-950 F D1): a run that acted and lost its answer says what landed, never «say it again» — `say_lost` splits nothing landed (`mute_lines`) from something landed (`failed.landed`, the `Words.acted` port and its double)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 49   # same: the host words what landed from declared data only (`PackWords.acted`: the card, the `remove` class, the verdict, the undo), the pack line as the model's example
_TOTAL_MAX += 75     # same, measured
_PACKAGE_CEILINGS["widgets"] += 15       # 2026-11-26 (V2-950 F1, 4.645): a sweep asks by what it removes — the video card counts a saved list's videos and the list itself (`youtube/library.radius`), and the agenda's `delete_list` counts the list beside its rows
_TOTAL_MAX += 15     # same, measured
_PACKAGE_CEILINGS["widgets"] += 2        # 2026-11-26 (V2-950 L1): the video card's «latest» is the call's declared `order` field (`data._wants_latest`), read by load/add/search/queue_search
_TOTAL_MAX += 2      # same, measured
_PACKAGE_CEILINGS["widgets"] += 11       # 2026-11-26 (V2-950 L2, 4.645): the music card counts what `delete_playlist` takes, the list and its songs (`musica/data.radius`)
_TOTAL_MAX += 16     # same, measured (+5: the read fails soft)
_PACKAGE_CEILINGS["widgets"] += 20       # 2026-11-26 (V2-950 L2b, 4.645): the contacts card counts what `delete_group` takes, the group and its members (`contactos/group_actions.radius`, read by `data.radius`)
_TOTAL_MAX += 20     # same, measured
_PACKAGE_CEILINGS["widgets"] += 2        # 2026-11-26 (V2-950 L3, 5.950): a contacts push marks only the rows Google confirmed and keeps the deletions it did not do (`gcontacts._sync`)
_PACKAGE_CEILINGS["connectors"] += 6     # same: the push says which rows landed and which deletions are left (`contacts/service.push`: `landed`, `left`)
_TOTAL_MAX += 8      # same, measured
_PACKAGE_CEILINGS["connectors"] += 64    # 2026-11-26 (V2-950 L4, 2.950): one mail poll is one IMAP login shared by its steps (`mailbox.begin_poll`/`end_poll`, the lent connection `_Lent`; `service._poll_once`)
_TOTAL_MAX += 64     # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 8    # 2026-11-27 (V2-950 follow-up, 13.200): an act that only asked his yes is said as its question when the run lost its answer (`PackWords.acted`)
_TOTAL_MAX += 8      # same, measured
_PACKAGE_CEILINGS["nucleo/llm"] += 4    # 2026-11-27 (V2-950 follow-up, 2.959): one model call resolves its route once — `_client_ready` returns it, `_client_for` takes it
_TOTAL_MAX += 4      # same, measured
_PACKAGE_CEILINGS["observability"] += 4    # 2026-11-27 (V2-950 follow-up, 2.950): the session heartbeat starts in a blank context, never the one of whoever emitted first
_TOTAL_MAX += 4      # same, measured
_PACKAGE_CEILINGS["widgets"] += 10       # 2026-11-27 (V2-950 T3, 4.662): an agenda edit that finds no row asks which, with that day's rows (`agenda/edit.not_found`)
_TOTAL_MAX += 16     # same, measured (+5: the read fails soft)
_PACKAGE_CEILINGS["widgets"] -= 6        # 2026-11-27 (V2-950 cleanup): `brief._payload_keys` lost its `every=False` branch and the `how` gate, no product caller
_TOTAL_MAX -= 6      # same, measured
_PACKAGE_CEILINGS["nucleo/switchboard"] += 6   # 2026-11-27 (V2-950, 2.1827): the model's yes counts only when his words ARE the declared yes (`act.deliver`)
_TOTAL_MAX += 6      # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 10    # 2026-11-27 (V2-950 C1, 2.1828): any line of ours of another turn displaces a row's question, an unknown one fails closed (`asked_last`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5   # same: the mouth notes every line of ours with its turn (`mouth._ours`), a question handed back is re-noted (`acts_tasks._say_one`)
_TOTAL_MAX += 15     # same, measured
_PACKAGE_CEILINGS["widgets"] += 2        # 2026-11-27 (V2-950 B1, 4.662): a task edit that finds no row asks which, with its list's rows (`agenda/tasklists`)
_TOTAL_MAX += 2      # same, measured
_PACKAGE_CEILINGS["widgets"] += 6        # 2026-11-27 (V2-950 B3, B4): `add_reminder` names its entry and returns its id; a loose notice's instruction is the language pack's line (`agenda/notice`)
_TOTAL_MAX += 6      # same, measured
_PACKAGE_CEILINGS["widgets"] += 1        # 2026-11-27 (V2-950 B4): the notice's own instruction is recognised by its pack line's first clause, in any language
_PACKAGE_CEILINGS["nucleo/acts"] -= 15   # 2026-11-27 (V2-950): `errand.TARGET_KEY`/`_TARGETS` had no reader
_PACKAGE_CEILINGS["nucleo/errands"] -= 6     # same: `mandate.watch_only` had no reader
_TOTAL_MAX -= 19     # same, measured
_PACKAGE_CEILINGS["widgets"] += 6        # 2026-11-27 (V2-950 B1): the task refusal lives in `tasklists._which`, out of `apply` (its line and branch ceilings)
_TOTAL_MAX += 6      # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 10   # 2026-11-27 (V2-950 C2, 2.1829): the same act asked again reuses its question, noted said in this turn (`acts_widget._ask`)
_PACKAGE_CEILINGS["nucleo/request"] += 15    # same: the open question is found for THAT act by its declared fields (`consent_ask._same_act`, `open_for_widget`)
_TOTAL_MAX += 25     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 13    # 2026-11-27 (V2-950 C2, the Advisor's condition): a question said in the turn now answering is not the last one (`asked_last._current`)
_TOTAL_MAX += 13     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 4     # 2026-11-27 (v3.202 gate): an unreadable turn is logged and fails closed (`asked_last._current`), never swallowed
_TOTAL_MAX += 4      # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 7     # 2026-11-27 (v3.202, the Advisor's simplicity check): one `asked_last.said_now` for a question said again in this turn
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 6   # same: its two copies in `acts_widget._ask` and `acts_tasks._say_one` go
_TOTAL_MAX += 1      # same, measured
_PACKAGE_CEILINGS["search"] += 11        # 2026-11-26 (V2-950 A1, 4.661): a fact search with pages and no answer asks ONE more rung (`web.search`, `held`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # same: the search receipt says `answered` (`tools_read._search`), and the prefix ceiling's cause (`prefix.MAX_TOKENS`)
_TOTAL_MAX += 13     # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1   # 2026-11-26 (V2-950 A2, 13.167): a running task's note is listed as the note of a task NOT finished (`open_block.line`)
_TOTAL_MAX += 1      # same, measured
_PACKAGE_CEILINGS["conversation"] += 7   # 2026-11-26 (V2-950 A3, 13.200): a run's line carries the facts it asserts, each landed act with its reservation (`Running.effects`/`facts`, `failed.landed`)
_TOTAL_MAX += 7      # same, measured
_PACKAGE_CEILINGS["widgets"] -= 212      # 2026-11-27 (V2-950 P1, 2.1880): ONE entry builds a consent question — `widgets/confirm.py` goes whole
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 11   # same: the manager's three copies of «ask and hand back the receipt» are `acts._asked`
_PACKAGE_CEILINGS["nucleo/dispatch"] -= 7     # same: the start question is no longer built by hand
_PACKAGE_CEILINGS["nucleo/cli"] -= 1          # same: the worker's held act asks through the entry
_TOTAL_MAX -= 232    # same, measured
_PACKAGE_CEILINGS["nucleo/request"] += 5      # 2026-11-27 (V2-950 P1, the Advisor's condition): a door's «ask his yes» refusal is built by the one entry (`inline_ask.held` → `ask_consent`)
_TOTAL_MAX += 5      # same, measured
_PACKAGE_CEILINGS["conversation"] += 101   # 2026-11-27 (V2-950, the split of run.py): `conversation/manager/run.py` (800) splits into `ending`, `act`, `say`, `order` and `run` (316), moves only — the four new files' headers, imports and TYPE_CHECKING blocks
_TOTAL_MAX += 101    # same, measured
_PACKAGE_CEILINGS["conversation"] += 55    # 2026-11-27 (V2-950 A4, 13.201): a line that waited re-reads the facts it asserts as done before it is said (`say._reread`, `UNWORDED`, the port `Tools.attest`, `RELIEVED`, `hold.drop` of the run about to publish, the fake's double)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 26   # same: the host keeps each reservation's end state and reads it now (`acts._kept`, `HostTools.attest`)
_TOTAL_MAX += 82     # same, measured
_PACKAGE_CEILINGS["widgets"] += 2098     # 2026-11-27 (V2-901): the cycling widget joins main — rides with GPS and heart rate, ghost, segments; every file under its shape
_TOTAL_MAX += 2098   # same, measured
_PACKAGE_CEILINGS["conversation"] += 17    # 2026-11-27 (V2-950 P2, 2.1881): the gate says the question with its row's label (`act._act` takes `asked`, `Running.door_asks`, `SayOrder.asks`), an offer only written is handed back once (`Reply.offers`, `OFFER`); `order._unsayable` folds two same-shaped refusals
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 11   # same: the receipt of a question is its gate's line (`acts._asked`, `_unsaid` keeps it), the mouth notes its label, `task_say` hands the question back as that line, `start_task(ask)` parks our offer (its question the model's, the one exception), the prefix says `offers`
_TOTAL_MAX += 28     # same, measured (with the prefix's `offers` and the offer's model-worded question, the Advisor's condition)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 13   # 2026-11-27 bridge D-10 (C4, node 13.212): a change to a widget he has is no sure order — the request read for a widget it names, and the cause beside it
_TOTAL_MAX += 13     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 69    # 2026-11-27 (V2-950 E1, 2.1882): his yes is written `approved` before its act runs, the boot asks again one cut while it ran as a NEW question the relay says (`waits.mark`, `cut_while_running`, `again_if_cut`), and a row that ends closes its open question (`waits.closed` on `task.ended`)
_PACKAGE_CEILINGS["nucleo/queue"] += 3       # same: a waiting task takes a new question (`wait` from waiting) and the boot adopts no one-step question as a worker task
_TOTAL_MAX += 76     # same, measured on main f4b2d46ee (the answer door's calls, the boot's, the pack line included)
_PACKAGE_CEILINGS["widgets"] += 50       # 2026-11-27 (4.671): a field may declare its VALUES (`types: {field: [values]}`) — read case-insensitively at the widget door (`field_types.value_of`/`coerce`), an undeclared one refused naming the field (`contract.value_unknown`)
_TOTAL_MAX += 50     # same, measured (with the `widget_value_unknown` pack field)
_PACKAGE_CEILINGS["nucleo/request"] += 67     # 2026-11-27 (V2-950 urgent, 13.250): did HE ask for this work? the bounded reader of his words (`request/asked.py`: one call to the table's fast model, frozen instruction, closed verdicts)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 14   # same: `start_task` and `build_widget` start work unasked only on its `requested`, else one offer / the start gate's question
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 1  # same: its seat in the table (`llm_routes`, the small judges' profile)
_TOTAL_MAX += 82     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 31    # 2026-11-27 (V2-950 A5, 2.1884): a line said out of turn is re-read before it reaches him — `circuit.still_owed` (its three checks and the re-read, one function), `still_owed_by`, `spec.by_id`, `spec.asserting`
_PACKAGE_CEILINGS["nucleo/pulse"] += 28      # same: ONE check at every door of the out-of-turn mouth (`notice_ask.moot`, `no_longer_so`), read by `notify`, the retry and the drain
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1   # same: the manager's take of a claimed line reads it (`owed._answered`)
_PACKAGE_CEILINGS["widgets"] += 2            # same: the app's own tell says what it asserts (`late_report`)
_TOTAL_MAX += 68     # same, measured (with the callers in `nucleo/acts` that say what their line asserts; the claim names its row)
_PACKAGE_CEILINGS["widgets"] += 258      # 2026-11-27 (V2-901): his bikes — a kind per ride, same-kind ghost, rankings and PRs (`widgets/cycling/bikes.py`)
_TOTAL_MAX += 257    # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 25   # 2026-11-27 (V2-950 P6, 2.1883): his exact declared answer to the consent question he heard last answers it before the model (`routing.answered`, by the route door)
_TOTAL_MAX += 25     # same, measured
_PACKAGE_CEILINGS["nucleo/switchboard"] += 3   # 2026-11-27 (V2-950 P6, sandbox pass 13): the host's proof that his yes answers the last question is handed on as its pick (`act.deliver(proven=)`): «last said» is read once, never again after the acknowledgement is noted
_TOTAL_MAX += 2      # same, measured (the answer door's silent drop now leaves its event, in the line it had)
_TOTAL_MAX += 1      # 2026-11-27 (V2-950 P6, #382): re-measured on main after #385 — P6 was merged at the commit before its +1 (the total had no slack left)
_PACKAGE_CEILINGS["nucleo/request"] += 15     # 2026-11-27 (V2-950, the Advisor's follow-up a): the reader reads a short answer with his sentence just before (`asked._before`, `BEFORE_S`), its instruction re-frozen
_TOTAL_MAX += 15     # same, measured
_PACKAGE_CEILINGS["widgets"] += 22       # 2026-11-27 (V2-950 S0, 4.700): `send_to` leaves later by `at`/`in_minutes` and its question says when (`held.said_when`, `confirm_values`, its end state for later)
_TOTAL_MAX += 22     # same, measured
_PACKAGE_CEILINGS["widgets"] += 24       # 2026-11-27 (V2-950 S0, 4.700): a send whose words name two people is refused naming both, never sent to one in silence (`outbound/several.py`)
_TOTAL_MAX += 28     # same, measured (re-measured: it had taken 6 from an older line)
_PACKAGE_CEILINGS["widgets"] += 25       # 2026-11-27 (V2-950 S0, 4.701, sandbox pass 9): an irreversible act refuses a field it does not read, naming it (`contract._unknown_field`), and `when` folds into `at`
_PACKAGE_CEILINGS["nucleo/workers"] += 2     # same: the exit door reads the call folded, as the act will, and hands the worker the refusal's detail
_TOTAL_MAX += 24     # same, measured
_PACKAGE_CEILINGS["widgets"] += 9        # 2026-11-27 (V2-950 S0): «who else do his words name» is a file of its own (`mensajeria/outbound/several.py`, its header), `targets.py` under its shape; `cancel_meeting` declares the `reason` its errand seam reads
_TOTAL_MAX += 6      # same, measured
_PACKAGE_CEILINGS["widgets"] += 2        # 2026-11-27 (V2-950 S0, pass 12): a time the send cannot read is refused before asking; the card's own Send keeps the time
_TOTAL_MAX += 1      # same, measured
_PACKAGE_CEILINGS["nucleo/request"] += 53     # 2026-11-27 (V2-950 P5, 2.1886): what he authorises is what runs — ONE `consent_ask.recount` both executors call at his yes (inline `rerun`, worker `_run_retained`), the worker's row keeps `n` too (`_act_of` resolves its `widget_data`), a changed count re-asks the same row
_PACKAGE_CEILINGS["widgets"] += 12            # same: ONE count, the widget's own (`confirm_gate.count`), 0 asks nothing, `{n}` in the question
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3   # same: a count of 0 answers `{"outcome": "already", "done": "met"}` with no row (`acts_widget._ask`)
_PACKAGE_CEILINGS["nucleo/cli"] += 24         # same: `_run_retained` counts again and a re-ask resumes nothing (+9); «his yes runs the retained act» moved by concern to `worker_api_retained.py` so `worker_api_answer` stays under the 300-line file line (+15, its header)
_TOTAL_MAX += 71     # same, measured
_PACKAGE_CEILINGS["conversation"] += 3    # 2026-11-27 (V2-950 P4, 2.1885): no cover said before an answer to our own question (`Config.cover_never_before`, the host's data)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 76   # same: `task_say` on our own one-step question waits for the answer door and says what ran (`acts_widget.ran`/`ran_line`, the host's exact-answer path too); `done` only from what the act attests (its receipt's, else its row's verdict), `started` while running or handed on, P5's `asked_again` (its question, by its gate) and `already`, no decision → the question back; the owed receipt after «under way» (`_owed`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 5      # same: «under way» vs «ended», decided under one lock (`waits.said_under_way`/`ended`), so its receipt is owed once
_PACKAGE_CEILINGS["nucleo/request"] += 9      # same: the answer door's ONE read of his answer is kept on its entry before anything runs (`inline_answer._decided`)
_PACKAGE_CEILINGS["nucleo/cli"] += 4          # same: the answer door waits for what ran (`answer_soon(wait=)`) and leaves the owed receipt when it ends
_TOTAL_MAX += 110    # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6   # 2026-11-27 (V2-950 P6-ext, 2.1887): the host's exact answer takes a worker's held act too (`asker.kind_of`), and a worker's noted no is said as not done (`routing.answered` waits for its door on a no)
_TOTAL_MAX += 6      # same, measured
_PACKAGE_CEILINGS["widgets"] += 33       # 2026-11-27 (V2-950 P5b, 2.1888): the question names its facts — ONE builder for every door (`confirm_gate.facts`/`own_question`: selector, slots, count, when; the description fallback and the three hand-built send sentences went), «which?» for an item it cannot name (`asks_which`), the call bound to its item (`confirm_gate.bound`, the trash by its mail id), and the cards' own readings (`confirm_values` for trash, reply, forward, compose, a draft and a saved YouTube list)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1   # same: «which?» answered with the `asks` mark (`acts_widget._ask`)
_PACKAGE_CEILINGS["nucleo/cli"] += 2     # same: the worker's bridge refuses a card act it cannot name with «which?» before its confirmation (`exit_risk.unnamed_call`)
_TOTAL_MAX += 20     # same, measured (the exit door fails closed too — `exit_risk.unnamed`; the old question builders went: `consent_ask.question`, the ready line's branch)
_PACKAGE_CEILINGS["nucleo/request"] += 10   # 2026-11-28 (V2-950 P7a, 2.1889): one live question per destination — `consent_ask.destination` (card + declared selector value) and `open_for_widget(at=)`, so another act on it is asked on its row and the one before is superseded
_TOTAL_MAX += 17     # same, measured
_PACKAGE_CEILINGS["nucleo/pulse"] += 4   # 2026-11-28 (V2-950 §3, 4.703): `create_unless_ringing(same_name=)` — the same notice asked again is that notice
_PACKAGE_CEILINGS["widgets"] += 4        # same: the agenda's notice door asks through it and says `notice_already`
_TOTAL_MAX += 8      # same, measured
_PACKAGE_CEILINGS["widgets"] += 17   # 2026-11-28 (V2-950 §3, 4.705): the agenda's list acts owe a READ end state — `spec_call._the_list` resolves the list by `pick_list` (General's delete owes its emptying)
_TOTAL_MAX += 17     # same, measured
_PACKAGE_CEILINGS["widgets"] += 33       # 2026-11-28 (7.19): a widget wears its own icon — the manifest's `"icon": "icon.svg"` becomes the registry row's URL (`registry.icon_url`), served inert by `client_files.widget_icon` (widgets/ICONS.md)
_TOTAL_MAX += 33     # same, measured
_TOTAL_MAX += 3      # 2026-11-28 (V2-651, 4.704): the `voice_id` act of the agent's own controls
_PACKAGE_CEILINGS["widgets"] += 2    # 2026-11-28 (V2-950 §3, 2.1890): the alias table folds `name`/`listId` into a declared `list` — the same list act is one question
_TOTAL_MAX += 2      # same, measured
_PACKAGE_CEILINGS["connectors"] += 13    # 2026-11-28 (V2-953, 2.1891): a message for later wakes a sleeping engine — the queue's earliest `not_before` ahead (`store.next_held_until`)
_PACKAGE_CEILINGS["nucleo/pulse"] += 7   # same: one more deadline reader (`deadlines._held_send`)
_TOTAL_MAX += 20     # same, measured
_PACKAGE_CEILINGS["widgets"] += 32    # 2026-11-28 (V2-953 #4, 4.702): the video feed's «Para ti» keeps out the creator's own channels and another alphabet, a quiet channel still shows two of its uploads, an unknown name keeps the refresh pending, «Borrar historial»
_TOTAL_MAX += 32     # 2026-11-28 (V2-953 #4, 4.702): the video feed's «Para ti» keeps out the creator's own channels and another alphabet, a quiet channel still shows two of its uploads, an unknown name keeps the refresh pending, «Borrar historial»
_PACKAGE_CEILINGS["widgets"] += 13       # 2026-11-28 (V2-953, 4.706): a message for later on his «Scheduled» list — the queue's rows (`held.board_rows`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 6  # same: the list reads them (`ledger.board("scheduled")`)
_TOTAL_MAX += 16     # same, measured
_PACKAGE_CEILINGS["widgets"] += 47       # 2026-11-28 (V2-953, 4.707) (+1: the sweep leaves a trash entry): a deletion's question names what goes — the rows (`confirm_gate.listed`), the day in words (`_day`), the one calendar (`_calendar_of`), a list's rows and its restore (`agenda/confirm.py`)
_TOTAL_MAX += 47     # same, measured
_PACKAGE_CEILINGS["connectors"] += 26    # 2026-11-28 (V2-953 §#3, 2.1893): his asked notice goes up to Google as its own popup and is read back (`asked_minutes`, `popup_minutes`, `meeting_to_event`)
_PACKAGE_CEILINGS["nucleo/pulse"] += 29  # 2026-11-28 (V2-953 §#3, 2.1892): ONE door keyed by the caller (`scheduler.once`, `key_for`, `_keyed`), the worker's instant rule on top of it
_PACKAGE_CEILINGS["widgets"] += 7       # same: our popup taken back off Google when unasked, a day of notices owed to the sync pass
_TOTAL_MAX += 62     # same, measured (the agenda's own twin lookup retired into the door)
_TOTAL_MAX += 4      # 2026-11-28 (INI-056 §4.1, 7.138): the status offers the Intel Mac's notarized .pkg beside the Apple silicon one, only when the manifest lists it signed (`daemon_downloads.package_intel`)
_PACKAGE_CEILINGS["widgets"] += 5       # 2026-11-28 (V2-955 M2a, 4.709): six message modules moved to the shared `widgets/messages/` — its one-line package docstring and the import lines split in two
_TOTAL_MAX += 5      # same, measured
_PACKAGE_CEILINGS["widgets"] += 6       # 2026-11-28 (V2-955 M2a-2, 4.709): the one store's shape moved to `widgets/messages/shape.py` and its platforms read from the connectors' declaration (`_platforms()`) instead of a literal tuple
_TOTAL_MAX += 6      # same, measured
_PACKAGE_CEILINGS["connectors"] += 63   # 2026-11-28 (V2-955 M2a-2, 4.710): the ONE store's read-modify-write door for every connector write (`store._locked`, `mutating`, the upsert's copies made after the lock), and the one reader of a platform's declared abilities (`catalog.abilities`)
_PACKAGE_CEILINGS["widgets"] += 95       # 2026-11-28 (V2-955 M2a-2, 4.709/4.710): the shared send machinery takes its card as a value (`messages/card.py`), says its words in its own pack (`messages/words.py`), reads what a platform can do from the catalogue (`messages/abilities.py`: the label, a declared address pattern instead of a name), the forward's mailbox files split off (`mensajeria/forward_files.py`), the contract written in data.py's header
_TOTAL_MAX += 158      # same, measured
_PACKAGE_CEILINGS["connectors"] += 31   # 2026-11-28 (V2-955 M2a-2 review, 4.710): the store's door put on each writer where it is defined (`store/door.py`, `@locked` on every writer) instead of a name list, and the abilities block's meaning written in its one reader
_TOTAL_MAX += 31      # same, measured
_PACKAGE_CEILINGS["widgets"] += 268      # 2026-11-28 (V2-955 M3, 4.711; the draft moves with the route (`_carry_draft`); peek and open by name read the merged conversation; one fold per reading; the Advisor's eight: route = the open chat, every platform paged, «abre el N» on the list he sees, the one directory pass): the ONE inbox — chats folded by person (`mensajeria/views/inbox.py`), the person's merged thread and its route, drafts and failed sends on their conversation, `for_you` and the kinds read from the catalogue, «this chat» for readchat/hide
_TOTAL_MAX += 268      # same, measured
_PACKAGE_CEILINGS["widgets"] += 135      # 2026-11-28 (V2-955 M4b, 4.717): a recording turned into the platform's voice note only when asked (`widgets/voice_note.py`: ffmpeg as its own process, local files, our names, timeout and caps, every temp removed) and the upload door moved out of `server_api.py` into `widgets/uploads.py`, writing to disk in chunks up to the cap
_TOTAL_MAX += 135      # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 274   # 2026-11-28 (V2-953 #6, 2.1894): a task for later — the one door that parks a row with its held act and its clock, its claimed fire through the exit door, «needs you», the boot reconcile (`circuit/later.py`); it replaces the messaging queue's own scheduling (#371/#407/#409), removed after the drain
_PACKAGE_CEILINGS["nucleo/cli"] += 9         # same: the seam where an act is cleared to run, in both roads (`worker_act`, `_run_retained`)
_PACKAGE_CEILINGS["memory"] += 7             # same: `tasks_store.task_claim`, the atomic waiting → running
_TOTAL_MAX += 302    # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 54    # 2026-11-28 (V2-953 #6, 2.1894/4.700) (+21: the fire split off by concern into `later_fire.py`, its header and imports): the question of any act for later says WHEN (`later.said`, moved from the messaging card's `held.said_when`, and `later.timed`), and a `run_at` in the card's payload is the call's (`later.lift`); the card's own time reading went (`held.when`, −51 in widgets)
_PACKAGE_CEILINGS["nucleo/cli"] += 2         # same: `worker_act` lifts the call's time first
_TOTAL_MAX += 2      # same, measured (the card's −51 pays for the rest)
_PACKAGE_CEILINGS["nucleo/circuit"] += 72    # 2026-11-28 (V2-953 #6, Advisor review of #416): a time it cannot keep refuses the act (`NOW_S`, `_refused`, read once in `lift`), only what he approved runs at its time (`later.changed`), the same act at the same minute is ONE task (`_parked_already`, measured twice on a sandbox), a recount asks once, the needs-you notice pushed on the engine's loop (`_push`)
_PACKAGE_CEILINGS["nucleo/cli"] += 2         # same: a time it cannot keep refuses before any question (`worker_act`)
_PACKAGE_CEILINGS["nucleo/pulse"] += 2       # same: a task's clock fires with ⏻ off and, unclaimed, is never a reminder (`due._fire_due`)
_TOTAL_MAX += 75     # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 16    # 2026-11-28 (V2-953 #6, sandbox pass 2): a task that kept its act for later is met — its delivery is the park (`later.parked_by`, read by `circuit._close`), never a relaunch that parks again or does it now
_TOTAL_MAX += 16     # same, measured (+5: the read fails soft)
_PACKAGE_CEILINGS["nucleo/circuit"] += 1      # 2026-11-28 (V2-953 #6, sandbox pass 3): only THIS run's park is its delivery (`parked_by(since)`)
_TOTAL_MAX += 1      # same, measured
_PACKAGE_CEILINGS["widgets"] += 5        # 2026-11-28 (V2-955 M4b follow-up): a temp file of the voice note or of an upload that will not go is said, not swallowed (the swallow ratchet had gone red on main)
_TOTAL_MAX += 5        # same, measured
_PACKAGE_CEILINGS["connectors"] += 36    # 2026-11-28 (V2-955 M5a, 4.718): who may write in a chat, as each platform says it — Telegram from its own entity (`account_ops.can_write`, a channel's info no longer rewritten as a group), WhatsApp from `announce` and his admin mark (`directory._chat_info`), the store keeping it with when it was reported
_PACKAGE_CEILINGS["widgets"] += 35       # 2026-11-28 (V2-955 M5a, 4.718): the exit door refuses a send to a chat he may not write in, only on a recent reported `false` (`outbound/queue.cannot_write`, `can_write_s`), its fact answered (`lane.refusal`), and the conversation's bar (`thread_meta.can_write`)
_TOTAL_MAX += 71       # same, measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 90   # 2026-11-28 (V2-955 «Programar» on V2-953 #6, 2.1895): his own tap for later is a task for later — the approvals a question at its time accepts (`later.APPROVED`: asked, hand), a time with its offset read as that instant (`later._instant`), and a card's face of its tasks for later (`later_card.py`: the row named by what its act declares, the card's live rows, the card told when one is kept or ends)
_TOTAL_MAX += 114      # same, measured (with the hand door in `widgets/server_api._later_by_hand` and the card's naming of its own Send in `mensajeria/actions/send.confirm_values`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 2    # 2026-11-28 (V2-955 «Programar», Advisor fixes): a row that needs him keeps why for its card (`later_fire.needs_you`), its refusal says why in his words (`later._refused`)
_PACKAGE_CEILINGS["voice"] += 13    # 2026-11-30 (a language other than es/en had an empty Inworld voice picker): the Inworld catalog covers every language Inworld ships, not only es/en — the rows are data in `inworld_voices.json`, these lines only load them
# 2026-12-01 (INI-042 H2, parts 1 and 3): a refused answer never says its question twice in one turn
# (`asked_last.told_since_he_began`); a row following its receipt answers `already_approved`; the host acknowledges his
# yes to a held act with the act under way (`acted_running`; once `consent_yes_ack`), never a cover picked by its likeness to his «yes»
_PACKAGE_CEILINGS["nucleo/circuit"] += 9
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6
_TOTAL_MAX += 14
_PACKAGE_CEILINGS["nucleo/input"] += 11     # 2026-11-30 (INI-042 A1, one up-to-date feedback row per thing): `support_note._SENT` remembers every row sent lately and `_same` finds the one a re-worded report is about, so it amends that row (`amends`) instead of opening another
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # same cause: the act's receipt says `updated` when the door amended a row
_TOTAL_MAX += 11       # same cause (INI-042 A1), measured on main after the 2026-11-30 merges
_PACKAGE_CEILINGS["conversation"] += 3    # 2026-12-01 (INI-042 H4, «sees the screen»): a reply said at once still reads whether a later order of his moved what its act did (`say._reread(waited=False)`, `RELIEVED` only)
_PACKAGE_CEILINGS["nucleo/circuit"] += 3  # same: an app's late tell with no end state asserts its card's report, re-read before it is said (`still_owed_by` → `late_report.contradicted`)
_TOTAL_MAX += 24     # same, measured on main after A1 (with the one name of a chat in `messages/names.apply` and `mensajeria/data.facts`, and «spec met» said once)
# 2026-12-01 (INI-042 H2 part 2, Architect's option A): his longer yes («Sí, adelante») decides a consent question only
# when his words START with its declared yes AND the model's `is: yes` on `task_say` agrees — `is` is a veto, never a
# yes-maker (`consent_ask.vouched_yes`, `consent_ask.declared_answer(lead=)`); only another QUESTION of ours displaces it
# (`asked_last.last(any_line=)`); one event counts each one the answer door took, in the Master (`vouched_taken`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 1
_PACKAGE_CEILINGS["nucleo/request"] += 30
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5
_TOTAL_MAX += 36
_PACKAGE_CEILINGS["widgets"] += 151     # 2026-12-01 (INI-042 H3, 4.720): the document reads itself aloud as a producer, as music plays — `read` and its walk (`documento/aloud.py`), its suspend and its place
_TOTAL_MAX += 151      # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 39   # same (13.90): the voice mouth's public `passage` — a card reading aloud says one passage at a time through the door our lines use, never over his voice, fed to the echo guard
_TOTAL_MAX += 46       # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 28   # 2026-12-01 (INI-042 H5, 13.251): while something sounds the manager's owed lines wait behind it (`owed.sounding`, the stop's own reader, failing open), written at once; a rule of his stops what sounds, is said, and brings it back; the host says which acts start what he hears (`HostTools.sounds`)
_PACKAGE_CEILINGS["conversation"] += 4      # same: no cover line before an act that starts what he hears
_PACKAGE_CEILINGS["nucleo/pulse"] += 1      # same: a reminder of his is marked to interrupt
_PACKAGE_CEILINGS["widgets"] += 13          # same: what was suspended comes back by its declared `resume` (`producers.resume`, shared with `hand_back`)
_TOTAL_MAX += 124      # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 38   # same (13.251, Advisor review): what he stops or starts while a rule is said is never brought back, and two rules in a row pause once and return once (`owed._carry`)
_PACKAGE_CEILINGS["widgets"] += 14          # same: what sounds counts the changes of his (`producers.moves`), never a notice's own pause
_TOTAL_MAX += 52       # same, measured
# 2026-12-01 (INI-042 H6, 4.724): a loose reminder asks for what it lacks — what, when or both, its two questions in the
# language packs (`agenda/notice._ASKS`), never a placeholder (a «what» that is only the notice's own name, the pack's
# `agenda.notice_names`, is none) — and owes its row in the agenda, rendered by the card's `spec_call._the_notice` with
# the act's own readers: «set» is said from that row read back, never the scheduler's ok; and an act whose door ends on
# its own question (`verdict: asked`) says it as is (`conversation/manager/act.py`)
_PACKAGE_CEILINGS["widgets"] += 43
_PACKAGE_CEILINGS["conversation"] += 2
_TOTAL_MAX += 45
# 2026-12-01 (INI-042 H9): a question about his ABILITY is a doubt for the «did he ask?» reader (one offer, never a
# start), and a late research brief yields to what he told the task after it (`prepare.LATE_BRIEF`)
_PACKAGE_CEILINGS["nucleo/dispatch"] += 4
_PACKAGE_CEILINGS["nucleo/request"] += 4
_TOTAL_MAX += 9
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 115  # 2026-12-01 (INI-042 H5 step 2, 13.252): a person stops what sounds once in its bound, spent when it really pauses (`owed._may_stop`); an urgent message said over a pause asks «look at it now?» (the pack's yes/no, read by the one reader); unanswered 20 s after it sounded, or his words after it, and what it stopped comes back — never over our reply
_PACKAGE_CEILINGS["nucleo/pulse"] += 45     # same: the look-now question on its own row through the notice door, and his declared answer to it
_PACKAGE_CEILINGS["connectors"] += 29       # same: who may stop his music — the triage's important AND urgent, a one-to-one chat, one of his contacts, once in `interrupt_min` per person
_PACKAGE_CEILINGS["widgets"] += 11          # same: `interrupt_min`, his card's setting (0 = nobody)
_PACKAGE_CEILINGS["conversation"] += 1      # same: an owed line carries the question it voices (`OwedLine.asks`)
_TOTAL_MAX += 199      # same, measured
_PACKAGE_CEILINGS["nucleo/pulse"] += 9      # 2026-12-01 (V2-956 T9, 3.198): a suspended host is not a dead voice — the unanswered ask counts from the last resume (`voice_recycle._unanswered_since`)
_TOTAL_MAX += 9        # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # 2026-12-01 (INI-042 H6): only the card's own sentence is its door's line — a refusal's receipt marks it (`acts_widget.receipt`, `says: door`), and a card's question keeps the mark (`acts._unsaid`)
_PACKAGE_CEILINGS["conversation"] += 1      # same: the manager says a refused act's question as is only with that mark (`act._one`)
_TOTAL_MAX += 3        # same, measured
_PACKAGE_CEILINGS["voice"] += 22            # 2026-12-01 (INI-042 #42, 13.253): each provider stream hands its messages under its own epoch, and one that arrives after the next stream began is the ended stream's (`ear_tap.Tap._late`, `on_message(epoch=)`, `install_stt`)
_TOTAL_MAX += 24       # same, measured
_PACKAGE_CEILINGS["widgets"] += 175      # 2026-12-01 (V2-955 M5b, 4.725): a group's members are ONE page, searched on the server, with honest counts and states (`mensajeria/groups.py`: `members_view`, `turn`, `ask_further`; the open act's members branch) and a send refused for rights says since when and asks its rights again once (`messages/outbound/queue.rights_refused`)
_PACKAGE_CEILINGS["connectors"] += 130   # same: the bounded members store (`messaging/store/members.py`, new: pages, search answers, total, cap, hidden, both bounds), Telegram answers a page with its total, a search and the hidden state (`account_ops._chat_info`), a failed order's declared reason (`ingest.NO_RIGHTS`, `store.rights_refused`)
_TOTAL_MAX += 307      # same, measured
_PACKAGE_CEILINGS["widgets"] += 182      # 2026-12-01 (V2-955 M5c-1, 4.726): a group of his is edited by ONE declared act (`mensajeria/group_edit.py`, new: the group found, what its platform declares, his people reached, the dated «not an admin», the order on the group's queue)
_PACKAGE_CEILINGS["connectors"] += 172   # same: each connector applies one change per call and echoes the row (`telegram/group_edit.py`, `whatsapp/service/group_edit.py`, new), the client's two calls, the declared reasons
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3   # same: the prefix reads the classes an act's call may be instead (`consent_refines`), so a refined class is not told held
_TOTAL_MAX += 361      # same, measured (nucleo +7: the two event types, the prefix)
_PACKAGE_CEILINGS["widgets"] += 139      # 2026-12-01 (V2-955 M5c-2, 4.727): a group's Info face (`mensajeria/group_info.py`, new: what the platform declares, the dated admin fact, his last change's outcome, the link asked on request and answered to his hand, the act's own question); a member named by its page id (`group_edit._held`)
_PACKAGE_CEILINGS["connectors"] += 99    # same: the link is READ for the screen that asked (`telegram/group_link.py`, new; WhatsApp `group_edit.link` + the client's call) and held in memory only (`messaging/link_box.py`, new)
_TOTAL_MAX += 238      # same, measured
_PACKAGE_CEILINGS["widgets"] += 38       # 2026-12-01 (V2-955 M5c-2b, 4.728): how many a group holds is the platform's declared value (`mensajeria/groups.over_limit`), what only admins may do is read in one place for every group act (`group_edit.refused_to_him`), the people acts name a member's row by id
_TOTAL_MAX += 38       # same, measured
_PACKAGE_CEILINGS["bus"] += 7            # 2026-12-01: an attempt to write the event log never waits inside SQLite (its busy wait adds up the sleeps it asked for, not the time that passed, and overran the lock budget on a loaded machine): the wait is the batch's one monotonic clock, the connection's own busy wait put back after (`log._insert`)
_TOTAL_MAX += 7        # same, measured
_PACKAGE_CEILINGS["widgets"] += 85       # 2026-12-01 (V2-955 M5c-2c-1, 4.729): the conversation with a person opens whether or not one exists yet, empty and leaving nothing (`mensajeria/person.py`, new), the view keeps it open until he leaves
_TOTAL_MAX += 85       # same, measured
_PACKAGE_CEILINGS["widgets"] += 134       # 2026-12-01 (V2-955 M5c-2c-1, 4.729): the conversation with a person opens whether or not one exists yet, empty and leaving nothing (`mensajeria/person.py`, new), the view keeps it open until he leaves
_TOTAL_MAX += 134      # same, measured (the resolver's read half in `messages/outbound/targets.py`, a first message from an empty conversation and the pointer following its receipt)
_PACKAGE_CEILINGS["widgets"] += 83       # 2026-12-01 (V2-955 M5c-2c-2, 4.730): «Nuevo chat» lists his contacts as a face of the list, a page at a time, searched on the server (`mensajeria/picker.py`, new; `directory.people`, the directory's own list for a caller that offers people)
_TOTAL_MAX += 83       # same, measured (an address he typed that is no contact, offered to his hand by the platform's declared shape: `abilities.address`, `picker._is_address`, `person._address`)
_PACKAGE_CEILINGS["nucleo/self"] += 7   # 2026-11-28 (V2-956 T6, 4.735): the live fact `listen_during_media` — his standing choice for the phone's mic while media plays, read through the rules cascade
_TOTAL_MAX += 7      # same
_PACKAGE_CEILINGS["widgets"] += 48       # 2026-12-02 (V2-955 M5c-2c-3, 4.730): a group ordered from «Nuevo grupo» lands him IN its conversation on the platform's echo, and a refusal brings the face back with its reason (`mensajeria/picker.py`: `creating`, `created`; the owner's seam `_land_in_created`)
_TOTAL_MAX += 48       # same, measured (the wait for the new group has one end, said as unconfirmed)
_PACKAGE_CEILINGS["connectors"] += 6     # 2026-12-02 (V2-955 M5c-2c-4, 4.727): how long the holder still keeps a link (`messaging/link_box.left`) — the life of an offer of it
_PACKAGE_CEILINGS["widgets"] += 2        # same: the link's face says it (`group_info.link` `expires_in`)
_TOTAL_MAX += 8        # same, measured
_PACKAGE_CEILINGS["connectors"] += 28    # 2026-12-02 (V2-955 M6): a later page of a Telegram group's members is read from where the last ended, with the platform's own offset (`telegram/group_members.py`, new; the page reader left `account_ops`)
_TOTAL_MAX += 28       # same, measured
_PACKAGE_CEILINGS["widgets"] += 8        # 2026-12-02 (V2-955 M6, 4.736): an act's answer carries the revision it was built at, as a data read does (`state.revision_of`, the action route) — how a card or a host knows which of two views is the later one
_TOTAL_MAX += 8        # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2    # 2026-12-02 (reply language): the reply order names the language of the entry it answers BEFORE its text (`model.ORDERS` `lang`) — an English entry was answered in Spanish
_TOTAL_MAX += 1        # same, measured
_PACKAGE_CEILINGS["widgets"] += 18       # 2026-12-02 (INI-042): the agenda's `update_task` owes what it CHANGED, each field as the row keeps it (`agenda/spec_call._the_task_change`, `tasklists.status_of`) — it owed a rename only, and a change of day, hour, status or list read `unverifiable`
_TOTAL_MAX += 18       # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6    # 2026-12-02 (reply language, second half): the entry he just wrote decides the reply's language, entry by entry (`prefix` LANGUAGE), and the model reads the STYLE line of the prompt's own language (`prefix.PROMPT_LANG`), whatever the engine's
_TOTAL_MAX += 6        # same, measured
_PACKAGE_CEILINGS["conversation"] += 42   # 2026-12-02 (INI-042, a sentence with two acts; node 13.151): a door that only REPORTS does not end an answer that holds another call (`before_model.Rest`, the look ahead at the same answer), and a stop that came with an act is told — the run goes on, told its stop took (`stop.STOP_TOOK`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 3    # same: the prefix ceiling's own history says its two causes (`prefix.MAX_TOKENS`)
_TOTAL_MAX += 44       # same, measured
_PACKAGE_CEILINGS["connectors"] += 11   # 2026-12-02 (widget i18n): a connector's screen name and «why not» read from pack `ui` (`catalog.label`, `catalog.why_not`) — the video source shelf showed «YouTube (cuenta)» on an English screen
_PACKAGE_CEILINGS["widgets"] += 11      # same: the search card's source lines and conclusions read from pack `ui` (`widgets.search.*`), not Castilian literals
_TOTAL_MAX += 22       # same, measured
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # 2026-12-03 V2-956 §2.12 (13.254): after a line we cut, its next words still playing in a car are our echo, even one alone (`guards.CUT_TAIL_WORDS`)
_PACKAGE_CEILINGS["voice"] += 1                      # same: the barge allows one misheard word of our echo (`echo_text.contained(slack)`)
_TOTAL_MAX += 5        # same, measured
_PACKAGE_CEILINGS["nucleo/pulse"] += 11   # 2026-12-03 (INI-042 D3): a voice recycle in course is not a dead voice — `voice_recycle.recycle` says it runs and `check_dead` reads `ok` meanwhile (the heartbeat exited the engine 2 s into a recycle between sessions)
_TOTAL_MAX += 11       # same, measured
_PACKAGE_CEILINGS["conversation"] += 4    # 2026-12-03 (INI-042 D1): an act held because he spoke on says what the hold is (`gateway/outbox.WHY[PERSON_SPEAKING]`) — the bare reason was called again twice and then blamed on the widget
_TOTAL_MAX += 4        # same, measured
_PACKAGE_CEILINGS["widgets"] += 45       # 2026-12-03 (INI-042 D1): «mark them all done except the police one» is ONE act of the agenda — `done {all: true, keep}` (`agenda/task_bulk.py`, new); it was an act per task, and between two acts he spoke on and the rest was held
_TOTAL_MAX += 45       # same, measured
_PACKAGE_CEILINGS["nucleo/queue"] += 69    # 2026-12-03 V2-941 Q1: the pulse's sweep of the queue is one file (`queue/sweep.py`: life + carrier), every automatic end through `circuit.settle`, an orphan said once (`queue/orphaned`) and ended behind `tasks.orphans_end`
_PACKAGE_CEILINGS["nucleo/pulse"] += 7     # same: the sweep reads who carries each row (`dispatch.unclosed_uids`) and an ended orphan says its one line (`task_orphaned`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 1   # same: `ledger.settle_unclaimed` is the one judge of a row nobody carries, the queue's orphans too
_TOTAL_MAX += 78   # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 156   # 2026-12-03 V2-941 Q2: an order his voice held is never lost — the checkpoint gives its batch back with its requests marked (`hold.give_back`), the next run reads what it did from the book by its trigger (`Gateway.done_for`, the `effect_ops` key by trigger, the result kept on the effect), its row ends in `ending.close` only, his cancel drops its entries (`drop_pending(ids)`), the `Tasks.order` port
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 88   # same: the host's `Tasks` port (`tasks.py`: the order's row in the `manager` lane, the screen's cancel, his cancel back to the conversation by `task.ended`) and OPEN without the conversation's own lane
_PACKAGE_CEILINGS["nucleo/queue"] += 4     # same: the `manager` lane, and a running row of a lane no session beats ends by its life (the crash backstop)
_TOTAL_MAX += 248  # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 5     # same, its review: one mapping of an effect's state to a step (`dispatch.status_of`), and a stop that landed first wins over the hold
_PACKAGE_CEILINGS["nucleo/queue"] += 3     # same review: the conversation's own lane is named once (`queue.CONVERSATION`) and `recent` never returns it
_TOTAL_MAX += 6    # same cause, measured
_PACKAGE_CEILINGS["conversation"] += 72    # 2026-12-03 V2-941 Q3: every automatic end says what landed and what did not — what went out read from the book by trigger (`failed.in_book`, `by_key`), the owed line carries its acts (`Owed.owe` `acts`, `Words.acted` `rest`), the liveness with no run (`run._owe_stalled`), an unworded reply, and a stop names what it let go on the screen (`failed.let_go`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 21   # same: the host words an owed line from its acts (off the conversation's thread) and names the order a stop let go (`order_let_go`), the rest said by `REST`
_TOTAL_MAX += 95   # same cause, measured (+2 the language spec's two lines)
_PACKAGE_CEILINGS["conversation"] += 9     # same, its review: one end owes ONE line (the first request of a run, of an order in one sweep; its close names the order), and what an act line says of the rest is chosen per caller (`rest`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1    # same: the pack's own line for a run that did not finish (`acted_not_done`)
_TOTAL_MAX += 10   # same cause, measured
_PACKAGE_CEILINGS["nucleo/queue"] += 1     # 2026-12-03 F1 (the operator's yes): `done` is a jump from `pending` — a pending row whose end state already holds ends done with no run
_TOTAL_MAX += 1    # same
_PACKAGE_CEILINGS["nucleo/dispatch"] += 46   # 2026-12-03 V2-941 Q4a: his words to a task reach its ROW — `control.to_row` (written first, a session takes them, none and nothing carrying it → his words resume it by id), the row door by id only, one push for both, `inject(his=)`; a second session leaves its words (`_a_slot` `resume`)
_PACKAGE_CEILINGS["nucleo/queue"] += 19    # same: the ONE reading of a carrier (`sweep.carries`), shared by the orphans and the row door; `Left.second`
_PACKAGE_CEILINGS["nucleo/workers"] += 4   # same: `task_record.left_second` (what a second session brought of his, on the row)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5   # same: `task_say` to an open task no process lists goes to its row
_PACKAGE_CEILINGS["nucleo/request"] += 5   # same: a redirect whose fast pass fails goes on as its worker
_TOTAL_MAX += 91   # same cause, measured
_PACKAGE_CEILINGS["nucleo/queue"] += 20    # same, its review: ONE rule brings a row back for his words (`sweep.bring_back`, once per line, only a running or pending row of a carried lane), applied at once by the row door and late by the sweep
_PACKAGE_CEILINGS["nucleo/workers"] += 13  # same: when his newest line still waits on a row (`task_record.waiting_his`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 6   # same: `task_say` to an unlisted open task says what is true (`NOTED`), and only for a carried lane
_TOTAL_MAX += 37   # same cause, measured
_PACKAGE_CEILINGS["nucleo/queue"] += 1     # same review (R4): a row the sweep brings back for his words is skipped, never also ended in that pass
_TOTAL_MAX += 1    # same
_PACKAGE_CEILINGS["nucleo/dispatch"] += 23   # 2026-12-03 V2-941 Q4b: a task row not written raises the console's alert while its worker runs (`listener._unrowed`), and the stopped agent's refusal is said once on the wall (`_not_started`)
_PACKAGE_CEILINGS["nucleo/pulse"] += 7     # same: the rehydration writes each row on its own (W10); an orphan archived done says its done line (F4)
_PACKAGE_CEILINGS["nucleo/queue"] += 14    # same: the boot takes its rows back one at a time and says the one that failed (W8)
_TOTAL_MAX += 44   # same cause, measured
_PACKAGE_CEILINGS["nucleo/pulse"] += 3     # same, measured on the sandbox: an out-of-turn line raised in a thread with no loop reaches the server's loop (`say_soon.notify_soon`), never dropped
_TOTAL_MAX += 3    # same
_PACKAGE_CEILINGS["nucleo/acts"] += 5      # same, its review: a refusal's notice is the wall's only (`errand_refusals.WALL`) — the turn's reply says it by voice
_TOTAL_MAX += 5    # same
_PACKAGE_CEILINGS["nucleo/dispatch"] += 29   # 2026-12-03 V2-941 Q5: his pause of one task and his «go on» as signals of his on its row (`control.pause_row`), a session stopped there and a resume born there (`_on_loop`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 27   # same: the queue's order doors split from `acts_tasks` by concern (`acts_queue`: priority, move, pause)
_PACKAGE_CEILINGS["nucleo/workers"] += 7   # same: `ended.PAUSED`, and a paused session leaves its row waiting for HIM (`session_finish._kept_for_restart`)
_PACKAGE_CEILINGS["nucleo/acts"] += 1      # same: the comment on a refusal's notice says what really happens to its row (Q4b review)
_TOTAL_MAX += 66   # same cause, measured
_PACKAGE_CEILINGS["nucleo/workers"] += 8   # same, its review (P1-P3): ONE reading of his pause (`ended.paused`), read by OPEN, its expiry and the resume
_PACKAGE_CEILINGS["nucleo/cli"] += 3       # same: a resume after his pause tells the worker he paused it and said go on (`rebrief`)
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 2   # same: OPEN says a paused task is paused by him, never a question
_PACKAGE_CEILINGS["nucleo/pulse"] += 1     # same: a pause that expires closes with its own line (`task_pause_expired`)
_TOTAL_MAX += 14   # same cause, measured
_PACKAGE_CEILINGS["nucleo/workers"] += 5   # same review: «go on» said while the paused session ends brings it back by id, never the wait written again
_TOTAL_MAX += 5    # same
_PACKAGE_CEILINGS["nucleo/dispatch"] += 1  # same: his pause writes the answer wait's deadline with its signal
_TOTAL_MAX += 1    # same
_PACKAGE_CEILINGS["nucleo/circuit"] += 1   # same: a pause that runs out is recorded as paused for that long, never «no answer»
_TOTAL_MAX += 1    # same
_PACKAGE_CEILINGS["nucleo/dispatch"] += 11  # 2026-12-03 (3.255): a later round of a task wears its row's name — `prepare._row_name` reads it, `_name_errand` composes none over it
_PACKAGE_CEILINGS["nucleo/workers"] += 3    # same: the worker's folder is keyed by its row — `workdir.for_task` takes the row id, stamped once
_TOTAL_MAX += 14   # same, measured
# 2026-12-03 INI-042 E14 — the browser's own consent circuit is deleted: its page-reading tables, the wait for his OK
# inside the worker's call, its two mouths and the parked-step readers. A browser act that commits him is declared by
# its worker and decided by the one consent rule (`widgets/navegador/click_gate.py`); the worker asks and is resumed.
_PACKAGE_CEILINGS["widgets"] -= 652             # click_gate 359 → 77, click_reason / buy_held / form_facts gone, the task's own question and its answer plumbing gone
_PACKAGE_CEILINGS["nucleo (top)"] -= 75         # `on_his_behalf`: the browser form rule and its identity regexes
_PACKAGE_CEILINGS["nucleo/request"] -= 39       # `stop_row`: the parked step and its decline
_PACKAGE_CEILINGS["nucleo/switchboard"] -= 28   # the board's and the delivery's STEP branch
_PACKAGE_CEILINGS["nucleo/cli"] += 20           # `cli.nav`: the two fields of an act that commits him (`--commits`, `--confirmed-by`) on every route to the mouse and the keyboard
_PACKAGE_CEILINGS["nucleo/workers"] += 8        # the web brief tells the worker that the commit is its to declare and its to ask about
_TOTAL_MAX -= 723    # measured
# same day, INI-042 E13 — a browser in USE keeps its lease (`remote_browser.keep`, +24 of the 75 above; +3 in widgets:
# a tab's `ensure` calls it): the renewal was only looked at when an endpoint was asked, and a consumer that already
# holds its browser never asks again — a worker's browser ended under it at the lease's first term.
# same day, the review of that change with a real model — a worker pressed «confirm and pay» without declaring it and the
# payment left: what an act IS is now read from the page's facts by the decision model among the declared types (`click_gate.read`,
# `facts`), and every route to the mouse or the keyboard hands the door the element it is about (`browser_steps._may_act`).
_PACKAGE_CEILINGS["widgets"] += 136
_TOTAL_MAX += 135    # measured
# same review: the policy is the genesis's — what each web act is (`consent.web_acts`) is read from it, and a type at or
# above the level that asks even with a clear order (money) takes his yes only as what he said AFTER he was asked about
# that very act (`click_gate._asked_since`, `_handed_back`; `exit_risk.his_own_words(since=)`).
_PACKAGE_CEILINGS["widgets"] += 50
_PACKAGE_CEILINGS["nucleo/workers"] += 1
_TOTAL_MAX += 52    # measured
# 2026-12-04 INI-042 E15 — an errand whose class asks before it starts is asked in the turn that orders it: the start
# door decides before launching (`acts_tasks._start` with `errand.asks_first`, parked through `confirm.require_consent`),
# and a yes that started the errand is said as the fixed acknowledgement (`acts_widget.ran`, `routing.answered`).
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 12
_PACKAGE_CEILINGS["nucleo/dispatch"] += 3
_TOTAL_MAX += 15    # measured
# 2026-12-04 INI-042 E2 — the sheet read from its beginning is a declared value (`read.from: "start"`, `actions.START`),
# and a piece of the document already on the sheet is never a new document (`actions._part_of`: `show` refuses it, the
# sheet stays whole and the caller goes to it with `goto`).
_PACKAGE_CEILINGS["widgets"] += 20
_TOTAL_MAX += 19    # measured
# 2026-12-04, the final review of the browser's door — ONE door before every act that can activate something (typing
# clicks its element, a key acts on what has the focus, a choice can send its form: `click_gate._inert`, the routes of
# `browser_steps`), and a strict yes is a yes, his answer whole, spent by the one act it allowed (`_a_yes`, `_spent`,
# `exit_risk.his_own_words(whole=)`). The shadow reader of an event nobody emits went (`observability/flows.py`).
_PACKAGE_CEILINGS["widgets"] += 52
_PACKAGE_CEILINGS["nucleo/workers"] += 1
_PACKAGE_CEILINGS["observability"] -= 1
_TOTAL_MAX += 51    # measured
# same review, the Tester's run — the tab is the TASK's: kept on its row (`dispatch/row_tab.py`) and a session that
# continues the row (his answer, a relay) starts on it, a session that asked keeps it open; a control that only holds a
# value is a step by structure; `cli.nav` takes the two fields on every verb and before it.
_PACKAGE_CEILINGS["nucleo/dispatch"] += 37
_PACKAGE_CEILINGS["nucleo/cli"] += 3
# INI-084 T1 (the Advisor, whose a fact is) — the health guard never stamps a record entry, his health line reads his
# own lane only, and the start clears the stamp from entries written before (`memory.unstamp_not_his`).
_PACKAGE_CEILINGS["memory"] += 15
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 1
_TOTAL_MAX += 15   # measured
# INI-084 P1/T2/U1 (the Advisor, whose a fact is) — one rule says what is HIS word (`his_word_sql`: his lane, not a
# worker's fact); the writer's guard asks it of a row before it exists, the health line reads with it, and the start
# clears every stamped row outside it and gives back the importance its writer gives (`importance_of`).
_PACKAGE_CEILINGS["memory"] += 31   # +2: the rule names what it does not cover yet (a widget's tick, the open API)
_TOTAL_MAX += 29   # measured
# INI-084 step 1, provenance (the Advisor, who vouches for a memory) — one field every write door assigns, `meta.by`
# (said · door · deduced · outside, `memory/provenance.py`): the writer keeps it over any the caller supplied, `said`
# needs his words and a turn of his, the rule for his word reads it, the distiller marks what he SAID, and a base from
# before is filled once from its stamps.
_PACKAGE_CEILINGS["memory"] += 73
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 14
_TOTAL_MAX += 89   # measured (on main 114f5a885: its slack was spent by #604/#605)
# the Advisor's R1/R2 on #607: a legacy distilled row is `deduced` unless the writer's own critical-health test
# holds on its sentence, and the gate for the first reader that authorizes on `said` is written beside the field.
_PACKAGE_CEILINGS["memory"] += 12
_TOTAL_MAX += 12
_TOTAL_MAX += 36    # measured
# same door, after a second reading of its design: an anchor dressed as a button is read like one, an act nobody could
# read is taken by his STRICTER rule of the two commit types, and a «no» of his that is cited confirms nothing.
_PACKAGE_CEILINGS["widgets"] += 22
_TOTAL_MAX += 26    # measured
# same door, the run with a real model — his yes to a payment was refused when the worker had asked BEFORE trying the
# act: a strict yes is now a plain yes he ANSWERED a question of the task with (an answer row says when it answered the
# start question: `ask_trace.keep_answer`; `exit_risk.his_own_words(whole=)` reads answers only), one yes one act; a
# form sent by GET is a step by structure. Net -9 in widgets (the handed-back mark went).
_PACKAGE_CEILINGS["widgets"] -= 9
_PACKAGE_CEILINGS["nucleo/workers"] += 1
_PACKAGE_CEILINGS["nucleo/circuit"] += 1
_TOTAL_MAX -= 6    # measured
# 2026-12-04 — a bare yes or no of his is an answer, never an order: `start_task` on it starts nothing (his «yes» to a
# task's question had opened a twin errand whose start question was then said in place of that task's).
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5
_TOTAL_MAX += 5    # measured
# 2026-12-04, the final review — a form is «sent by GET» only when the page DECLARES it (its method, or with none its
# address): one with neither is sent by the page's script and its button is read (`click_gate._an_address`, `_inert`); a
# strict yes counts from the later of «handed back» and «spent» (`_fresh_since`, `_mark`); a bare answer starts no task
# only while a task waits on a question (`acts_tasks._start`).
_PACKAGE_CEILINGS["widgets"] += 20
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1
_TOTAL_MAX += 21    # measured

# 2026-12-04 — `about_self` in the conversation manager returns the entry's card and the facts it names (the build
# among them), and its topic is a closed enum of the catalogue's ids (`tools_read._about`, `_topics`).
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 10
_TOTAL_MAX += 10    # measured

# 2026-12-04 — «still on it» is said again only when the errand's reported step changed, remembered while its row
# lives (`pulse/still_on_it.due`, `_key`, `_step`).
_PACKAGE_CEILINGS["nucleo/pulse"] += 10
_TOTAL_MAX += 9    # measured

# 2026-12-04 — the note a worker resumes with names a fourth reading of words that did not decide its held act: they
# are about something else, and the act is redone unchanged (`worker_api_resume.rebrief`).
_PACKAGE_CEILINGS["nucleo/cli"] += 2
_TOTAL_MAX += 3    # measured

# 2026-12-04 — a report cut at his pause and its whole are one feedback row: the shorter wording's words inside the
# other count as the same thing (`support_note.SAME_INSIDE`, `_same`).
_PACKAGE_CEILINGS["nucleo/input"] += 5
_TOTAL_MAX += 5    # measured
# 2026-12-04 — `widgets/check/`, a declared new mechanism: ONE check of a widget folder, a draft included, that a
# worker runs on what it built and the install door runs again (levels 0-2: the contract read off the files, the
# data level in a child process over a temporary container, the client syntax). The harness's checks moved in from
# `tests/`, which does not travel in the image; `validator._validate` split into what reads and what runs.
_PACKAGE_CEILINGS["widgets"] += 449
_TOTAL_MAX += 450    # measured
# same mechanism, level 3: the folder's real `widget.js` mounted at three sizes and measured (`check/paint.py`); the
# two page measurements moved in from the browser suites, which now import them (`check/paint_js.py`).
_PACKAGE_CEILINGS["widgets"] += 347
_TOTAL_MAX += 347    # measured
# same mechanism, level 4: a widget's acceptance criteria travel in its folder and are read as its `acceptance`
# collection (`widgets/acceptance.py`, `rows.declared` / `_rows`); `check/accept.py` checks each one with evidence.
_PACKAGE_CEILINGS["widgets"] += 228
_TOTAL_MAX += 228    # measured
# same mechanism, the way in: a draft becomes a widget only through `widgets/install.py` (it runs the check itself,
# compares the base revision, keeps the previous copy, switches with one rename), reached by a worker as the act
# `widget_build` (`cli/worker_api_widget.py`) and the verbs `draft|check|install` of `cli.widget` (`cli/widget_build.py`).
_PACKAGE_CEILINGS["widgets"] += 154
_PACKAGE_CEILINGS["nucleo/cli"] += 84
_TOTAL_MAX += 238    # measured
# same mechanism, the method: building a widget is the worker playbook `widget` — named by the task's birth
# (`playbook.builds_widget`), its end state declared by the playbook and kept (`spec.born`, `PLAYBOOK`), its family
# read on request (`catalog._widget`), a pen only in its row's folder and the templates readable (`workdir`).
_PACKAGE_CEILINGS["nucleo/workers"] += 45
_PACKAGE_CEILINGS["nucleo/circuit"] += 4
_PACKAGE_CEILINGS["nucleo/dispatch"] += 1
_PACKAGE_CEILINGS["widgets"] += 6
_TOTAL_MAX += 56    # measured
# same mechanism, while it runs: a user's widget has budgets at the doors that already exist (`widgets/budget.py` —
# `store.save`, a hook's deadline in `server_api` and `background`, `outcome.call`, an upload); the numbers sit with
# the ones the check measures (`check/budgets.py`).
_PACKAGE_CEILINGS["widgets"] += 129
_PACKAGE_CEILINGS["connectors"] += 1
_TOTAL_MAX += 130    # measured
# same mechanism, what it reaches: a widget declares it in its manifest (`uses`, which `connector_families` became)
# and gets it through one door (`widgets/access.py`): declared rows of the person's data, declared hosts at
# `outcome.call`, and the worker's policy asks him before an install that would read his data (`_install_asks`).
# The network is part of the door (`Access.fetch`): the static level refuses a draft that reaches it by itself.
_PACKAGE_CEILINGS["widgets"] += 273
_PACKAGE_CEILINGS["nucleo/cli"] += 17
_TOTAL_MAX += 290    # measured


# 2026-12-05 — one relauncher on the same row (`workers/relay.relaunch`, `baton`): the five causes stop building a
# context each, and the row keeps what its start passed (`dispatch.confirm.passed`, `started_with`), read by every
# continuation (`worker_api_resume.context_for`).
_PACKAGE_CEILINGS["nucleo/dispatch"] += 32   # …and `ordered` apart from `confirmed`: only his yes answers consent
_PACKAGE_CEILINGS["nucleo/cli"] += 26   # …and his answer no act has used yet reaches every relaunch (`standing_answer`)
_PACKAGE_CEILINGS["widgets"] += 12      # the browser's door says whether a yes was used (`click_gate.spent_since`)
_TOTAL_MAX += 60    # measured

_PACKAGE_CEILINGS["nucleo/cli"] += 2
_TOTAL_MAX -= 300   # measured: the word-matched resume store and the quota job went

# 2026-12-05 — a relaunch resumes its own row by id: the boot resumes the queue's pending rows through the one resume
# door (`queue/boot._resume_when_listening`, `worker_api_resume.resume_soon(fresh=…)`, `heard_of` moved beside it). The word-
# matched web resume store and the quota job went (`workers/resume.py`, `workers/quota_wait.py`): those packages shrank.
_PACKAGE_CEILINGS["nucleo/queue"] += 21
_PACKAGE_CEILINGS["nucleo/cli"] += 14

# A task matter is a notice, never an ending: it is said by its own prompt (`spoken_delivery.matter`), with no errand
# and no verdict, and the final sweep of a tab tells only a session that ended (`findings.ended`).
_TOTAL_MAX += 7    # measured: `nucleo/workers` holds it under the ceiling it already had

# 2026-12-05 INI-083 D-A18-1 — one count of relaunches per row and one cap, whatever the cause (`relay.tries_left`,
# `relay.count`; a provider change spends none): the five separate counts went, the shared reader landed.
_TOTAL_MAX += 25    # measured

_PACKAGE_CEILINGS["nucleo/circuit"] -= 60   # 2026-12-05 INI-083 A21: a results sheet starts no worker — `reopen.on_criteria` and its brief writer are gone; the sheet says its task ended (`ended_task`) and his word reopens it
_TOTAL_MAX -= 60  # measured

# The switch of route: a widget is built by a task like any other — born with the widget it builds (`acts_life._build`,
# and `start_task` of that kind through the same door), the datum kept on its row (`confirm.WIDGET`) so every relaunch
# builds the same one and a second request reaches that row (`confirm.building`). The registry's builder branch went.
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 33
_TOTAL_MAX += 27   # measured: what the datum on the row and its two readers took

# A widget's row is a widget's row to its ending: born looking at its widget (`acts_life.born_with`), exempt from the
# search's judges (`breadth._built`, `surfaces.not_researched`), its new widget named by its first draft and the
# install door's receipt kept on the row (`worker_api_widget`), read where its ending is told (`open_block._installed`).
# A build is done only with its own install (`worker_api_widget.owes_its_install`, read by `circuit.verdict_of`), and
# the door keeps the copy he had before the build, whatever cuts the build installs (`install._switch`).
_PACKAGE_CEILINGS["nucleo (top)"] += 1
_PACKAGE_CEILINGS["nucleo/circuit"] += 9
_PACKAGE_CEILINGS["nucleo/cli"] += 67
# A request that names two widgets of his alike comes back to be named (`acts_life.name_it`): a tie has no first.
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 22
_TOTAL_MAX += 125  # measured: the naming, the receipt, its readers, the copy kept and the tie
_PACKAGE_CEILINGS["nucleo/workers"] -= 67    # 2026-12-05 INI-083 #533: the round registry matched by word overlap went (`brief_store` rounds, `_ROUND_MATCH`): a search's next round is its own row reopened by id
_PACKAGE_CEILINGS["nucleo/circuit"] -= 5     # same: `reopen.on_words` bumps the row's round through `brief.expand`
_PACKAGE_CEILINGS["nucleo/queue"] -= 2       # same: the boot resumes on the listener's signal (`listener.subscribed`), the fixed `RESUME_DELAY_S` went
_TOTAL_MAX -= 70     # same, measured (dispatch +4 inside its slack: the listener's signal)
# 2026-12-05 — which feedback row a report amends is the model's choice by the row's id (the note act's `amends`, its
# receipt's `row`, TIMELINE's line of an act that wrote a row); the word-share matcher (`support_note._same`,
# `SAME_SHARE`, `SAME_INSIDE`, `_SENT`) is gone.
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5
_PACKAGE_CEILINGS["nucleo/input"] -= 41
_TOTAL_MAX -= 47   # measured

# 2026-12-05 — words that are no declared answer to a worker's held act reach it only by the manager's verdict that
# they change it (`task_say` `changes`, `worker_api_answer.refusal`); the «something else» rail and its `unclear` went.
# Measured on main after #549/#551: +4 lines, inside the total's slack — no ceiling moves.

_PACKAGE_CEILINGS["nucleo/pulse"] -= 321     # 2026-12-05 INI-083: the boot's second relauncher went (`pulse/rehydrate.py`, `rehydrate_said.py`) — no caller ran it; the queue's boot resumes its rows by id
_PACKAGE_CEILINGS["nucleo/dispatch"] -= 7    # same: the registry no longer writes the trail only it read
_TOTAL_MAX -= 336     # same, measured (reset −8)

# 2026-12-05 INI-083 system 3 — what is said out of turn says an act the way the turn does: the turn's sentence moved
# beside the verdicts (`verdict.SAID`) with the row's receipt (`verdict.of_row`); a notice is keyed by its declared kind
# and row and fact, never one replacing another; the final sweep is told once
# its row closed (`session_steps`, `findings.ended` → `reopen.finished`). The verb list and `NOT_INSTALLED` went.
_PACKAGE_CEILINGS["nucleo/circuit"] += 6
_TOTAL_MAX += 32   # measured

# A money act is allowed only by his yes to the question that asked for THAT act (INI-083 system 2): the question
# declares `{type, ref}` (`click_gate.asked_for`, the door that owns the type fixes the ref), its answer row is the
# grant (`ask_trace.grant` / `spend`: one yes, one act), and `consent.always_asks` is the one reader of the level.
_PACKAGE_CEILINGS["nucleo (top)"] += 10
_PACKAGE_CEILINGS["nucleo/circuit"] += 47
_PACKAGE_CEILINGS["nucleo/cli"] += 16
_PACKAGE_CEILINGS["widgets"] -= 27   # the browser's marks, its plain-yes reader and its own level reader gone
_TOTAL_MAX += 48  # measured on main after #553: the grant, its question's `--for`, the one level reader; the old marks and _send_stays gone

# 2026-12-05 — the database closes a loop thread's read-only connection only between its reads: each reader carries
# its own lock and `close` takes it (closing it under a read crashed the process in SQLite, measured 2/10).
_PACKAGE_CEILINGS["memory"] += 4
_TOTAL_MAX += 4   # measured

# A session's final sweep is bound for EVERY session (`session_steps._swept`): only a web one bound it, so the
# `finally` of every other session raised before its asks were purged and its state synced (#553).
_TOTAL_MAX += 1   # measured

# The old builder's callers go: the manager's own build act, the two HTTP build endpoints with their client callers and
# the boot's journal resume. A build parked on its start question is already its widget's row (`confirm.building`).
_TOTAL_MAX -= 201   # measured: what the callers took with them

# The old builder itself goes: the generator, its backend and follow-up, the regex reading of a code request, the
# build journal and the retry loop only it used.
_TOTAL_MAX -= 1124   # measured

# The install door tells the screens: one `widget/installed` event with the revision now in the catalog
# (`install._tell_the_screens`), so a screen drops the module and the catalog entry it cached.
_TOTAL_MAX += 7    # measured: the event and its docstring
# INI-083 system 4: what is a widget's is declared by it — a shipped manifest's `template`, `offers` and `engine:<module>`
# (its folder the anchor, `paths.shipped`), no list of ids — and the verdict reads a `receipt` any end state declares
# (`spec.receipt_owed`, for any row) and `replaceable` on the end state (`spec.held_by_its_act`), not a playbook's name.
_PACKAGE_CEILINGS["nucleo/circuit"] += 26
_PACKAGE_CEILINGS["nucleo/workers"] += 8
_PACKAGE_CEILINGS["nucleo/cli"] -= 12
_PACKAGE_CEILINGS["widgets"] -= 22
_TOTAL_MAX -= 4    # measured: the readers in their owners, the id lists and the cut-from-his-words id gone

# A widget's id comes whole out of a name in any script (`generator_folders.safe_id` transliterates; a script that
# does not come out Latin takes its row's id, `of_row`) — it cut «navegación» to `navegaci-n`.
_TOTAL_MAX += 8   # measured

# INI-083: what a widget may cost is said by its owner — the `widget` family text reads every budget off
# `widgets/check/budgets.py` (`catalog.budgets_named`), and a cut `access.fetch` says `truncated` and `size`.
_TOTAL_MAX += 21  # measured on main a01032ed3

# INI-083 B step 1a: ONE door to a widget's python (`widgets/hooks.py`, 141 lines) replaces 35 hand imports and the
# copies of their binding (server_api `_data_module`, pending_work `_may_declare`, reset's signature read, …).
_TOTAL_MAX += 42  # measured

# His no marks a draft taken back only when the card's undo SAID ok (`send_errand.withdraw`, INI-083 X1 of #559).
_TOTAL_MAX += 2   # measured

# A widget check's report says what every call it ran RETURNED, green too, cut by a budget that counts the rest
# (`widgets/check.lines`, `RETURNED_CHARS`): a worker read a source by writing criteria it knew false.
_TOTAL_MAX += 18   # measured (+6: a criterion says what its action returned on every path it ends on, X1)

# 2026-12-05 INI-083 A25 — the retired work agents are gone (`agentes/claude_code.py`, `codex.py`, `base.py`, `get_agent`,
# `web.run` and its plan); their live readers stay.
_TOTAL_MAX -= 536  # measured on main 0b72538df
_TOTAL_MAX -= 30  # measured — 2026-12-05 INI-083 A25 step 2: `errands/launches.py` is gone (no writer, no reader)
# 2026-12-05 INI-083 A11 — the browser's own pilot is gone (`automate`, its loop, its model call, its prompts): work of
# several steps on the web is a worker's task on its row. The total comes down to what landed.
_TOTAL_MAX -= 484    # measured on main 0b72538df
# 2026-12-05 INI-083 finding 4 — what a task left undone is a FIELD: every ending but `met` keeps its slot
# (`circuit/ending.py`: verdict, `by`, `why` as a code, each clause unmet or unread with what was observed), `verify.unmet`
# hands the clauses as data and `verify.said` words them for a model; the write cuts of `outcome` went (node 7.159)
_PACKAGE_CEILINGS["nucleo/circuit"] += 67
_TOTAL_MAX += 86   # measured

# INI-083 finding 4, step 2 — why a row ended is a CODE of one closed vocabulary (`verdict.REASONS`, one English line
# each), passed as `settle(why=…)` by every writer; the outcome keeps only the writer's fact (node 7.160 at 0).
_PACKAGE_CEILINGS["nucleo/circuit"] += 33
_PACKAGE_CEILINGS["nucleo/queue"] += 2   # the boot ends an old message-lane row through `settle` (`lane_gone`)
_TOTAL_MAX += 38   # measured

# INI-083 finding 4, the Advisor's X1–X3: an errand's ending goes through `settle` with a code; a request row keeps the
# act it was opened by in its own slot (`request/model.ACT`, `act_of`), never in its outcome, and `done_lines` reads it.
_PACKAGE_CEILINGS["nucleo/circuit"] += 1
_PACKAGE_CEILINGS["nucleo/request"] += 21
_TOTAL_MAX += 26   # measured
# 2026-12-05 INI-083 — no core writer puts a sentence into his memory: a pill is fields and one-word markers, and what a
# fact means for the model is one English line its owner declares (`meta.means`, e.g. `reset.DISCARDED_MEANS`), read
# beside it by the short-term block (`recent_short` returns it).
_PACKAGE_CEILINGS["memory"] += 7

# 2026-12-05 INI-083 R1 (the Advisor on #566) — a look-now question ends with a code: two codes join `verdict.REASONS`
# (`turn_ended`, `never_sounded`), and `notice_ask.close_quietly` takes `why=` and `said=`, never text.
_PACKAGE_CEILINGS["nucleo/circuit"] += 2
# 2026-12-05 INI-083 H8 n1 — a word on a contact card that is another person's name today is listed for him to decide
# (`contactos/naming_actions.held_words`, carried by the card's view as `aliasHeldBy`), never removed for him.
_TOTAL_MAX += 9
# 2026-12-06 INI-084 (2.1913) — what memory deduced never authorizes: `find_contact`'s memory fallback answers
# `match: "deduced"`, a question naming them even when there is one (`nucleo/request/send_contact.py`).
_PACKAGE_CEILINGS["nucleo/request"] += 5
_TOTAL_MAX += 5     # measured

# INI-084 E1 (the Advisor on #583) — «deduced never authorizes» is enforced in code: `find_contact` notes on the task row
# how it resolved each person (`send_contact.keep`/`resolved`, slot `resolved`) and the exit door asks for a recipient
# the task only deduced, whatever rule would release it (`send_contact.deduced_among`, read in `exit_gate.gate`).
_PACKAGE_CEILINGS["nucleo/request"] += 52
_TOTAL_MAX += 54   # measured
# INI-084 E1, the Advisor's N1–N3/N5 on #584 — each resolution keeps its word (a lookup by the name the deduction handed
# out does not lift it), his yes to the question writes `said`, a recipient by number, address or conversation is mapped
# to her contact, and the row is the one copy (`send_contact.keep`/`said`/`_ids_of`).
_PACKAGE_CEILINGS["nucleo/request"] += 33
_TOTAL_MAX += 37   # measured (+1 in nucleo/cli: the retained path writes `said`)
# INI-084 E1, the Advisor's R1/R4 on #584 — a deduction is lifted only by his yes or by his alias for the same word
# (`send_contact._lifts`, rows carry who.find's `by`); `several`/`partial` are kept as the match they are.
_PACKAGE_CEILINGS["nucleo/request"] += 7
_TOTAL_MAX += 7   # measured

# INI-084 (the Advisor on the baseline's two findings) — a correction never crosses people: the write chokepoint reads
# the contact each pill is stamped with and refuses a supersede across two (`memory/writer/ops._contact_of`).
_PACKAGE_CEILINGS["memory"] += 16
_TOTAL_MAX += 16   # measured
# INI-084 X2 (the Advisor on #586) — a refused cross-person correction is kept as data on the survivor
# (`meta.correction_refused`) and emitted, never only logged (`memory/writer/ops._refuse_correction`).
_PACKAGE_CEILINGS["memory"] += 20
_TOTAL_MAX += 20   # measured
# 2026-12-06 — the cycling ghost runs BESIDE the recording: one door (`cycling/ghost.aside`) that every ghost step of the
# sample path and of the view goes through, so a failing accessory never drops a sample; no rival is a normal state.
_TOTAL_MAX += 23   # measured; said once per step and ride, with its traceback

# INI-083 D6 (pass 2 of the navigation fire test) — every build is slices: criteria named by id, at most
# SLICE_CRITERIA per slice (`widgets/acceptance._slices_problem`), the install door puts in the slices green with every
# earlier one (`acceptance.installable`), and what is left reaches the row's ending by name (`baseline.left`).
_PACKAGE_CEILINGS["nucleo/circuit"] += 18
_TOTAL_MAX += 63   # measured
_TOTAL_MAX += 17   # INI-083 D6 F1/F2: what is installed never goes down (`acceptance.lost`), a widget installed before slices said once

# INI-083 copied seed — the install door compares a draft against the values of his records a widget build was handed
# (`worker_api_widget._his_data`), the ledger of those values (`nucleo/workers/handed.py`, cleared at close by
# `ledger.forget_at_close`), and the check's sentinel rows for a widget's declared reads (`widgets/check/sentinel.py`):
# a new mechanism.
_PACKAGE_CEILINGS["nucleo/cli"] += 54
_PACKAGE_CEILINGS["nucleo/circuit"] += 15   # +5 H1: the slot is cleared where every row ends (`ledger.forget_session`)
_TOTAL_MAX += 276   # measured
_TOTAL_MAX += 46   # measured — INI-083 N3: his yes installs the revision the door checked, kept on the row with its age (M1) and asked with no row (M2), over N1's owner keys (`contactos/keys.py`) and its A2 line
# INI-084 step 1, PR-A — a piece's records reach memory by DECLARING them (`collections.<c>.record`), one sync
# (`nucleo/memory_agent/records.py`, run on the store's save, drained at start and by REM) and a registry of entry kinds
# in memory (`memory/record_kinds.py`: no vector, its own lane, out of his recall and the viewer) that replaces the
# `'contact'` memory knew by name in six places; the address book's own index (`contacts.sync/entity/names_of`) is
# deleted, its line moved to the card's `record` hook (`widgets/contactos/record.py`).
_PACKAGE_CEILINGS["memory"] += 104
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 29
# INI-084 E2/R3 (the Advisor's A1–A5) — his yes to a question that SHOWED whom his word was taken to be makes it his
# word on her card through `directory.learn` (`send_contact.shown`/`_learns`), his pick among several deduced people
# is `said` on the task (`send_contact.chose`), and one deduced person goes straight to the exit door's question.
_PACKAGE_CEILINGS["nucleo/request"] += 40
_TOTAL_MAX += 285   # measured (+73 the card's record hook, +2 the start drain, +1 the store's save, +3 the answer path)
# INI-084 PR-A, the Advisor's M1/M2 — the save only MARKS a widget pending (O(1): with 2,000 cards a save went from
# 8.6 to 40 ms when it synced inline) and a read of `record:<kind>` writes what is pending first (`record_kinds.fresh`,
# `records.fresh`); a collection that could not be READ invalidates nothing (`widgets/rows.held`).
_PACKAGE_CEILINGS["memory"] += 29
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 31
_TOTAL_MAX += 67   # measured
# INI-084 E2 (the Advisor's A3) — his pick among several deduced people is `said` on the task
# (`worker_api_answer` → `send_contact.chose`).
_PACKAGE_CEILINGS["nucleo/cli"] += 3
# INI-083 N0 — the voice ladder has ONE reader (`provider_chain.table_chain`), called by the product and by the lab's
# seed, so the lab never rebuilds a product ladder by hand.
_PACKAGE_CEILINGS["nucleo/llm"] += 6
_TOTAL_MAX += 6   # measured
_TOTAL_MAX += 39   # INI-083 N5 (+4 C1: no alarm, no per-criterion bound): each acceptance criterion runs inside its own budget, the check keeps a total ceiling, and a criterion that ran out is named «unchecked» (`widgets/check/child.py`, `data.py`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 11   # INI-083 N2: the one writer of endings archives a row that still owes its receipt as unfinished (`spec.owed`)
_TOTAL_MAX += 23   # INI-083 N2: `unfinished` declared in `ended.REOPEN_GRACE_S` and read by OPEN (`queue.recent`), and the guard above
_PACKAGE_CEILINGS["nucleo/request"] += 5   # INI-083 N7: what a widget cannot do today is a change of that widget, named by its id (`kind.change_of`), offered by the refusal of an act it does not declare
_TOTAL_MAX += 5    # INI-083 N7, measured: `kind.change_of` and the refusal that names it
# INI-083 N6 — a central requirement impossible today installs only on his answer: the draft's `requirements.json`
# read by the install door (`acceptance.unfit`), and the row's record of every answered question (`asker.answered`).
_PACKAGE_CEILINGS["nucleo/circuit"] += 7
_TOTAL_MAX += 69   # measured
_PACKAGE_CEILINGS["nucleo/cli"] += 6       # INI-083 F1: a worker's question declares the requirement it decides (`ask --decides`), takes the declared yes/no and records his no
_PACKAGE_CEILINGS["nucleo/circuit"] += 1   # same: the row's record keeps what each answered question decides and a declared no (`asker.keep`)
_TOTAL_MAX += 24   # INI-083 F1 + A1, measured: the above, the door matching the requirement by identity (`acceptance.unfit`), and contactos keying an address that is one of his rows' cities as naming no one (`keys._cities`)
_TOTAL_MAX += 92   # INI-083 N13, measured: the copy door compares by the forms a value compares by — the owner's key asked about every run of the draft's words, and the folded text (`access.fold`) — looked up by run instead of one alternation of every value (6 s -> 0.26 s on 4,100 rows); a hook resolved once for a scan (`hooks.resolved`)
_TOTAL_MAX += 59   # INI-083 N13 R1-R3, measured: the comparison of his data in its own module (`widgets/his_data.py`, moved out of access/install); a pass that cannot finish refuses, its clock read inside a line; a key that fails on a stored value fails closed; a hook called directly when it takes one value
_PACKAGE_CEILINGS["memory"] += 23   # INI-083 N10, measured: a row of his is numbered at birth (`tasks_store.numbered_at_birth`), from the one counter the queue's insert now shares (`_mint`), and the queue keeps that number when it adopts the row
_PACKAGE_CEILINGS["memory"] += 5    # INI-084 D1, measured: `relations.read` runs the record lanes' refresh before reading (twice: an entry whose people the first round wrote is placed), `forget_after` keeps record entries
_PACKAGE_CEILINGS["nucleo/circuit"] += 7   # INI-083 N10, measured: `ledger.born` numbers his errand's row; `ledger.number_of` is what the turn that started it says
_TOTAL_MAX += 30   # INI-083 N10, measured: the above — one task, one number, from birth
_TOTAL_MAX += 13   # INI-083 N3, measured: «never goes down» is part of the install door's one verdict (`install.refusal` with `install.lost`), read before he is asked; only his yes to a question that declares a criterion retires it (`acceptance.retired`)
_PACKAGE_CEILINGS["nucleo/switchboard"] += 15   # INI-083 N14, measured: the delivery door takes words to a row waiting on his answer only with the manager's one verdict (`reads`: answers · changes · neither) or as one of its declared answers by identity (`act._declared`)
_TOTAL_MAX += 16   # INI-083 N14, measured: the above
_PACKAGE_CEILINGS["nucleo/circuit"] += 38   # INI-083 N11, measured: the receipt readers split out of `spec.py` (over 800 lines) into `spec_receipt.py`; the end of a row whose receipt measured its cut is read off that receipt (`spec.by_receipt`); a build's end is the playbook's and keeps its receipt through every cleaning; his no ends a row that owes a receipt as done
_TOTAL_MAX += 39   # INI-083 N11, measured: the above, and the install receipt carrying the criteria its door measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 14   # INI-083 N11 R1, measured: his no withdraws only the end whose receipt its act writes, after that end was born (`spec.withdrawn`); an end left with no clause keeps its receipt
_PACKAGE_CEILINGS["nucleo/cli"] += 1   # INI-083 N11 R1, measured: the install act declares the receipt it writes (`writes`), and his no records it
_TOTAL_MAX += 16   # INI-083 N11 R1, measured: the above
_PACKAGE_CEILINGS["nucleo/cli"] += 29   # INI-083 N12, measured: the widget door says whether an ended row still HOLDS its checked draft, by that row's end (`worker_api_widget.holds_draft`), no clock of its own
_PACKAGE_CEILINGS["nucleo/dispatch"] += 1   # INI-083 N12, measured: `confirm.building` answers with that row
_PACKAGE_CEILINGS["nucleo/circuit"] += 1   # INI-083 N12, measured: `spec` re-exports `withdrawn`, read by the widget door
_TOTAL_MAX += 38   # INI-083 N12, measured: the above
_PACKAGE_CEILINGS["nucleo/cli"] += 9   # INI-083 N15, measured: the writer verb of requirements.json (`widget requirements`), and every verb that reads it refusing another shape
_TOTAL_MAX += 45   # INI-083 N15, measured: the above and ONE shape validator in its owner (`acceptance.shape`/`requirements`/`write`)
_TOTAL_MAX += 12   # INI-083 A4, measured: two values of one of his rows are his record only from two declared fields (`his_data._record`, the field of each value)
_PACKAGE_CEILINGS["nucleo/circuit"] += 1   # INI-083 N6-b, measured: the row's record keeps an answer the door took as a change (`asker.keep`: `changes`)
_PACKAGE_CEILINGS["nucleo/cli"] += 1   # INI-083 N6-b, measured: the answer door marks what the manager's verdict took as a change
_TOTAL_MAX += 40   # INI-083 N6-b, measured: the above, and a requirement's origin (`by`) read by the one validator and the door (`acceptance.taken`/`_said`)
_TOTAL_MAX += 42   # INI-083 N9 + R1-R3, measured: where the row holds the receipt its end declares, the spoken ending is built on it (`spoken_delivery.receipt_of`, `_told` without the model), its callers pass the row, and the install door writes what is tellable (`tell`)
_PACKAGE_CEILINGS["nucleo/cli"] += 1   # INI-083 N9 R1, measured: the install receipt carries its door's `tell`
_TOTAL_MAX += 16   # INI-083 N9 R4+R5, measured: the install door names the sentence its receipt is told in (`install.tellable`: `say`), the voice only formats it; unmet with none is said unmet
_TOTAL_MAX += 33   # INI-083 N13 (+R1 limits written), measured: an address is its place and its city (`access.parts`, declared by its owner; `his_data` adds the place as a value that names nobody alone)
_TOTAL_MAX += 2    # INI-083 main red, measured: a decision retiring a criterion of the widget he has is its own citation (`acceptance.unfit` reads the installed criteria)
_TOTAL_MAX += 31   # INI-083 N10-rest/N17, measured: `reopen_task` reopens by #n through `numbered`, a find says it only showed (`acts_reopen.py`, split from `acts_tasks` at its 300-line ceiling)
_TOTAL_MAX += 1    # INI-084 D1, measured: `recall(who=, on=)` refreshes the record lanes it reads (an entry saved a moment ago is read), and a sandbox reset keeps a piece's record entries
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 17   # INI-083 N10-rest/N17, measured: same

_TOTAL_MAX += 5   # INI-083 N16, measured: his proven yes counts on any yes/no question (`decides`, `options`), never when the manager reads a change in it (`reads`)
_PACKAGE_CEILINGS["nucleo/request"] += 4   # INI-083 N16, measured: same
_TOTAL_MAX += 14   # INI-083 side classes, measured: the worker language block names his card narration (+1); his no reaches the resumed worker as the identity of the act it refused (`worker_api_resume.declined_act`), scoped to that act
_PACKAGE_CEILINGS["nucleo/cli"] += 13   # INI-083 side class, measured: same
_TOTAL_MAX += 12   # INI-083 N3-rest, measured: the install door's verdict is whole — the draft's part (`install.drafted`: requirements and his data copied) read with the check's (`by_check`) before he is asked
_TOTAL_MAX += 10   # #621 R1, measured: the copy pass runs with the check off the voice loop and is kept with that revision (`worker_api_widget._checked`)
_PACKAGE_CEILINGS["nucleo/cli"] += 9   # #621 R1, measured: same
_TOTAL_MAX += 23   # INI-083 N9 pass 4, measured: the receipt's sentence is the one source of the row's result, its spoken ending and its OPEN line (`spoken_delivery.told`/`sentence`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 4   # INI-083 N9 pass 4, measured: same
_TOTAL_MAX += 27   # INI-083 N9 pass 4 + N17, measured: the receipt's sentence is the one source of the row's result, its spoken ending and its OPEN line (`spoken_delivery.told`/`sentence`)
_PACKAGE_CEILINGS["nucleo/circuit"] += 2   # INI-083 N9 pass 4, measured: same
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 13   # INI-083 N9 pass 4 + N17, measured: OPEN's ended line carries the sentence; a find carries how the row ended (`acts_reopen._ended`)
_TOTAL_MAX += 14   # INI-083 N11-EN, measured: an end his no withdrew settles cancelled as his decision (`spec_receipt.his_no`, read by `circuit._settle_row`), never done
_PACKAGE_CEILINGS["nucleo/circuit"] += 14  # INI-083 N11-EN, measured: same


# INI-083 #565, the Advisor's X1/R3 — look-alike rows are `not_a_row` (`refs.REASON`), and the last line of ours is
# reset between tests (`route.reset`, autouse).
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 9
_PACKAGE_CEILINGS["nucleo/cli"] += 1   # INI-083 #565, measured on main 2026-12-07 (its slack is gone): `widget.py` reads the ref index
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 8   # same: `route.py` (`not_a_row`, the reset of the last line of ours)
_TOTAL_MAX += 24   # INI-083 K1-K2, measured: the copy door judges what a draft WROTE against its base read where it is installed at its `.base` revision (`his_data._base_of`/`_strings`); inherited text pairs, never refuses alone
# INI-083 B step 1b — a widget made for the user runs in ONE host process, never in the engine: the door
# (`widgets/hooks.py`) sends its hooks there (`widgets/host.py` + `widgets/host_child.py`, the two halves of one piece),
# the check's child runs them in itself (`hooks.run_here`), and a guard tells an import that took another road
# (`widget` · `escaped`). A host refusal carries its declared reason, worded for him as `act_failed`'s {why}
# (`refusal_line.said`). A declared new mechanism.
_PACKAGE_CEILINGS["nucleo/request"] += 5
_TOTAL_MAX += 610  # measured on main 9b9508dfd

# INI-083 B step 1b, the Advisor's X1–X3 on #557 — a reader declares in its call that it repeats after a cut
# (`again`, the fixed `host.READS` list went), the child says which call it started (`started`, charged on a hang), and
# the check's child installs the host's refusal of the engine for a budget-bound widget (`host_child.refuse_engine_to`).
_TOTAL_MAX += 36   # measured
# Rebased on main 424cf46ee (2026-12-07): the widget host's two halves (`widgets/host.py`, `widgets/host_child.py`)
# and the check child's use of them now count against a `widgets` ceiling main tightened since; measured.
_PACKAGE_CEILINGS["widgets"] += 413
_TOTAL_MAX += 10   # measured after the rebase
_PACKAGE_CEILINGS["nucleo/circuit"] += 13  # INI-083 N20/N21, measured: the receipt is read at EVERY close, before the state the closer brings, in one function (`spec_receipt.end`): his no, a done that owes it, his stop over a met receipt of this run

# INI-083 H7 (the Advisor on #571) — a field declared `day` carries the weekday code with its date; the door checks with
# the calendar that they agree (`field_types.day_mismatch`) and refuses silently otherwise (`contract.DAY_MISMATCH`);
# the DAYS block gives each day's code (node 4.757).
_TOTAL_MAX += 31   # measured

# INI-083 H7, the Advisor's design after the Tester's round 4 — a new instant already past is refused by its OWNER: the
# agenda resolves day and hour with its fields and refuses `in_the_past` (`widgets/agenda/past.py`, its `would_refuse`
# and its act) with the instant and the same weekday one week on as data; `contract.IN_THE_PAST` names the code.
_TOTAL_MAX += 59   # measured

# INI-083 H7b (the Advisor's design on #571) — a day a MODEL writes has ONE form: at the doors a model writes through
# (`server_api.brain_action`, `contract.would_refuse`) a bare date or a word is refused by format (`contract.model_form`,
# `field_types.uncoded_day`, code `day_form`); a mismatch names the code's dates (`field_types.code_dates`); one DAYS list
# for both models (`field_types.days`); a repeating series begun in the past is still to come (`past._series_ahead`).
_TOTAL_MAX += 82   # measured
# INI-083 H7 (#571) rebased on main 2026-12-07: main tightened `widgets` since; the day type and its calendar check
# (`widgets/field_types.py`, `widgets/contract.py`) and the agenda's past-instant refusal (`widgets/agenda/past.py`)
# count against it, and the brain's DAYS block reads the coded day (`conversation_host/memory_read.py`). Measured.
_PACKAGE_CEILINGS["widgets"] += 165
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1
# #571 rebased again over main 8c8abc362 (#639, #646 tightened the ceilings), measured
_PACKAGE_CEILINGS["widgets"] += 14
_TOTAL_MAX += 34
# INI-083 H7 R1/R2 (the Advisor on #571): `model_form`/`_day_help` move to their owner `field_types`; `brain_action` asks
# `contract.would_refuse` (form + the owner's dry no), the act no longer refuses; two limits written. Measured.
_PACKAGE_CEILINGS["widgets"] += 2
_TOTAL_MAX += 2
# INI-083 #557 n1 — a hook that does not answer is doubt, never absence: each reader declares its meaning
# (`hooks.call(unanswered=…)`), a consent or radius hook that did not answer is an unknown scope (`act_policy._refined`,
# `_scope`: he is asked, the manifest's class stands), and `host.health` names what escaped.
_PACKAGE_CEILINGS["nucleo/acts"] += 10
_TOTAL_MAX += 34   # measured
# Rebased on #557 after main 424cf46ee: the readers' `unanswered=` in `widgets/hooks.py` and the escape list in
# `widgets/host.py` now count against main's tightened `widgets` ceiling, which had no slack left; measured.
_PACKAGE_CEILINGS["widgets"] += 18
_TOTAL_MAX += 10   # #575's hook readers, measured after #557's squash onto main 8c8abc362 (its slack is gone)
# INI-083 H5c — an irreversible task asks at its exit naming the row it found: a class declares `asks_first`
# (`EventType`), the worker's card act asks by the turn's one gate verdict (`exit_risk.card_ask`), and a waiting question
# is said again by its id (`asker.again`, `task_say again`).
_PACKAGE_CEILINGS["nucleo/circuit"] += 10
_TOTAL_MAX += 17   # measured
# INI-083 H5c (#573) rebased on main 2026-12-07: `card_ask` (the one gate verdict at a worker's card act) absorbs
# main's `unnamed_call`; `again` moved out of `circuit/asker.py` (300 lines) into `circuit/asked_last.py`, read by
# `task_say` through `_asked_last`. Measured.
_PACKAGE_CEILINGS["nucleo/cli"] += 1
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 5
_TOTAL_MAX += 4
# #573 rebased again over main 8c8abc362 (#639 tightened `nucleo/circuit`; `again` lives in `asked_last`), measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 1
_TOTAL_MAX += 28
# #573 rebased over main 00e1a33f0 (#575, #579 tightened the ceilings), measured
_PACKAGE_CEILINGS["nucleo/acts"] += 2
_TOTAL_MAX += 3

# INI-083 #573 — a question shown out of band is told: the out-of-turn door notes a question it shows as the mouth notes
# its own (`proactive._told` → `asked_last.ours`), so his bare yes or no in words answers it, not only its button.
_PACKAGE_CEILINGS["voice"] += 16
_PACKAGE_CEILINGS["nucleo/circuit"] += 1
_TOTAL_MAX += 13   # measured
_TOTAL_MAX += 4   # #578 restacked on #573 over today's main (2026-12-07), measured
# INI-083 H5 (pass 2 of the navigation fire test) — the check proves a draft's `ref`: a closed one over published rows
# (`widgets/check/static._refs`), an open one by a value that is not a row (`child._open_ref_lands_on_a_row`).
_TOTAL_MAX += 5   # measured
_TOTAL_MAX += 2   # INI-083 H5 minor: the landing is read off the id field (`child._ids(value, field)`)
_TOTAL_MAX += 2   # INI-083 #589, measured on main 2026-12-07 (its slack is gone): the check's ref proof (`static._refs`, `child`)
# INI-083 #589 restacked on #579 over today's main (2026-12-07): main tightened `widgets`; the check's ref proof
# (`widgets/check/static._refs`, `widgets/check/child._open_ref_lands_on_a_row`, `widgets/refs.py`) counts against it.
_PACKAGE_CEILINGS["widgets"] += 57   # measured
_TOTAL_MAX += 43   # measured
# INI-083 #589 rebased onto main 00e1a33f0 after #579's squash: main is over its total before this change; the ref
# proof (`widgets/check/static._refs`, `child._open_ref_lands_on_a_row`, `widgets/refs.py`) measured on top.
_PACKAGE_CEILINGS["widgets"] += 14
_TOTAL_MAX += 32
# #571 merged with main fb8f58add (#589's `widgets` lines on top of H7's), measured
_PACKAGE_CEILINGS["widgets"] += 14
# INI-084 step 1 (2.1922): the agenda's answer names each attendee through the resolver memory's edge comes from
# (`record_relations.named`, sharing `people`'s loop in `_each`), so the two readers of one row agree on who is in it.
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 12
_TOTAL_MAX += 9    # measured
# Same step: a cut of a who/on read says the span it shows and where the rest falls (`relations._text`), so a day
# outside the shown span is never read as «nothing that day».
_PACKAGE_CEILINGS["memory"] += 3
_TOTAL_MAX += 3    # measured
# Same step, the Advisor's review of #636: a person read with no day starts today, nearest first, and counts what falls
# before (`relations.read`, `before`); «not tied» is counted on THIS answer's entries; the agenda read's verdicts are
# resolved once per key (`record_relations.named`).
_PACKAGE_CEILINGS["memory"] += 11
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 4
# Same step, the live run's finding: the gateway took `on` off EVERY call as the model's attribution hint, so recall's
# declared day never reached memory; a tool that declares `on` now owns it (`authority.own_args` / `hint`, one place
# for dispatch and the outbox). A who read says whose its lines are and what its cut left before today, as data the
# model reads (`relations` `with`/`before`, `tools_read._recall`).
_PACKAGE_CEILINGS["conversation"] += 20
_PACKAGE_CEILINGS["memory"] += 3
_PACKAGE_CEILINGS["nucleo/conversation_host"] += 1
_TOTAL_MAX += 63   # the same step's total (the who read from today, the gateway's hint ownership, the agenda read's
                   # verdicts), measured after the rebase on main 8c8abc362, whose slack is gone
# #636 R1: an entry with her and no day is read last in a who read, never dropped uncounted; the limit of a past
# question with no day written in `relations.read`.
_PACKAGE_CEILINGS["memory"] += 5
_TOTAL_MAX += 5    # measured
_PACKAGE_CEILINGS["widgets"] += 10   # INI-084 (2.1922): the agenda read names attendees (`query._people`), measured on main fb8f58add
# INI-083 A13 (b) — a card act is waited to its REAL end and never run twice: `_PENDING` keyed by the act's identity
# (`server_api._identity`), `_run_widget` answers a repetition with the same `pending`, `_card_act` waits the real end.
_PACKAGE_CEILINGS["widgets"] += 12   # measured
_TOTAL_MAX += 12   # measured
# INI-084 step 1 (2.1926): a send is an entry tied to the person it was for — the `instant` clock and `ids` people over
# one or more fields (`record_relations`), a record that `lasts` (`records.sync`), a gone target never waited for
# (`relations.place`), the card's `send` line (`mensajeria/record.py`), the receipt read against her (`_reached_other`,
# `contactos.record.owner`, the `other` end state in `sent.outbox_settle`), a store collection read by `key` (`rows`);
# `edges_v16_about` and its restore gone (−11).
_PACKAGE_CEILINGS["nucleo/memory_agent"] += 29
_PACKAGE_CEILINGS["widgets"] += 74   # re-measured after #653
_TOTAL_MAX += 69   # measured on main 51af9efa1+
# #652 R1: the `other` end has its own line (`wording` `send_other`, its verdict `send_other`), never «not sent».
_PACKAGE_CEILINGS["nucleo/circuit"] += 1
_TOTAL_MAX += 3    # measured
# INI-083 after #571: an end state reads the call through the door's own types (`card_call` → `field_types.coerce`),
# so a coded day is the bare date the row keeps; data_ops withdraws a refused act's end state (-3 there).
_PACKAGE_CEILINGS["nucleo/circuit"] += 8   # measured (+3: a withdrawn end state is closed on the timeline)
# INI-083 #653 follow-up: a withdrawn end state takes its copy on the row with it (`spec.withdraw`), and the refusal's
# limit (an owner that broke halfway reads as refused) is written where it is decided (`data_ops`).
_PACKAGE_CEILINGS["nucleo/circuit"] += 5   # measured
_PACKAGE_CEILINGS["nucleo/acts"] += 1   # measured
# INI-083 #649 R1 — a key only a card's own screen writes is declared once (`screen_only`) and read by one mechanism
# (`field_types.screen_keys`, `screen_key`): never offered, refused at the model's doors, accepted by the funnel.
_PACKAGE_CEILINGS["widgets"] += 35   # measured
_TOTAL_MAX += 3   # measured (the manifest's per-key sentences went)
# …and a refusal at the model's door is the same `action_refused` event as at the funnel (`server_api._refused`)
_PACKAGE_CEILINGS["widgets"] += 6   # measured
_TOTAL_MAX += 6   # measured
# #650 R1 (Advisor): the call HIS HAND wrote keeps its screen keys at the model's door — provenance `hand` read from
# the task at its time (`later_fire.fire`) into `field_types.his_hand()`, which `screen_key` reads. +2: #571's coded-day
# FORMAT is read by plain parsing instead of two regexes, so the regex ratchet stays at its ceiling (722).
_PACKAGE_CEILINGS["widgets"] += 37   # measured (+14 R1b: the coded day read by `date.fromisoformat`, Advisor)
# #650 R1b: the provenance is read where every caller of a held act meets (`worker_api_retained._run_retained`):
# its time, his yes at the answer door, `confirm_send`.
_PACKAGE_CEILINGS["nucleo/cli"] += 13   # measured
_PACKAGE_CEILINGS["nucleo/circuit"] += 3   # measured
_TOTAL_MAX += 94   # measured on main a95b548ce: #650 (R1, R1b) +82, and +12 that #655 left undeclared (main was 12 over)
# INI-083 #651 (Advisor, option C): the form of a day field travels with the one DAYS list (`field_types.DAY_FORM`,
# `days`), so the manager's first dated call carries it; the worker's own copy went. `when`↔`at` twins (`contract`).
_PACKAGE_CEILINGS["widgets"] += 7   # measured
_TOTAL_MAX += 7   # measured
# INI-083 F1: a model's call never carries a key its act does not declare, on any act (`contract.model_keys`, read by
# `would_refuse`); `brain_action` checks the call as it came, before the instance's `q` is stamped.
_raise("widgets", 22)   # measured (+3 R1: his held tap keeps what the funnel took from him, `his_hand`)
# INI-083 (after #658): a notice is an instant or a lead before the item (`field_types.NOTICE`, `lead_minutes`), checked at
# the model's door like a day, or an hour on the item's day; the agenda's `asked_instant` reads the lead and no longer falls back to the item's hour.
_raise("widgets", 24)   # measured (−8 after #659: a dated notice has one reader, `coded_day`; the hour form `HH:MM` on the item's day; the day-before word table and the phrase reading out of `asked_instant`)
# INI-083 (Advisor 138b1e79, measured against form + rule alone): the week around the date in DAYS' form in the
# uncoded-date refusal and the day_mismatch help (`field_types._week`); a coded day reads `T` as the date–hour separator.
_raise("widgets", 10)   # measured
_raise("nucleo/conversation_host", 14)   # INI-083 N17/N18, measured: words handed to an ENDED task relaunch nothing — it answers as a find (`acts_tasks._ended_row`), and an order on a widget whose ended build holds its draft reopens it at `_start`
_raise("widgets", 1)   # INI-083 N13 pass 5 (#642), measured: `his_data.fold` says that any non letter-or-digit separates a run, not only a space
# INI-083 N9-met (#644), measured: `spoken_delivery` says a met receipt whole and first, the worker's report after it.
# `nucleo/workers` grew inside its own slack, so only the total grows: the package ceiling stays where it was.
_raise("nucleo/workers", 14)
_PACKAGE_CEILINGS["nucleo/workers"] -= 14
_raise("nucleo/cli", 3)   # INI-083 F2-EN, measured: the requirements writer answers what a central impossible requirement owes (`owes`), and `check` reads the same `unfit`
_raise("widgets", 9)   # INI-083 F2-EN, measured after merging main (whose `widgets` ceiling fell by 8 in #659): `acceptance.unfit` says what a central impossible requirement owes
# INI-080 (the presentation is dynamic), measured: the first-run presentation is POINTS of content declared once in the
# genome and owed to the turn's model, told in its own words and settled by the ids a reply that sounded whole names in
# `told` — `presentation.owed/declare/settle` replace the fixed text and its settle-by-name; the genome's reader of the
# points, the told ids as an agent-side setting, and the PRESENT block of the owed points (built in its owner).
_raise("nucleo/self", 164)   # INI-080: the opener in every language the model may write first in its reply, one message
_raise("genome", 8)
_raise("config", 4)
_raise("nucleo/conversation_host", 2)
_raise("nucleo/conversation_host", 4)   # INI-080, measured: the adapter hands the reply to `presentation.present` (the opener first by code) and the `told` field carries each point with the words that carry it
_raise("nucleo/conversation_host", 12)   # INI-080: `reply.opener` offered first (after `lang`) while the opener is owed
_raise("conversation", 11)   # INI-080, measured: a reply that can no longer be said tells the host at once (`hold.unsaid`, `Record.discard`)
_raise("nucleo/conversation_host", 4)   # INI-080, measured: the record adapter frees the opener a discarded reply carried (`presentation.discard`)
_raise("voice", 168)   # 2026-12-08 the ready word (INI-080): ONE readiness signal raised by what raised it (logged), one pool word of the language at that instant (`speech/ready_word.py`), the TTS handshake as a bounded check
_raise("widgets", 82)   # 2026-12-09 V2-961 P1b, measured (R1: `bikes.compared`, a segment's PR and last time under the kind rule): what a cycling period adds up to is ONE function (`widgets/cycling/totals.py`, read by the home and the stats to come), each segment's latest time, the age the zones came from said once by the engine
_raise("widgets", 171)  # 2026-12-09 V2-961 P2, measured (with R3: `rides_rev`, one revision the card reads again on): the cycling list as ONE paged read (`widgets/cycling/rides.py`, `rides_page`) and its derived thumbnails
_raise("widgets", 119)  # 2026-12-09 V2-961 P3b, measured (+19 on the reading: `end_ms` cuts only for a save from another screen, `is_auto_paused`/`claim_pause`, the limits on the row): the cycling recorder pauses itself and marks laps (`recorder.py`: auto-pause as an interval of time, laps worked out at the save, the age of the last fix, an unfinished ride ended at its last sample; `lap` in `actions.py`; the row, the digest and `lap` at rest in `data.py`)
_raise("widgets", 68)  # 2026-12-09 V2-961 P4a, measured (+4 on the reading: the columns named once, a ride compared within its own kind): one saved ride's page reads ONE series (`ride_page.py`, taking `ride_detail` out of `data.py`): the rows the charts, the map and the scrubber share, time in each heart-rate zone, the saved laps, and each segment crossed with its place on the series and his position as he is compared now
_raise("widgets", 162 + 69 + 59 + 1)  # 2026-12-09 V2-961 P4b, measured (+1, R8: the trim result says the stretch kept; +59, R5–R6: the digest says the riding time to the second; one clock for the page, the marks and the cut — riding time, `ride_edit.at` the inverse of `recorder.elapsed_s` — and the trim's question names the stretch through `confirm_values`; +69: the Advisor's R1–R3 — the way back `restore_ride`, one running distance `recorder.km_at`, the ride's clock in its row and in `read_query`, a refusal that says how a stretch is given): the save keeps the ride's timeline and ONE function (`recorder.figures` + `actions._derive`) works its figures, laps and segment times out of it, for the save and for a trim; the trim in time and the GPX of the full track (`ride_edit.py`, the two actions, the track kept once, a ride's segment times dropped in one place)
_raise("widgets", 107 + 6 + 3 + 3)  # 2026-12-09, measured (V2-961 P5a; +3: a deleted segment says its name and how many times went with it — a bare id was said as a count; +3, R2: a cut read says how many of how many it shows and how the rest is named; +6: the widget's read lists the segments as records — measured by text, a segment named was told it did not exist): the segments are read, never carried — `segment_page.py` (the list as ONE paged read sorted over every segment, a segment's page with its PR naming its reference, the ranking of the kind he compares with through `bikes.ranking`, the trend), the state keeps the home's three; `js/segments_list.js` and `js/segment_page.js` on the kit (the old picker and page left `js/segments.js`)
_raise("widgets", 145 + 4)  # 2026-12-09, measured (V2-961 P6; +4 on the reading: the voice says the totals first, from `totals.totals` and the streak with no track read, and its rows say they are not to be summed): the Stats screen — one `stats` read over week, month, year and all (`widgets/cycling/stats.py`: kinds, zones, records, PRs set, weeks in a row over `totals.totals`), `totals` grown to `all` with bars per sub-period, the voice reading the same figures
_raise("widgets", 27 + 15 + 33 + 28)  # 2026-12-09, measured (V2-961 P5b; +28 on the reading: whole-word naming, one `names.taken` for segments and bikes, refusals as words; +33: one naming rule for rides, segments and bikes; +15: a segment name names one segment, measured by text: a redraw said loosely made a homonym): the segment editor's own bounded read in the ride's one km, the cut by km, the ride a segment was drawn on, a redraw's result in figures and the digest hashed once per write
_raise("widgets", -41)  # 2026-12-09, measured (V2-961 P7a; +8 on the reading: an option with no value refused, every option told to the model): the cycling act table is read off its handlers' names and one door (`names.on_row`) refuses a row that is not there for every act — net of the read moving to `told.py` and Setup's options
_raise("widgets", 18)  # 2026-12-09, measured (V2-961 P7b, the voice list measured once): one list of what a ride answers to (`data.ride_names`) read by the resolver and declared to the core index; one zone reader (`actions.zone_key`) for start and set_zone; a trim says the length left
_raise("widgets", 4 + 12)  # 2026-12-09, measured (V2-961 §12 L0a; +12 on the reading: a sample is new by its time per kind, not by the sending process's counter (`take`), `still` (standing is not lost GPS), the strap chosen on the recording phone carried by the claim and said by the digest): a batch over `BATCH_MAX` refused whole and said so (`actions.a_samples`, `ride_over`), the piece size in the live row
_raise("widgets", 107)  # 2026-12-09, measured (V2-961 §12.10 L0b): the still ends read in one place (`recorder.still_ends`), cut by the trim at every save and by `trim_ride {still}` (`ride_edit.span`), a made timeline and the row kept for a byte-for-byte restore (`made`, `row_orig`), a bound outside the ride refused (`outside`), one unreadable sample skipped and counted (`recorder.readable`)
_raise("widgets", 70)  # 2026-12-09, measured (#707 R1-R4): the rule read over the ride's clock and «moved» by two far fixes, the save made first and the cut after it (`_cut_still`), the riding time a made timeline had and will have said in the question and the result, a still cut refused dry before the question (`would_refuse`)
_raise("widgets", 62)  # 2026-12-10, measured (V2-961 §12.1/§12.3 L1; +13 for R1–R3: the sections named in the digest from the bundle, a live page with no ride says so): the page on screen and the live pages said by name every turn (`told.name`, `_pages_line`), the screen a `show` opens read once by its door and its end state (`actions.view_of`, `told.spec_call`)
_raise("widgets", 19)  # 2026-12-10, measured (V2-961): the average is the moving steps' km over their seconds, one set of steps (`engine.moving` returns both), and store migration 4 works every saved ride's average out again
_raise("widgets", 79)  # 2026-12-10, measured (V2-961, R1–R5 included): moving time has one owner and one counting (`engine.moving_s`, `engine.moving_time`, `engine.avg_kmh`), read by the live ride, the save, the records and the totals, and a ride saved before gets it on read (store migration 3)
_raise("widgets", 17)  # 2026-12-10, measured (V2-961; +8 on the reading: `work` only when the work FINISHED, a rebuild that rebuilt nothing a refusal, `work.on` gone): a work act's own end state (`work`: the last work act that finished, a count), so `recalc_segment` and `reconstruct_gaps` read as done when they change nothing
_raise("widgets", 57)  # 2026-12-10, measured against main 481a2a9ee (V2-961 L3 voice follow-up): the Ghost page ON a segment (`show` part ghost + segment through `segment_actions.race`, honour or refuse), its end state `ghost_races`, the bar told as its controls (`told._bar_line`, `seg_main`), `show` on the Ghost page answering with the one it races
_raise("widgets", 11)  # 2026-12-10, measured (V2-961, #725 R1-R2: the writers of a closed ride write each fix once): `widgets/cycling/trackstats.py` split out of engine.py (its header), the stats' distance and the recorder read `engine.counted`
_raise("widgets", 23)  # 2026-12-10, measured (V2-961 L3, 4.792): `ghost.order`, the one order of the segments he is inside (1 is the main one), `ghost_select` by number or name, `ghost_selected` read as done, the digest numbered
_raise("widgets", 73)  # 2026-12-10, measured (V2-961 L2, 4.790; +23 of them the split that keeps actions.py under its 400 ceiling, `ending.py`): stop holds the ride (`held`), save and continue as acts, an empty ride not kept, the digest names the live controls and the open choice
_raise("voice", 43)   # 2026-12-09 INI-080 #681: not-ready only from a failed mouth, a late ready upgrades it, a screen asks for the barrier, the greeting path lifts by the mouth
_raise("voice", 64)   # 2026-12-09 INI-088, measured: a one-piece synthesis (`synthesize`, a greeting) notes what the adapter caught like a streamed one (`tts._Chunked`); a switch alert names the transport cause a plugin logged while it handled it (`relay._PluginErrors`, `relay._explain`: the exception's chain, then the live exception behind a `livekit.plugins.<x>` warning), since a plugin may wrap a refused socket or a 402 in a bare `APIConnectionError()`; ElevenLabs' builder declares model, sentence minimum and rate
_raise("nucleo/energy", 4)   # 2026-12-09 INI-088: the default TTS rates are keyed by provider, not model — said beside them (`tariffs.py`)
_raise("nucleo/energy", 51)   # 2026-12-09 INI-089 (8.31): the spend families (`families.py`) the gate reads; the fuse marks out of credit instead of ⏻; an early renewal denied spends what is left; the courtesy lot; `asking()` (boot lease pending = wait, not no credit)
_raise("widgets", 10)   # 2026-12-09 INI-090 S4 (4.788), measured: a refusal at either door of `brain_action` crosses `action_shape.on_refusal` (the declared shape and the named field's value set); `peek` with no chat names its rows
_raise("nucleo/circuit", 368)   # 2026-12-09 INI-090 S1 F1: ONE row type for timed work (`later_rows.py`: `does` say|act|goal, `mode` scheduled|recurring, a lifetime by cadence, its #n at birth, OPEN's line, stop and change by #n with a receipt read back), its fire by `does` and the boot that rebuilds a lost clock from the row (`later_fire.py`), the board's timed rows (`ledger.board`), and one event per step with its evidence (created, fired, stopped, changed, lived out, reconciled); +3 a duplicate notice is what it says plus its time, never the minute alone (`later_rows.ringing_at`), and only a held act is an errand's verdict while a reminder it set is a delivery (`later.parked_by`, read by `_close` before «nothing delivered», `later.reminded`)
_raise("nucleo/circuit", 66)   # 2026-12-10 INI-090 S1 F2: a `goal` timed row runs by worker — `later_goal.py` (one run: single-flight with the skip counted, a worker on the `scheduled_run` playbook as a child of the row, a run that cannot start said with its reason), the first run at creation (`later_rows`), the fire's evidence (`form`, `worker`, `first`, `skipped`) and a notice delivered with no engine loop (`later_fire._push`)
_raise("nucleo/circuit", 26)   # 2026-12-10 INI-090 S1 F2 review: a run's outcome is its worker's ending (`later_goal.ended` on `task.ended`: the verdict and summary on the row, a one-off closing then; a started or skipped run writes no result)
_raise("nucleo/circuit", 141)  # 2026-12-10 INI-090 S1 F3 (+13 at review: a step only reads by its declared effects, crosses the worker act's whole door, one slot one source): a `goal` row's form, chosen once by its first run through one door (`later_goal.choose_form`): a recipe of 1-3 declared widget reads that never leave, data only, tried when recorded, and its fire with no model (`run_recipe`) whose failed verdict falls back to a worker in the same fire (two in a row turn it to worker); keep-warm (`_warm`) resumes the last run's session at a cadence of 10 min or less
_raise("nucleo/circuit", 144)  # 2026-12-10 INI-090 S1 F4 (+28 at review: a cut between the row and its clock is resumed, never repeated — `_moved`, one try per clock — and a migrated row lives the long life): the clocks written before rows moved onto rows at boot (`later_migrate`: a loose clock adopted by a `say` row, a clock a widget's row names given to it by its declared `clock` field, the board's `cron:` copies dropped, counted); the mirror (`ledger.scheduled_mirrored`, −40) is gone
_TOTAL_MAX -= 270   # 2026-12-10 INI-090 S1 F4: the old clocks' second registry deleted (`scheduler_notices.py`, the mirror, `reconcile_board`, `cancel_scheduled`, `prompt_for`, the agenda's supersede); the total comes down to what landed
_raise("nucleo/circuit", 3)    # 2026-12-10 INI-090 S1 close: `reconcile` builds no clock for a row whose source clock (`runs.migrated_from`) still rings it
_raise("nucleo/cli", 4)        # 2026-12-10 INI-090 S1 F3: the worker's `act schedule_form`, routed to the scheduler helper (`worker_api_schedule`) and allowed by the policy
_raise("nucleo/conversation_host", 36)   # 2026-12-09 INI-090 S1 F1: OPEN lists the timed rows by #n (`open_block._timed`), `stop_task #n` stops one by its receipt, `task_change #n` (`acts_queue._change`)
_raise("nucleo/dispatch", 3)   # 2026-12-09 INI-090 S1 F1: his board cancel of a timed row is `later.stop` (the row and its clock)
_raise("nucleo/pulse", 18)   # 2026-12-09 INI-090 S1 F1: a declared clock-owner map (`scheduler.CLOCK_OWNERS`, read by `_board` via `scheduler_refs._owner_of`): every move of a job a task row owns, by ANY cancel door, is told to its owner, so the row follows its clock — never a row alive with none
# INI-090 S2 (2.1928), measured: his words that continue an open row go to the row the model names — `start_task`'s
# `amends` hands them to that row by its own doors, and a parked START takes a change as its new order on its own row,
# judged again by its class (`confirm.amend_start`, `restate`; the answer door's `holds` lets a start's change through).
_raise("nucleo/dispatch", 45 + 6)   # +6: the refinements' bounds named once (`REFINEMENTS_KEPT`, `REFINEMENT_CHARS`)
_raise("nucleo/conversation_host", 4 + 19)   # +19: the `amends` door in its own module (`acts_amend.py`), off `acts_tasks`
_raise("nucleo/conversation_host", 11)   # after #708: `amends` on a live timed row answers by its #n and names `task_change`
_raise("nucleo/cli", 1)
_raise("widgets", 13)   # INI-090 S6.3b (2.1929): what is IN USE, read from the declared stop on reported values (`state_render.in_use`, `state.reported_apps`)
_raise("nucleo (top)", 49)   # INI-090 S6.3b (2.1929): the idle stop holds while a widget is in use (`idle_stop.in_use`, `suspend.say_held` → `engine.held`)
# INI-090 S5 step 1 (3.256), measured: a media request's time and length read once by one structured call and applied by
# code (`search.media.read_condition` · `window` · `fits`; the `model`/`sentence` seams in `search/hooks.py`).
_raise("search", 205)
_raise("server", 7)   # the engine wires the two seams at boot (`server/boot/surfaces.py`)
_raise("nucleo/memory_agent", 3)   # its route: `media_condition` on the errand_scope seat, gpt-4.1-mini as stand-in
# INI-090 S5 step 2 (3.257), measured: the media rows carry their date and length — the Data API provider in the one video
# door (`search/video._api`, `api_rows`, the page's upload bucket `bucket_for`), its health probe; the music resolver's
# private Data API call folded into that door (connectors -36) and iTunes rows dated, podcast episodes (`itunes.episodes`).
_raise("search", 128)
_raise("connectors", 4)
# INI-090 S5 step 2 review: the Data API goes through egress like every keyed provider — `youtube` family and its
# stand-in key (`nucleo/energy`), the header and the 503-as-not-keyed reading in `search/video._api_get`.
_raise("search", 12)
_raise("nucleo/energy", 3)
# INI-090 S5 step 3 (3.258), measured: the media door applies the condition — read in parallel with the sources,
# rows outside it dropped by code, one ask inside the window when none fits, `nothing_matched` with what there is.
_raise("search", 75)
# INI-090 S5 step 4 (3.259), measured: video and music orders go through the media door — the condition on the receipt
# (`media.as_where`, `receipt`), the card's fetcher as the door's video source, rows named once; the cards' wiring.
_raise("search", 57)
_raise("widgets", 39)
_raise("connectors", 9)
# INI-090 S5 review of step 3: a provider declares that it asks by upload time (`Provider.windows`), read by the door
# (`search.media._windowed`) instead of naming a source.
_raise("search", 3)
# INI-090 S5 class 1 (3.260), measured: no second road to play a video — the door records the ids it hands back and
# answers whether an act may play one (`search.media._hand`, `from_the_door`); the card refuses any other.
_raise("search", 23)
_raise("widgets", 20)
# INI-090 S5 class 1 review (3.260): a row the door named outside the condition plays only in a later turn — the record
# keeps the refusing turn (`search.media._HANDED`, the `turn` seam in `search/hooks.py` wired at boot); the card's rows
# known by their ids (`widgets/youtube/data._row_ids`).
_raise("search", 25)
_raise("widgets", 11)
_raise("server", 1)
_raise("widgets", 179)   # V2-952 T2/T4 (4.810, 4.811), measured: saved video lists are collections with a page (`youtube/lists.py`: migration of old snapshots, create/add-by-identity/move/remove/rename/play, `open_list` never takes the queue), `ended` names its video and `autoplay` is a stored preference (`player_actions._advance`)
# INI-090 protocol: each seam of an operator's 🔒 decision carries its versioned copy, `CRIT-<id> 🔒 · <sentence> — nodes`.
_raise("nucleo/queue", 1)
_raise("nucleo/request", 3)
_raise("search", 3)
_raise("conversation", 3)   # INI-090 E-F1, measured: one predicate `envelopes.may_go_on` (an end nobody knows waits like no mark), read by the inbox and the grace oracle
# 2026-12-10 V2-965 P1 (4.628, 4.816, 4.817): a declared new mechanism — every messaging row act by its stable id
# (`widgets/messages/rowid.py`, the card's `ref_index` in `widgets/mensajeria/screen_index.py`), a batch of replies as
# ONE act with one outbox row of N parts, an errand ended by its LAST act (`nucleo/request/errand_end.py`), and the
# mailbox finding a mail by its Message-ID (`connectors/email/mailbox/dispose.py`).
_raise("connectors", 140)   # measured growth of the package: +125; +19 audit round 1: a mail unread fails its part (`Unlocated`), an unthreaded reply says so
_raise("nucleo/request", 107)   # +8 audit round 1: an unasked act with its own outbox row counted when taken out
_raise("widgets", 358)
# 2026-12-11 V2-965 P3 (4.825): a declared new mechanism — the row contract read off a widget's files
# (`widgets/check/ids.py`) by the install door, the catalog load and the shape test; an installed widget built before it
# loses its offending acts on the worker's side only (`worker_policy.contract_closed`).
_raise("widgets", 180)   # measured: the contract module, the door's level 0 and the load (+178 in the package, +2 the total)
_raise("nucleo/cli", 14)   # measured: the worker door asks the contract, and says why
# 2026-12-11 V2-965 live test (4.841): a declared new mechanism — his answer to the consent question he heard last
# reaches it: a reply with no act while that question waits is handed back once with its #n (`order._question_open`),
# read through the host's one reading of that question (`Route.heard_open` → `routing._heard_last`).
_raise("conversation", 41)   # measured: the guard, its reason and its port method (+37 the package, +4 the total)
_raise("nucleo/conversation_host", 9)   # measured: the reading shared by `answered` and `heard_open`
# 2026-12-11 V2-965 live test (4.842): a declared new mechanism — a line claimed for the voice that never sounded is
# shown at once on the screen open, by its other way (`owed.release` → `notices.drain_to_screen(key=)`), and a
# question painted there is told (`asked_last`).
_raise("nucleo/conversation_host", 11)   # measured: the release's drain and its screen reading (+10 the package, +1 the total)
# 2026-12-11 V2-965 live test (4.843): a line written on his wall whose voice never began is noted as told, with the
# question it relays (`asks`) — the never-started branch of the mouth notes as the text path does.
_raise("nucleo/conversation_host", 2)   # measured: the note and its cause
# 2026-12-11 V2-965 live test (4.844): the backed route's check reads a `send_to` as the act reads it (`send_parts`:
# each of `sends` over the call), so a confirmed batch reaches its owner.
_raise("widgets", 6)   # measured: the batch branch of `answers._send_or_forward`
# 2026-12-11 V2-965 live test (4.845): a yes the engine follows resumes no session — the answer door and a task for
# later say so to the errand (`errand_end.no_session`), so its last receipt ends the row.
_raise("nucleo/request", 5)   # measured: `errand_end.no_session`
_raise("nucleo/cli", 3)   # measured: the answer door's call
_raise("nucleo/circuit", 2)   # measured: the task for later's call
# a collection written where the op goes is refused naming the call it meant (`rows.plan`)
_raise("widgets", 6)   # measured: the op check
# 2026-12-11 V2-965 live test (4.846): a mail he sent to himself is kept — his own mail is an echo only when not
# addressed to him (`email.mailbox.parse._to_him`).
_raise("connectors", 7)   # measured: `_to_him` and its use
# 2026-12-11 V2-965 live test (4.845): a followed act's last receipt is not the errand's end while the errand's own
# goal is unmet — the session that asked resumes with the receipt (`errand_end._resumed`), the goal kept beside the
# act's end state on the row (`spec.persist`), and the re-brief says the act ran and its receipt came back.
_raise("nucleo/request", 56)   # measured: `errand_end` hands every receipt back to the worker; `worker_gone` resumes a worker row nobody carries once, then `worker_lost` (CRIT-T2f, +12)
_raise("nucleo/cli", 3)   # measured: the re-brief's receipt lines (what landed, what failed is the worker's, checkpoint 8)
_raise("nucleo/circuit", 4)   # measured: the goal carried in `spec.persist`
# 2026-12-11 T-later-if-late (4.847, operator decision): a one-shot missed while off follows its declared `if_late`
_raise("nucleo/circuit", 46)  # measured: `later.if_late`/`missed`, lateness read before life, boot applies it (+43 the package, +3 the total: `langspec` lines)
_raise("nucleo/cli", 1)       # measured: the worker's `schedule` passes `if_late` through
# 2026-12-11 T-later-if-late, auditor fix: his yes to a missed goal starts its worker; his no ends a timed row
_raise("nucleo/circuit", 16)  # measured (+13 the package, +3 the total: the test store fake): `later.GOAL_RUN`, `later_goal.goal_on_his_yes`, `stop(why)`
_raise("nucleo/cli", 5)       # measured: the act's route and the answer door's no on a timed row
# 2026-12-11 T-pulse-tells-him (4.848, 4.849, operator decision): the pulse reminds the last-asked open question while he
# is there, tells one digest when he comes back, and says «still on it» on the channel he has up to his own cadence
_raise("nucleo/pulse", 131)   # measured: `ask_remind`, `notice_return`, `still_on_it` cadence, a claimed courtesy dropped
_raise("voice", 28)           # measured: `screens.on_back` — a surface back after every one was gone
_raise("nucleo (top)", 18)    # measured: `style_policy.remind_after_s` / `progress_every_min`, his two values
_raise("server", 16)          # measured: the return digest wired to `screens.on_back`
_raise("nucleo/conversation_host", 2)   # measured: a typed line marks its surface present; a reminder's round read off
# 2026-12-11 T-pulse-tells-him, auditor fix: the digest is the last question it names told; reminders count from the tell
_raise("nucleo/circuit", 7)   # measured: `asked_last.told_at`, the one owner of «told»
# 2026-12-18 V2-979 step 2, measured: every delivered line is a PRESENTATION (conversation, endpoint, whole, start
# and end) and each entry of his is bound to the one it may answer as of its onset, or to none (`asked_last.bound`);
# the mouth re-reads a line's question and its ledger row right before it sounds (`mouth.withdrawn`), the ledger's one
# check withdraws a line about an entry answered since (`notice_ask.entry_settled`, `turns.answered`), the old voice
# path re-reads its question after waiting for quiet (`proactive._still_asks`).
_raise("nucleo/circuit", 49)
_raise("nucleo/conversation_host", 37)
_raise("nucleo/pulse", 23)
_raise("voice", 14)
_raise("nucleo/cli", 1)
# V2-979 step 2, second reading, measured: a voiced line's ACTIVE interval opens at its start and closes at every end
# (`asked_last.sounding`/`over`, the mouth's acks and its stop), so an entry begun over it is bound to nothing.
_raise("nucleo/circuit", 23)
_raise("nucleo/conversation_host", 33)
# V2-979 step 2, third reading, measured: a line is «sounding» from its hand-off to the voice (and a shown or painted
# question from before it is written) and leaves it in the SAME step it is recorded (`asked_last.ours(key=)`); an end
# whose outcome is unknown is never whole (`mouth._whole`); the out-of-turn door paints a question inside its interval.
_raise("nucleo/circuit", 5)
_raise("nucleo/conversation_host", 20)
_raise("voice", 23)
# V2-979 step 5 (2.1982), measured: his answer is a state of its own question — `answer_claim` over the question's
# artefact (`gen` minted when asked, `rev` grows on every write, `claim` accepted → started → done | unknown, released),
# ONE compare-and-set of the store (`artifact_move` with `expect`, the row's wait in the same statement, a replaced
# generation filed in the same transaction; `artifacts_in` read at boot), `asker.keep` as its one writer (only the
# holder marks it answered), the check right before the act runs (`worker_api_retained._moved`,
# `consent_ask.same_act`/`ask_again`), the boot's reconcile under the one-engine lock; `inline_ask._TAKEN` went.
_raise("memory", 62)
_raise("nucleo/circuit", 239)
_raise("nucleo/cli", 43)
_raise("nucleo/request", 16)
_raise("server", 5)
_raise("nucleo/pulse", 29)    # measured: reminder rounds from the tell; the digest's identity and `tell`
# 2026-12-11 T-pulse-one-waker, operator rule «maximum observability of the pulse, nothing for an empty tick»
_raise("nucleo/pulse", 80)    # measured: `pulse/ran`, the one dispatch point and record of what a beat runs
_raise("nucleo/pulse", 75)    # measured: `pulse/syncs`, the one table of system syncs; the widgets' own loops went
# 2026-12-11 T-pulse-one-waker, email mover (2.144): the connector listens (IMAP IDLE) instead of polling
_raise("connectors", 143)  # measured (+32 the auditor fix: no gap before the IDLE, `_seen_high`, a failed wait kept alive): `email/idle.wait_change` (RFC 2177 IDLE, renew, unsupported) and `_listen` with reconnect backoff; `ingest.wait_any` awaits his orders (the nap loop and the poll tick went)
_raise("nucleo/pulse", 19)  # measured: `syncs.every_s`, the one reader of the `background` key (a widget's manifest, a connector's catalog entry); `widgets/background.parse_period` now defers to it
# 2026-12-11 T-pulse-one-waker, WhatsApp mover (2.1933): the bridge pushes (`GET /events`) and the connector listens
_raise("connectors", 107)  # measured: `client.events`, `_listen`/`_on_event`/`_serve_demands`, the pulse's catch-up row, the held sends' row and the `contacts` push (+18, the auditor fix); the poll tick and `CHANGES_EVERY_S` went (+2: the IDLE close logs what failed)
_raise("nucleo/pulse", 4)   # measured (auditor, #764): `syncs._inflight` — a row whose run is still going is never started twice
_raise("connectors", 1)     # measured: `stop` unregisters the held sends' row
# 2026-12-11 T-pulse-one-waker, Telegram mover (2.1934): Telethon's handlers wake the connector; it listens
_raise("connectors", 75)   # measured: `_serve`/`_woken`/`_keep_connected`, the walk's pulse row, `ingest.retry_later` (a failed order re-queued once, later, for every listening connector); the batch tick went (+2: the IDLE close logs what failed)
_raise("connectors", 17)    # measured (auditor, #765): `retry_later` bounded by `RETRY_MAX` attempts; the walk row paced only while a walk or an ask is pending (`walker.busy`)
# 2026-12-11 T-conv-design-review §15, the design bench: the replay takes a real model port, its tools and its memory
_raise("conversation", 130)   # measured (the product grows 130; the package had 5 lines of slack): `replay.Timed` (the port's wall time is the replay's) and `testing/recorded.py` (recorded receipts answer the calls that match; the rest `diverged`)
# 2026-12-11 T-shortcut-learns (V2-941, 13.275): the Shortcut's LEARNED feed — the one table reads each account's
# active learned rows under the shipped ones (`shortcut.index`, the KV door), and `shortcut_learn.py` writes them from
# the manager's telemetry: one declared act met, grounded by declared names, promoted on its repeat, disqualified on a
# second call, retired on a miss or a correction. No executor, no second table (`nucleo/actionmap` stays deleted).
_raise("nucleo/conversation_host", 186)   # measured (the package had 2 lines of slack, the total none)
_raise("nucleo/conversation_host", 22)   # measured, T-shortcut-learns design gate: words that may answer us never learn (`route.was_asked`, the last reply's `offers`), any other resolution disqualifies a counting phrase, a hit is corrected only by its own account
# 2026-12-11 T-conv-design-review §9.1, dispositions by receipt: a no_reply on a turn of his is asked once by one path
# (`order._asked_on_his_turn`, its second silence counted apart), and a create after a change that did not land is said
# by the host's receipt line (`order._by_receipt`); the receipt's class vocabulary in `ports`, `failed.went` shared.
_raise("conversation", 53)   # measured (the product grows 53; the package had 5 lines of slack)
# the host stamps each act's receipt with the class its owner declares (`acts.act_class` / `_classed`).
_raise("nucleo/conversation_host", 32)   # measured (grows 32; 2 lines of slack)
# 2026-12-11 T-conv-design-review §9.2, EFFECTS: our acts in TIMELINE, each drawn from its receipt in the book by ONE
# pure drawer (`composer/acts.py`); the gateway keeps the receipt's declared fields (`dispatch._kept`), a line's re-read
# is kept on its row (`BookTx.reread`). The host's act lines left `memory_read._ended` (moved, net 7 lines).
_raise("conversation", 7, moved_from="nucleo/conversation_host")   # measured
_raise("conversation", 120)   # measured (the product grows 120)
# 2026-12-12 identity standard S1 (T-conv-design-review §18), approved by the operator 2026-12-12: an id key takes an
# id — `untyped`/`wrong_kind` at the one door (`widgets/refs.py`), `pos` for the printed number, the prefix registry
# read on a refusal (`runtime_ids.registered`), one `sch` mint for timed rows read in either form, minted list, task,
# playlist and segment ids.
_raise("widgets", 32)   # measured (refs: the two refusals on every id key and `pos`; mints replace title slugs; segment mint)
_raise("nucleo (top)", 27)   # measured (runtime_ids: the prefix registry read from its owners as loaded, the mint refusing a taken id)
_raise("nucleo/circuit", 10)   # measured (later: one `sch` mint, `is_timed` for both forms)
# 2026-12-13 V2-967: a day is ONE record — `widgets/agenda/day.py::record` gives a day's appointments AND timed tasks,
# each with its kind and id, and every reader of a day reads through it (show_day, read_query, today_line, free time,
# the planner); `show_day`'s synonyms fold at the one funnel (`contract._ALIASES`). A read leaves what it answered
# (`dispatch.read` → `conv_effect/answered`: its first characters, length and hash).
_raise("widgets", 92)   # measured (the product grows 92: day.py, the readers moved onto it, the `day` synonyms)
_raise("conversation", 12)   # measured (the read's `answered` event)
_raise("config", 28)   # 2026-12-13 V2-969 (operator decision): HIS idle timeout, one knob — `settings.idle_min` (default 5, refused outside the policy's `idle_min_bounds`, the ⚙ row); the product total holds (the tab's own sleep and the «left» path went)
_TOTAL_MAX -= 28     # same cause: the product total does not grow — the tab's own sleep and the «left» path went
# 2026-12-13 V2-968 C8+C9 (operator's yes): a worker cut by the account's energy settles `cannot` with its cause
# (`circuit.ending.cut`/`cut_line`, `REASONS["out_of_energy"]`, the row keeps it — `ending_why`); a stop that finds an
# errand never started ends it `withdrawn` (`control.cancel_row`); a held errand is told once that it has not started
# (`still_on_it.held_due`, the gate still starts nothing — T592).
_raise("nucleo/circuit", 39)   # measured
_raise("nucleo/dispatch", 5)   # measured
_raise("nucleo/pulse", 24)     # measured (still_on_it: `HELD_S`, `HELD`, `held_due`)
_raise("nucleo/workers", 7)    # measured (the record's `ending_why` and `cut`, the events that keep the refusal)
# 2026-12-13 V2-968 Advisor fixes + C7 (operator's yes): the cut is keyed on the record's own cause — the gateway's
# energy refusal read as its declared code (`energy.limits.refused`), kept by `ending.note_cut` from the worker's events
# —; verify-after-act: a reply over an act whose end state was not seen waits `confirm_wait_ms` for it, else the host's
# receipt line says it as ordered (`order._unconfirmed` in `_by_receipt`'s path).
_raise("conversation", 38)     # measured
_raise("nucleo/circuit", 17)   # measured
_raise("nucleo/energy", 20)    # measured
_raise("nucleo/conversation_host", 2)   # measured (`open_block.line`: a held errand is NOT started, with why)
_raise("widgets", 253)   # measured (the total grows 272), V2-967 T2: the agenda answers any query through ONE bounded door — `rows_range` (every `rows.list` says rows/n/truncated/more/range_read/complete; a collection declaring `range` is read by its `read_rows` seam, clipped at `max_days`), the agenda's `record` over a span (`day.records`), a yearly series and a timed stretch (`endDate`) as one row; a clause on a field no row carries is refused (`unknown_field`), never a complete «none»; a `from` beside `whole` cuts the series; a read by words names each row's id; a refused field names the act of the same widget that takes it (`contract._takes_it`), a series rule's synonyms fold to `repeat`; a declared value set reads each value's word in every language pack (`field_types.value_words`), and a record kind is what the manifest declares (`record.kinds`); a day field that receives a rule is refused naming the fields the widget declares `rule` (`field_types.rule_fields`); a value set marked open (`*`) keeps his own word
_raise("nucleo/conversation_host", 19)   # measured, V2-967 T2: `read_widget` takes the same structured `query` (a read, it writes nothing; an object or its literal), lists the collections a query reads (`queries`), and a read's optional arg may declare its own schema
_raise("server", 13)   # measured, 2026-12-13 V2-970 T2: the server keeps a client audio-trace row by its values alone (`server/voice_api.trace_row`: kind-named fields holding a number, a boolean or a short lowercase kind — a device's name never), a declared new mechanism
_raise("voice", 3)   # measured, 2026-12-13 V2-970 T2 F1: the turn-input fact keeps the declared input only as a KIND (`child_session.input_of`): an older client's capture label, often a person's name, is kept as `unknown`
_raise("memory", 102)   # measured against main (the package grows 102, 4 of them under its old ceiling), V2-967 T5: a fact a piece owns is answered only from its read — recall turns every row with `meta.owner` into ONE pointer per owner, never its value, and names in one line the kinds it does not answer (`recall._pointers`, `_owned`); HIM never carries an owned fact; the owner stamp of the one-shot backfill, reversible (`api/owned.py`: `ownerless`, `stamp_owners`, `stamp_written`, `unstamp_owners`); the kinds no piece owns declared beside its lanes (`history.UNOWNED_KINDS`)
_raise("nucleo/memory_agent", 200)   # measured, V2-967 T5: who owns a fact is a declaration (`owner.py`: the registered owner the task's declared end state names, else ONE small verdict over the written pill, outside the distiller's turn, that picks `<kind>.<field>` among the fields each record declares, each record offered with what it declares it is (`about`); the pill is written first and its verdict stamps it after (`after_write`), so the next turn's distiller sees it as before — its `label` never offered — and is kept only on a declared field); stamped by the writer and the result door; the one-shot backfill by the same two sources, a dry run by default and undone by its ids (`owner_backfill.py`)
_raise("nucleo/circuit", 6)   # measured, V2-967 T5: a closed task's pill carries the owner of what the task acted on (`ledger._owner_of`)
_raise("nucleo/conversation_host", 1)   # measured, V2-967 T5: the recall tool hands the model the kinds memory does not answer (`owned`)
_raise("widgets", 52)   # measured (the total grows 52), V2-973 S2: a row holds several resources of one source — one reading of them, primary first (`contactos/identity.resources`), one writer that never moves the primary (`hold`/`drop`, read by `imports._refresh` and `fusion.fold` for every source, the writable one included), and a removal owes each written source every resource the row holds (`contactos/sources.owe`/`withdraw`)
_raise("widgets", 10)   # measured, V2-961: a cycling row's id is opaque — one age order (`cycling/engine.newest_first`: counters older than minted ids, minted ones by when they were made, the id last) read by the save's matcher, the rides and segments lists and their cursors (`rides.after` checks the key's shape); a ride's files named by its id, never a path (`tracks.path`)
_raise("widgets", 6)    # measured, V2-961 C: a ride on no bike has an unknown class and enters every same-kind comparison — one filter `cycling/bikes.same_class` read by the ranking, the PR, the passes, the ghost and a ride's page
_raise("widgets", 3)    # measured, V2-961 H+I: one address per page — the cycling live pages are views of their own (`actions.view_of` takes an old `recording` link silently)
_raise("widgets", 2)    # measured, V2-961: cycling `start` never answers ok for a clock it leaves off (a paused ride goes on, a held one keeps its choice)
_raise("widgets", -4)  # 2026-12-17 V2-976-T2 Timer: preserve the deadline across reads and repeated starts
_raise("widgets", 5)  # 2026-12-17 V2-976-T3 Activity: exclude unreliable fixes from the recorded track
_raise("widgets", 3)  # 2026-12-17 V2-976-T4 Photos: keep indexed matches available offline
_raise("widgets", 2)  # 2026-12-17 V2-976-T5 Agenda: retire superseded booking proposals
_raise("widgets", 5)  # 2026-12-17 V2-976-T6 Contacts: scope named splits to their holder
_raise("widgets", 6)  # 2026-12-17 V2-976-T7 Messaging: preserve draft and order identity through composition
_raise("widgets", 5)  # 2026-12-17 V2-976-T8 Document: refuse oversized replacements before saving
_raise("widgets", 7)  # 2026-12-17 V2-976-T9 Files: keep navigation tied to the selected drive
_raise("connectors", 5)  # 2026-12-17 V2-976-T9 Files: keep navigation tied to the selected drive
_raise("widgets", 3)  # 2026-12-17 V2-976-T10 Images: align append, replacement and playback state
_raise("widgets", 9)  # 2026-12-17 V2-976-T11 Browser: report one page identity to the host and voice
_raise("widgets", 12)  # 2026-12-17 V2-976-T12 Markets: validate periods and quotes before replacing a chart
_raise("widgets", 24)  # 2026-12-17 V2-976-T13 Music: resolve playlist actions to one named list
_raise("widgets", 32)  # 2026-12-17 V2-976-T14 Results: align spoken positions and selection with the visible row
_raise("widgets", 17)  # 2026-12-17 V2-976-T15 Search: respect explicit places and reject undeclared actions
_raise("widgets", 456)  # 2026-12-17 V2-976-T16 Map: native road navigation and saved places (+450), final URL after redirects (+6)
_raise("widgets", 21)  # 2026-12-17 V2-976 Map: geocoders declare their least interval, the prominence-ranked one leads
_raise("widgets", 704)  # 2026-12-17 V2-972: manuscript, per-chapter audio and atomic widget snapshots (4.868).
_raise("voice", 16)  # 2026-12-17 V2-972: expose the existing voice catalogue and synthesis factories to file producers.
_raise("library", 5)  # 2026-12-17 V2-972: atomic text exports and structured write failures.
_raise("bus", 6)  # 2026-12-18: the payload field of each events column declared once (`bus/log._FIELD`), read by the projection and the tagger; the correlation column takes only a string
_raise("nucleo/conversation_host", 23)  # V2-961 T17: FRONT prioritizes local actions and shortcuts defer openings that also name a front view.
_raise("widgets", 81)  # V2-961 T17: rows project declared IDs, cycling resolves row targets and waits for pending samples before saving.
_TOTAL_MAX -= 3  # V2-961 T17: absorb the headroom left when merged onto main (2026-12-18), so the two package increases leave the product at its measured 212299 lines.
_raise("nucleo (top)", 13)  # 2026-12-18: `runtime_ids.request_token` (a control token: one request, job or walk) and `process_token` (this process's), 128 random bits each, so no widget mints one of its own and none repeats after a restart (§20.3).
_raise("widgets", 2)  # 2026-12-18: stories books and chapters, and map saved places, minted by `new_id` with the ids already stored as `taken`.
_raise("widgets", 42)  # 2026-12-18: stories saves without opening (`_saved`), an edit invalidates only its chapter (`_invalidate`, a chapter's own revision checked by the render), a live reading keeps a cursor per chapter (`_passage`) and a read is checked before it stops what sounds (`check`).
_raise("bus", -1)  # 2026-12-18: the payload field of each events column is the third element of its schema row (`bus/log._COLUMNS`); the parallel `_FIELD` map is gone.
# V2-979 T3 (13.4, 13.5): per-run review of a coverage alert before sealing, including the silent-order repair.
_raise("conversation", 61)  # measured: alert, review, stable replay trigger and seal
_raise("nucleo/conversation_host", 10)  # host +11, using one spare total line: alert-scoped schemas and recording without routing
# V2-979 T4: observe bound answers, typed readings and asynchronous vetoes without changing delivery.
_raise("conversation", 19)  # Run and call observation scopes.
_raise("nucleo/conversation_host", 92)  # Host +102, using ten spare total lines.
_PACKAGE_CEILINGS["conversation"] -= 16  # Retire prior slack at the measured 9001.
_PACKAGE_CEILINGS["nucleo/conversation_host"] -= 22  # Retire remaining slack at the measured 7138.
# V2-979 step 6 (2.1983), measured: a question of ours that sounded whole on his voice opens his window at its end —
# `mouth._addressed` armed only by the close that won `whole` (`asked_last.close` returns its end), at the voice
# receipt's own end (`mouth._receipt_end`), through the pulse's own arm (`attention.note_addressed_speech(ended=)`).
_raise("nucleo/conversation_host", 27)
_raise("nucleo/circuit", 5)
_raise("voice", 11)
# V2-979 step 5 (2.1987): a receipt and its wait share the exact source generation and revision, including queued
# waits. The dispatching call owns its reservation explicitly. A replaced act settles in the archive, even on boot.
_raise("memory", 23)  # row guards and archived receipts, using four spare lines
_raise("nucleo/circuit", 27)  # guarded question creation, transitions and archival recovery
_raise("nucleo/cli", 30)  # receipt before resuming, durable question instead of the session cache
_raise("nucleo/queue", 3)  # queue writer carries the wait guard
_raise("nucleo/request", 31)  # the answering call hands its reservation to the dispatcher
_raise("nucleo/acts", 7)  # dispatch reports the real outcome
_raise("nucleo (top)", 7)  # live lock ownership
_raise("nucleo/conversation_host", 9)  # acknowledge only the current reservation

_raise("nucleo/workers", 13)  # The worker exit checks the retained decision before any waiver, mandate or default release.

# Retained receipts: a refusal before dispatch is distinct from an effect that needs verification.
_raise("nucleo/circuit", 4)  # The scheduling door classifies its own refusals and missing clock receipts.
_raise("nucleo/cli", 2)  # Confirmation reads the receipt and the resumed worker sees the same outcome.
_raise("nucleo/workers", 8)  # A voice preference can silence the notice of a verified success after memory is written.

# A retained decision follows the declared act across questions, without copying its payload.
_raise("nucleo/circuit", 28)  # File the decision with the answer and preserve legacy receipts before replacement.
_raise("nucleo/request", 10)  # Reuse the consent question's declared fields for the act fingerprint.
_raise("nucleo/workers", 3)  # Read matching decisions at the exit before accepting a waiver.
_raise("nucleo/circuit", 3)  # An approval without a receipt is uncertain outside its own answer.
_raise("nucleo/cli", 3)  # Carry the answering question's identity outside the widget payload.
_raise("nucleo/circuit", 22)  # Match the refusal to the current goal and its receipt before skipping verification.
_raise("nucleo/cli", 21)  # Verify the recorded decision and end only its own timed or sole goal.
_raise("nucleo/request", 14)  # Fingerprint declared recipients and texts after applying shared fields.
_raise("nucleo/workers", 1)  # Match overlapping fingerprints, including legacy single terms.
_raise("nucleo/circuit", 33)  # Match pre-dispatch predicates and retry a missing answer before replacement.
_raise("nucleo/cli", 5)  # Keep the refused identity and resume only on a durable decision.
_raise("nucleo/request", 1)  # An implicit recipient is resolved by the widget.
_raise("nucleo/workers", 1)  # Read the recorded veto even when its answer archive was lost.
_raise("nucleo/circuit", 1)  # Match full selectors and publish a refusal after verifying its archive.
_raise("nucleo/cli", 4)  # Only the same refusal may complete a partial write for this question.
_raise("nucleo/circuit", 9)  # Preserve a goal unless the refused effect covers every row constraint.
_raise("nucleo/circuit", 14)  # Share the row value reader and match complete content from declared composed slots.
_raise("nucleo/circuit", 71)  # Reopen a withdrawn delivery on its own row, retiring only its question and old authority.
_raise("nucleo/circuit", 2, moved_from="nucleo/workers")  # Read retained decisions beside the answer archive.
_raise("nucleo/cli", 6)  # Restrict the resumed brief and standing authority to the new order.
_raise("nucleo/conversation_host", 30)  # Separate numbered recovery from finds and filter automatic memory.
_raise("nucleo/dispatch", 3)  # A previous launch's approval cannot license the new one.
_raise("nucleo/errands", 7)  # Identify a withdrawn task without a display artifact.
_raise("nucleo/queue", 2)  # Keep withdrawn sends off automatic lists and renew their card on the reopen transition.
_raise("nucleo/request", 10)  # Bind the order reader to the archived task's number and goal.
_raise("nucleo/circuit", 11)  # Keep all explicitly recovered question ids and pass the complete renewed order.
_raise("nucleo/request", 1)  # Reject a recovery that exceeds the order reader's turn budget.

# V2-979: integrate retained decisions with the generation's writer and reuse the answer door for inline calls.
_raise("memory", 6)  # Guard the veto with the question move (+2), including four lines of shared slack used above.
_raise("nucleo/circuit", 16)  # File scoped decisions, keep the veto on history failure and verify the holder.
_raise("nucleo/cli", 25)  # Consume one reading and settle only the generation that owned the answer.
_raise("nucleo/request", 21)  # Check the durable inline decision and read the matching generation's receipt.
_raise("nucleo/circuit", 18)  # Bind both inline paths to the observed question across the first legacy claim.
_raise("conversation", 4)  # Carry the original event, expected response and wait generation in the envelope.
_raise("memory", 21)  # Atomically compare and replace related KV records.
_raise("nucleo/cli", 5)  # Deliver an external event to the waiting task as data separate from an answer.
_raise("nucleo/conversation_host", 42)  # Rebind inbox events after restart and correlate each selected destination.
_raise("nucleo/events", 205)  # Durable producer receipts, exact wait selection, retry and live rule validation.
_PACKAGE_CEILINGS["nucleo/events"] -= 163  # Charge the measured total within existing package slack.
_raise("conversation", 6)  # Return a proven pre-start failure to the same inbox request and yield until the next beat.
_raise("memory", 2)  # Persist the initial wait at birth and claim only the expected wait atomically.
_raise("nucleo/events", 6)  # Distinguish a failed handoff from a started effect and respect the current stream wait.
_raise("memory", 3)  # Distinguish storage failures from missing events, waits and thread bindings during recovery.
_raise("nucleo/conversation_host", 5)  # Return a failed restoration to the same manager request before dispatch.
_raise("nucleo/events", 7)  # Retry failed reservations at manager priority, never an uncertain effect.
_raise("nucleo/events", 6)  # Keep a failed live mandate check retryable before claiming a stream.
_raise("nucleo/cli", 20)  # Recheck stops and unread instructions before a confirmation, dispatch or scheduled exit.
_raise("nucleo/workers", 1)  # Match queued lines by author as well as text.
_raise("memory", 16)  # Edit related artifacts atomically against the task row.
_raise("nucleo/cli", 40)  # Review updates on the authenticated bridge and guard dispatch, including retained calls.
_raise("nucleo/workers", 310)  # Durable ordered inputs, scoped decisions and one start per effect, with correlated events.
_PACKAGE_CEILINGS["nucleo/workers"] -= 218  # Charge the measured total only for the part within existing package slack.
_raise("nucleo/cli", 2)  # Expose the identity of the initial order through authenticated state.
_raise("nucleo/workers", 237)  # Bind consent to one intervention and exact call, including the scheduled origin.
_PACKAGE_CEILINGS["nucleo/workers"] -= 7  # Initial order provenance and clock linkage use existing package slack.
_raise("memory", 2)  # Distinguish missing evidence from unreadable evidence during a guarded exit.
_raise("nucleo/cli", 6)  # Carry the exact origin question through its owner's answer.
_raise("nucleo/workers", 37)  # Verify the bound delivery and current parent review before starting.
_raise("widgets", 51)  # Resolve the reviewed delivery at its owner and carry checked file identity through the queue.
_PACKAGE_CEILINGS["widgets"] -= 5  # Existing package slack consumed by the binding.
_raise("connectors", 21)  # Recheck the approved file bytes before publishing the order.
_PACKAGE_CEILINGS["connectors"] -= 6  # Existing package slack consumed by the file check.
_raise("connectors", 67)  # Verify private per-file copies at consumption, including reconnects, and clean them up.
_raise("nucleo/cli", 8)  # Recheck delivery after wording and carry it through the retained answer.
_raise("nucleo/workers", 7)  # Check the effective call at confirmation, reservation and scheduled dispatch.
_raise("widgets", 47)  # Bind the selected draft revision and the actual outbound recipients, content and files.
_raise("nucleo/circuit", 9)  # Read every generation strictly while retaining the same renewal boundary.
_PACKAGE_CEILINGS["nucleo/circuit"] -= 9  # The existing package allowance covers the guarded history read.
_raise("nucleo/cli", 4)  # Carry the approved time and late policy across the last-minute handoff.
_raise("nucleo/workers", 6)  # Refuse unreadable authorization and reserve the immediate effect with its clock.
_raise("widgets", 53)  # Bind resolved membership, roles, chat and message identities through the final queue write.
_raise("connectors", 8)  # Verify the reviewed first message files before creating a group on either platform.

# Scoped event recovery and guarded worker exits consumed the same pre-merge headroom (§8).
_raise("memory", 4)  # Atomic event records and guarded task artifacts together measure 11861.
_raise("nucleo/conversation_host", 4)  # Event routing and authenticated order provenance together measure 7255.
_TOTAL_MAX -= 8  # Both mechanisms were already counted in the total, measured 215001.

# Scoped search evidence, message references and private communication receipts (§8).
_raise("search", 50)  # Freeze candidate order and revisions for bounded detail reads.
_raise("nucleo/conversation_host", 40)  # Ground each offer separately from the answer and other numeric facts.
_raise("conversation", 94)  # Check the selected revision and render verified offer claims at publication.
_raise("nucleo/events", 7)  # Distinguish connector accounts and correlate arrival with delivery.
_raise("connectors", 145)  # Account-scoped archive migration, provider quotes and verified retry receipts.
_PACKAGE_CEILINGS["connectors"] -= 6  # Existing room consumed, measured 24227.
_raise("widgets", 30)  # Keep the qualified message identity from lookup to queue and receipt.
_PACKAGE_CEILINGS["widgets"] -= 5  # Existing room consumed, measured 61561.
_raise("observability", 29)  # Opaque exchange and message references.
_PACKAGE_CEILINGS["observability"] -= 29  # Fits the existing package budget.
_PACKAGE_CEILINGS["nucleo/workers"] -= 6  # Replaced raw result telemetry with the common exchange.
_TOTAL_MAX -= 6  # Same reduction, measured 214438.

# Carry the same connector scope through the conversation's remaining consumers.
_raise("connectors", 33)  # Pin the sender across reconnects and scope read receipts at the adapter.
_raise("memory", 9)  # Qualify the indexed thread binding without rewriting legacy records.
_raise("nucleo/errands", 3)  # Match the binding on both live delivery and reconciliation.
_PACKAGE_CEILINGS["nucleo/errands"] -= 3  # Within existing package room.
_raise("widgets", 2)  # Preserve the mailbox in read keys and mailbox removals.
_raise("search", 4)  # Expose the owner's monetary amount check to the evidence reader.
_raise("nucleo/conversation_host", 6)  # Separate free-standing nonmonetary facts from offer amounts.
_raise("conversation", 4)  # Check complete facts, including the unit, before allowing verbatim numbers.

# Scoped delivery and verified snapshots consumed the same pre-merge package headroom (§8).
_raise("connectors", 15)  # Keep the refusal trace private and retry only a verified first attempt on the same account.
_raise("widgets", 13)  # Resolve the original account-qualified draft and bind the actual reply chain before enqueue.
_TOTAL_MAX -= 11  # Six connector and five widget lines already counted in the total. Measured 215468.

# Scoped remote exchanges (§8). Net growth 354 lines, total measured 215355.
_raise("a2a", 81)  # Sealed response recovery, scope checks and per-envelope cursor receipts.
_PACKAGE_CEILINGS["a2a"] -= 1  # Existing room.
_raise("connectors", 82)  # Bind a cluster turn to its connection, return peer and live permission across a relay.
_raise("memory", 2)  # Strict enumeration distinguishes an unavailable journal from an empty one.
_raise("nucleo/cli", 18)  # Carry the authenticated row revision through the exchange and report gates.
_raise("nucleo (top)", 169)  # Transactional thread ownership, recoverable worker wake and uncertain receipt handling.
_PACKAGE_CEILINGS["nucleo (top)"] -= 82  # Existing room.
_raise("nucleo/request", 2)  # Distinguish cluster transport submission from an uncertain send.
_PACKAGE_CEILINGS["nucleo/request"] -= 2  # Existing room.

# Scoped remote returns (§8): the existing thread and task slot form the outbox and idempotent receiver.
_raise("nucleo/cli", 30, moved_from="nucleo (top)")  # Rebuild the remote brief at the worker's resume door.
_raise("nucleo/cli", 71)  # Render a single reference in state and recovery and acknowledge it on authenticated review.
_raise("nucleo (top)", 68)  # Commit pending returns, scope receipt and wake recovery, distinguish pre-send refusals.
_raise("a2a", 23)  # Retire unbound queries and revalidate the grant after projection and before transmission.
_raise("connectors", 7)  # Explicit frame acceptance, peer scope and journal evidence of a write.

# Remote wait recovery (§8): reclaim the active thread before settling an orphan or relaunching a queue lane.
_raise("nucleo/circuit", 29)  # Restore the outstanding wait; release it only through the row's owner.
_raise("nucleo/queue", 6)  # Filter the boot plan per task before dispatch.
_PACKAGE_CEILINGS["nucleo/queue"] -= 2  # Existing room.

# Structured quantities (§8). Canonical fields keep scale until a lossless evidence projection.
_raise("nucleo/conversation_host", 94)  # Read typed evidence across complete, possibly multiline records.
_raise("widgets", 78)  # Keep unknown units outside selections and exact row keys through dispatch and writes.
_TOTAL_MAX -= 57  # Remaining headroom after speech chunk handling. Measured total 216141.

# Worker wait handoff (§8). The same transaction owns the playbook cursor and the question.
_raise("memory", 23)  # Share the transactional slot write with the guarded task transition.
_raise("nucleo/circuit", 13)  # Verify the committed wait after a missing acknowledgement and ignore stale snapshots.
_raise("nucleo/cli", 46)  # Drain bridge responses and rebuild the pending turn from its exact answer.
_raise("nucleo/queue", 44)  # Fence the carrier and persist the playbook position for an unanswered question.
_raise("nucleo/workers", 43)  # Reap a parked provider, including silent streams and failed terminations.
_raise("nucleo/queue", 31)  # Require a readable owner. Transfer the cursor only from the verified source and retain carriers until provider exit.
_raise("nucleo/circuit", 2)  # Reissue the new generation from the matching saved position.
_raise("nucleo/pulse", 2)  # Reconcile failed stops with the existing orphan sweep.
_raise("nucleo/workers", 1)  # Track failed cleanup independently from receipt of an answer.
_raise("nucleo/dispatch", 3)  # Keep the old owner registered until its actual exit.
_raise("nucleo/circuit", 23)  # Resolve a sealed input at its onset against the generation captured at presentation.
_raise("nucleo/switchboard", 6)  # Enforce the same literal destination on model-directed deliveries.
_raise("nucleo/conversation_host", 5)  # Attach the source generation to the question and reject withdrawn orders.
_raise("conversation", 2)  # Carry the question generation from the tool receipt into its immutable order.
_raise("memory", 3)  # Select a pending question by its handle before applying the page limit.
_raise("nucleo/circuit", 1)  # Only a unique open record supplies a presentation.
_raise("conversation", 2)  # A missing question receipt must end the current stream.
_raise("nucleo/conversation_host", 3)  # Resolve the current presentation directly, beyond the first task page.
_raise("nucleo/circuit", 23)  # Require a single open owner and whole presentation across channels for typed replies.
_raise("nucleo/conversation_host", 2)  # Abstain before scanning unrelated tasks when an input has no target.
_raise("conversation", 1)  # Carry the sealed envelope kind into host routing.
_raise("nucleo/switchboard", 2)  # Model-selected typed decisions require the same unique owner as literal options.
_raise("conversation", 32)  # Keep a non-replayable assessment for the current tool invocation and wait for its veto.
_raise("nucleo/circuit", 1)  # Limit the question-only view to complete non-question lines.
_raise("nucleo/cli", 12)  # Verify button uniqueness and pass the observed generation to the durable claim.
_raise("nucleo/conversation_host", 7)  # Correlate a live consent verdict with its call, generation and delivery.
_raise("nucleo/circuit", 15)  # A worker goal its dispatched call makes true (same list, its text, the person it reaches) ends on its exact receipt.
_raise("nucleo/cli", 4)  # A relaunched worker is told every answer he already gave on the row, not only the last.
_raise("widgets", 85)  # INI-103-T7: a trip guided by the screen that asked, its router preference with fallback, homonyms asked, turns said.
_raise("widgets", 39)  # INI-103-T7 e2e: a place service that never answered is a state (Unreachable), not «no such place»; states said by `say`; homonyms told apart by province or country; router «no route» vs unreachable.
_raise("widgets", 7)  # INI-103-T7, the operator's decision: a widget declared `used_by: workers` (the web browser) is out of the manager's index, words, shortcut, acts and reads (`runtime.workers_only`), still in the workers' index.
_raise("nucleo/conversation_host", 3)  # INI-103-T7, the operator's decision: a widget declared `used_by: workers` (the web browser) is out of the manager's index, words, shortcut, acts and reads (`runtime.workers_only`), still in the workers' index.
_raise("widgets", 10)  # INI-103-T7 cloud audit: an act that ends work in course by its widget's declared stop runs on his words (`state_render.ends`); the map declares its route.
_raise("nucleo/request", 4)  # same: the bounded reader of his words reads a stop of running work (`asked.STOP`), as it reads a data change.
_raise("widgets", 2)  # operator, 2026-12-22: a read of a widget carries its whole state line (`state_render.READ_MAX`), the prompt line stays short.
_raise("widgets", 15)  # operator, 2026-12-22: the route has its own voice (`mute_guidance`/`unmute_guidance`, `muted` shown and reported); FRONT puts the widget in front before the agent's own controls.
_raise("widgets", 2)  # operator idea, 2026-12-22: the route voice button in the panel (same door as his words) and the map announcement kinds (`guidance` the silence mutes, `alert` it never does).
_raise("conversation", 11)  # INI-103-T2: `asks` is a closed vocabulary (which · answer), each value its own hold and WHY.
_raise("nucleo/conversation_host", 3)  # INI-103-T2: an unread answer says its door's own question again (`routing.unresolved`).
_raise("nucleo/conversation_host", 3)  # INI-102-T20: the reading declares its certainty; the judge runs only for an unsure one, the trace says which.
_raise("conversation", 1)  # INI-102-T20: an answer's assessment carries the reading's certainty (`before_model.Answer.sure`).
_raise("conversation", 66)  # INI-103-T2 v3: a model request ends at its transport timeout (`guard.model_timeout_ms`, its clock only while waiting on the provider: `run._armed`), the stand-in once, the one line; the pulse cuts only a hung request (`run.cut_hung`); `work=action` with no act takes the repair round (`order._no_act`); OPEN leaves out the request in course (`compose._not_answering`); our question line carries its id (`timeline._asks`); the run's observation carries its batch's inbox seal and the inbox lists its unaccounted entries in order (`Mailbox.unaccounted`).
_raise("nucleo/conversation_host", 11)  # INI-103-T2: an act declares what it runs with (`acts._on`, `runs_with`); the batch's inbox seal is kept (`routing.entered`) and the host says whether his words entered since wait in a manager's inbox (`sessions.words_entered_since`).
_raise("nucleo/workers", 6)  # INI-103-T2: his line keeps its batch's inbox seal and the exit reservation reads, by order of entry, his words still in the inbox in the same operation (`exit_claim._unread`, CRIT-T13c).
_raise("nucleo/circuit", 3)  # INI-103-T2: an errand's card keeps the inbox seal of the words it is born from (`ledger.card_of`).
_raise("nucleo/conversation_host", 20)  # INI-103-T2: the host waits for the manager to route his held words (`sessions.routed`, bounded by two declared transport timeouts: `decided_within_s`) and lists them (`words_entered_since`); his no taken by the answer door is told at once (`routing.answered`); a waiting question is said again only by its door (prefix ORDERS).
_raise("nucleo/workers", 13)  # INI-103-T2: an act held only by his unrouted words waits for the manager's decision and goes once more (`exit_claim.routed_after`, bounded by two declared transport timeouts: `sessions.decided_within_s`), on the worker's act and on the act his yes runs (`worker_api_retained._run_held`).
_raise("nucleo/cli", 5)  # INI-103-T2: the worker's act and the act his yes runs go once more after his unrouted words are routed (`exit_claim.routed_after`).
_raise("conversation", 10)  # INI-103-T2: the inbox says which of his entries reached no destination yet (`Mailbox.unresolved`: unaccounted, or failed/expired with no later entry of his resolved), so a failed turn never releases what his words held.
_raise("nucleo/conversation_host", 3)  # INI-103-T2: his unrouted words are read in the send's OWN account's inbox (`sessions.words_entered_since(…, account)`, `routed(…, account)`) and no other.
_raise("nucleo/workers", 4)  # INI-103-T2: the reservation carries the account its words belong to (`exit_claim._unread` → `his_words.account`).
_raise("nucleo/conversation_host", 2)  # INI-103-T2: a control travelling with his answer in one `task_say` (a mute, `again` false, sent as text) never skips the reading of that answer (`model.FastModel.stream`).
_raise("nucleo/conversation_host", 2)  # INI-103-T2: words after his taken yes that change nothing are no new answer and ask nothing (`consent_ask.interpreted` → `taken`, `routing.unresolved`).
_raise("nucleo/cli", 2)  # INI-103-T2: the read of open questions closes a notice's question nothing would receive (`worker_api_asks.open_asks` → `notice_ask.outlived`).
_raise("nucleo/pulse", 16)  # INI-103-T2: a notice's question whose answer runs nothing, born before this boot, closes when read (`notice_ask.outlived`).
_raise("nucleo/circuit", 9)  # INI-103-T2: every open row has an owner that can close it — a standalone question row carries the process that opened it (`asker.PROCESS`), and the reconciler closes a question whose owner process is gone (`ledger.reconciled` → `notice_ask.outlived`, why `no_receiver`).
_raise("nucleo/pulse", 21)  # INI-103-T2: the owner process of a notice's question read off its row (`notice_ask.owner_process`); +4 of it so the merge with the parallel #988 fits its measured total (217037 against 217033).
_raise("nucleo/cli", 8)  # INI-103-T2: the one relauncher writes the row's sign of life as it is published (`worker_api_resume._alive`), so the sweep never ends a row whose session is still starting.
_raise("conversation", -31)  # INI-103-T14: no assessment of his answer rides with a call (`before_model.Answer`, `assess`, the call's `observe`) — the manager only routes.
_raise("nucleo/conversation_host", -154)  # INI-103-T14: no reading, certainty or veto on `task_say` (`model._veto`, `_question`, the reading block), no «ask again» receipt (`routing.unresolved`, `trace_answer`), no mute or aside branch in `acts_tasks._say_one`.
_raise("nucleo/circuit", -18)  # INI-103-T14: nothing but its worker asks a question again (`asked_last.again`, `told_since_he_began` gone).
_raise("nucleo/request", -25)  # INI-103-T14: `consent_ask.interpreted` is exact-only on our own act; `revision_scope` and `vouched_taken` gone.
_raise("nucleo/switchboard", -23)  # INI-103-T14: `act.deliver` hands his words over as he said them (no `reads`, no `_aside`).
_raise("nucleo/workers", -4)  # INI-103-T14: `cites_instruction` gone with the revision judge; the send gate reads `released_by_his_words`.
_raise("nucleo/cli", 1)  # INI-103-T14: the answer door stamps that his words came after the question he heard last (`heard`, C13c), what the send gate reads.
_raise("nucleo/conversation_host", 20)  # INI-103-T14: words routed to a task whose question is not the last one he heard are not delivered; the model is told whose question he heard last (`acts_tasks._heard_later`, C13c), an explicit group aside.
_raise("nucleo/circuit", 8)  # INI-103-T14: `asked_last.told_last` — typed with two questions open, the last one told is the one he answers (C13c)
_raise("nucleo/cli", 0)  # INI-103-T14: the heard stamp also reads the last question told
_raise("nucleo/conversation_host", 3)  # INI-103-T14: a group spares no worker question not told last; the hand-back names the last question told when no sealed reader names one (`HostRoute.heard_open`)
_raise("nucleo/switchboard", 1)  # INI-103-T14: `heard` is read where his words enter (`act.deliver`), never when the door runs
_raise("nucleo/cli", 1)  # INI-103-T14: `confirm_send` runs the held act exactly as asked once his words released it
_raise("nucleo/circuit", 2)  # merge of #987+#992: each branch kept its own circuit lines under its own ceiling; together they sum two more.
_raise("nucleo/conversation_host", 4)  # INI-103-T7: a control of his the widget in front takes as its own (`"takes_control"` in its manifest, read by `widgets.actions.taken_controls`) is never the agent's shortcut, and FRONT names which action it is.
_raise("nucleo/conversation_host", 5)  # INI-103-T4: an edit is read against our last line said before his words (`routing.ours`, `route.suggestion(None)`), whether or not the model flagged it as an offer: his yes to an unflagged alias offer had nothing to answer.
_raise("conversation", 4)  # INI-103-T4: a refusal its door made is told what it means from the one table (`outbox.WHY`): "did he ask?" found no order — ask him, never «the widget refused it».
_raise("conversation", 11)  # INI-103-T18, the operator's yes: a reply that asks for what an act lacks claims no act (`order._a_question`), read before the report and the repair round.
_raise("connectors", 231)  # V2-980-T1: a series born in Google is ONE row (`calendar/series_fold`: fold, unfold, the cut of its rule), its master's rule and hour read and set (`service.series_rule`/`set_series_rule`/`set_series_time`), and ONE reader of where a stretch ends (`calendar/span`).
_raise("connectors", 116)  # V2-981-T4: a mail leaves with the Message-ID written down before, a silence after its text is `Uncertain` and is looked for in Sent, and `Mailbox.restore`, the way back of the bin
_raise("widgets", 508)  # V2-980-T1: WHICH days of a row an order touches, ONE answer per row read by cancel, clear, move, edit and invite (`agenda/reach`); a Google series removed, cleared and moved as one (`agenda/gseries`: whole, one day, from a day, a window, an instance or its master moved, the undo; the window's ONE trash entry, `meeting_trash.put_parts`); a stretch read and said once (`recur.stretch`/`is_series`/`said`), the card's bar (`expand(bars)`, `spanEnd`).
_raise("widgets", 14)  # V2-980-T3: «repeat the turn» is a declared read of the map (`repeat_turn`, `_turn_now`): the panel's turn said even with the route's voice off, no trip or no turn yet said as such; `clear` keeps the trip, which only `stop_navigation` ends.
_raise("widgets", 64)  # V2-980-T10: an order over many days checked whole first (`gseries.check`, `_cut_plan`), undone part by part (`meeting_trash` parts leave the entry), `whole` read once (`reach.yes` through the door's `as_bool`, `whole`, `only_the_day`), a run of days named by one of them one question in either shape (`reach.inside`), a stretch on every one of its days (`series.on`).
_raise("widgets", 22)  # V2-980-T4: `map/data.py` 457 → 290, back under the 400-line shape: the trip's acts move to `navigation.py` and the pins' to `places.py`, each behind one dispatch seam (`trip_act`, `pin_act`); the lines are those seams and their imports, the behaviour is unchanged.
_raise("widgets", 495)  # V2-980-T5: what is on the road ahead (`map/roads.py`): one table of public traffic sources (DGT situations and cameras, SCT) read into one shape, one table of kinds (how long drawn, how long said, said with its way unconfirmed), matched to the route by road name and 100 m; `road_ahead`, the trip's heartbeat and his question; where no source covers or answers, said as such; a stretch told by its start or as inside it, the one that can be said winning its place, the sources read at once within one budget, his position gone at arrival, with his location off and after 15 min with no beat, a late source told by its last good read with its hour and no caller waiting on a read under way, an average speed camera his only when whole.
_raise("widgets", 9)  # V2-980-T4: `set_view`, how a guided trip is drawn (driving or overview), his for the trip; the route, its mode and its voice are not touched.
_raise("widgets", 105)  # V2-980-T6: his places — `learn here` from the trip's fresh or stopped beat, named by his road and numbered, with the way he was going; `tell`; his places ahead as their own items (on his side, never at the ends; whether one is told is his setting, `place_voice` (tell_place/quiet_place, by id or saved name, and its toggle on each saved place of the card; `beside.py` keeps roads.py under its 400; stopped, a beat every 30 s, a stop taken for 60 s, a lost state beat sent again); a refusal says why and saves no other point), said once about 3 km ahead by `announce` kind place; the screen beats when he stops and moves again.
_raise("widgets", 19)  # V2-980-T8: a row selector said as text resolves to the whole-number key the rows hold («1» → 1) unless a row holds that text; `where`, `ids`, exclusions and `select` read it once.
_raise("widgets", 26)  # V2-980-T13: `contract._bare_id`, a bare `id` read as the reference the act declares, the same one twice said once (one identity, two names: the read says `id`, the act its own key); +4 the dry door folds as the live one (`would_refuse`)
_raise("widgets", 13)  # V2-980 (agenda reds): the Google series' six refusals read through the pack (`say`), `recur.on_date` (no caller) gone
_raise("widgets", 8)  # V2-980-T8 archivos: the viewer is the store's (`preview`): `open_file` files it whichever door asked, `go_up` closes it first, every other library verb and `show_section` close it.
_raise("widgets", 25)  # V2-980-T8 review: the mail folder said by what is shown, an Inbox category by its key; the files viewer ends with its card, a new run, a file gone or a torrent move
_raise("widgets", 11)  # V2-980-T8 musica: a queue the player keeps read-only says what can be done instead, by the act the card declares (`_queue_refused`)
_raise("widgets", 15)  # V2-981-T3: a rebuilt widget of ours keeps the classes its old card declared (`bridge/before.CLASSES`); in any other, removing what is `his` is a removal
_raise("widgets", 1853)  # V2-981-T2: `widgets/_host`, the widget contract as tables, its gate, its page and its template — a declared new mechanism that replaces the validator, the generator's rules and each widget's own checks as widgets are rewritten
_raise("widgets", 362)  # V2-981-T4: a part of a contract widget leaves by the one door and he hears what became of it (`bridge/sends`): unknown, for some only, or not sent again; and his word ends one nobody ever knew about
_raise("widgets", 28)  # V2-981-T3: the fields of each act printed beside its name in the index of every turn (`takes`, checked by `brief._takes`)
_raise("widgets", 151)  # V2-981-T4: the outbox of the widget host (`widgets/_host/outbox`): each part written down before the network, one that may have left is `uncertain`, and only his order sends it again
_raise("widgets", 27)  # V2-981-T4: a mail that may have left is kept whole with its part, so that sending it again is the same bytes
_raise("widgets", 1035)  # V2-981-T3: the host of contract widgets — its rows, its doors with intents, the process its logic runs in, the wall around it and the document of its frame
_raise("widgets", 76)  # V2-981-T4: the files a contract widget holds (`widgets/_host/blobs`): whose each one is, its bytes checked when they leave, and gone when nothing names them
_raise("connectors", 65)  # V2-981-T4: a mail is written once and leaves as it was kept (`Mailbox.compose`, `Mailbox.send_kept`)
_raise("widgets", 928)  # V2-981-T3: the bridge (`widgets/_host/bridge`), a contract widget answering the doors of the present engine — its generated manifest, its clocks on the one scheduler, what it says by the one door of notices, its card, a row named with its accents; a declared new mechanism that goes away when the core reads `widget.json`; the old timer left with it (−146)
_raise("connectors", 30)  # V2-981-T4: whether a mail could come back from the bin is known before it goes (`Mailbox.can_come_back`), and the number it has when it does
_raise("connectors", 39)  # V2-981-T4: the connector says with a code why a mail did not leave (`smtp._not_sent`), and whether it is there to take an order (`takes_orders`)
_raise("connectors", 14)  # V2-981-T16: an order turned down before it is tried is told to him by one road, in every connector (`ingest.not_sent`)
_raise("connectors", 20)  # V2-981-T16: a file that is not the one he said yes to is told to him too, by the same road, at the door and at the connector (`ingest.file_changed`)
_raise("widgets", 30)  # V2-981-T4: the gate of contract widgets follows a door: one kept in a name or handed on is refused before the widget runs (`subset.kept_doors`)
_raise("widgets", 126)  # V2-981-T4: his word ends a mail nobody knows about — two acts of the host over the ones in doubt, in every widget that sends by a road (`widgets/_host/bridge/doubts.py`)
_raise("widgets", 337)  # V2-981-T4: what leaves a contract widget is what he was shown and said yes to, once, and one nobody knows about is sent again only when he was told it may arrive twice (`widgets/_host/bridge/asks.py`)
_raise("widgets", 53)  # V2-981-T16: the files of a message are tied when he is asked (`mensajeria/actions/send._with_its_files`), so that one that changes before it leaves is held; and a reply that is held names the person
_raise("connectors", 133)  # V2-981-T4: a mailbox is read by headers with the epoch its numbers are of (`folders.epoch`, `since`, `names`, `carries`), searched between days and in any script (`search.find_rows`), and says when it may hold something else
_raise("widgets", 449)  # V2-981-T4: a widget of the contract reads his mailbox and hears what changes in it (`_host/letters`, its rows and what is still to be told; `_host/bridge/mail`, its four reads and its three events)
_raise("connectors", 61)  # V2-981-T4: a mail goes from the inbox alone: only its number is expunged, its mark is taken back when it could not go, and he hears why
_raise("connectors", 90)  # V2-981-T4: a connector answers what a part of its own is (`email/road`): who it is for, how it is called, written and looked for
_raise("widgets", 5)  # V2-981-T4: whoever keeps the parts asks it by its road (`_host/bridge/sends.ROADS`), which each part says
_raise("connectors", 236)  # V2-981-T4: his mailbox changed by its places (`email/moves`): archived, binned, taken back or marked, each on its own, its end read from the mailbox when the line dies, and one that moved elsewhere found again
_raise("widgets", 413)  # V2-981-T4: archive, bin and mark by a widget of the contract (`_host/bridge/moves`): parts that reach nobody, asked only when the bin could not give one back, and taken back by the one `undo`
_raise("connectors", 167)  # V2-981-T4: a reply and a forward take who they go to, their thread and their files from the letter they are about (`email/answering`)
_raise("widgets", 32)  # V2-981-T4: they leave by the road of a new mail (`_host/bridge/sends`), which asks the mailbox before he is asked, and are named by whose letter it is and when it came
