# Widget house style — READ THIS before creating or editing any widget

The one-page map of the pieces (manifest fields, voice, storage, i18n, layout, who creates and changes a widget and
how) is note `docs/modules/zaelar-widget-spec`; the rules themselves are here.

You are building/editing a widget for **zaelar**, a warm voice-first assistant. The canvas supports BOTH a dark
theme (the default) and a light theme — the user toggles between them live from the toolbar (☾/☀), and a widget
already on screen must re-paint correctly the instant they do, with **zero JS changes**, purely via CSS. Make
widgets feel polished and consistent with the rest. These are HARD rules — follow them every time.

## Data contract for every native and third-party widget

On creation and on every edit, trace one record from its source through the action, result, memory, store and
view. Read the installed schema and existing acceptance criteria first. Keep a single declaration per boundary.

- Declare authored content in the action's `slots`, for example `"text": {"key": "body", "from": "composed"}`.
  Use the actual payload key. Declare each authored field separately. Use `his_words`, `reading`, `card` or `held`
  for other sources. A search term, a recipient and a reference to an existing message are selectors.
  Test a later correction and unpunctuated dictation. Never silently rewrite literal punctuation.
  At intake and on each task update, separate speakers, recipients, content and instructions. Check the latest
  revision before acting. Use the recorded consent outcome without interpreting it again. Literal dictation includes
  commands addressed to the reader. A waiver must come from the operator outside that content. If the boundary
  is ambiguous, ask where the text ends. Check the content and the effect separately in the widget's tests.
- In each manifest action, give `payload` a flat object of field names and descriptions or examples. State each
  field's JSON type, meaning, requiredness, unit, source convention and valid range where relevant. Declare the
  supported conversions and value sets in `types` as described below. Keep exact decimals and opaque
  identifiers as strings. Validate their semantics in the handler before writing. Reject an invalid or ambiguous
  input and name its field. Never guess a default from the language of the question.
- Use the existing action `types` understood by `widgets/field_types.py`. Use `bool` for true/false, `list` for
  items, `int` for an integer checked by the handler, `notice` for a reminder and `rule` for a repetition rule.
  A value set such as `["latest","relevance"]` accepts its declared choices only. For `day`, the model sends a
  weekday code and date from its DAYS block (`"thu 2026-12-10"` or `"thu 2026-12-10 17:00"`). The door checks
  the weekday and passes the date and optional time to `apply_action`. A mismatch is refused. Resolve bare dates
  and other forms together with their time in `data.py`.
- Document the action result, `view_data` fields, memory and stored record next to their producers in `data.py`.
  Name the keys, JSON types, optional fields, defaults, provenance and version. Refer to the input definition for
  unchanged fields. Include item types for arrays, keys for objects and the stable ID for each collection. Declare
  screen state separately in the existing manifest `state`. Keep the checked top-level `view_data_shape` in
  `golden.json` aligned with deliberate schema changes. Remember only needed values or durable references.
  Keep personal data in the widget store, out of code, prompts, examples and development notes.
- Example manifest action fragment and a corresponding call (the same record can be returned under `record`,
  saved under its ID and referenced in memory by that string ID):

```json
{"payload":{"id":"opaque string","amount":"exact decimal string","currency":"ISO 4217 code","paid":"boolean","count":"integer"},"types":{"paid":"bool","count":"int"}}
```
```json
{"id":"0007","amount":"-1299.990","currency":"EUR","paid":false,"count":0}
```

**Read the complete source field once.** Preserve original text and declared source convention when importing.
The engine API is `i18n.quantities`. For example, `canonical(parse("-1.299,990", "es"))` and
`canonical(parse("-1,299.990", "en"))` both produce `"-1299.990"`. Use `canonical(value)` for a validated exact
value. Exchange and persist ASCII decimal strings with an optional minus sign, no grouping, a decimal point
for fractions, no exponent and all significant trailing zeros. Keep the unit separate. Require the explicit
currency code for money, since a symbol alone can be ambiguous. A missing unit stays unknown. Declare percent
points (`{"value":"12.50","unit":"%"}` means 12.50 percent) separately from a ratio (`"0.1250"`). A measurement
such as `{"value":"0.010","unit":"m"}` retains its unit and scale. Never route amounts through Python floats,
JS `Number`, `parseFloat`, unary plus or a numeric input's `valueAsNumber`. Use decimal arithmetic with explicit
precision and rounding rules. Preserve existing integer counts and numeric fields with their original JSON types.

**Render last.** Use `display(value, code)` for a localized label and `spoken(value, code, unit)` for speech.
Keep the value separate through editing and submission. Never recover it from a label, truncated preview or voice
output. Native code uses the engine API through its declared imports. Sandboxed widgets cannot import engine
packages. Accept canonical strings at that boundary, keep them exact and let the host handle speech. If the
source convention is unavailable or unsupported, retain the input and ask for an unambiguous value before acting.

- Treat IDs, references, phone numbers and versions as opaque text. Preserve case, whitespace, leading zeros,
  alphabets, original digit shapes, combining marks and direction. Never normalize identifiers or original text.
  Use UTF-8, text nodes and `dir="auto"` or `bdi` for mixed directions. Convert localized digits only in a derived
  numeric field under a supported source convention.
- Distinguish a missing key, JSON null, an empty string, false and zero. Define what omission preserves and how
  to clear a field. The typed door treats null or blank as absent for converted fields. Use explicit JSON booleans.
  Keep calendar days (`2026-10-25`) distinct from instants (`2026-10-25T02:30:00+02:00`), retain the IANA zone
  (`Europe/Madrid`) for local schedules and disambiguate repeated or skipped wall times before scheduling.
- Exercise the real action with synthetic multilingual values in `acceptance.json`. Read the saved record back
  from the store in the view. Use an object or array in the existing field check's `is` for exact JSON comparison
  including types, string spelling, nulls and scale. Keep scalar checks for human-readable outcomes. Run the same
  check after editing, including an old-version fixture and a second load.
  For example, a check of the stored fields for a reversible action can use
  `{"action":"record","payload":{"id":"0007","amount":"0.010","currency":"EUR","paid":false,"count":0},"field":"record","is":{"id":"0007","amount":"0.010","currency":"EUR","paid":false,"count":0}}`.

- **Store versioning**: use `DB_VERSION = 1` and `store.load("<id>", seed, version=DB_VERSION, migrate=_migrate)`.
  Bump the version on a stored schema change. Return an upgraded dictionary from `_migrate(db, from_v)`, handling
  each older version in order. Preserve originals, unknown fields and existing types. Add derived fields only if
  missing and unambiguous. Make each step idempotent. The store sets reserved `_v` in memory on load. Persist the
  upgraded state on the next successful mutation with `store.save`. Never save a fallback seed over a failed
  migration or downgrade a newer record. Test both a fresh store and repeated reads before and after saving.

## Visual style (match the existing widgets: `agenda`, `meteo-soria`, `results`)
- **Theme via CSS variables — NEVER hardcode a hex color for anything theme-dependent.** The host page defines
  these custom properties on `:root` (both themes, every design profile) and every widget inherits them since it
  renders inside that DOM tree — just reference them in your injected `<style>`, no import needed.
  **THE ELEVATION LADDER (V2-689) is the half that decides whether the screen reads as a product or as a flat
  sheet.** Five rungs, each one step lighter than the last, and **a box never repeats the rung of the box around
  it**. If you find yourself nesting a `--hb-bg` inside a `--hb-bg`, the inner one wants `--hb-bg-soft`:
  - `--canvas` `#16191E` — the desk. You never paint this; it is what your card sits on.
  - `--hb-bg` `#1F242B` — **SURFACE-1, your card's ground.** The host already paints it: do not repaint it, and
    do not draw your own outer border or shadow around everything (see «the CHROME belongs to the host»).
  - `--hb-bg-soft` `#272D35` — **SURFACE-2**, a panel inside your widget: a toolbar strip, a group box, a step.
  - `--hb-bubble` `#313740` — **SURFACE-3**, a card inside that panel, a row, a chat bubble, a selected item.
  - `--hb-hover` `#3C434F` — the interaction rung: hover/active, one step above whatever it sits on.
  Borders are **alpha**, so a hairline keeps its weight on every rung: `--hb-line` (.14, the default),
  `--hb-line-subtle` (.09, inside a panel), `--hb-line-strong` (.24, a focused or active edge).
  Text: `--hb-ink` primary · `--hb-muted` secondary (labels, timestamps) · `--hb-muted-2` tertiary (source
  attributions, metadata).
  ⚠️ **A tertiary ink is chosen for SURFACE-1. On a lighter rung it loses about a point of contrast**, so on a
  `--hb-bg-soft` panel or a `--hb-bubble` card, secondary text wants `--hb-muted`, not `--hb-muted-2`. Node
  4.170 measures this on every run and names the element and the ground it got wrong.
  **Colour is for STATE, SELECTION and IMPORTANT ACTIONS — nothing else.** `--hb-accent` (`#AE90FF`) does ALL the
  interactive work; the rest appear rarely and only when they mean something: `--hb-ok` `#3DDC97`, `--hb-warn`
  `#FFC53D`, `--hb-risk` `#FF7384` (destructive only), `--hb-accent2` `#2EC4FF` (info/echo). `--hb-neutral` is the
  grey for an unset state (an unfilled bar, a dot with no category); `--hb-warn-bg`/`-border`/`-ink` are the amber
  nudge banner.
  **A thing that has a KIND takes its colour from the CATEGORICAL RANGE** (2026-10-28, the operator: vivid colours
  on a dark ground, «no tutti frutti»): `--hb-c-red` `#FF6259` · `--hb-c-orange` `#FF8C42` · `--hb-c-amber`
  `#FFC53D` · `--hb-c-green` `#3DDC97` · `--hb-c-teal` `#2DD4BF` · `--hb-c-cyan` `#2EC4FF` · `--hb-c-blue`
  `#5B9BFF` · `--hb-c-violet` `#A47CFF` · `--hb-c-pink` `#FF77C0` · `--hb-c-grey` `#8B98AC`. A calendar category,
  a tag, a chart series, a source: bars, dots and tints (`color-mix(in srgb,var(--hb-c-blue) 24%,transparent)`),
  never body text, and never a hex of your own — the same ten mean the same things on every card, and both
  themes and every profile carry them (`widgets/agenda/js/shared.js::HUES` is the reference consumer). **A state must never be said by colour ALONE** — pair it with a shape, an icon, a border or a word,
  or it disappears for a colourblind reader.
  **SELECTION is an accent-TINTED chip, never an inverted fill (V2-690).** The one shape for «this is the
  active tab / row / view», everywhere in the product: `background: color-mix(in srgb, var(--hb-accent) 18%,
  transparent)`, an accent ring at ~55%, and the LABEL in `var(--hb-ink)` at weight 700 — colour marks the
  POSITION, weight and contrast make it readable (V2-691: the accent as a small label on its own tint was the
  tightest text on the whole screen, and «no abusar del lila para texto pequeño» is the rule). An inverted block
  (ink ground, background-coloured text) is a SECOND filled language on the screen and becomes the loudest
  thing on the card — the agenda's view tabs were exactly that until this pass. When the accent has to be a
  large FILLED surface instead (a chat bubble, a highlighted block), use `--hb-accent-fill`, which is the
  accent one notch down: a column of pure-accent boxes stops the accent meaning «interactive».
  ⚠️ **TEXT ON A FILLED TINT IS THE DARK INK, NEVER WHITE (V2-691).** The accent and the status colours are
  LIGHT, so white on top of them measures ~2:1 and the dark ink measures ~7:1. Any `background:var(--hb-accent)`
  (or `--hb-ok`/`--hb-warn`/`--hb-risk`/`--hb-accent2`) takes `color:var(--canvas)`. There is no case where a
  filled tint in this product carries white text, and node 4.170 fails the build if one appears.
  **TWO TYPE FLOORS, and they are the operator's (V2-691): UI text 13px, metadata never under 12px**, measured
  in REAL px after the root-size knob — `--fs-micro` (12.75px) is the smallest step that exists and
  `--fs-caption` (13.8px) is normal text. Line height comes from `--hb-lh` (1.55) for anything read in
  sentences and `--hb-lh-tight` (1.35) for a single-line label. **When minimal styling and easy reading
  disagree, reading wins** — a standing instruction from the operator, not a preference of one pass.
  **Geometry comes from tokens too**: spacing from the fixed scale `--sp-1`…`--sp-6` = 4/8/12/16/24/32 (nothing in
  between — an arbitrary 9px is how a dozen widgets end up almost-but-not-quite aligned); radii `--hb-r-s` 8 /
  `--hb-r-m` 10 / `--hb-r-l` 12; control heights `--hb-ctl-h` 36 / `--hb-ctl-h-sm` 32 / `--hb-icon-h` 28;
  transitions `--hb-t-fast` 120ms / `--hb-t` 160ms / `--hb-t-slow` 180ms — fast and functional, never decorative;
  and `--hb-focus-ring` for the keyboard focus every interactive element must have.
  Give every `var(...)` a hex fallback matching the DARK default above (e.g. `var(--hb-bg,#12151A)`) so a widget
  still renders sanely even if loaded outside the host page. Example:
  `background:var(--hb-bg-soft,#171B21);color:var(--hb-ink,#F2F4F7);border:1px solid var(--hb-line,rgba(255,255,255,.10))`.
- **Type**: `font-family:var(--sans,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif)` —
  NEVER the raw stack alone: `--sans` is a THEME TOKEN (V2-617), so the operator's typeface choice in
  ⚙ Apariencia reaches your widget only if you read the token. Sizes in **rem** (the desktop's root font size
  is the ⚙ size knob — `1rem` scales with it, a hardcoded `13px` does not): title ~0.9rem/600, body
  ~0.78–0.875rem. The canonical steps exist as tokens too: `var(--fs-micro/-caption/-ui/-body/-title/-display)`.
- **Cards**: a panel is `background:var(--hb-bg-soft,#171B21)` + 1px `var(--hb-line,...)` + `border-radius:
  var(--hb-r-l,12px)` + `padding:var(--sp-4,16px)`; a card INSIDE it is `var(--hb-bubble,#1D222A)` + 1px
  `var(--hb-line-subtle,...)` + `var(--hb-r-m,10px)` + `var(--sp-3,12px)`. Keep shadows very light or absent —
  depth on a dark ground comes from luminance, borders and spacing, never from a big drop shadow or a glassy
  blur. Optional 3–4px left accent bar in `var(--hb-accent,...)` to mark a category.
- **Layout: THREE SIZES, ONE WIDGET.** The same `widget.js` has to read well at all three, because the operator
  moves between them with one gesture: (1) a **PHONE** (`frontend/mobile/`: the widget IS the screen, ~390px
  wide, 366px of usable content); (2) the **DESK CARD**, a free-floating window that opens at your
  `manifest.size` and which the operator then drag-resizes down to `manifest.min`; (3) **MAXIMIZED / FULL
  SCREEN**, the whole canvas (~1400×800 and up), reached by the ⤢ button, a double-click on the header, or by
  voice. Write it FLUID and it works at all three; write it for one and it breaks at the others. In practice:
  - **The third is the one that gets forgotten**, and it is the one the operator asks for when he actually
    wants to LOOK at something. At that size a layout that only knows how to be narrow leaves a 400px column
    stranded in the middle of an enormous empty card. Let the content REFLOW into the room it is given:
    `repeat(auto-fit,minmax(<N>px,1fr))` for anything list- or grid-shaped, a `max-width` on long PROSE only
    (in `ch`, never a px cap on the root), and `height:100%` on the one element that should fill the card
    rather than a fixed pixel height.
  - **The CHROME belongs to the host, never to the widget.** Every card is built by
    `frontend/app/widgets/desktop.js` with a header carrying its name and its ⚙ aliases, a ✕ to close, a ⤢ to
    maximize/restore, eight drag-resize handles, a draggable header, and its chip in the widget rail to
    minimize — and the operator can drive every one of those by voice as well
    (`fullscreen_widget`, `arrange_canvas`, `show_widget`, `[[close]]`). So **never draw your own
    close/maximize/minimize/resize control, your own title bar, or your own outer border+shadow around
    everything** — that is a second frame inside the first. What a widget owns is the INSIDE. `ctx.close()` is
    there for content that means «I am done»; `ctx.top()` resets the scroll after you swap screens.
  - **THE CARD CHANGES SHAPE UNDER YOU, and its widest shape is THE WHOLE SCREEN.** A double-click on the
    header takes a card from its ~400px default to the full viewport and one more click takes it back — with
    no remount, no event of your own and no warning, and the same goes for a drag-resize, the chat column
    docking beside it and `arrange_canvas` retiling everything. So lay out by fraction and `minmax()`, never
    by a width you measured once at mount. *The padding and the scrolling are the HOST's*: your root is
    wrapped in a scroller that already carries `padding:var(--sp-4)`, so an outer padding of your own doubles
    it, and a negative margin to break out of it misaligns at every other size.
  - **Never escape the card**: no `position:fixed`, no `100vw`/`100vh`, no `z-index` above 5 on anything you
    render. Those are the three ways a widget's CSS leaves the window it lives in and lands on top of the
    desk's own chrome, and each of them looks right in a floating card and wrong the moment the operator
    maximizes it. Covering the viewport is the HOST's gesture (the header's ⤢, the voice order, or
    `"fullscreen":"native"` in the manifest for a media surface), never a style you write.
    V2-693 was the other half of this rule being broken — the HOST was dropping the window's header, padding
    and scrolling while maximized, so a maximized directory could not be scrolled and had no visible way out.
    It took a screenshot from the operator to find, because nothing was checking what a maximized window is.
  - **Never a fixed `min-width` above 360px** — it is the one declaration no container can absorb, so the card
    ends up scrolling sideways and the operator has to drag the widget around to read it. *The validation gate
    rejects this* (`widgets/validator.py`). Sizes come from `%`, `minmax()`, `flex-wrap`, `grid-template-columns:
    repeat(auto-fit,minmax(140px,1fr))` — that one line is a row on a desk and a column on a phone, for free.
  - **Your ROOT element (the one `render(el, data, ctx)` sets `el.className` on) must be `width:100%` — never
    a fixed `width:<N>px` or `width:min(<N>px, <M>vw)` cap** (V2-615, the operator: *"si lo amplío para poder
    ver el texto mejor, que se pueda ampliar — todos los widgets deben ser auto-escalables"*). The desktop host
    (`frontend/app/widgets/desktop.js`) mounts your `el` directly into a fully fluid card with NO intermediate
    fixed-size wrapper, and drag-resize sets that card's width directly — so a hardcoded cap on your root is not
    a safety net, it is the operator dragging a card wider and NOTHING inside it using the extra room (measured
    live: a long URL wrapped across five lines inside a 480px column while the card itself sat empty at 900px).
    Nine of the fourteen system widgets carried this exact anti-pattern before it was fixed catalog-wide — it was
    desktop-era advice this file's own previous line already half-retracted for mobile but never actually
    corrected on desktop. `results`, `documento` and `youtube` are the reference: `width:100%;box-sizing:
    border-box`. *Measured, not assumed*: `tests/browser/e2e/widgets/test_widget_roots_fill_a_wide_desktop_card.py`
    renders every widget in the catalog on a 900px card and fails if its root measures meaningfully less.
  - **COMPACT still, and horizontal WHERE IT FITS** — but a single column is not a failure mode on a phone, it is
    the right answer. What is still wrong is a column of tiny stacked rows that wastes the width it *does* have.
  - **Genuinely wide content scrolls in its OWN box**: put a wide table/timeline inside a wrapper with
    `overflow-x:auto`. Wide is fine; wide that pushes the CARD sideways is not.
  - **Tap targets**: the phone shell already applies a 44px floor to every `button`/`input`/`select`/`a[href]`
    inside a card, and forces inputs to 16px (below that iOS Safari zooms the page on focus and never recovers).
    So you do not have to size for thumbs — but do not FIGHT the floor either: a control that must stay small
    (a checkbox, a slider track) is already excepted, and anything else you pin with a hard `height` will look
    cramped exactly where it matters most. Prefer `padding` over `height` on your own buttons.
  - **The phone — copy the platform's own app for your genre, never a pattern of your own** (2026-11-17, the video
    widget, modelled on the YouTube app after the operator called its phone view «malísimo»). Below ~520px of
    container (`@container`, never a viewport breakpoint):
    - **Sections are a bar of ICONS that fits without scrolling** (V2-952 final design, 2026-12-10: the operator
      rejected text chips that scroll sideways). At most five destinations, each a 44px icon button from the shared
      media vocabulary (`widgets/ICONS.md` §«Media vocabulary», constants in `frontend/app/lib/icons.js`) with
      `aria-label` and tooltip; the current one in the selection shape. Labels show beside the icon only from ~600px.
      A player is a PAGE opened from an item or the now-playing bar, never a section. Never a ⋯ dropdown laid over
      the content (it lands on the keyboard's own Paste/Select callout). Any part that scrolls sideways (a chart, a
      map, a strip) declares `data-hpan`: the phone deck pages on a sideways swipe and only leaves alone what declares it.
    - **One search door.** The bar's 🔍 turns the bar itself into the field (← · field · ✕); an empty field lists his
      recent searches; the results page keeps the query in that field. Never a second search box in the body.
    - **Loading is skeleton rows** in the shape of what is coming. Never «0 results · searching…» over an empty page.
    - **Lists are ONE column**: full-width media (16:9 for video) with its badge (a duration) in a corner, then the
      title clamped to two lines, then «source · age». An item carries at most ONE visible action icon at its end
      («Save to…» on a found item, delete on an item of a list he owns) — never a ⋮, never buttons overlaid on the
      picture. «Save to…» is the one sheet left (inside the card, sticky to its foot, z-index ≤ 5, scrim inside). A
      list he can reorder (a queue, his own playlist) shows a drag grip at the row's start: one gesture moves an item
      up, down or to the top, and the drop is ONE `move` action. Tapping the picture plays it now. If the
      voice addresses items by number, the ordinal is a small muted index beside the title, not a badge on the image.
      At ≥ ~600px the same item becomes a row (media left, text right).
    - **A now-playing bar is slim**: one row ≤ 64px at the card's foot (thumb · title/source · play/pause · next),
      a thin progress line on its top edge, hidden while a field has focus (the keyboard would float it mid-screen).
    - **A media page is the platform's watch page**: the media full width, a seek bar under it, then title and
      source, ONE row that fits: its actions as icons from the media vocabulary, tinted when on, then what comes next with its autoplay switch. The player block (media, seek, controls) is its own
      surface, flush to the top. Never text chips that scroll sideways.
    - **The header names the WIDGET.** The shells use `data.title` as the card's header only when the manifest
      declares `"live_title": true` — for a card whose content IS its identity (a document, a page). A player's
      current item is not.
  - Measured, not assumed: `tests/browser/e2e/mobile/render_widgets_on_a_phone.py` renders EVERY widget in the
    catalog — including this one, once it exists — at 390px with its real data and fails on horizontal overflow,
    anything escaping the screen, controls under 40px and inputs under 16px.
- **Language**: Spanish labels when the user speaks Spanish (numbers/dates in es too).
- **THE COMPONENT KIT — use it instead of inventing your own (`frontend/app/core/components.css`, V2-689).** It is
  loaded on every page, desktop and phone, and `hb-`/`hbk-` are the two class prefixes a widget is ALLOWED to
  reuse (`widgets/validator.py` exempts exactly those two from the collision gate, on purpose — this kit is
  offered to you). Reaching for it is both less code and the only way your widget looks like the rest of the
  product and repaints when the operator changes design profile:
  - **Button** — `hb-btn` plus exactly ONE variant: `hb-btn--primary` (accent; the ONE affirmative action of a
    screen), `hb-btn--secondary` (the neutral companion — a «Back» is ALWAYS this), `hb-btn--ghost` (no box until
    hover, for toolbars), `hb-btn--danger` (red, **only** for something that destroys data; `--solid` for the
    action a confirmation dialog is about). `hb-btn--sm` for a dense row. Do not hand-roll a button: that is how
    fifteen widgets end up with fifteen heights.
  - **IconButton** — `hb-iconbtn`, with `--lg` (comfortable/touch), `--framed` (standing alone on a surface),
    `--danger`. Add a `title` to any icon whose meaning is not obvious — a tooltip is not optional on an icon.
  - **Toolbar** — `hb-toolbar` (+ `--sub` for a second band) with `hb-toolbar-title`, `hb-toolbar-sub`,
    `hb-toolbar-spacer`, `hb-toolbar-group` and `hb-toolbar-sep` (a separator has to mark a change of PURPOSE;
    it is not decoration between icons).
  - **Your widget's BAR — one line, then rows, then a menu (V2-882).** The one bar a widget adds is the house
    bar, never a `display:flex;flex-wrap:wrap` of your own (*the validation gate rejects a class named `…bar`
    that wraps*). Mark its parts in ORDER OF IMPORTANCE — `hb-bar-lead` (the primary control and the navigation:
    a section switch, ‹ Today ›, a search box) · `hb-bar-title` (the content's title: a date range, a folder
    trail) · `hb-bar-tray` holding `hb-bar-views` (the view switcher) and `hb-bar-aux` (the least important:
    account, provider icons, the plug) — and make it live with `import { bar } from "/frontend/app/lib/toolbar.js"`
    → `bar(el, {more: tt("more", null, "More")})`. It is ONE line while everything fits; when it does not, it
    takes the declared steps in order, measured on the bar itself (no breakpoint of yours): **(1)** the compact
    faces — an element marked `hb-wide` hides and its `hb-narrow` twin shows (four tabs → one `<select>`), a
    `hb-bar-label` beside a `hb-bar-icon` goes; **(2)** `hb-bar-aux` takes a second row on the bar's right edge;
    **(3)** under 480px, or when two rows still do not fit, the tray folds into ONE ⋯ menu that unfolds, and the
    title takes its own row. The lead and the title are always visible; there is never a third row. A content
    tooltip is `data-hb-tip` + `aria-label` with `tips(scroller)` from the same module — a `title` is drawn by the
    operating system and can land over the bar. Full rule: note `docs/conventions/zaelar-widget-header-standard`
    §«One line, then rows, then menus».
  - **Panel / Card** — `hb-panel` (+ `hb-panel-head`, `hb-panel-title`, `hb-panel-note`) and `hb-card`
    (+ `hb-card--interactive`, `.is-selected`). They already sit on the right rungs of the ladder.
  - **Tabs** — `hb-tabs` / `hb-tab` (+ `.is-on`). **Breadcrumbs** — `hb-crumbs` / `hb-crumb` / `hb-crumb-sep` /
    `hb-crumb-cur`: use them whenever your widget has a screen you can go «back» from, so it always says where
    back goes.
  - **Fields** — `hb-input`, `hb-select`, `hb-textarea`, wrapped in `hb-field` with `hb-label` and `hb-hint`.
  - **StatusBadge** — `hb-badge` (+ `--ok`, `--warn`, `--error`, `--info`, `--accent`, `--bare` to drop the dot).
  - **Divider / section title / empty state** — `hb-divider`, `hb-sectitle`, `hb-empty-state`.
  The older `hbk-*` kit still works and is fine for a quick list: `hbk-card`, `hbk-hd` (header row: `<b>` title +
  `.hbk-sub`, `.hbk-sub.hbk-right` for a trailing timestamp), `hbk-muted`, `hbk-empty`, `hbk-chip`, `hbk-btn`.
- **Every interactive element needs five states**: default, hover, active, **keyboard focus** and disabled. The
  components above give you all five; if you write your own control, give it a hover, a `:focus-visible` carrying
  `box-shadow:var(--hb-focus-ring)`, and a disabled face that actually reads as disabled (a control that looks
  live and does nothing is worse than one that is visibly off).

## Hard rules

- **A card only a search fills declares `"fill"`** (V2-832): `{"tool": "<turn tool>", "filled_by": "<view field>"}` when a
  turn tool fills it (the picture viewer), or `{"action": "<its action>", "key": "<payload key>", "filled_by": "<view
  field>"}` when its own search does (the video catalogue). It is EMPTY while its view has no `filled_by`; an order on
  it while empty becomes that search. One reader, `nucleo/acts/fill.py` — the engine never names a card for this.
- **Declare `"screens"` in `manifest.json`** (V2-792 — one agent open on the computer AND the phone at once):
  `"shared"` for a reflection of data (calendar, list, contacts, map, results): open on any number of screens, opens
  where it was asked, the others get a chip, every copy shows the same data live. `"single"` for anything that takes
  the device's sound or picture (video, music, recording): it lives on one screen and asking for it from another
  screen MOVES it there (the old one stops and closes). `runtime.output` ⇒ `"single"` (the gate enforces it). The host
  does the moving: a widget never detects other screens itself. A `"shared"` widget may be MOUNTED TWICE at the same
  time (one copy per screen), so the truth lives in `data.py` and changes only through actions — never keep
  authoritative state in the browser (a JS variable, localStorage). Policy: `widgets/screen_policy.py`. Before calling it
  done: `python -m tests.widget_harness --two-screens <id>` (a desktop and a phone browser) and the operator's manual pass
  (`--manual <id>`) — note `docs/ops/zaelar-two-screen-test`.
- **Declare `"state"` in `manifest.json`** (V2-884 — REQUIRED, the gate rejects a manifest without it): what the card's
  face SHOWS, as its surface reports it per screen — the brain reads that, never the last order. `"order"` names the
  store keys your handlers write (what was asked); `"report"` declares the fields the card says, each typed (`bool`,
  `int:lo-hi`, `enum:a|b`, `id`, `text:N` ≤ 60), with `follows` (the order key or keys it confirms: `?ordered` until that
  screen drew it) and `rest` (left out of the line when at rest); optional `"facts"` are derived by `facts(order,
  report)` in `data.py`. In `widget.js`, after every paint: `ctx.state({...}, {applied: true})`; a change by his hand
  that does not re-render (scroll, zoom) calls it without `applied`. Report what was PAINTED, never the stored order. A
  face nothing moves: `"state": {"static": "<why>"}`. A third party's page the host shows (address, title) is
  `"by": "host"` — said by the host from `_host`, never by the card. Never `"adopt"` on a `"shared"` app. Mechanism:
  `widgets/state.py` · `state_decl.py` · `state_render.py`; references: `agenda`, `timer`, `navegador`.
- **Self-contained**: no external libraries, no CDN, no network from `widget.js`. The imports from outside your folder are the app shell's icon set, written exactly `import * as I from "/frontend/app/lib/icons.js";`, and its bar, `import { bar, tips } from "/frontend/app/lib/toolbar.js";` (any other spelling is refused by the gate) — use its glyphs instead of drawing your own, and its bar instead of a toolbar of your own. Inject your `<style>` once (id-guarded).
- **Security**: any web/3rd-party/user text → build DOM with `textContent` (NEVER `innerHTML` for untrusted data).
- **Class names must not collide with `frontend/app/styles.css`'s global classes** (checked by the generator's
  validation gate — see below). Scoping your rules under your own root wrapper (`.hb-msg .conn{...}`) does NOT
  protect you: the element still has `class="conn"`, and if the app-wide stylesheet ALSO has a bare `.conn{...}`
  rule (no ancestor prefix), its properties apply too — CSS cascades per-property, not per-rule. This shipped as a
  real bug once: `mensajeria`'s own connection card used `.conn`, which collided with the app's bare
  `.conn{position:fixed;left:20px;bottom:14px;...}` (the mic/SSE status line) and got yanked out of the widget
  card to a fixed corner of the screen — looking like a second, detached window. Pick class names specific to your
  widget's own vocabulary (`.linkcard`, `.wicon`, not `.conn`/`.ic`/`.me`/`.item`/`.row` if a short generic name is
  already in wide use elsewhere).
- **Contract**: `widget.js` exports `render(el, data, ctx)`; `data.py` has `view_data(q="")` (stdlib only, never raises — it is executed as a smoke-test at generation time); `manifest.json` has `{id,version,title,description,whenToUse,keywords[],entry:"widget.js"}`; `__init__.py` empty.
- **Translation (V2-613; MANDATORY for a shipped widget since V2-694)**: `ctx.t(key, params?)` — a synchronous, in-memory lookup, never a network call — resolves a key from `i18n/genesis/en/ui.json`+`es.json` (add yours as `widgets.<id>.<key>`, same file BOTH bundles) into the operator's active UI language, falling back to English then to the literal key. `ctx.lang` (a getter, the raw active code like `"es"`) is for the rarer need that ISN'T a string swap — day/month names, date order, currency — hand it to `Intl.DateTimeFormat`/`NumberFormat` instead of hand-building a template that only reads right in one language's word order (`widgets/clock` is the reference: `Intl.DateTimeFormat(ctx.lang, {...})`, not a hardcoded Spanish day-name array). **A widget SHIPPED to every operator may not paint a single hardcoded sentence** — `tests/browser/unit/i18n/test_widget_keys.py` fails the build over one, in either direction: an accented literal outside a translation call, or ANY literal assigned to `textContent`/`title`/`placeholder`/`alt`/`ariaLabel`. The shape the catalog uses is a tiny local helper, `tt(key, params, fallback)`, where the FALLBACK is byte for byte the string that would otherwise have been hardcoded — so the widget still renders correctly outside the engine (a render test, a headless DOM stub) and only an engine with a bundle loaded shows the operator's language. ⚠️ A module-level TABLE of labels (`const STATUS = {ok: "Hecho"}`) is the trap: it is built once, at IMPORT time, before any `ctx` exists, so its text freezes in whatever language was active then and survives every later switch — make it a function and resolve per paint. Your widget's NAME is a translated string too (`widgets.<id>.name`), read by the canvas and by the voice resolver; the `manifest.json` `name` stays as the fallback and as an alias, so the word it shipped with never stops opening it. A one-off widget generated FOR this operator, after their language is already known, is already being written in it and needs none of this. Both are GETTERS/live functions on `ctx`, so `render()` can be called again after a language switch (the host does this automatically for every open card) and see the new language without a data change.
- **If `data.py` also has `apply_action(action, payload)` (any mutation beyond pure read), declare EVERY action in `manifest.json` under `"actions"`: `{"add_meeting": {"desc": "one line", "payload": {"field": "type/example"}}, ...}` — one entry per action, no more, no less. ALSO add a top-level `"usage"` one-liner (how the brain should drive the widget: which action for which intent). This is the widget's DATA API — how the FlashBrain calls it via `[[widget.data:ID]]{"action":"add_meeting","payload":{...}}[[/widget.data]]`. An action NOT declared here is invisible to the brain even if `apply_action` accepts it; a declared action `apply_action` does NOT handle is a dead entry — **the validation gate REJECTS either mismatch** (`widgets/validator_actions.py::_validate_actions_sync`), so keep `actions` and `apply_action` in sync. Keep `desc` short (it's injected into the brain's prompt every turn) and `payload` a flat example shape, not a JSON-schema.
  - **A choice he makes in words is a field with its values declared, never a table of his words.** «On foot or by
    car», «avoid tolls»: the action's `payload` declares the field and its values (`"mode": "car|walk|bike"`), and the
    voice model fills it from what he said, in any language. A widget that maps his phrases itself (`_mode_of`, a set
    of «no toll» words) works in one language and one phrasing, and decides by words where a declared value exists.
  - **`desc` is what the action IS, ≤ 200 characters (V2-778, 2026-10-02).** The screen question that routes an order
    reads only the first `turn_brief.MAX_DESC_CHARS` (200) of `desc` — whatever is past that is beheaded silently, and
    three live sessions paid for it (V2-742, V2-753, V2-755). The payload's rules (a repeat, a date range, what a field
    means) go in that field's own text under `payload`; `hint` is a few words beside the name (`brief.HINT_MAX`). The
    old `how` field had no reader left and was removed (V2-950). The beheaded-descriptor count only goes down.
  - **`apply_action` is a TABLE, never an if-chain (V2-778 F1-12, 2026-10-01).** One small function per action —
    `def _a_<name>(action: str, p: dict) -> dict:` — a module-level dict LITERAL `ACTIONS = {"add": _a_add,
    "done": _a_done}` in `data.py` (several names may share one function), and `apply_action` is only the lookup:
    `handler = ACTIONS.get(action) if isinstance(action, str) else None`, `{"ok": False, "error":
    "unknown_action", "action": action}` when there is none, `handler(action, p)` otherwise. The gate
    (`widgets/validator_actions._table_actions`) reads the table's KEYS as the handled actions, so it must stay a plain
    `{"name": fn}` literal — a comprehension or a dict built at runtime is a dispatch the gate cannot read, and
    an unreadable dispatch fail-opens: the contract check switches off without a sound. When `data.py` grows,
    the handlers move to a sibling `actions.py` that reads `data` through an alias (`from . import data as
    _d`; `_d.<name>`), and `data.py` imports them back under their names before the table. Reference:
    `widgets/musica/data.py` + `widgets/musica/actions.py`. Why: the six catalog widgets had grown 270-560-line
    `apply_action` if-chains where one branch's edit could silently fall through into the next; a table makes
    each action a function that is read, tested and sized on its own. The older if-chain still validates (the
    catalog is being converted one widget at a time), but nothing new is written that way.
  - **Every declared action is a DATA-OP the FlashBrain runs itself, instantly** (V2-025) — a data mutation is NEVER escalated to a code agent. The FlashBrain invokes it via the function-calling tool `widget_data(widget_id, action, item, payload)` (V2-026 — reliable; the inline `[[widget.data]]` tag is only a fallback). The only thing you mark is IRREVERSIBILITY: add **`"confirm": true`** (alias `"irreversible": true`) to an action ONLY if it has real, non-undoable consequences (pay, send, publish, delete-all, empty) — the FlashBrain still does it, but asks the operator for a yes/no first. Leave reversible edits (add, done, snooze, drop, mute) bare. The canonical semantics live in `widgets/actions.py`. The legacy `"safe": true|false` flag still parses (both map to a direct data-op now) but is **deprecated — do not emit it**; use `"confirm"` for the irreversible ones. `widgets/agenda/manifest.json` is the reference (`add_meeting` bare, `drop_project` `confirm:true`, plus a `usage` line).
  - **A STEP is declared `"repeatable": true`** (V2-795) — an action where each call is one more step (`next`, `previous`, `volume_up`, a relative `seek`). The same call again a few seconds later is then a new order, never the previous turn's op dragged along: the anti-drag guard (`nucleo/flash/data_ops.is_context_bleed`) reads this flag and nothing else. Do not mark an action that WRITES a row (`add_meeting`): there a duplicate is exactly what the guard exists to stop. An op the card fires about itself (`ended`, `enrich_art`) is `"internal": true` and is never offered to the model.
  - **Two hands, one declaration — the row contract (V2-965, `widgets/check/ids.py`).** His voice and hand act on the screen; a worker acts on the data and has no screen; both call the SAME actions. (1) Every row lives in a declared collection keyed by a STABLE id (`"collections": {"<rows>": {"id": "<key>", "via": {"delete": "<act>", "patch": "<act>"}}}`), never by a place (`n`, `index`); every action that touches an existing row declares that id as its `ref`, and no payload takes a place. (2) A place («the third one») is only the screen's alias: `ref_index()` publishes the rows in the order the screen paints them, each with its id, and `widgets/refs.py` turns the place into the id before the action runs — a worker sends the id it got from `rows.list`. (3) `"worker": false` only on an action that changes just what his screen shows (`view`, or one that lives on a screen, `on`) or the card's own bookkeeping (`internal`); a data operation is never closed to the worker. An action whose choice is not obvious says when to use it in `usage` (messaging's `reply` vs `send_to`). The check refuses a draft that breaks any of these (a fork may keep only what its shipped twin still carries); an installed widget built before the rule keeps working for him and loses the offending actions on the worker's side, said in the log (`python -m widgets.check --installed` lists them).
  - **If an action targets an EXISTING item, SAY WHICH payload key names it: `"ref": "<key>"` in the action spec** — or `"ref": {"key": "<key>", "open": true, "optional": true}` when it needs more: `optional` = the action also runs with no row named (it then acts on the current one); `open` = the key also takes a value that is not a row (a free query, a URL) and the widget handles it. The door (`widgets/refs.py`) resolves a row by IDENTITY only — its id, or (on his screen) the number its card prints or its exact name (label or `also`); anything else goes back to the calling model as the near rows `{item, label, hint}`, and the model calls again with the `item` of the one he means (INI-083 H5). Never by word overlap. `widgets/refs.py` also accepts the older convention (a key whose name ends in `id`: `taskId`, `projectId`, `chatId`) — but a key named anything else is invisible without `ref`, and invisible here does not fail loudly: `resolve()` answers "nothing to resolve" and hands the widget an EMPTY payload whatever the operator said. Measured live (V2-595): `youtube.play_item` declares the key `item`, published its `ref_index()` rows for weeks, and answered `item_not_found` to «play the first one» over a list of five.
  - **An act that makes something TO COME (an appointment, a reminder, a task with a day) refuses an instant that has already passed**, because only your widget knows the instant its fields name (the day and the hour travel apart). Define `would_refuse(action, payload)` in `data.py`: every door a MODEL writes through reads it before acting (`contract.would_refuse`, from `server_api.brain_action` and the confirmation doors), and your `apply_action` does NOT repeat it — a slot he picks himself on the screen is his choice, not a model's guess, and it saves. The refusal: return `{"ok": False, "error": "in_the_past", "resolved": "wed 2026-12-09 09:00", "next": "wed 2026-12-16 09:00", "detail": "…"}` — the instant you resolved and the same weekday one week on, in the day field's form — with no `message`: the model calls again with `next` or asks him, and nothing is said for it (`widgets.contract.IN_THE_PAST`; the agenda's `widgets/agenda/past.py` is the reference). An act that may record what already happened declares a `happened` bool in its payload and keeps the row when it is true. Two limits: an overdue task a model writes as still pending is refused and asked about (it is not `happened`); beyond the 8 days of DAYS the model computes the code itself, at the cost of a retry when it gets it wrong.
  - **If any action targets an EXISTING item by an id (a `taskId`/`projectId`/`chatId` in its payload), add `def ref_index() -> list[dict]` to `data.py`** returning the widget's LIVE referenceable items as `[{"id","label","field"[,"hint"]}]` (`field` = the payload key that identifies it, e.g. `"taskId"`; `label` = human text to match; only current items — skip done/dropped). This lets `widgets/refs.py` resolve a natural-language reference the operator speaks ("the daemon task") to the real id — the model NEVER guesses ids (V2-026). Without it, actions that take an item id can't be driven reliably by voice. `widgets/agenda/data.py:ref_index()` is the reference. Also normalise any relative dates/times the operator might speak inside the widget layer (see `agenda.data._resolve_date/_resolve_time`), so a meeting "tomorrow at five" lands correctly.
- **The screen's sensors (V2-870 P2, V2-890)**: `const d = await ctx.device()` gives the screen's location, motion and compass — the same code in a browser and in the native phone app. `d.capabilities()` → `["location","motion","heading"]` (what this screen has); `await d.location({precise})` → `{lat, lon, accuracy, altitude, heading, speed, at}`; `d.watchLocation(onFix)` → `stop()` (follows while the card is on screen); `await d.motion(onReading)` / `await d.heading(onDeg)` → `{stop}`. Every failure is a VALUE (`{error: "denied"|"unavailable"|"unsupported"|"timeout"}`), never a throw: show what the app cannot do instead of breaking. The system asks the permission on first use — call it from a tap the first time (iOS Safari requires a gesture for motion/compass). Nothing is stored by the door: a widget that keeps a track saves it through its own `ctx.action`. (Where the person is, coarse, already reaches the agent's state through the shell when his «Use my location» permission is on — V2-875 — so a widget answering «near me» can rely on the agent knowing the town without asking the device.) Stop every watcher when the card goes away.
- **Which screen this is, and taking it (INI-103-T7)**: `await ctx.screen()` gives this screen's id (the one the engine names screens by), so a card can tell work its own screen asked for from work another screen asked for (the map guides only on the screen that asked for the trip). `ctx.fullscreen()` makes the card cover its screen (on the phone every card already does: it comes to the front); call it only for what this screen asked for, never on a data push.
  - **What each screen has — read it, never assume it** (`await d.details()`; the app runs on every screen of the
    person, so the same code meets a desktop browser, a phone browser and the native app):

    | Sensor (`sensors.<name>`) | Native app — iPhone | Native app — iPad | Phone/desktop browser |
    |---|---|---|---|
    | `location` (one reading, follow on screen) | ✓ | ✓ (Wi-Fi iPads: approximate) | ✓ while the page is open |
    | `location` inside an `activity` (screen locked) | ✓ blue indicator shown | ✓ | ✗ foreground only |
    | `heart_rate` (Bluetooth strap or watch in «broadcast heart rate»; `{bpm, rr_ms?}`) | ✓ | ✓ | ✗ |
    | `motion_activity` (`{mode: walking·running·cycling·driving·stationary, confidence}`) | ✓ | ✓ most models | ✗ |
    | `altitude` (barometer, `{relative_m, pressure_kpa}`) | ✓ | ✓ most models | ✗ |
    | `motion` / `heading` (raw accelerometer, compass) | ✓ | ✓ | ✓ phones; desktops usually ✗ |
    | `camera`, `push` | not yet (`available: false`) | not yet | — |

    Android: same names when its build ships; until then `details().platform` is `"web"` there.
  - **An activity** — `await d.activity({sensors, label, kind}, onSample)` → `{stop, background}` or `{error}`.
    Samples are `{kind, t, seq, …}`: `location` `{lat, lon, accuracy_m, altitude_m?, speed_mps?, course_deg?}`,
    `heart_rate` `{bpm, rr_ms?}`, `motion_activity`, `altitude` as above. Start one ONLY from the person's tap or
    request (never on render), stop it with `stop()`, and keep the track through `ctx.action` into `data.py` (the
    card may be closed and reopened mid-ride; the native buffer hands over what was missed). Before the first
    activity with `heart_rate`, `await d.heartRateStraps()` → `{straps:[{id,name}], pick(id)}` lets the person pick
    the strap once. Never claim a reading you do not have: no strap → say so, do not draw a zero.
- **Background execution — decide this for EVERY widget (V2-034).** Does this widget's data change on its own, off-screen, so the operator could ask about it by voice without opening the card (an inbox, a feed, weather)? If NO (most widgets — a search box, a chart computed on read), leave it foreground-only: `view_data()` runs on demand, nothing else. If YES, declare a cycle in `manifest.json`: `"background": {"every": "1m"}` (also accepts `"1m"`/`"30s"`/`"1h"` or a number of seconds; **minimum 1s** — a fast feed 1m, weather 1h) and add `def tick(ctx=None):` to `data.py`. The scheduler calls `tick(ctx)` every cycle OFF the hot path — fetch/refresh, `store.save(...)` ONLY if data changed, and WRITE anything the operator might ask about into central memory THROUGH `ctx` (so data.py stays stdlib-only, no `import memory`): `ctx.remember(text, slot="<widget>:<key>")` — use a `slot` so it SUPERSEDES instead of piling up — or `ctx.ingest(source, entity, text)` for incoming items. `tick` must be cheap and never raise (a failing tick is isolated). A `backed` widget is already background (its owner self-schedules) and needs no `tick()`. Reference: `widgets/meteo-soria` (passive, `every:1h`, weather → `slot=weather:soria`) and `widgets/mensajeria` (backed, messages → memory → voice).
- **Does your widget PRODUCE something (V2-092)?** «Produce» = it keeps doing something after the operator stops
  looking: playing audio or video, recording, running a live process. If YES you MUST declare it — otherwise your
  widget keeps going with the agent STOPPED, and that shipped as a real bug (with the agent stopped, a YouTube
  video kept playing, restarted itself on page reload, and played over the music player at the same time):
  ```json
  "runtime": {
    "output": "audio",                                   // exclusive channel it takes (omit if it competes for none)
    "produce": ["load", "play", "restart", "unmute"],     // the actions that START it producing
    "suspend": "pause",                                  // the action that makes it STOP
    "active_when": {"videoId": true, "paused": false}     // how "it is producing" reads from view_data()
  }
  ```
  `suspend` and every `produce` entry must be REAL declared actions (a typo here = a stop that stops nothing, and it
  would fail silently). `active_when` may be a LIST of conditions when a widget can produce more than one way (AND
  inside one, OR between them); it accepts dotted paths (`yt.paused`). With that declared, three things come free
  via `widgets/producers.py`: the global stop suspends you, taking the `output` channel silences whoever else had it
  (the speaker is ONE), and the server refuses your `produce` actions while the agent is stopped.
  **Also gate it in `widget.js`**: `ctx.running === false` means the agent is stopped, so do NOT autoplay on mount —
  and for an `<iframe>`, leave `autoplay=0` out of the `src` itself, because a pause sent afterwards arrives late and
  the first instant is audible. Read it as "stopped only if explicitly false" (an old `ctx` has no such field).
- **Isolation is the prime directive — a widget must NEVER be able to break the rest of the system.** Stay inside your own folder for CODE. Stay inside your own `widgets/_data/<your-id>/` directory for DATA — no background threads, no long-lived connections/websockets, no imports from `voice/`/`brains/`/`server/`, no writing anywhere else on disk. A crash in your `view_data`/`render` must degrade to an empty state, never take down the canvas or another widget.
- **Persistence = INDEPENDENT per widget, in its OWN data directory** (the ideal, chosen deliberately, and kept separate from your CODE folder on purpose — `[[modify]]`/`[[delete]]`/regeneration rewrite `widgets/<id>/`, so data living there would be destroyed by your next edit). Use the shared helper `from .. import store`:
  - `store.load("<id>", {})` / `store.save("<id>", db)` — atomic JSON at `widgets/_data/<id>/state.json`, one directory per widget.
  - `store.data_dir("<id>")` — the directory itself, for anything beyond a flat JSON (media/, attachments, a criteria file the voice can edit) — still 100% isolated to your own namespace, never write outside it.
  NEVER a single shared blob — that would couple widgets and let one corrupt another. To READ system-produced data (e.g. `.meshkore/logs/`) read it with stdlib; don't copy it into your store. Prefer deriving on read; persist only what can't be recomputed.
- **Communication is brain-mediated.** Widgets are dumb and never talk to each other. The brain is the only orchestrator (it reads one widget's data and pushes to another via its tag protocol; the FlashBrain runs the declared data-ops, the SlowBrain writes/changes the widget's code). Do not add cross-widget calls or an event bus.
- **This contract describes PASSIVE widgets** — a single writer (the widget's own `ctx.action`/the brain), no background process. A widget that needs a genuinely live backend (an open connection to an external service, a poller, something that changes state on its own between user actions) is a different, more advanced shape — see note `docs/modules/zaelar-modules` §Widgets ("backed" widgets, designed 2026-07-07, not yet wired) before attempting one; don't improvise a background thread inside a passive widget's `data.py`.
- **No polling, ever.** `widget.js` already can't fetch its own data (network from JS is banned outright — see below), so there's never a reason to poll. The host (`desktop.js`) re-renders your widget automatically, exactly once, whenever your `data.py` calls `store.save()` (any path: the widget's own `ctx.action`, or the brain via `[[widget.data]]`) — it's pushed over SSE, not polled. Your `render()` just needs to be safe to call repeatedly with fresh `data`. (A `setInterval` purely for a LOCAL cosmetic tick with no data implications — a clock face, a countdown display — is fine, e.g. `clock`/`agenda`/`timer`; that's not polling.)
- **A screen change is ONE transition, and it belongs to the WIDGET, not to whoever asked (V2-626).** If your `render()` has module-level state that can hide the main face — a setup screen, a detail view, a pending confirmation — then changing what the widget is showing must go through a SINGLE function that resets all of it, and every entry point (a click, the title, a view the brain pushed through your declared action) must call that function. Do not clear those flags inline in each handler: the next entry point will not know, and it will fail SILENTLY — the header changes, the body does not, and there is no error anywhere. This is state mechanics, so it must not depend on which caller triggered it. Real bug: messaging lit the email icon by voice and left the WhatsApp connector screen underneath it, because the click path cleared the screen inline and the pushed-view path never learned to.
- **Keywords**: keep them PRECISE and non-overlapping with other widgets (e.g. a clock owns `hora/reloj`, NOT `tiempo` — that's weather). Avoid generic words that collide — validation REJECTS a manifest whose keywords are ALL already owned by other widgets.
- **Harness**: `make test-widgets` runs every widget through contract + golden `view_data()` shape + ES-module parse. `golden.json` in your folder is the recorded shape snapshot — if you intentionally change `view_data()`'s shape, delete it so the harness re-records it.

## Memory — DO NOT make the user repeat themselves
- Each widget folder has a **`notes.md`** = the running log of decisions and constraints for THIS widget.
- **Before editing**: READ `widgets/<id>/notes.md`. Treat every line as a standing decision — **never undo or regress** a recorded choice (e.g. if it says "horizontal hours, NOT vertical", keep it horizontal).
- **After editing**: APPEND one short bullet to `widgets/<id>/notes.md` recording what was asked + any constraint stated ("user wants X; rejected Y"). Keep it terse.
- The point: the next session reads notes.md and continues in the same direction instead of looping back to rejected ideas.
