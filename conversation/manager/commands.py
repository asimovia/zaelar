"""Parse the manager's orders. Tasks use ordinary tools. Only stop commands select a scope.
A reply classifies its own speech independently of an unstarted promise (later), an offer
or the completeness of the user input. An invalid classification cannot attest an effect.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Literal, get_args

from conversation.manager.claims import Claim
from conversation.ports import Command
Work = Literal["conversation", "action", "mixed"]
WORK = get_args(Work)


@dataclass(frozen=True)
class Reply:
    text: str
    claims: tuple[Claim, ...] = field(default_factory=tuple)
    complete: bool | None = None
    later: bool = False        # the model's reading: the text promises work this run neither did nor started
    offers: bool = False       # …or OFFERS work and asks his yes for it: no work begins
    work: Work | None = "conversation"  # Action claims are spoken from this turn’s effects only.
    needs_input: bool = False            # the reply asks for a prerequisite, not a new offer


@dataclass(frozen=True)
class NoReply:
    reason: str
    complete: bool | None = None
    not_his: bool = False      # the model's reading: these entries are not his (another voice), not «nothing to add»


class Scope(str, Enum):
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
    return v if isinstance(v := args.get("complete"), bool) else None


def parse(cmd: Command) -> Reply | NoReply | Stop | Unknown:
    if cmd.name == "reply":
        claims = tuple(Claim.from_args(c) for c in cmd.args.get("claims") or ())
        return Reply(str(cmd.args.get("text", "")), claims, _complete(cmd.args), cmd.args.get("later") is True,
                     cmd.args.get("offers") is True, cmd.args.get("work") if cmd.args.get("work") in WORK else None,
                     cmd.args.get("needs_input") is True)
    if cmd.name == "no_reply":
        return NoReply(str(cmd.args.get("reason", "")), _complete(cmd.args), cmd.args.get("not_his") is True)
    if cmd.name in STOPS:
        return Stop(STOPS[cmd.name])
    return Unknown(cmd.name)
