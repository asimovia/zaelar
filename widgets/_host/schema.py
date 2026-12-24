"""The widget contract: `contract.json`, the one place where its keys, types, verbs and limits are written, and its forms.

The gate (`check`), the creators' page (`page`) and the loader read these names; none keeps its own copy. A key that is not
in the file is an error: a minor adds one, with the first widget that needs it. What a reader has to compute, the
grammar of a type or of a name, is a function here.
"""
from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("contract.json").read_text(encoding="utf-8"))


def _pairs(table: dict, *keys: str) -> dict:
    """`{name: {…}}` → `{name: (one value for each key)}`, in the order of the file, which is the order of the page."""
    return {name: tuple(entry[k] for k in keys) for name, entry in table.items()}


def _keys(name: str) -> dict:
    return _pairs(DATA["keys"][name], "required", "is")


MAJOR, MINOR = DATA["contract"]["major"], DATA["contract"]["minor"]
STATUS = DATA["contract"]["status"]     # "rc" until the two pilot widgets run unchanged on both hosts
FOLDER = _pairs(DATA["folder"], "required", "is")

TOP, ACT, FIELD, STATE = _keys("widget"), _keys("act"), _keys("field"), _keys("state")
COLLECTION, SETTING, SCREEN = _keys("collection"), _keys("setting"), _keys("screen")
OFFERS, TIME, KEPT = _keys("offers"), _keys("time"), _keys("data")
I18N, I18N_ACT, PHRASE, REPLY = _keys("i18n"), _keys("i18n_act"), _keys("phrase"), _keys("reply")

TYPES = _pairs(DATA["types"], "written", "is")
PLAIN = DATA["plain_types"]             # the types written with their name alone
EFFECTS = DATA["effects"]
LATER = DATA["later"]                   # named by the contract, opened by a minor with the first widget that needs it
DONE = _pairs(DATA["done"], "effect", "values", "is")
DONE_ROWS = DONE["rows.<collection>"][1]
SIZES = DATA["sizes"]                   # by the width of its rectangle: [from, to)
ROW_KEYS = DATA["row_keys"]             # the host's, in every row: no field takes these names
HOST_COLLECTIONS = _pairs(DATA["host_collections"], "is", "fields")
VERBS = DATA["verbs"]                   # the host fixes their meaning; any other act is named `verb_object`
ENDS_WORK, ACTIVE = DATA["ends_work"], DATA["active"]       # those verbs need that field of `state`
ACT_NAME_MAX = DATA["act_name_max"]     # measured with the present judge of his words; the inner id counts too
HANDLERS = _pairs(DATA["handlers"], "takes", "when")
EVENTS = DATA["events"]                 # type → what it carries beside `type`
USES = _pairs(DATA["uses"], "options", "gives")
FLOORS = _pairs(DATA["floors"], "value", "says")            # what a widget may rely on
LIMITS = _pairs(DATA["limits"], "value", "says")            # what the host may tighten, warned for one minor
WORDS = DATA["longest"]                 # the longest sentence of each kind in `i18n`
CLAIMS = DATA["claims"]
RULES = DATA["rules"]                   # the gate's, one code each; a code is never used again

AUTHOR_OURS = "zaelar"
LANGS_OURS = ("en", "es")
PLURAL = ("one", "other")               # a sentence may be `{one, other}`: the fact `n` chooses
GONE = "gone"                           # alone in an act that no longer exists: the key of its reason
MIGRATIONS = "MIGRATIONS"

# ── names and numbers ────────────────────────────────────────────────────────────────────────────────────────────

NAME = re.compile(r"[a-z][a-z0-9_]{1,31}")
_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def _whole(text: str) -> bool:
    """A whole number as it is written: digits, and no zero before others."""
    return bool(text) and text.isascii() and text.isdigit() and (text == "0" or text[0] != "0")


def is_name(text: object) -> bool:
    return isinstance(text, str) and bool(NAME.fullmatch(text))


def is_widget_id(text: object) -> bool:
    return isinstance(text, str) and text.count(".") == 1 and all(map(is_name, text.split(".")))


def is_version(text: object, parts: int = 3) -> bool:
    return isinstance(text, str) and text.count(".") == parts - 1 and all(map(_whole, text.split(".")))


def is_act_name(text: str) -> bool:
    """`verb_object`: small letters and digits, two words or more, the first without digits."""
    words = text.split("_")
    return len(words) > 1 and words[0].isalpha() and all(w.isascii() and w.isalnum() and w == w.lower() for w in words)


def is_host_name(text: str) -> bool:
    """A public name such as `api.example.com`: no address of numbers, no port, no path."""
    labels = text.split(".")
    return (4 <= len(text) <= 253 and len(labels) > 1 and text.isascii() and text == text.lower()
            and labels[-1].isalpha() and len(labels[-1]) > 1
            and all(x.replace("-", "").isalnum() and x[0] != "-" and x[-1] != "-" for x in labels))


def seconds(text: object) -> int | None:
    """`"15m"` → 900. `None` when it is not a number from 1 and one of `s`, `m`, `h`, `d`."""
    if not isinstance(text, str) or text[-1:] not in _SECONDS or not text[:-1] or not _whole(text[:-1]):
        return None
    return int(text[:-1]) * _SECONDS[text[-1]] or None


def is_offset(text: str) -> bool:
    """In a phrase a time may be an offset from now: `+420s`, `-10m`."""
    return text[:1] in ("+", "-") and seconds(text[1:]) is not None


# ── types ────────────────────────────────────────────────────────────────────────────────────────────────────────


class BadType(ValueError):
    """The type is not written in the grammar."""


@dataclass(frozen=True)
class Type:
    name: str
    optional: bool = False
    size: int = 0                       # text and list: the maximum
    low: int = 0                        # int
    high: int = 0
    words: tuple[str, ...] = ()         # enum
    widget: str = ""                    # id: the other widget, "" for its own
    collection: str = ""                # id
    item: "Type | None" = None          # list


def type_of(field: object) -> Type:
    """The type of a field as a manifest writes it: alone, or beside what else is said of the field."""
    return parse_type(field["type"] if isinstance(field, dict) else field)


def parse_type(text: object) -> Type:
    """`"text:40?"` → `Type`. Raises `BadType` with what was expected."""
    if not isinstance(text, str) or not text:
        raise BadType("a type is a string")
    optional = text.endswith("?")
    body = text[:-1] if optional else text
    name, _, rest = body.partition(":")
    if name in PLAIN and not rest and ":" not in body:
        return Type(name, optional)
    if name == "text" and rest != "0" and _whole(rest):
        return Type(name, optional, size=int(rest))
    if name == "int":
        low, dots, high = rest.partition("..")
        if dots and _whole(low.removeprefix("-")) and _whole(high.removeprefix("-")) and int(low) <= int(high):
            return Type(name, optional, low=int(low), high=int(high))
    if name == "enum":
        words = tuple(rest.split("|"))
        if len(words) > 1 and len(set(words)) == len(words) and all(map(is_name, words)):
            return Type(name, optional, words=words)
    if name == "id":
        widget, slash, coll = rest.rpartition("/")
        if is_name(coll) and (is_widget_id(widget) if slash else True):
            return Type(name, optional, widget=widget, collection=coll)
    if name == "list":
        inner, _, size = rest.rpartition(":")
        if size != "0" and _whole(size) and inner and not inner.startswith("list") and not inner.endswith("?"):
            return Type(name, optional, size=int(size), item=parse_type(inner))
    if name in TYPES:
        raise BadType(f"`{text}` is written `{TYPES[name][0]}`")
    raise BadType(f"no type `{name}`; the types are {', '.join(TYPES)}")


def _day(value: str) -> bool:
    parts = value.split("-")
    if [len(p) for p in parts] != [4, 2, 2] or not all(p.isascii() and p.isdigit() for p in parts):
        return False
    year, month, day = map(int, parts)
    return year > 0 and 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1]


def fits(kind: Type, value: object) -> bool:
    """Is this value one of that type? `None` fits only an optional one. A bool is never a number."""
    if value is None:
        return kind.optional
    whole = isinstance(value, int) and not isinstance(value, bool)
    if kind.name in ("text", "id", "blob", "date", "enum") and not isinstance(value, str):
        return False
    if kind.name == "text":
        return len(value) <= kind.size
    if kind.name == "int":
        return whole and kind.low <= value <= kind.high
    if kind.name == "number":
        return whole or (isinstance(value, float) and value == value and abs(value) != float("inf"))
    if kind.name == "bool":
        return isinstance(value, bool)
    if kind.name == "enum":
        return value in kind.words
    if kind.name in ("time", "duration"):
        return whole and value >= 0
    if kind.name == "date":
        return _day(value)
    if kind.name == "list":
        return isinstance(value, list) and len(value) <= kind.size and all(fits(kind.item, v) for v in value)
    return bool(value)                  # id, blob: opaque, never empty
