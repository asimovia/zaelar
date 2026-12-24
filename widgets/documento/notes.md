# documento — notes

- **Created 2026-09-02 (V2-549)** on the operator's request: «a widget that is like a blank sheet, a generic
  one, to show other things — a PDF, an HTML, a recipe, a report we make — basically the square, and we fill it
  with the content». Explicit asks: it must be IN the widget list, and the code + its tools must stay LIGHT,
  «without overloading the prompts with skills, tools or other things».
- **Three kinds, closed on purpose**: `markdown` (default), `html`, `pdf`. A fourth kind means a fourth
  renderer inside a widget whose whole value is being small. Photos → `imagenes`. A live page → `navegador`.
  Several options to compare → `results`. Those borders are written into `whenToUse`; do not blur them.
- **The frontier with `results` is WHAT the answer is, not what it contains**: `results` = a set you compare
  (cards, sources, criteria); `documento` = ONE thing you read. The operator's own example: «I asked for a
  recipe and it brought a list of recipes — I only ordered one, and I trust its criteria».
- **No new tool, no new skill.** Three declared actions (`show`, `append`, `clear`) and nothing else; the
  brain drives it with the generic `widget_data`. That was a stated constraint, not an implementation detail.
- **`show` and `append` are `view: true`** (V2-547): `show` is the action that IS this widget's purpose, and an
  unflagged one turns «enséñame la receta» into an empty card.
- **An empty `show` never blanks the sheet** — it returns an error instead (the `imagenes` rule). Leaving the
  operator staring at a blank card is worse than saying nothing arrived.
- **No `innerHTML` anywhere.** The html kind is parsed inert (DOMParser), then whitelisted; `class` and `style`
  are stripped on the way in so a foreign fragment lands in THIS sheet's typography and follows the live theme.
  If you ever need to keep an attribute, add it to the narrow per-tag list, never a blanket pass-through.
- **`prompt_digest` is the reason this beats a screenshot**: with the sheet open, «how much flour?» is a
  question about text we already hold. A PDF says outright that its inside is not readable from here rather
  than letting the model invent it.
- **`live_title: true`** — the card header shows the document's own title, so the body does not repeat it.
- **V2-644 (2026-09-09) — the sheet becomes a REPORT surface.** A sixth errand surface (`informe`) binds this
  widget to a task at commission time (`nucleo/docsheet.py` → `begin_task`/`retitle_task`/`finish_task`; never
  worker actions). While the errand runs, `view_data().process` is DERIVED per read from
  `dispatch.task_progress` (the results sheet's live-view pattern; `documento` declares `engine:` in its manifest for
  that deferred import); at finish the narrative is persisted. The card grows Proceso|Documento tabs only
  when a process exists — the plain V2-549 recipe renders unchanged. The document itself is PAPER now: a
  white page (fixed light palette scoped to `.hbd-sheet`) on the desk, whatever the host theme — the
  operator's own words («como un documento de Word o un PDF, con su fondo blanco»). Default tab: alive+empty
  → Proceso; body → Documento; finished+empty → Proceso (what happened beats a blank page). `process` is
  ALWAYS a dict in view_data — a None would freeze the golden's shape as NoneType and turn the harness red
  the first time a live engine had a bound errand.
- **V2-862 (2026-11-08) — a report is KEPT, and a chat reference reopens IT.** At the errand's end (finished or
  half done) `keep_task` writes the text to the library's documents shelf (the same `save_text` door as
  `save_to_library`, one owned file) and returns the sheet's fields for the task's `document` artifact
  (`nucleo/docsheet._keep`). This sheet holds ONE document and the next report overwrites it, so `restore` is how
  the reopen door (`nucleo/turn/task_recall._kept_document`) puts back the report a chat reference names. A PDF is
  never copied (it was never ours); an empty sheet keeps nothing. note `docs/modules/zaelar-chat-refs`.

- Every fresh sheet keeps the current store schema, including task changes, clearing and reopening an older report.

## 2026-12-24 · review for the next core (V2-980-T15)

- Fixed: «saved to your files» was a Spanish literal for every speaker; it is `widgets.documento.saved`, es and en.
- Acts against what he asks: show, add, go to a part, read aloud and go on, save to his files, empty. Nothing he
  would ask lacks an act with data behind it; printing or sharing have none.
- Seams (5 modules): `widgets.store`, `widgets.say`, `widgets.numbers_said` (the platform); `library.index` (saving
  into his files and keeping a report); `nucleo.dispatch` (the live process of a report errand);
  `nucleo.conversation_host.voice_mouth` (reading aloud, three sites). For INI-104: the core knows this widget
  (`nucleo/docsheet.py` binds a report errand to it, `nucleo/turn/task_recall` reopens a kept report).
- Proof that travels: `phrases.json` (es and en).
