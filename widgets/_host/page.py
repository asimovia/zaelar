"""The creators' page: `python -m widgets._host.page` writes `widgets/CONTRACT.md` from the modules that enforce it."""
from __future__ import annotations

import inspect
from pathlib import Path

from widgets._host import catalog, ctx, schema as S, subset
from widgets._host.rules import RULES

PAGE = Path(__file__).resolve().parents[1] / "CONTRACT.md"


def _cell(text: object) -> str:
    return str(text).replace("|", "\\|")


def table(head: tuple, rows) -> str:
    lines = [head, ("---",) * len(head), *rows]
    return "\n".join("| " + " | ".join(_cell(c) for c in r) + " |" for r in lines)


def keys(spec: dict) -> str:
    return table(("Key", "", "What it holds"), ((f"`{k}`", "required" if need else "", says) for k, (need, says) in spec.items()))


def doors(cls: type) -> str:
    """The signatures of a protocol as they are written, with what each one says."""
    out = []
    for name, fn in vars(cls).items():
        if inspect.isfunction(fn) and not name.startswith("_"):
            sig = str(inspect.signature(fn, eval_str=True)).replace("(self, ", "(").replace("(self)", "()").replace("typing.Any", "JSON").replace("widgets._host.ctx.", "")
            out.append((f"`{name}{sig}`", " ".join((fn.__doc__ or "").split())))
    return table(("Door", ""), out)


def _connectors() -> str:
    rows = []
    for family, c in catalog.CONNECTORS.items():
        typed = lambda t: ", ".join(f"{k}: {v}" for k, v in t.items()) or "nothing"          # noqa: E731
        rows += [(f"`{family}`", "read", f"`{op}`", f"`{typed(fields)}` → {c['answers'][op]}") for op, fields in c["reads"].items()]
        rows += [(f"`{family}`", "send", f"`{op}`", f"`{typed(spec['part'])}`") for op, spec in c["sends"].items()]
        rows += [(f"`{family}`", "event", f"`{e}`", says) for e, says in c["events"].items()]
        rows += [(f"`{family}`", "rows", f"`connector:{family}.{n}`", says) for n, says in c["sets"].items()]
    return table(("Connector", "", "Name", "Takes → what it answers, or what it is"), rows)


def text() -> str:
    sizes = ", ".join(f"`{n}` {f'under {hi}' if not lo else f'{lo} to {hi}' if hi else f'over {lo}'} px" for n, (lo, hi) in S.SIZES.items())
    return f"""# Writing a widget

<!-- Written by `python -m widgets._host.page` from `widgets/_host/`. Do not edit it here. -->

Contract **{S.MAJOR}.{S.MINOR}{'-' + S.STATUS if S.STATUS else ''}**. A widget is a folder. Copy `widgets/_host/template/`, change it, and run the gate until it
says `ok`:

```
python -m widgets._host.check <folder>
```

It reads your files and runs none of them. Each line it prints is `file:line  W<nnn>  what is wrong → how to fix it`.

## The folder

{keys(S.FOLDER)}

## `widget.json`

{keys(S.TOP)}

**Types.** A field is written short, `"label": "text:40?"`, or long, `{{"type": "text:40?", "was": ["name"]}}`. A `?` at the end makes it optional.

{table(("Type", "A value of it"), ((f"`{form}`", says) for form, says in S.TYPES.values()))}

**An act.**

{keys(S.ACT)}

{table(("Effect", "What its function may do"), ((f"`{k}`", v) for k, v in S.EFFECTS.items()))}

A field of `in` may add {', '.join(f"`{k}` ({says})" for k, (_, says) in S.FIELD.items() if k != 'type')}. An act that no longer exists stays as
`{{"gone": "<text key>"}}`. Its name is `verb_object`, {S.ACT_NAME_MAX} characters at most, or one of these verbs, whose meaning is fixed:

{table(("Verb", "Means"), ((f"`{k}`", v) for k, v in S.VERBS.items()))}

{' and '.join(f'`{v}`' for v in S.ENDS_WORK)} need `"{S.ACTIVE}": "bool"` in `state`: true while there is work in course. A bare «stop» goes to the widgets where it is true.

**`done`.** What the host looks at to say it is done: never the function's word. At least one line, and all of them hold.

{table(("Key", "Value", "Effect", "It holds when"), ((f"`{k}`", " or ".join(f"`{v}`" for v in vals), eff, says) for k, (eff, vals, says) in S.DONE.items()))}

**`data`.** {'; '.join(f"`{k}`: {says}" for k, (_, says) in S.KEPT.items())}. Each collection:

{keys(S.COLLECTION)}

Each setting: {', '.join(f"`{k}` ({says})" for k, (_, says) in S.SETTING.items())}. Every row also has {' and '.join(f'`{k}`' for k in S.ROW_KEYS)}, given by the host. The host keeps three more
collections you can read: {'; '.join(f"`{k}`, {says} ({', '.join(f)})" for k, (says, f) in S.HOST_COLLECTIONS.items())}.

**`state`.** A field, or `{{"type", {', '.join(f'"{k}"' for k in S.STATE if k != 'type')}}}`: {'; '.join(f"`{k}`, {says}" for k, (_, says) in S.STATE.items() if k != 'type')}.

**`uses`.** An object: each entry with its options, `{{}}` when it has none.

{table(("Entry", "Options", "Gives"), ((f"`{k}`", ', '.join(f'`{o}`' for o in opts), says) for k, (opts, says) in S.USES.items()))}

**`screen`.** {'; '.join(f"`{k}`: {says}" for k, (_, says) in S.SCREEN.items())}. The sizes go by the width of its rectangle: {sizes}. Every widget paints the three and scrolls inside.

**`offers`.** {'; '.join(f"`{k}`: {says}" for k, (_, says) in S.OFFERS.items())}.

{_code()}"""


def _code() -> str:
    floors = "; ".join(says for _, says in S.FLOORS.values())
    limits = ", ".join(f"{n:,} {says}" for n, says in S.LIMITS.values())
    return f"""## `logic.py`

An act is a function with its name: `def set_timer(ctx, seconds, label):`. Every field of `in` arrives by name, already of its type; an optional one
that nobody gave is `None`. Besides:

{table(("Function", "When it is called"), ((f"`{n}({', '.join(a)})`", says) for n, (a, says) in S.HANDLERS.items()))}
{table(("`MIGRATIONS`", "`{2: function}`: takes the rows of each collection from shape 1 to 2, keeping their ids"), ())[: -len("| --- | --- |") - 1]}

{table(("Event `type`", "It carries"), ((f"`{k}`", v) for k, v in S.EVENTS.items()))}

A function answers one of these:

{table(("Answer", "Keys", "Needs"), ((k, '; '.join(f'`{n}`: {says}' for n, says in shape.items()), need) for k, (shape, need) in ctx.ANSWERS.items()))}

`step` answers {'; '.join(ctx.STEP_ANSWERS.values())}.

**`ctx`.** {'; '.join(f'`{v}`' for v in ctx.VALUES)} are values. {ctx.__doc__.split('door.')[1].split('.')[0].strip()}: nothing is changed unless the function answers `ok`.

{doors(ctx.Ctx)}

{doors(ctx.Rows)}

`from {subset.HOST_MODULE} import {', '.join(ctx.HELPERS)}`: the errors you may catch.

**The Python.** It has {subset.SYNTAX}. It does not have {subset.NOT_SYNTAX}. Modules: {', '.join(f'`{m}`' for m in subset.MODULES)}. Built-in names:
{', '.join(f'`{b}`' for b in subset.BUILTINS)}. `print` writes to the widget's log.

Call a door where you name it: `ctx.rows("x").list()`, never `r = ctx.rows("x")`. Hand `ctx` on only to a function of your package whose parameter is `ctx`.

The process runs in UTC. His zone is `ctx.zone`: «tomorrow at nine» is `datetime(…, tzinfo=ZoneInfo(ctx.zone)).timestamp()`.

## `view.js`

`export function render(root, data, host)` paints `data`, which is what `view(ctx, q)` answered. It is called again after every change. The frame asks
nothing of the network and holds no other frame. Its modules import by name, from `"kit"` or from `view/`, and the host joins them in one script.

{table(("`host`", ""), ((f"`{k}`", v) for k, v in catalog.HOST.items()))}

{table(("Kit", "Props", "Draws"), ((f"`{k}`", p, v) for k, (p, v) in catalog.KIT.items()))}

Colours, as CSS variables that follow his theme: {'; '.join(f"`{k}`, {v}" for k, v in catalog.THEME.items())}.

{table(("Host part", ""), ((f"`{k}`", v) for k, v in catalog.PARTS.items()))}

## Connectors

{_connectors()}

## `i18n/<language>.json`

{keys(S.I18N)}

A sentence may have blanks, `{{label}}`, or be `{{"one", "other"}}`: the fact `n` chooses.

## `phrases.json`

`{{"cases": [...]}}`. What judges a phrase is what is true at the end, never which act ran.

{keys(S.PHRASE)}

A text may be `{{"en", "es"}}`, and at the end `~part` (it contains it) or `!~part`. A time may be an offset from now: `+420s`.

## Limits

You can rely on this: {floors}. The host may tighten these: {limits}.

## The gate's rules

{table(("Code", "Rule"), RULES.items())}
"""


if __name__ == "__main__":
    PAGE.write_text(text(), encoding="utf-8")
    print(PAGE)
