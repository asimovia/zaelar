"""The worker's METHOD: the playbook's nine checkpoints, in the session's language (V2-851 §6, F3).

Not code: the method given with the brief. Which playbook a task follows is read from facts the engine already has —
the errand's surface, its mandate — never from words of the request (a table of verbs is not a
router, V2-750). The row's `playbook` column records the name, so «how is it going» and the battery read it back.

  · `which(...)` — `document` (its surface is a document), `message` (it runs under a mandate that names channels),
    else `errand` (there are no lists: several things asked at once are several tasks); `widget` when the task is
    born as `kind: code` naming a widget — building or changing one, its end state declared here (`declared_end`);
    `meeting`/`booking` (a conversation that ends on his agenda) only the worker names; the name rides the send
    (`exit_gate`) and the errand born from it inherits it (V2-859 T562: one notion of playbook, no word table);
  · `done_when(name)` — the end state, stated up front;
  · `block(name, done_when)` — the nine checkpoints.

Rules are DATA in the brief (`rules_bridge.brief_block`); the door is their only authoritative reader.
"""
from __future__ import annotations

from nucleo.workers.prompts.catalog import words as _words   # the `worker_brief.*` pack reader, one copy

ERRAND, DOCUMENT, MESSAGE = "errand", "document", "message"
MEETING, BOOKING = "meeting", "booking"
WIDGET = "widget"                        # building or changing a widget: a draft, one check, one door (`widgets/install`)
SCHEDULED_RUN = "scheduled_run"          # one fire of a `goal` timed row (INI-090 S1 F2): do it once, tell him, stop
ENGINE_NAMED = (WIDGET, SCHEDULED_RUN)   # named and ended by the engine: no playbook to pick
WITH_A_PARTY = (MEETING, BOOKING)        # they go on as an errand with the other person (`nucleo/errands`)
#: The checkpoint loop's bound (§6): a third failure at the same checkpoint → `ask` or end with the reason.
ATTEMPTS = 2


def _note(what: str, e: Exception) -> None:
    from loguru import logger
    logger.debug(f"playbook: {what} unread ({type(e).__name__}: {e})")


def builds_widget(kind: str, context: dict | None) -> bool:
    """Does this task BUILD a widget? A datum of its birth (`kind: code` with a widget's surface or the widget it
    names), never its words."""
    from nucleo import surfaces
    ctx = context or {}
    return (kind or "") == "code" and bool(ctx.get("widget") or str(ctx.get("surface") or "") == surfaces.WIDGET)


def widget_of(context: dict | None) -> str:
    """The id of the widget a build task builds, or '' while a new one has none: its first draft names it."""
    return str((context or {}).get("widget") or "").strip().lower()


def declared_end(kind: str, context: dict | None) -> dict:
    """The end state a playbook DECLARES itself, or {}: a widget build ends when every acceptance criterion the
    widget carries is met (`widgets/acceptance.done_when`) — never a condition read from the request's words."""
    if not builds_widget(kind, context):
        return {}
    from widgets import acceptance
    return acceptance.done_when(widget_of(context))      # a new one's id comes with its first draft, and its end with it


def which(*, surface: str = "", mandate: dict | None = None, request: str = "", declared: str = "",
          kind: str = "", context: dict | None = None) -> str:
    """The playbook a task follows, from what the engine already decided about it. One the escalation already DECLARED
    (an answered send names `message`, V2-851 F2e) wins over every inference below."""
    if declared in NAMES or declared == SCHEDULED_RUN:
        return declared
    if builds_widget(kind, context):
        return WIDGET
    try:
        from nucleo import surfaces as _surfaces
        if _surfaces.opens_doc(surface or ""):
            return DOCUMENT
    except Exception as e:  # noqa: BLE001
        _note("surface", e)
    if (mandate or {}).get("channels"):
        return MESSAGE
    return ERRAND


def done_when(name: str) -> str:
    """The end state the worker states at checkpoint 1 (the research brief, when there is one, adds its funnel)."""
    return str(_words(f"done_when.{name}") or _words(f"done_when.{ERRAND}") or "")


NAMES = (ERRAND, DOCUMENT, MESSAGE, MEETING, BOOKING)      # the ones a worker may name; `widget` only the engine does

#: The card each playbook's end state is READ on (the deliverable its work fills): the sheet for a hunt or a list, the
#: document, the outbox. Declared once; the brief tells the worker what that card declares, from its manifest.
DELIVERABLE = {ERRAND: "results", DOCUMENT: "documento", MESSAGE: "mensajeria",
               MEETING: "agenda", BOOKING: "agenda"}


def results_contract(brief: dict | None) -> bool:
    """Does this errand owe a RESULTS SHEET (V2-868 D3)? Only when its research brief declares a deliverable on it.

    Measured on the operator's console: «track my parcel by talking to the seller's bot every day» had no research
    brief (the spec said it ends in nothing a card can attest), yet the playbook named the results card as the place its
    end state is read, so the worker declared `results.items` as its goal, landed on a sign-in and wrote ONE item made
    of its own status («login pending», a daily hour) and a recalled price. A status became a result. The card an
    errand fills is the brief's declared deliverable: the composer's «not a research» owes none; a brief still on its
    way (None) keeps the contract, as before."""
    if brief is None:
        return True            # no brief YET (composing in parallel, or the composer down): the contract stands
    if not isinstance(brief, dict) or not brief.get("goal"):
        return False           # the composer answered «not a research» (`brief_store.not_research`)
    widget = str((brief.get("deliverable") or {}).get("widget") or "results").strip().lower()
    return widget == DELIVERABLE[ERRAND]


def goal_grammar(name: str, *, card: str | None = None) -> str:
    """Checkpoint 1's grammar line: the shape a row's end state takes and what this playbook's card declares.
    Measured 2026-11-06 (eleven errands, both languages): the brief showed only the prose «DONE WHEN» and every first
    `report goal` was prose, refused at the door — one round trip and a late checkpoint 1 per errand. '' with no pack."""
    tpl = str(_words("goal_grammar") or "")
    if not tpl:
        return ""
    try:
        from nucleo.circuit import spec_declares as _sd
        card = DELIVERABLE.get(name, "") if card is None else card
        declares = _sd.said_of(card) if card else ""
        return tpl.format(shape=_sd.SHAPE, declares=declares).replace(" .", ".")
    except Exception as e:  # noqa: BLE001
        _note("goal_grammar", e)
        return ""


def catalogue(suggested: str, *, with_a_party: bool = True) -> str:
    """The playbooks the worker chooses among (V2-852 T19b — the WORKER picks; the engine's `which` only suggests):
    one line each, the end state its own (`done_when.<name>`), plus how checkpoint 1 is closed. '' with no pack.
    `with_a_party=False`: a worker sent to do it ON a website talks to no one, so no `meeting`/`booking` (and its
    brief is the one nearest the C11 ceiling — +332 chars put it over, 2026-11-07)."""
    intro = str(_words("playbooks_intro") or "")
    names = NAMES if with_a_party else tuple(n for n in NAMES if n not in WITH_A_PARTY)
    lines = [f"  · {n} — {done_when(n)}" for n in names if done_when(n)]
    if not intro or not lines:
        return ""
    return "\n".join([intro.format(name=suggested), *lines, str(_words("playbooks_checkpoint") or "")]).rstrip()


def chosen(rec, name: str) -> str:
    """The worker closes checkpoint 1's first half: it names the playbook this task is. '' when taken, else why not."""
    name = str(name or "").strip().lower()
    if name not in NAMES:
        return f"unknown playbook «{name}» — one of: {', '.join(NAMES)}"
    try:
        rec.playbook_chosen = name
    except Exception as e:  # noqa: BLE001
        _note("chosen", e)
    record(rec, name)
    return ""


def checkpoint_one(rec) -> str:
    """'' when checkpoint 1 is closed for an act that LEAVES the machine, else what the worker must do first: the
    playbook it chose, and — for a `message` — a readable end state on the row (the harness judges the send by it)."""
    name = str(getattr(rec, "playbook_chosen", "") or "") or _durable(rec)[0]
    if not name:
        return ("checkpoint 1 is not closed: name the playbook this task is (`python -m nucleo.cli.report playbook "
                "<name>`) and record your goal (`report goal`) before anything leaves the machine")
    if name == MESSAGE and not (dict(getattr(rec, "done_when", None) or {}) or _durable(rec)[1]):
        return ("checkpoint 1 is not closed: a message's end state goes on the row first (`report goal` — the "
                "message to that person appears as sent on its widget)")
    return ""


def _durable(rec) -> tuple[str, dict]:
    """(playbook, end state) as the TASK keeps them — its row and its spec — never only the process's memory: his
    yes can reach a record whose worker already ended (2026-11-05: the send he confirmed was refused as «checkpoint 1
    is not closed» although the row and its spec held both). ("", {}) when unreadable."""
    try:
        from nucleo.circuit import ledger, spec
        uid = str(getattr(rec, "uid", "") or "") or ledger.task_uid(getattr(rec, "task_id", ""))
        row = ledger.store().task_get(uid) or {}
        e = spec.of_task(str(getattr(rec, "task_id", "") or "")) or {}
        return str(row.get("playbook") or ""), dict(e.get("done_when") or {})
    except Exception as e:  # noqa: BLE001
        _note("durable", e)
        return "", {}


def block(name: str, end_state: str, *, with_a_party: bool = True, results: bool = True,
          task_context: dict | None = None) -> str:
    """The method block for a playbook, or '' when the language pack has none. `results=False` (V2-868 D3): the errand
    owes no results sheet (`results_contract`), so checkpoint 1 is not told that its end state is read on one."""
    tpl = str(_words("playbook") or "")
    if not tpl:
        return ""
    # All trusted routes share checkpoint six. A reopened task can already carry it in its note.
    review = _words("confirm_step") if name in NAMES and not (task_context or {}).get("confirm_step_in_note") else ""
    out = tpl.format(name=name, attempts=ATTEMPTS, done_when=end_state, review=f" {review}" if review else "")
    ctx = task_context or {}
    if not ctx.get("first_act") and (ctx.get("errand_class") or {}).get("choice") == "sends_for_him":
        out = _words("content_review") + "\n" + out
    if name in ENGINE_NAMED:  # named and ended by the engine: what its checkpoints mean, no playbook to pick, no goal
        return out + "\n" + str(_words(f"playbook_{name}") or "")
    if cat := catalogue(name, with_a_party=with_a_party):
        out += "\n" + cat
    owes_sheet = results or DELIVERABLE.get(name) != DELIVERABLE[ERRAND]
    if grammar := (goal_grammar(name) if owes_sheet else goal_grammar(name, card="")):
        out += "\n" + grammar
    return out


def record(rec, name: str) -> None:
    """Write the playbook on the task's durable row (the `playbook` column). Never raises."""
    try:
        from nucleo.circuit import ledger
        _ts = ledger.store()                      # the task store through its one importer (memory boundary)
        uid = str(getattr(rec, "uid", "") or "") or ledger.task_uid(getattr(rec, "task_id", ""))
        before = _ts.task_get(uid) if uid else None
        if before:
            from nucleo import queue              # a task of the queue: a signal of its owner
            if not queue.wrote(uid, "progress", playbook=name):
                _ts.task_patch(uid, playbook=name)
            from nucleo.circuit import progress   # where in its playbook the task is, on the timeline
            progress.changed(uid, "playbook", before)
    except Exception as e:  # noqa: BLE001 — a row without its playbook is the row it was
        _note("record", e)


def continues_as(rec, wid: str, act: str) -> str:
    """The playbook a send CONTINUES as (`meeting`/`booking`, the name the task gave) when the act declares a
    follow-through (`objective`); the errand born from it inherits that, never its words (V2-859 T562). '' else."""
    from widgets import contract as _contract
    try:
        name = str(getattr(rec, "playbook_chosen", "") or "") or _durable(rec)[0]
        return name if name in WITH_A_PARTY and "objective" in _contract._declared(wid, act) else ""
    except Exception as e:  # noqa: BLE001 — an unstamped send opens what it opened before: nothing new
        _note("the playbook a send continues as", e)
        return ""
