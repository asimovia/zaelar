"""The model's orders (§5.4). The manager's: `reply(text, claims, complete)`, `no_reply(reason, complete)`, and the four
stops (plan v3.2 §3) — `stop_voice`, `stop_media`, `stop_run`, `stop_all`, no parameters: the system actions that stop
things, chosen by the model from what he said; no word of his is read to choose one. The task orders
(`task.start`, `task.continue`, `task.answer`, `task.cancel`) are tools of the catalog like any other — the manager
does not know the workers. Anything else is refused and said, never guessed.

`complete` is the model's own reading of what it was given (v3.1 §1.6 quater): True — an answerable thought; False —
something seems to be missing. It only sets how long a spoken batch waits before it is published; anything but a
boolean is no field at all, and the fixed graces rule.

`later` is its reading of its OWN text (demo sandbox 2026-11-22, INIT): True — the text says something will be done that
this run neither did nor started («now I'll put the calendar events in»). Work is started only by its call, so
such a reply is refused once with the reason; a second one is never closed as an answer. `offers`, the same reading
of a text that OFFERS work and asks his yes: an offer is an act — its question parked on a row, said by the gate — so
such a reply is handed back once with the reason."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from conversation.manager.claims import Claim
from conversation.ports import Command


@dataclass(frozen=True)
class Reply:
    text: str
    claims: tuple[Claim, ...] = field(default_factory=tuple)
    complete: bool | None = None
    later: bool = False        # the model's reading: the text promises work this run neither did nor started
    offers: bool = False       # …or OFFERS work and asks his yes for it: an offer is the act's (`start_task` with `ask`)


@dataclass(frozen=True)
class NoReply:
    reason: str
    complete: bool | None = None
    not_his: bool = False      # the model's reading: these entries are not his (another voice), not «nothing to add»


class Scope(str, Enum):
    """What a stop stops: our voice · what is playing · the run in course (and our voice) · everything, his tasks too."""
    VOICE, MEDIA, RUN, ALL = "voice", "media", "run", "all"


@dataclass(frozen=True)
class Stop:
    scope: Scope


#: the stop orders, by name (`stop_<scope>`) → their scope
STOPS = {f"stop_{s.value}": s for s in Scope}
#: the scopes that silence our voice, and the ones that abandon the run in course (anything it would still say)
SILENCES = frozenset({Scope.VOICE, Scope.RUN, Scope.ALL})
ABANDONS = frozenset({Scope.RUN, Scope.ALL})


@dataclass(frozen=True)
class Unknown:
    name: str


def _complete(args: dict) -> bool | None:
    v = args.get("complete")
    return v if isinstance(v, bool) else None


def parse(cmd: Command) -> Reply | NoReply | Stop | Unknown:
    if cmd.name == "reply":
        claims = tuple(Claim.from_args(c) for c in cmd.args.get("claims") or ())
        return Reply(str(cmd.args.get("text", "")), claims, _complete(cmd.args), cmd.args.get("later") is True,
                     cmd.args.get("offers") is True)
    if cmd.name == "no_reply":
        return NoReply(str(cmd.args.get("reason", "")), _complete(cmd.args), cmd.args.get("not_his") is True)
    if cmd.name in STOPS:
        return Stop(STOPS[cmd.name])
    return Unknown(cmd.name)
