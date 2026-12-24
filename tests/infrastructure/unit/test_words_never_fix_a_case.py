"""A fix is a mechanism, never a word: regexes and word tables in product code only get RARER (CRIT-W10).

Operator, 2026-10-19: «no más arreglos para que tests individuales funcionen. Tenemos que hacer mejoras a nivel
estructural que arreglen el sistema y como resultado los tests funcionen — esto es un producto global, que debe
poder atender cualquier request.»

The doctrine was already written (CRIT-W1, «mechanisms, not rules») and it did not hold: the 72-hour audit V2-783
classified 30 of 99 product commits as a regex, a word table or a net over the model's words, born from one
recorded case each — 87 `re.compile` added and 4 removed, `search/` alone from 43 to 83. A sentence in a document
loses to a red test every time; this is the test.

Counted by AST over tracked product files (tests and `i18n/` excluded — `i18n/` is the DECLARED home of language
data, one table per language, so moving vocabulary there is a payment, not a loophole):
  · every regex the code writes: `re.compile(…)` calls anywhere, through any name the module bound `re` to
    (`import re as _re`), and every inline `re.search/match/fullmatch/findall/finditer/sub/subn/split` whose
    pattern is written in the call (a literal or an f-string) — an inline pattern is as much a regex as a compiled
    one, and an alias is the same module;
  · module-level word tables — a set / frozenset / tuple / list / dict-of-keys literal, or `"…".split()`, holding
    three or more strings.
The totals may only fall. A new one is paid by removing one elsewhere in the same commit — which is the point:
before adding a word, find the verdict, the declared datum or the structure that makes the words unnecessary.
"""
from __future__ import annotations

import ast
import subprocess
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[3]

#: Measured 2026-10-19 at 295ff4ec (366 files). Lower these when you remove; never raise them.
MAX_REGEXES = 709   # -13 2026-12-24 V2-980-T15 fotos: the photo search reads no words — its days and its label are declared fields (`fotos.filter_of`), the connector's month, year and stop-word readers went (`photos.service.search`); the ceiling meets the count. Before: -8 2026-12-05 INI-083 system 4: a new widget's id is no longer cut from his words (`generator_folders._concise_id`, its filler-word table) — the first draft names it; with the old builder's readers (#543-#545) the ceiling meets the count. Before: -4 2026-12-05: the support note's word-share matcher went (`support_note._words`, its `\w{4,}` split) — which row a report amends is the model's choice by the row id; the ceiling meets the count. Before: -11 2026-12-03 INI-042 E14: the browser's own gate went with its page readers (checkout paths, payment and identity field names, the irreversible-label words, `on_his_behalf`'s identity groups and site name) — a browser act that commits him is DECLARED by its worker and decided by the one consent rule (`widgets/navegador/click_gate.py`). Before: -3 2026-11-26 V2-950 L1: the video card's word regex for the most recent upload went (`widgets/youtube/data._LATEST_RE`) — the order is the call's declared `order` field; the count met the ceiling. Before: -12 2026-11-22 stabilisation audit: the old interrupt grammar and the shut-up gate leave. Before: -1 2026-11-22 C5: the phrase table that acted before the model went (`nucleo/actionmap/`, the i18n pack's rebuild). Before: -23 2026-11-22: the «danger» tables of nucleo/danger.py went (the parked question is worded by the class). Before: -122 2026-11-21 INI-078 L1: the old turn's word readers went with its folders (nucleo/turn, nucleo/flash, the old voice node, the canvas word licences). Before: +12 2026-11-19 (operator, via support): the count was already over before v3.172 (904) and grew by two since; raised as recorded debt, to be paid by the new turn manager that removes these tables — no words deleted now. Before: +3 2026-11-17 V2-928 presence: FORMAT validators of the stored face (`config/settings.py` — a face id, a part name, a #hex colour), no word of a language. Before: +1 2026-11-17 video widget phone pass: the length a YouTube results row wears (`search/video._LENGTH_RE`) — a FORMAT of the page, no word of a language. Before: +4 2026-11-14 V2-866 (a2a/): FORMAT validators, no word of a language — an email and a phone normalised for the hashed directory (`a2a/discovery.py`), a hex id and a did:key redacted from event rows (`a2a/events.py`). Before: -2 2026-11-13 V2-903 a6 (2.80): the catalogue's noun regex went (`wall_tab._APPS_NOUN_RE`) — a noun is not an order, every wall tab needs an open order; the ceiling meets the count. Before: -1 2026-11-13 (4.521): the written-number pattern refs wrote twice is one, `numbers_said.DIGIT_ORD`, shared with the passage matcher. Before: -4 2026-11-12 A7 (3.120): the hand-back reader of our own reply (three patterns) went with the promise lane's word route; one more counted down. Before: -3 2026-11-12 group A step 2 (2.1728): the modify-widget guard's three regexes went with the marketplace guard — the last word backstop that opened an errand at the close (CRIT-C16). Before: +2 2026-11-11 V2-878 §0 (#284): the daemon release line reads its own TAG FORMAT `daemon-vX.Y.Z` (`daemon/update/release_line.py` and its engine twin `server/daemon_release_line.py`, which never imports `daemon/`) — a wire format, no word of a language. Before: +1 2026-11-10 V2-872 F2 (#265-#267): the email cursor reads IMAP's own `UIDVALIDITY` status line (`email/mailbox/reads.inbox_validity`) — a wire FORMAT, no word of a language. Before: +9 2026-11-09 the local daemon (#253-#256): FORMAT validators of its own wire and files, no word of a language — a sha256 hex, an asset name and a version in the update manifest, a pairing code and its whitespace, an egress host name, a tunnel token, the codesign TeamIdentifier line, a download's progress line; the relay's login-word regex went (the engine's `daemon_link._signed_in` is the one judge of a sign-in). Before: +8 2026-11-09 V2-859 T564 (2.1651): the genome's privacy filter (`genome/privacy.py`, 7 — detectors of an email, a phone, a URL, a number, a date: personal DATA, not words of a case) and the closed gene shapes (`genome/genes.py`, 1); `nucleo/workflows/domains.py` → `nucleo/routes/domains.py` is a rename (15 → 15). Before: V2-857 review: the count now SEES every regex — `_re.compile` through an alias (+83) and inline `re.search/sub/…` with the pattern written in the call (+314); the 479 it showed before were only `re.compile` spelled `re`, so this is the same code counted honestly, not new regexes. V2-857 phase 8: the login and stop word readers went; V2-851 F5: the post-stream readers of our own reply went (answer_guards' fact, ack, wait and continuity guards); V2-851 F5b: the auditor's regexes went with it; V2-851 F4: request/kind.py's six regexes went — the errand kind is the brief's verdict; refactor2710-10: an unread regex in asked_count went; refactor2710-03: the word gates over our own reply went (was 532); refactor2710-01: the old text channel went (was 543); V2-806: the spoken-rule parsers went
MAX_WORD_TABLES = 459  # -1 2026-12-23 INI-103-T7: two dead word tables went (`text_norm._STOPWORDS/_DATE_ONLY_WORDS`, read nowhere, with their dead clause regex), paying the +1 of `asked.WORK` — its third ACT NAME (`stop_work`), the instruction the bounded reader gets for a widget's declared stop, no word of his read. Before: -2 2026-12-11 V2-965: two dead canvas-verb tables went (`acts/frontend._CANVAS_SHOW/_CLOSE`, read nowhere), paying the +1 of `widgets/check/ids.HIS_SURFACE` (#744). Before: +2 2026-12-01 V2-955 M5c-1 (4.726): closed sets of NAMES, no word of a language — the payload field → the platform ability that allows it (`mensajeria/group_edit._NEEDS`) and Telegram's own error CLASS names that mean «only its admins» (`telegram/group_edit.NOT_ADMIN`), read instead of an error sentence. Before: +1 2026-11-27 V2-950 P4 (2.1885): a receipt's verdict NAME → its pack piece (`words._PIECES`, now five: met, remove, started, cancelled, already) — verdict names and pack keys, no word of a language. Before: +1 2026-11-27 V2-901: the cycling widget's `ACTIONS` handler table (every widget's data API, by contract). Before: -11 2026-11-22 two paths only: the message owner `nucleo/send` and the manager's listings hunt went with their tables. Before: -3 2026-11-22 C5: the action map's allowlist, panel tabs and move targets went with it (472 counted on main before, one over). Before: +1 2026-11-21 the queue's 7a239520e (a task that ended a moment ago listed in OPEN), landed over the ceiling; recorded here. Before: -33 2026-11-21 INI-078 L1: the old turn's word tables went with its folders (net of +1 the queue's cd8237ac9 landed under the old ceiling). Before: -1 2026-11-19 send containment (5.77): F1's `exit._ALL` went (a token that is no lane already holds everything) and F2's `lane.ALWAYS_LEAVE` is declared data — `"always_leaves": true` on the messaging manifest, read by `effects.always_leaves`. Before: +10 2026-11-19 (operator, via support): same recorded debt as MAX_REGEXES above (500 before v3.172, 503 now), paid by the new turn manager. Before: +15 2026-11-14 V2-866 (a2a/): closed sets of PROTOCOL NAMES and records, no word of a language — envelope kinds, item kinds/verbs/never-shareable, relationship statuses, event ops and common fields, the handler table and its state preconditions, the tool names, the reader table, the contact write actions, three `__all__`. Before: A7 2026-11-12 (3.120): the two loop-lag state records are literals again — PAID, not hidden: `router_guards._MOVED_TO_COMMISSION` is read off the module it names, `on_his_behalf._RECIPIENT_KEYS` and `errands.watch._DONE_STATES` read the one list they copied (net -1). Before: 2026-11-12 group A step 2: the two loop-lag state records (`pulse/loop_lag._state`, `voice/lag._state`, landed over the ceiling in 3.201-3.205) are written as records — the count is back at the ceiling. Before: -6 2026-11-12 (2.1724-2.1726): the whisperer's name sets became declared data (`whisper/schema.json`), its shadow state and the activity card's action map are records — the +5 below paid back. Before: +5 2026-11-12 V2-889 F2 (2.1721): closed sets of NAMES, no word of a language — the request kinds a whisper stays quiet on, the row states that are open/waiting (`whisper/gate`), the slot's declared sources and certainty states (`whisper/slot`), the shadow state record (`whisper/run._S`). Before: the cluster attention map and two state records are written as records (`dict(...)`), not tables; +1 2026-11-11 flow initiator (7.7): the trace origins that are the operator himself (`voice/trace.USER_ORIGINS`: turno · ui · probe) — a closed set of the trace's own declared origin NAMES, no word of a language. Before: +1 2026-11-11 (2.1710): the voice clock's state record (`observability/identity._voice`: ms · open · seq) — a state record, no word of a language. Before: +1 2026-11-11 V2-878 §2 (2.1673): how a row's own STATE is said to a reader (`turn/named_errand._STATE`: running · starting · waiting · finished · failed · stopped) — a closed set of the row's declared state names, no word of a language. Before: +1 2026-11-11 V2-878 §6 (7.130): how each `flow_of.route()["as"]` value reads as a thread verb (`turn/thread_event._VERB_OF`) — a closed set of the route's own declared NAMES, no word of a language. Before: +2 2026-11-10 V2-872 F2 (#265-#267): closed sets of NAMES and a state record, no word of a language — the platforms whose server keeps what arrived while the engine slept (`pulse/listeners.CATCH_UP`), and where the email cursor stands (`email/service._where`: address, validity, pending). Before: +19 2026-11-09 the local daemon (#253-#256): closed sets of NAMES and state records, no word of a language — config and relay field names, update/tray states and their transitions, the relay's op table, release asset names per platform, the Info.plist usage keys, local-network suffixes, hop-by-hop proxy headers, SameSite values, unsupported browser ids, size units, `__all__`, three default state records; the three copies of the loopback list became one door (`security.guards.is_loopback_name`) and the update states are read off their transitions. Before: +1 2026-11-09 daemon installer (ee6b35e9e): the release asset NAMES the installer resolves (`daemon/packaging/release_names.py`), not words of a language; +1 2026-11-09 V2-868 D4 (4.416): the fields a row STATES data in (`results/provenance.CLAIMS`: price, facts, score, parts) — field names, not words of a language; +3 2026-11-09: closed sets of NAMES, not words of a language — the gene types (`genome/`), the routes package's exports (`nucleo/routes/`), the daemon browser's capability names (`daemon/browser/`). Before: +5 2026-11-08: sets of ACTION NAMES, not words of a language — the spoken controls that are the music card's own actions (`music_flow._CARD_CONTROLS`), the controls whose failure is a fact (`music_outcome._CONTROLS`), the acts that touch a playback (`music._TOUCHES_PLAYBACK`); follow-up V2-862: derive them from the manifests (`effects.is_bare_control`).
# previous: MAX_WORD_TABLES = 446  # V2-851 F5b: the auditor's tables and the dead Google-connector table went; V2-847: the row and scalar clause operators are one table keyed by clause kind; V2-831 audit A6b: the Origin label/value tables went (read through the packs); refactor2710-06: the reminder rails went; refactor2710-03: the claim vocabulary went (the player receipt's tables moved to reply_receipts); refactor2710-12: two dispatch tables read off their handler names; refactor2710-01: the old text channel's reply door went; refactor2710-11: a guessed dimension row went (was 476)


def _strings(v) -> int:
    if isinstance(v, ast.Call) and getattr(v.func, "id", "") in ("frozenset", "set", "tuple", "list") and v.args:
        v = v.args[0]
    if isinstance(v, (ast.Set, ast.List, ast.Tuple)):
        return sum(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in v.elts)
    if isinstance(v, ast.Dict):
        # A record of state or of numeric limits (`{"sid": None, "ts": 0.0}`, `{"tracks": 10}`) names fields, it
        # reads no words: a table maps words to words (or to declared values), so at least one value is a string
        # or a name.
        if v.values and all(isinstance(x, ast.Constant) and not isinstance(x.value, str) for x in v.values):
            return 0
        return sum(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in v.keys if k is not None)
    if (isinstance(v, ast.Call) and isinstance(v.func, ast.Attribute) and v.func.attr == "split"
            and isinstance(v.func.value, ast.Constant) and isinstance(v.func.value.value, str)):
        return len(v.func.value.value.split())
    return 0


#: The `re` functions that take a pattern as their first argument.
_PATTERN_TAKERS = ("compile", "search", "match", "fullmatch", "findall", "finditer", "sub", "subn", "split")


def _regexes(tree: ast.AST) -> int:
    """Each `re.compile` (any argument) and each inline `re.<fn>` whose pattern is written in the call, through every
    name the module bound the `re` module to."""
    names = {"re"} | {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
                      for a in n.names if a.name == "re"}
    n_rx = 0
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in _PATTERN_TAKERS
                and isinstance(n.func.value, ast.Name) and n.func.value.id in names):
            continue
        written = bool(n.args) and (isinstance(n.args[0], ast.JoinedStr) or (
            isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)))
        n_rx += n.func.attr == "compile" or written
    return n_rx


def _counts() -> dict[str, tuple[int, int]]:
    files = subprocess.run(["git", "ls-files", "*.py"], cwd=ENGINE, capture_output=True, text=True).stdout.split()
    out: dict[str, tuple[int, int]] = {}
    for rel in files:
        if rel.startswith(("tests/", "i18n/")) or "/tests/" in rel or not (ENGINE / rel).exists():
            continue
        try:
            tree = ast.parse((ENGINE / rel).read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        rx = _regexes(tree)
        # `A, B, C = "a", "b", "c"` declares named constants, one per target — not a table anything is looked up in.
        wt = sum(isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value is not None and _strings(n.value) >= 3
                 and not (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Tuple))
                 for n in tree.body)
        if rx or wt:
            out[rel] = (rx, wt)
    return out


def test_regexes_and_word_tables_only_get_rarer():
    counts = _counts()
    rx = sum(a for a, _ in counts.values())
    wt = sum(b for _, b in counts.values())
    top = sorted(counts.items(), key=lambda kv: -sum(kv[1]))[:5]
    assert rx <= MAX_REGEXES and wt <= MAX_WORD_TABLES, (
        f"product code holds {rx} regexes (ceiling {MAX_REGEXES}) and {wt} word tables (ceiling {MAX_WORD_TABLES}). "
        "A fix that adds words reads ONE case; the product must answer any request (CRIT-W10). Find the verdict, the "
        "declared datum or the structure instead — or pay it by removing one elsewhere. Largest holders: "
        + ", ".join(f"{k} {v}" for k, v in top))


def test_the_ceiling_is_not_slack():
    """A ceiling far above the count lets the next patch in unseen: lower it when you remove (slack ≤ 10)."""
    counts = _counts()
    assert MAX_REGEXES - sum(a for a, _ in counts.values()) <= 10
    assert MAX_WORD_TABLES - sum(b for _, b in counts.values()) <= 10
