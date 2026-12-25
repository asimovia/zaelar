# Writing a widget

<!-- Written by `python -m widgets._host.page` from `widgets/_host/`. Do not edit it here. -->

Contract **1.0-rc**. A widget is a folder. Copy `widgets/_host/template/`, change it, and run the gate until it
says `ok`:

```
python -m widgets._host.check <folder>
```

It reads your files and runs none of them. Each line it prints is `file:line  W<nnn>  what is wrong → how to fix it`.

## The folder

| Key |  | What it holds |
| --- | --- | --- |
| `widget.json` | required | everything declared; a key the contract does not have is an error |
| `logic.py` | required | one function for each act; everything it reaches comes in `ctx` |
| `logic/<name>.py` |  | more of its Python, imported as `from logic.<name> import …` |
| `view.js` | required | the screen, inside a closed frame |
| `view/<name>.js` |  | more of its view |
| `view.css` |  | its style |
| `i18n/en.json` | required | every word a person reads or hears |
| `i18n/<language>.json` |  | the same in another language; ours carry `es` |
| `phrases.json` | required | what people really say, and what must be true after |
| `icon.svg` | required | its icon |
| `notes.md` |  | why it is as it is; the host does not read it |

## `widget.json`

| Key |  | What it holds |
| --- | --- | --- |
| `contract` | required | `"1.<minor>"`: the lowest minor it needs |
| `id` | required | `<author>.<name>`, each `[a-z][a-z0-9_]{1,31}` |
| `version` | required | `major.minor.patch` |
| `acts` | required | what it can be asked to do |
| `data` | required | `shape`, `collections`, `settings` |
| `state` |  | typed fields the conversation knows of it |
| `uses` |  | what it reaches outside itself |
| `time` |  | `{"every": "15m", "always": false}`: a period of at least a minute; `always` also with no screen |
| `screen` | required | `min` per size, `parts` |
| `offers` |  | `read` (collections) and `events` (name to typed facts) for other widgets |

**Types.** A field is written short, `"label": "text:40?"`, or long, `{"type": "text:40?", "was": ["name"]}`. A `?` at the end makes it optional.

| Type | A value of it |
| --- | --- |
| `text:N` | a string of at most N characters |
| `int:a..b` | a whole number from a to b |
| `number` | a finite number |
| `bool` | true or false |
| `enum:a\|b` | one of the words listed |
| `time` | an instant: whole seconds since 1970, UTC |
| `date` | a day: `YYYY-MM-DD` |
| `duration` | whole seconds, 0 or more |
| `id:<collection>` | the id of a row; of another widget, `id:<widget>/<collection>` |
| `list:<type>:N` | at most N values of one type; a list holds no list |
| `blob` | a handle to bytes the host keeps; never the bytes |

**An act.**

| Key |  | What it holds |
| --- | --- | --- |
| `in` |  | typed fields |
| `effect` | required | exactly one: view, read, write, send |
| `done` |  | what proves it; required for `write` and `send` |
| `to` |  | `send` only: `{connector, op}` |
| `was` |  | former names |
| `hand` |  | `"screen"`: only the view may call it |
| `errors` |  | its refusal codes |

| Effect | What its function may do |
| --- | --- |
| `view` | changes what is shown, nothing kept |
| `read` | answers a question; changes nothing |
| `write` | changes its rows, sets or cancels an alarm, emits an event, starts a job |
| `send` | prepares what leaves the house and changes nothing of its own; the host asks, sends and keeps the receipt |

A field of `in` may add `from` (`"composed"`: content written for him), `was` (former names). An act that no longer exists stays as
`{"gone": "<text key>"}`. Its name is `verb_object`, 24 characters at most, or one of these verbs, whose meaning is fixed:

| Verb | Means |
| --- | --- |
| `open` | brings it to the screen |
| `close` | takes it off the screen; nothing is lost |
| `back` | the screen before this one |
| `refresh` | asks its sources again |
| `search` | finds in what it holds or reaches |
| `next` | the one after |
| `previous` | the one before |
| `play` | starts or goes on sounding |
| `pause` | holds the work in course; `resume` goes on from there |
| `resume` | goes on with what was held |
| `stop` | ends the work in course |

`stop` and `pause` need `"active": "bool"` in `state`: true while there is work in course. A bare «stop» goes to the widgets where it is true.

**`done`.** What the host looks at to say it is done: never the function's word. At least one line, and all of them hold.

| Key | Value | Effect | It holds when |
| --- | --- | --- | --- |
| `rows.<collection>` | `added` or `changed` or `removed` | write | at least one of its rows was added, changed or removed by this call |
| `job` | `<name>` | write | the long work of that name was started: `ctx.job(name)` |
| `parts` | `accepted` | send | the connector took every part |

**`data`.** `shape`: a whole number, from 1; `collections`: its rows; `settings`: typed fields with a default. Each collection:

| Key |  | What it holds |
| --- | --- | --- |
| `fields` | required | typed fields |
| `says` |  | the fields a person names a row by |
| `his` |  | true: personal data, kept by a reset |
| `source` |  | `own` (when absent) or `connector:<family>.<set>` |
| `was` |  | former names |

Each setting: `type` (the type), `default` (its value until he changes it), `was` (former names). Every row also has `id` and `rev`, given by the host. The host keeps three more
collections you can read: `_jobs`, its long work (id, name, state, progress); `_outbox`, its send parts (id, act, state, part, error, refused); `_alarms`, its pending alarms; the id is the key (id, at, facts).

**`state`.** A field, or `{"type", "per", "private"}`: `per`, `"screen"`: reported by the view; `private`, never shown to the model.

**`uses`.** An object: each entry with its options, `{}` when it has none.

| Entry | Options | Gives |
| --- | --- | --- |
| `net:<host>` |  | `ctx.fetch`: GET and HEAD to that host |
| `connector:<family>` |  | its reads, its events and the ops named in `to` |
| `widget:<id>/rows/<collection>` |  | `ctx.widget`: reads those rows |
| `widget:<id>/event/<event>` |  | hears that event in `on` |
| `speak` | `per_hour` | `ctx.say` |

**`screen`.** `min`: `[width, height]` for each size; `parts`: host parts it places. The sizes go by the width of its rectangle: `compact` under 480 px, `medium` 480 to 900 px, `expanded` over 900 px. Every widget paints the three and scrolls inside.

**`offers`.** `read`: collections; `events`: name to typed facts.

## `logic.py`

An act is a function with its name: `def set_timer(ctx, seconds, label):`. Every field of `in` arrives by name, already of its type; an optional one
that nobody gave is `None`. Besides:

| Function | When it is called |
| --- | --- |
| `view(ctx, q)` | to paint: reads its collections, no network, writes nothing |
| `state(ctx)` | the declared `state` fields, from its rows |
| `on(ctx, event)` | something happened: see the events |
| `step(ctx, job)` | one step of long work |
| `MIGRATIONS` | `{2: function}`: takes the rows of each collection from shape 1 to 2, keeping their ids |

| Event `type` | It carries |
| --- | --- |
| `time` | `missed`: how many periods passed unheard |
| `time.due` | `key`, `at`, `facts`, `late` (seconds) |
| `time.cancelled` | `key`, `at`, `facts`: cancelled from outside the widget |
| `start` | nothing: the host is up, or the widget has just been installed or updated |
| `connector` | `family`, `event`, `facts` |
| `widget` | `widget`, `event`, `facts`, `undone`: true when what caused it was taken back |
| `part` | `id`, `state`, `error`: what became of a send part |
| `grant` | `entry`, `granted` |
| `undone` | `act`, `rows`: what was taken back |
| `said` | `key`, `state`: how a sentence of its own went |

A function answers one of these:

| Answer | Keys | Needs |
| --- | --- | --- |
| done | `ok`: true; `facts`: what is true now; `say`: its own sentence: a key of `i18n`; `show`: what the screen must present, in the answer of any act: the host opens the widget and gives it to `view` as `q` | `ok` |
| refused | `ok`: false; `error`: one of the act's `errors`; `facts`: the blanks of its sentence | `ok` and `error` |
| ask | `ask`: the field that is missing; `options`: `[{value, label}]`, when they are few | `ask` |
| send | `send`: the parts, as the connector's op types them | `send`, in a `send` act only |

`step` answers `{cursor, progress}`: call me again (`progress` from 0 to 1); `{"wait": <event type>, "cursor"}`: call me when that happens; `{ok, facts, say}` or `{ok: false, error, facts}`: it ended.

**`ctx`.** `now`; `zone`; `lang`; `settings` are values. A door that changes something records an INTENT: nothing is changed unless the function answers `ok`.

| Door |  |
| --- | --- |
| `rows(collection: str) -> Rows` |  |
| `fetch(url: str, head: bool = False) -> dict` | GET, or HEAD. `{"status", "headers", "text", "blob"}`: `status` is the number, also when it is an error; `headers` has only `content-type`, `content-length`, `etag`, `last-modified` and `retry-after`, in small letters; the body is `text` when its type is text, JSON or XML, else a `blob`, and the other is `None`. A body over its limit, or no answer, raises `Failed`. Needs `net:<host>`, also for every redirect. |
| `connector(family: str, op: str, args: dict \| None = None) -> Any` | One of the family's READS. What leaves goes out by a `send` act, never by here. Needs `connector:<family>`. |
| `widget(id: str, collection: str) -> Rows` | Another widget's rows, read only. Needs `widget:<id>/rows/<collection>`. |
| `emit(event: str, facts: dict \| None = None) -> None` | One of its own `offers.events`, to the widgets that listen. |
| `say(key: str, facts: dict \| None = None, urgency: str = 'next', valid_for: int = 3600, ring: bool = False) -> None` | A sentence of `i18n` told to him without his asking. `urgency` is `now` or `next`. Needs `speak`. |
| `at(key: str, when: int, facts: dict \| None = None, label: str = '') -> None` | An alarm: `on` hears `time.due` at that instant, also if the machine slept. The same key moves it. `label` is what he hears if the widget could not be run. |
| `cancel(key: str) -> None` | Takes that alarm away. One that does not exist is not an error. |
| `media(blob: str) -> dict` | The handle of a blob that came in for this widget: `{"blob", "type", "name", "bytes", "width", "height"}`. The kit's `picture` paints it. No address is taken: a picture from outside comes by `fetch`. |
| `job(name: str, cursor: Any = None) -> str` | Starts long work: the host calls `step` until it ends. Returns the id of its row in `_jobs`. |
| `t(key: str, facts: dict \| None = None) -> str` | A sentence of `i18n`, in his language. |

| Door |  |
| --- | --- |
| `get(id: str) -> dict \| None` |  |
| `list(where: dict \| None = None, sort: str = '', limit: int = 200) -> list[dict]` | `where` is equality by field. `sort` is a field, `-field` for the last first; without it, oldest first. |
| `put(fields: dict) -> str` | A new row. Returns the id the host gave it. |
| `patch(id: str, fields: dict, if_rev: int \| None = None) -> None` | Changes those fields only. A row that does not exist raises `KeyError`. |
| `delete(id: str, if_rev: int \| None = None) -> None` |  |

`from host import Refused, Failed, Conflict`: the errors you may catch.

**The Python.** It has functions (also inside functions, and `lambda`), `if`, `for`, `while`, `break`, `continue`, `pass`, `return`, `try` / `except` / `else` / `finally`, `raise`, `del`, assignments with unpacking, comprehensions, slices, f-strings, the conditional expression, `import` at the top of the file. It does not have classes, decorators, generators, `async`, `with`, `global`, `nonlocal`, `match`, `:=`, `assert`, names with `__`. Modules: `collections`, `datetime`, `html`, `itertools`, `json`, `math`, `re`, `unicodedata`, `zoneinfo`. Built-in names:
`True`, `False`, `None`, `abs`, `all`, `any`, `bool`, `dict`, `divmod`, `enumerate`, `filter`, `float`, `frozenset`, `int`, `isinstance`, `len`, `list`, `map`, `max`, `min`, `ord`, `chr`, `print`, `range`, `repr`, `reversed`, `round`, `set`, `sorted`, `str`, `sum`, `tuple`, `zip`, `Exception`, `KeyError`, `IndexError`, `TypeError`, `ValueError`, `ZeroDivisionError`, `OverflowError`. `print` writes to the widget's log.

Call a door where you name it: `ctx.rows("x").list()`, never `r = ctx.rows("x")`. Hand `ctx` on only to a function of your package whose parameter is `ctx`.

The process runs in UTC. His zone is `ctx.zone`: «tomorrow at nine» is `datetime(…, tzinfo=ZoneInfo(ctx.zone)).timestamp()`.

## `view.js`

`export function render(root, data, host)` paints `data`, which is what `view(ctx, q)` answered. It is called again after every change. The frame asks
nothing of the network and holds no other frame. Its modules import by name, from `"kit"` or from `view/`, and the host joins them in one script.

| `host` |  |
| --- | --- |
| `act` | `act(name, fields)`: asks for one of its acts; a promise of its answer |
| `state` | `state(fields)`: reports the `per: screen` fields |
| `t` | `t(key, facts)`: a sentence of `i18n` |
| `lang` | his language |
| `size` | `compact`, `medium` or `expanded` |
| `part` | `part(name).do(command, args)`: drives a host part |
| `pick` | `pick({kind})`: he chooses a file; a promise of a `blob`, or null |
| `open` | `open(url)`: the host's page shows the address and takes his tap; no tap is asked for a host the widget already reaches by `net:` |
| `close` | `close()`: takes the widget off the screen |

| Kit | Props | Draws |
| --- | --- | --- |
| `list` |  | its children, scrolling inside the widget |
| `row` | title, detail, picture, onOpen | a line; its children are its buttons |
| `sheet` | title, onClose | a panel over the widget |
| `chips` | options, value, onPick | a few choices in a line; an option is `{value, label}` |
| `button` | label, icon, onPress, main | one action |
| `field` | label, value, kind, onDone | a `text`, `number` or `date` he types |
| `toolbar` | title | the bar at the top; its children are its buttons |
| `skeleton` | rows | what is seen while it loads |
| `empty` | text | what is said when there is nothing |
| `picture` | blob, alt | an image, from a `blob` or from what `ctx.media` gave |

Colours, as CSS variables that follow his theme: `--ground`, behind everything; `--soft`, a surface over it; `--ink`, text; `--muted`, text that matters less; `--line`, a border; `--accent`, what he may press; `--on-accent`, text over the accent; `--good`, it went well; `--warn`, careful; `--risk`, it went badly, or removes.

| Host part |  |
| --- | --- |
| `commit` | the send button: shows the final destination and takes his tap |

## Connectors

| Connector |  | Name | Takes → what it answers, or what it is |
| --- | --- | --- | --- |
| `email` | read | `folders` | `nothing` → `folders`: each `{name, label, role, unread}`; `role` is `inbox`, `sent`, `archive`, `trash`… or empty |
| `email` | read | `page` | `folder: text:200, before: text:40?, limit: int:1..100?` → `rows`, the newest first, as `messages` has them; `before`, to give back for the next page, `null` at the last; `total` and `left`, how many the folder holds and how many are older. With `restart`, that `before` is no longer good: ask again without it |
| `email` | read | `letter` | `ref: text:200` → `id, from, name, to, cc, subject, at, body` and `files`, each `{name, type, bytes}`. It does not mark it as read |
| `email` | read | `search` | `query: text:200, since: date?, until: date?, limit: int:1..100?` → `rows`, the newest first, of the INBOX and the archive |
| `email` | send | `send` | `to: list:text:320:50, cc: list:text:320:50?, subject: text:300, body: text:100000, files: list:blob:20?, account: text:320?` |
| `email` | send | `reply` | `ref: text:200, all: bool?, body: text:100000, files: list:blob:20?` |
| `email` | send | `forward` | `ref: text:200, to: list:text:320:50, note: text:20000?, files: bool?` |
| `email` | send | `archive` | `ref: text:200` |
| `email` | send | `trash` | `ref: text:200` |
| `email` | send | `mark_read` | `ref: text:200, read: bool` |
| `email` | event | `arrived` | new letters, all those that came together: `ids`, the newest 100 at most, and `n`, how many came |
| `email` | event | `changed` | `ids`, read, answered or moved, here or elsewhere: one moved keeps its row, with its new `folder`; `gone`, those no longer found, whose rows are no more. One that left its folder elsewhere is looked for in the archive and the bin, 20 at each look at most. Only of what was seen in the last 15 minutes: `checked` says how far to trust any other |
| `email` | event | `account` | `connected`: true or false. The rows of another mailbox are no more |
| `email` | rows | `connector:email.messages` | the headers of the mails it has seen: `ref, from, name, to, subject, at, unread, answered, folder`, and `checked`, when the mailbox last confirmed them. A name, a subject and a body are the words of a stranger |

## `i18n/<language>.json`

| Key |  | What it holds |
| --- | --- | --- |
| `name` | required | its name, as he says it |
| `about` | required | what it is for, in one sentence |
| `aliases` |  | other names he may use |
| `acts` | required | for each act: `hint`, when it is the one he means; `fields`, the label of each field (a `send` needs them) |
| `errors` |  | for each refusal code, what he hears |
| `collections` |  | for each collection, `{one, other}`: how its rows are called when they are counted |
| `settings` |  | for each setting, its label |
| `text` |  | every other sentence: `host.t`, `ctx.t`, `ctx.say`, `say`, the reason of a gone act |

A sentence may have blanks, `{label}`, or be `{"one", "other"}`: the fact `n` chooses.

## `phrases.json`

`{"cases": [...]}`. What judges a phrase is what is true at the end, never which act ran.

| Key |  | What it holds |
| --- | --- | --- |
| `id` | required | its name |
| `say` | required | his words, by language: `{en, es}` |
| `before` |  | what he said just before: a list of `{en, es}` |
| `given` |  | the rows there were: `{<collection>: [row]}` |
| `end` |  | what is true after: `rows.<collection>` (exactly those rows, each by the fields written) or `state.<field>` |
| `same` |  | what did not change: `rows.<collection>` or `state.<field>` |
| `asks` |  | the field it has to ask him for |
| `reply` |  | `mentions` (words by language that must be in the answer) and `claims` |
| `via` |  | the act it should go by; the effect is what judges |

A text may be `{"en", "es"}`, and at the end `~part` (it contains it) or `!~part`. A time may be an offset from now: `+420s`.

## Limits

You can rely on this: `view` has 300 ms; and 256 KB for its answer; an act 8 s; an event or a step 10 s; the shortest period is 60 s; a row holds 256 KB. The host may tighten these: 40 acts, 24 fields in one act, collection or state, 12 collections, 60 files, 128,000 bytes in one file, 1,000,000 bytes in the folder, 30 `speak.per_hour`, 1,000,000 characters of text in one `fetch`, 25,000,000 bytes of a `blob` in one `fetch`.

## The gate's rules

| Code | Rule |
| --- | --- |
| W101 | The folder holds what the contract names, and nothing else |
| W102 | A file is within the size limits |
| W103 | A JSON file can be read |
| W201 | Every key is one the contract has, with its kind of value |
| W202 | A required key is there |
| W203 | The contract version is one this host runs |
| W204 | A type is written in the grammar |
| W205 | A name is well formed and is not taken |
| W206 | An act is a fixed verb or `verb_object`, and short |
| W207 | The effect agrees with `done`, `to` and `hand` |
| W208 | What is named exists: a collection, a field, a connector, an op, a part, an event |
| W209 | `stop` and `pause` come with the state field `active` |
| W210 | A default is a value of its type |
| W301 | The logic is written in the subset of Python |
| W302 | There is one function per act and handler, with its arguments |
| W303 | A door of `ctx` exists and is declared in `uses` |
| W304 | A handler does only what its effect allows |
| W305 | An answer has one of the known shapes, and its codes are declared |
| W306 | What time brings has someone to hear it |
| W307 | A shape above 1 has its migrations |
| W401 | Every word a person reads is in `i18n`, and nothing is left over |
| W402 | The languages say the same things with the same blanks |
| W403 | A sentence is within its length |
| W501 | The view is modules the host can join, with one `render` |
| W503 | The view's words come from `host.t` |
| W504 | The view uses what `host` and the kit have |
| W601 | A phrase says what must be true at the end |
| W602 | One phrase at least looks like his and is not: nothing of the widget changes |
