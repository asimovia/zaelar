# Widgets — the specification, and how one is created or changed

> **Feeds awareness.** A widget's state is its own and reads the same whatever its visibility; what the card reports confirms it. How a declared `state` reaches each model, with a screen or without one: [`zaelar-prompt-composer.md` § The screen, the widgets and the world in the tail](zaelar-prompt-composer.md#the-screen-the-widgets-and-the-world-in-the-tail-ui-state).

The one-page map of what a widget IS and where each rule lives. It does not repeat the rules: the long contract is
`widgets/AGENTS.md` (the house style and the hard rules, read by every agent that writes a widget) and the code
agent reads `widgets/AGENTS.md` (its catalog family `widget` points there). When a rule changes, it changes there
(`.meshkore/docs/ops/zaelar-widgets-workflow.md` §1), and this page only if a PIECE is added or moved.

## 1. The folder

```
widgets/<id>/                     built-in (in the repo)        widgets/_user/<id>/  his own or a fork (gitignored)
├─ manifest.json   identity · screens · state · actions · voice vocabulary · size · runtime
├─ data.py         view_data(q) (hot path, no network) · apply_action table · ref_index · prompt_digest · facts
├─ actions.py      the handlers, when data.py grows (imported back into data.py's ACTIONS table)
├─ widget.js       render(el, data, ctx) — ES module, no build step, no network from JS
├─ notes.md        the decision log of THIS widget: read before touching it, append after
├─ golden.json     the recorded shape of view_data() (the harness writes it)
└─ __init__.py
```

A folder in `widgets/_user/` SHADOWS the built-in with the same id. Before diagnosing a widget, check which file runs.

## 2. The manifest

| Field | What it decides | Rule lives in |
|---|---|---|
| `id`, `version`, `title`, `name`, `description`, `entry` | identity; `name` is also translated as `widgets.<id>.name` | `widgets/AGENTS.md` §Translation |
| `screens` | `shared` (data, any number of screens) or `single` (takes sound/picture, moves between screens) — REQUIRED | `widgets/screen_policy.py` |
| `state` | what the FACE shows (`order` · `report` · `facts`), or `{"static": why}` — REQUIRED | `widgets/state.py`, `state_decl.py` |
| `actions` | the data API the voice drives: `desc` (≤ 200 chars) + `hint` + `payload`, and the flags `ref`, `confirm`, `repeatable`, `view`, `instant`, `internal`, `done_when`, `activation` | `widgets/actions.py`, `widgets/AGENTS.md` |
| `usage`, `whenToUse`, `keywords`, `aliases` | the voice's vocabulary: which card an order goes to | `widgets/brief.py`, `widgets/aliases.py` |
| `fill` | a card only a search fills | `nucleo/acts/fill.py` |
| `runtime` | a widget that PRODUCES (audio/video/recording): `output`, `produce`, `suspend`, `resume`, `active_when` | `widgets/producers.py` |
| `background` | a cycle `tick()` off the hot path | `widgets/AGENTS.md` §Background |
| `size`, `min`, `fullscreen`, `live_title` | the desk card's footprint; `live_title` lets `data.title` become the card header on desk AND phone | `frontend/app/widgets/desktop.js`, `frontend/mobile/app/shell/Deck.js` |
| `collections`, `uses` (`connector:<family>`), `security` | rows the brain can address; the connector shelf; the sandbox level | `widgets/AGENTS.md` |
| `collections.<c>.his` | in a widget that `offers` his data: the fields that are his in a record of that collection (`name`, `address`, `phones.value`). The install door refuses a draft carrying two values of the same record from two of these fields (two of one field are judged each by its own key, INI-083 A4), and the check hands sentinel rows with them | `widgets/access.py` (`his_records`), `widgets/his_data.py` (`copied`) |
| `collections.<c>.identifying` | the fields of `his` whose one value names a person or place of his on its own, each with the OWNER's key that says so (`{"address": "keys.address_key"}`: a function of the holder's package, value → key, `""` for a value that names nobody, like a door number; `""` as the name is the value's text form; a key that cannot be read counts every value): the install door refuses a draft carrying any one keyed value, matched by that key over every run of the draft's words, so the same value in another case, spacing or format («600 11 22 33» for «+34600112233») is the same value; every other value of `his` matches by its text form (`his_data.fold`: marks, case and spacing folded). How good the key is belongs to its owner. A lone value of another field (a full name with no other datum of that person) is not refused | `widgets/access.py` (`identifying`), `widgets/his_data.py` (`copied`) |
| `collections.<c>.parts` | the fields of `his` that CARRY another field of the same row (`{"address": "city"}`: an address carries its row's city). The rest of the value — the place — is a value of his that names nobody alone and, with the city or any other field of the row, is his record by the two-field rule: the install door refuses «plaza Mayor de Cercedilla» for his «Plaza Mayor, Cercedilla» (INI-083 N13). Not covered: the place alone, an abbreviation of it, a city named twice in the address (the first is taken out), an address that carries more than its city («…, Cercedilla (Madrid)») |

## 3. Voice, storage, language

- **Voice** reaches a widget only through its declared actions; the model never invents ids (`ref_index()`); a screen
  change is ONE transition inside the widget (`selectTab`-style), reached the same way by a click and by a pushed view.
- **Storage** is per widget: `store.load/save("<id>")` → `widgets/_data/<id>/state.json`, versioned with
  `DB_VERSION` + a lazy `_migrate`. Keys may be added; renaming or dropping one needs the migration.
- **Language**: every visible string is `tt(key, params, literal)` with the row in both `i18n/genesis/en/` and `es/`;
  no label table at module level; `ctx.lang` for dates and numbers. The word for these things in any visible text is
  «widget».

## 4. Layout — three sizes, one widget

The same `widget.js` serves the phone (~366px of content, `frontend/mobile/`), the desk card (`size` → `min`) and the
maximized card (~1400px). Laid out by container (`@container`), never by a width measured once. The chrome, padding
and scrolling are the host's; a widget never escapes its card (`position:fixed`, `100vw/vh`, `z-index > 5`).
The phone copies the platform's own app for the genre — chips that scroll sideways (`data-hpan`), one search door,
one-column lists with a ⋮ sheet, a slim now-playing bar, skeletons while loading, the header naming the widget.
Full text: `widgets/AGENTS.md` §Layout and «The phone». Measured by
`tests/browser/e2e/mobile/render_widgets_on_a_phone.py` and
`tests/browser/e2e/widgets/test_widget_roots_fill_a_wide_desktop_card.py`. The worked example is
`widgets/youtube/` (its `notes.md` records why each phone pattern was chosen).

## 5. Creating and changing a widget

| Who | How | What they read |
|---|---|---|
| A developer in this repo | edit the folder; `python -m tests.widget_harness <id>`; the targeted tests | `widgets/AGENTS.md`, `widgets/<id>/notes.md`, `.meshkore/docs/ops/zaelar-new-widget-or-connector-workflow.md` |
| The USER, by voice («hazme un widget de…», «cámbiale…») | a worker task born with the widget it builds, through the install door (`widgets/install.py`); a change to a built-in becomes a fork; `restore_widget` returns to the shipped one | the catalog family `widget`, which points to `widgets/AGENTS.md` |

Either way the validation gate (`widgets/validator.py`, `validator_actions.py`, `validator_js.py`) decides whether it
enters the catalogue. A change to the widget SYSTEM (a new manifest field, the store, the hosts) follows
`.meshkore/docs/ops/zaelar-widgets-workflow.md`.
