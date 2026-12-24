- Request history: this widget is the generic presentation surface for real search/research results. It never searches
  by itself; workers, the browser, or the brain deliver data through declared actions.
- Early fixes added visible `price`, image support, result counts, and item selection without inventing local fallback
  data. The old assumption that `[[push:results]]` could fill this surface was false: that channel was blocked by the
  provider path, so the widget was redesigned around persisted declared actions.
- Since 2026-08-02, `view_data()` returns the last delivered payload from store. With nothing delivered it returns a
  blank sheet, never demo project data. Delivery uses `present`, `append`, `clear`, and `choose`; `ref_index()` exposes
  real persisted items so the brain can distinguish "open with data" from "open and empty".
- Since 2026-08-12, the sheet has four persistent tabs:
  - Results: cards and one item's full record.
  - Summary: work state, explored/discarded counts, and milestones.
  - Sources: each attempted website/source and what happened there.
  - Criteria: the task as executed, including operator corrections.
- The card supports dynamic records through a closed block vocabulary (`text`, `facts`, `chips`, `gallery`, `meter`,
  `table`, `link`, `section`). Raw worker HTML is never accepted; everything renders through `textContent`.
- The widget is fluid-width and lets the canvas own sizing. The manifest declares preferred size; maximized in-app mode
  preserves the orb/chat, while native fullscreen is opt-in for widgets that explicitly request it.
- Documentation is split by audience: compact `usage` for every prompt, and detailed `worker_guide` only when a worker
  asks for widget details. Keep prompt-facing docs minimal and measured.
- Presentation quality rules:
  - The task title belongs in the card header; do not repeat generic catalog names such as "Results".
  - Clip long headers safely, preserving the full text in Criteria when needed.
  - Use tabular numerals for comparable values.
  - Keep lists scannable; heavy blocks belong in detail view.
  - Sources are irreplaceable audit data and should survive digest clipping before criteria do.
- Regression notes:
  - Always run `node --check` on widget JS. Backticks inside template literals broke production more than once.
  - Tests should exercise data through `apply_action`/`view_data`, not by rendering raw unsanitized fixtures.
  - Layout calculations must use the same CSS variables that paint the grid; duplicated numeric spacing caused a lost
    column when spacing changed.

## V2-571 (2026-09-03) — the browser lives INSIDE the process tab
- Operator redesign: a browser task and this sheet are ONE flow, so the separate `navegador::tN` monitor card no
  longer opens for an errand with a sheet. The PROCESS tab embeds the browser instead: capture top-left
  (`/widgets/navegador/asset/shot-<tid>.png`, cache-busted by `shot_rev`, refreshed by SSE — the task registry
  notifies this sheet's card on every view change), the search FILTERS (criteria.hard + changes) beside it, and
  the event feed below in REVERSE chronological order (newest first — the first line is what happens NOW).
- `data.browser` is DERIVED per read (`live._browser` → `dispatch.sheet_browser`), never persisted: a stored
  capture would outlive its browser. `{}` once the errand ends; the tab keeps only its persisted history.
- The browser's interaction moved here too: `auth_done` (declared action) forwards «Ya he iniciado sesión» to the
  navegador owner's mailbox via `widgets/supervisor.enqueue` — the sheet never writes the browser's state. A
  pending question renders with «the task is waiting for your answer» — it names no channel: no voice turn
  collects it, and where the page lives differs (a local window, or a browser away from him in the cloud); a wall renders with its reason.
- V2-797: only a tab NO errand drives keeps its monitor card (manual browsing), or an errand whose deliverable is
  not a sheet. An errand's tab opens no card at start; a wall or a login raises (opens) the errand's sheet.

## 2026-09-05 — nota de DISEÑO del operador (sesión 0e3a42d6, rel 2282121-2304882): filas con VÍDEO

Pedido explícito «para el desarrollador, no lo implementes en vivo»: cuando una fila de la hoja es un
VÍDEO (resultados de búsqueda de vídeos que acaben aquí, o fichas con vídeo), el formato actual pinta la
imagen «poco alta y demasiado ancha» (el `.hr-img` de 100%×128px con object-fit cover aplasta un 16:9).
Su fórmula: **miniatura a la IZQUIERDA con la proporción del vídeo (16:9), textos a la DERECHA**
(título/canal/duración), en fila horizontal — no la tarjeta vertical genérica. Tocaría `makeCard` +
`.hr-img` con una variante por tipo de item (p. ej. `it.kind === "video"`), y el grid de `gridStyle`.
Sin construir a propósito; cuando se haga, nodo de RENDERIZADO (el layout solo se mide pintándolo).

## V2-797 (2026-10-26) — a layout system, not character budgets
- The sheet no longer budgets characters per field (title 34, subtitle 70). Fields are stored whole up to a
  STORAGE cap (`presentation.DEFAULTS`); the presentation audit reports data quality only (shape, links, `columns`).
- One card template for every result: plate (photo layouts) · title · subtitle · meta chips (score, badge, declared
  `meta`, else the first three facts) · foot (price + «Ver detalle»). Every card is a container (`hrcard`): text is
  clamped to its lines for its real width, «Ver todo» appears only when something was cut and shows it whole.
- `split` stacks when the GRID is one column (<430px) or the card's content box is under 340px.
- A missing or dead photo keeps its plate with a monogram, so a row never mixes shapes.
- Tokens: the local scale maps onto palette.css (`--sp-*`, `--fs-*`, `--hb-r-*`); a card is `--hb-bg-soft` on the
  sheet's `--hb-bg`. Rendered contract: `tests/browser/e2e/widgets/test_a_result_card_fits_any_space.py` (node 4.274).
- 2026-11-11 V2-877 #9 / V2-876 P-40: the sheet paints only fields addressed to HIM — no `summary.state` (process status), no `quality_bar` / `min_candidates` (the worker's checklist and budget), an engine-filed rejection shows `reason` (one line per filer, i18n), worker ticks stripped, a tab with nothing to read hidden. Phone (`.zm-scroll`): one result per row, title 16 / source 14, 44px actions; a missing photo is a neutral tile, never an initial.

## 2026-12-24 · review for the next core (V2-980-T15)

- Fixed: `scroll` reads a declared value set (`types.where`: down · up · top · bottom), never his words — the word
  table read Spanish only and sent «go to the end» down; anything else is refused naming the field. `choose` says
  what it does (any sheet; `choosable` only adds click-to-choose). `usage` named an `index` field that does not exist:
  a place goes in `pos`. `layout` keeps its declared aliases (V2-754): the model once sent the whole declaration as the value; that stays open, the door refuses it. `list` has a hint.
  `tab` and the worker's report acts (`sources`, `progress`, `rejected`) say which one SHOWS and which one files:
  «show me the sources» ran `sources` (a write, worker's work) in 4 of 8 runs.
- Open, the core's (INI-104): the change judge reads only act names (`nucleo/request/asked.py`), so «I'll take the
  third one» is sometimes refused `not_requested` on `choose`; no act can be offered to workers alone, so the report
  acts stay in the conversation's list. An opened record's end state reads the card's report: unknown until painted.
- Seams (14 modules, 48 import sites): `widgets.{store,say,presentation,supervisor,enums,runtime}` and `i18n` (the
  platform); `voice.observer.emit` (6 sites, events); `nucleo.dispatch` (the live process and browser of its errand),
  `nucleo.circuit.{ledger,reopen}`, `nucleo.consequence`, `nucleo.errands.first_rows_notice` (the errand it belongs
  to); `search.{candidacy,asked,excluded,row_fit,public_fetch}`, `scrape.extract`, `rules` (what is a candidate, its
  pictures, what he ruled out); `observability.identity` (the summary's audit strip). None is new.
- Proof that travels: `phrases.json` (es and en), run by text from outside the engine.
