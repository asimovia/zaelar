"""The ports: everything outside the package comes in through one of these seven, and only through them (§4).

Thread rule: no port may block the loop. Ports that do I/O are `async`; an adapter that is synchronous underneath
wraps itself in `asyncio.to_thread` — in the ADAPTER, never in this package. The manager times every port call and
emits `conv_run/port_slow` past `Config.port_budget_ms`.

`Store` is the ledger and the durable inbox in one (I1 and the one-row-per-operation reservation need ONE transaction for «dequeue + item + effect
reservation + spent handle»). It is synchronous on purpose: a local transaction, measured like the rest.
Workers are not a port: they come in as `worker.update` envelopes and go out as one more tool (`task.start`).
"""
from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Protocol

from conversation.types import EffectClass, Evidence

# ── the clock ────────────────────────────────────────────────────────────────────────────────────────────────────


class Clock(Protocol):
    def now_ms(self) -> int: ...                        # wall clock
    def mono_ms(self) -> int: ...                       # monotonic, for deadlines
    async def sleep_until(self, mono_ms: int) -> None: ...
    # optional: `zone(now_ms) -> (offset_min, name)`, the person's local time at that instant; without it, UTC


class Telemetry(Protocol):
    def emit(self, kind: str, label: str, payload: dict) -> None: ...   # never raises, never blocks


# ── the model ────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Turn:
    """One line of today as the model sees it. Ours is cut to what was heard; a `system` one is a line of what ended
    (a task, an act) or of what is folded, in its place by time."""
    role: str            # "user" | "agent" | "system"
    channel: str
    text: str
    ref: str = ""        # intervention id (theirs) or say id (ours)


@dataclass(frozen=True)
class Layer:
    """One layer of the prompt, in the order the model reads it. `stable`: sent byte for byte as the call before, so
    the provider's cache serves it; `role` is how a client sends it — `system` text, the conversation's `turns`, or
    `user` text."""
    name: str
    role: str
    stable: bool
    content: Any


@dataclass(frozen=True)
class PromptParts:
    """The prompt as named parts; `layers()` is the ONE order every client builds from (the model's messages, what an
    event shows of it) — never the fields one by one."""
    prefix: str                     # stable between turns (cache)
    state: str                      # the TAIL: NOW · OPEN · the host's blocks
    conversation: tuple[Turn, ...]  # TIMELINE: today, folded behind, literal ahead
    input: str                      # the batch, each entry with its id, channel and state
    steps: tuple = ()               # (ToolCall, result) pairs of this run, fed back to the next model call
    channel: str = ""               # the batch's: "voice" when it holds his voice, else "text" (the host sizes the reply)
    him: str = ""                   # HIM: who he is, as the host's snapshot keeps it (stable until it changes)

    alerted: bool = False           # the current input carries a coverage alert

    def layers(self) -> tuple[Layer, ...]:
        """From what never changes to what changes every turn: PREFIX · HIM · TIMELINE · TAIL · INPUT."""
        return tuple(x for x in (
            Layer("PREFIX", "system", True, self.prefix), Layer("HIM", "system", True, self.him),
            Layer("TIMELINE", "turns", True, self.conversation), Layer("TAIL", "system", False, self.state),
            Layer("INPUT", "user", False, self.input)) if x.content or x.role == "user")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    schema: dict = field(default_factory=dict)
    #: the event type the tool's act is, in the host's vocabulary — opaque here; the host derives `effect_class` from
    #: it (a tool with no act is a read only if all it declares is reading). Undeclared, the gateway refuses the tool:
    #: the one door out is never open by default.
    act: str = ""
    effect_class: EffectClass | None = None
    core: bool = False              # never filtered out (I7)
    about: str = ""                 # what it is FOR, in the host's words: the model reads it, the package never does
    act_class: str = ""             # Static declaration kept even if the call times out before a receipt.


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    args: dict


@dataclass(frozen=True)
class Command:
    """A structured order of the model: reply, no_reply, task.start/continue/answer/cancel. The host's adapter may
    attach `unclaimed_figures` (how many figures of the text carry no claim, counted over OUR output): a measure the
    `command` event carries, never read for a decision."""
    name: str
    args: dict


UNCLAIMED = "unclaimed_figures"


@dataclass(frozen=True)
class Done:
    usage: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Failed:
    reason: str
    whose: str = "provider"   # "provider" | "ours"


ModelEvent = TextDelta | ToolCall | Command | Done | Failed


#: the `model_id` that asks the port for its stand-in: a provider other than the one the account's runs use. A run
#: asks for it once, when its deadline passed before the model said anything (nothing to undo, nothing fired).
RELAY = "relay"


class Model(Protocol):
    def stream(self, prompt: PromptParts, tools: list[ToolSpec], *, run_id: str,
               model_id: str) -> AsyncIterator[ModelEvent]: ...


# ── tools ────────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ToolResult:
    status: str                         # "ok" | "rejected" | "failed" | "unknown"
    data: Any = None
    evidence: tuple[Evidence, ...] = ()
    receipt: dict | None = None


class Tools(Protocol):
    def catalog(self) -> list[ToolSpec]: ...            # the ONE list of tools
    async def call(self, name: str, args: dict, *, effect_id: str | None, idempotency_key: str | None,
                   deadline_mono_ms: int) -> ToolResult: ...

    #: the verdict of the act that reservation took out, read NOW where it lives (`met` · `unmet` · `unverifiable` …),
    #: or `RELIEVED` (a later order of his changed it); None: nothing to read. A line that waited re-reads its facts here
    def attest(self, effect_id: str) -> str | None: ...


class Tasks(Protocol):
    """The host's tasks, by id. A button that cancels one is handled here; the task's row and its writer are the
    host's. Without this port a `cancel_task` control has no handler and is refused when accepted.

    `order` is the row of an ORDER that outlived its run (V2-941 Q2): an act of it was held by his voice, so its
    batch went back to the inbox. `key` is its trigger (the same trigger is the same row); `state` is `held` (born,
    or back to waiting), `start` (its batch runs again), or its end — `done` · `failed` · `cancelled`, with `why`.
    Without this port the order still waits in the inbox and is done: the row is its state for him, never its life."""
    def cancel(self, account: str, task_id: str) -> bool: ...

    def order(self, account: str, key: str, state: str, *, words: str = "", env_ids: tuple = (),
              lives_ms: int = 0, why: str = "") -> None: ...


class Events(Protocol):
    """The host's door for an EVENT that entered the inbox (R-2): it carries out the route the host's router already
    decided — a row resumed, a reply stream, a notice, nothing — by the doors that already do them, and answers in one
    word what happened (`resumed` · `streamed` · `noticed` · `nothing` · …). The conversation's model is never called
    for an event; what he must hear of it is a line owed (`Owed`), said by the manager when it is free."""
    async def run(self, account: str, env: Any) -> str: ...


class Route(Protocol):
    """The host's doors that already decide whose his words are when something of his is OPEN — a process running or
    waiting on his answer (plan F2 §3), in their own order. `take` answers the line to say when one took them (""
    for a take with nothing to say), or None when nobody did and the model answers. With nothing open it costs nothing."""
    def remember(self, account: str, text: str) -> None: ...   # record only, without executing a shortcut
    async def take(self, account: str, text: str) -> str | None: ...

    #: its first stage, FlashBrain.Shortcut: his WHOLE utterance when it is, verbatim, a declared act the host may run
    #: now — the same `ToolCall` the model would make, run by the manager through the same gateway; None: the model's
    async def shortcut(self, account: str, text: str) -> "ToolCall | None": ...

    #: the task (`#n`) whose consent question he heard LAST and that still waits, his words begun after it ("" none):
    #: a run that answers him with neither an act nor a question is handed back once (V2-965, `order.QUESTION_OPEN`)
    def heard_open(self, account: str) -> str: ...


class Stops(Protocol):
    """The host's hands for a stop the MODEL ordered (plan v3.2 §3): what each scope stops beyond our voice — what is
    playing (`media`, `all`), his tasks (`all`, cancelled and resumable), the attention window. Local and immediate;
    it writes nothing outside and deletes nothing."""
    #: how many things it ended (0: nothing running in scope; voice alone is already quiet)
    async def stop(self, scope: str, endpoint: str | None) -> int: ...


class Prefs(Protocol):
    """The operator's standing preferences, read when a decision needs one — so a change applies to the next one, with
    no restart. The host reads its rules; without this port every preference is its default."""
    def __call__(self, key: str, default: Any) -> Any: ...


class Words(Protocol):
    """The host's fixed lines in the person's language, for the few facts the manager says itself, as they are (a
    figure it could not confirm). `near`: what the line answers (his words in the batch) — the host says it in THAT
    language when it can tell. An empty line means the host has none: the manager then says nothing."""
    def price(self, value: str, unit: str, near: str) -> str: ...
    def line(self, key: str, near: str = "") -> str: ...
    #: the line said while a voice answer works: `near` his words, `hint` the tool the model called first ("" none).
    #: The host chooses it (its catalog, its chooser); "" for none. It may block: the manager calls it in a thread.
    def cover(self, near: str, hint: str = "") -> str: ...
    #: a reply in its sentences (the host's marks of a sentence's end): a sentence can be taken out alone
    def sentences(self, text: str) -> list[str]: ...
    #: the line for a run that acted and lost its answer — or any automatic end of an order that acted: `acts` what
    #: landed (`act`, `args`, `data` with its `done`), worded from declared data only, never «say it again»; and what
    #: those acts do not cover is said too (`rest`: `not_done` — it did not reach its end; `let_go` — his stop let it go;
    #: "" — nothing about it: a finished line whose facts were re-read).
    #: "" for none. It may block: called in a thread.
    def acted(self, acts: list[dict], near: str = "", rest: str = "not_done", *, answer: str = "") -> str: ...


class Record(Protocol):
    """The host's record of the conversation («what did I tell you yesterday»): one pair per answered batch, handed
    over at least once (`ref` names the run, so a repeat can be told apart; `channel`, how his words came: `voice` or
    `typed`)."""
    def pair(self, account: str, said: str, answered: str, *, ref: str, channel: str = "voice") -> None: ...

    def discard(self, ref: str) -> None: ...      # run `ref`'s reply will never sound: give back what it declared (optional)


# ── memory (read only) ───────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Block:
    title: str
    text: str
    ref: str = ""


class Memory(Protocol):
    async def state_blocks(self, account: str, *, budget_tokens: int) -> list[Block]: ...
    #: HIM as read now — its text, and in `ref` the ids of the rows it carries; None: not read
    async def him(self, account: str, *, budget_tokens: int) -> Block | None: ...
    #: what ended since then — a task of his, an act of ours on his data — as [{at, text, key}]; None: not read
    async def ended(self, account: str, *, since_ms: int) -> list[dict] | None: ...
    #: what his own memory holds about `query` (the memory's one door): its lines, each with `relevance` and `line`
    async def recall(self, account: str, query: str, *, k: int, budget_ms: int | None = None,
                     lexical_only: bool = False, line_chars: int = 160, score_with: str = "") -> list[dict]: ...


# ── the mouth ────────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class SayOrder:
    say_id: str
    run_id: str
    request_id: str
    text: str
    channels: frozenset[str]          # {"voice", "text"}
    endpoint: str | None
    lang: str = ""
    notice_key: str | None = None     # this line says a line owed (`Owed`): its outcome goes back to that ledger
    origin: str = ""                  # where it came from (`says.origin`): a COVER answers nothing
    asks: str = ""
    ask_gen: str = ""                 # immutable generation of the question that supplied the text


@dataclass(frozen=True)
class OwedLine:
    """A line the engine owes the person, already worded for them (a worker's result, a contact's message, a
    reminder, the line that says a run failed), held for the voice by its own ledger."""
    key: str
    text: str
    task_id: str | None = None
    asks: str = ""                    # the ask_id of the question this line voices, if any: his yes/no is read against it


#: the title of the host's state block that shows the lines owed by voice (`Owed.arrived`), its `ref` their keys, one per
#: line: an answer of the model published with that block in view carried them — they are settled, never said again
ARRIVED = "ARRIVED"
#: the origin of the line said while a voice answer works: it answers nothing — never the line his next words, or his
#: yes to a question of ours, are read against
COVER = "cover"
#: what an act's receipt says (`says`) when its effect is something he HEARS — a song, a video started: the sound is
#: the answer. The reply of a run whose last act said so is written, never spoken: our voice does not talk over what
#: he asked to listen to
SOUND = "sound"
#: an act's re-read (`Tools.attest`) when a later order of his changed what it did: a line about it has nothing to say
RELIEVED = "relieved"
#: a receipt's `act_class`, stamped by the host from the act's owner: what the act does to an object — makes one,
#: changes one, takes one away. The package reads only these values, never an act's name; a receipt without one
#: changes nothing.
ACT_CLASS = "act_class"
ADD, EDIT, REMOVE = "add", "edit", "remove"
#: the classes of an act that leave nothing of his that lasts — a screen shown, a read, a setting of the moment, what
#: plays: TIMELINE draws such an act only when it was refused or is unknown. Any other class, or none, is drawn.
GO, READ, SET, CONTROL = "go", "read", "set", "control"
TRANSIENT = frozenset({GO, READ, SET, CONTROL})
#: the receipt's handle for the object the act made or touched — its #n, else its row, else its id — stamped by the
#: host from what the door's receipt returns; and, for a refusal, the door's code and the field it named
ACT_HANDLE, REFUSED, FIELD = "act_handle", "refused", "field"
#: the receipt fields the book keeps structured beside the verdict (`settle`): what TIMELINE draws an act from
RECEIPT_FIELDS = (ACT_CLASS, ACT_HANDLE, REFUSED, FIELD)


class Owed(Protocol):
    """What the engine owes the person lives in ITS ledger, never copied into the inbox: the manager asks for the next
    line held for the voice when it is free and nobody speaks, says it as it is (no model), and reports back. A claim
    has a deadline in that ledger: a line never said goes back to `owed`, and from there to its other ways (a push,
    the next screen). One consumer at a time."""
    def next(self, account: str) -> OwedLine | None: ...          # a line held for the voice, if any
    def arrived(self, account: str) -> list[OwedLine]: ...        # the lines held for the voice, none taken: the state
    def settle(self, key: str) -> None: ...                      # it sounded: spoken
    def release(self, key: str) -> None: ...                     # it did not: back to owed, for its other ways
    def owe(self, account: str, key: str, reason: str, *, voice: bool = True, what: str = "", acts: tuple = (),
            rest: str = "not_done") -> None: ...
    # the manager owes a line (a failure; `unknown`: an act whose outcome we do not know, `what` naming it): the host
    # words it in the person's language; `voice` False: on the screen only, never said. With `acts` (an automatic end
    # after acts landed, or a stop that let an order go), the line says what landed and what not (`Words.acted`, `what`
    # his words); a stop with nothing landed and `what` names the order it let go


class Mouth(Protocol):
    """Two verbs: say a line, stop our voice. Cutting our voice when the person talks over it is the voice process's
    own local rule, not an order of this package."""
    async def say(self, order: SayOrder) -> None: ...
    def stop(self, endpoint: str | None, *, reason: str) -> None: ...   # local and immediate


# Acks come back to the manager as signals (`mouth/say.py`): SayStarted, SayEnded (with what was heard and its source).


# ── the store: the ledger + the durable inbox, ONE writer per account ────────────────────────────────────────────


class StaleEpoch(RuntimeError):
    """The lease is not the account's current one: another writer took over. Nothing was written."""


class Conflict(RuntimeError):
    """A conditional write found another value than the one expected: someone else moved the row first."""


@dataclass(frozen=True)
class Lease:
    account: str
    owner: str
    epoch: int


class Tx(Protocol):
    """One transaction. Every write is idempotent by id; `cas` and `insert_unique` are the two atomic primitives the
    invariants are built on (a seal against a substitution; one effect per (mandate, trigger, operation)). A
    transaction inside another is refused at once, loudly: the inner one would be lost at the outer commit.

    `scan(table, states)` reads only the rows whose `state` is one of `states` — what is in course — so a reader that
    sweeps pays for what is live, not for the account's history. Nothing is moved or archived to keep a table small:
    what is done stays, and the host's hygiene deletes it by age."""

    def get(self, table: str, key: str) -> dict | None: ...
    def put(self, table: str, key: str, row: dict) -> None: ...
    def cas(self, table: str, key: str, field_name: str, expect: Any, new: dict) -> bool: ...
    def insert_unique(self, table: str, key: str, row: dict, unique: str) -> tuple[dict, bool]: ...
    def scan(self, table: str, states: tuple[str, ...] | None = None) -> list[tuple[str, dict]]: ...
    def next_seq(self, name: str) -> int: ...


class Snapshot(Protocol):
    def get(self, table: str, key: str) -> dict | None: ...
    def scan(self, table: str, states: tuple[str, ...] | None = None) -> list[tuple[str, dict]]: ...
    #: the newest n, newest first; with `kinds`, only rows of those kinds written since `since_ms`
    def recent(self, table: str, n: int, kinds: tuple = (), since_ms: int = 0) -> list[tuple[str, dict]]: ...


class Store(Protocol):
    def acquire(self, account: str, owner: str) -> Lease: ...           # a new epoch for this owner (fencing)
    def current(self, account: str) -> Lease | None: ...
    def tx(self, lease: Lease) -> AbstractContextManager[Tx]: ...      # raises StaleEpoch; checked again at commit
    def check(self, lease: Lease) -> None: ...                         # raises StaleEpoch; the last controllable point
    def snapshot(self, account: str) -> Snapshot: ...                  # every row: audits, recovery, tests
    #: what a run reads — by state and by the newest rows, each read bounded: its cost follows what is in course and
    #: the window of the conversation, never the account's history
    def view(self, account: str) -> Snapshot: ...
    def close(self) -> None: ...
