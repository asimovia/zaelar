# fotos — decision log

## V2-564 (2026-09-03) — first build

- Google Photos only, via the Picker API. Google shut off third-party read access to a user's *existing*
  library in March 2025 — there is no "browse the whole library" scope left for a third-party app. Apple
  Photos and Amazon Photos are catalog-only (`connectors/catalog/apple-photos.json`,
  `connectors/catalog/amazon-photos.json`, both `state: "not-possible"`) — no connector code for either.
- Everything this widget shows comes from `connectors/photos/store.py`, our own local index of what has been
  picked. Google is never a live source of truth for browsing/searching — only for the one-time import.
- Voice search v1 = date-range (past-oriented, `connectors/photos/service.py::_parse_date_hint`, NOT
  `nucleo/pulse/scheduler.py::parse_when`, which is future-only) + a trip label the operator gave a batch, or a
  filename. No visual content recognition. Stated in the manifest so the FlashBrain never claims it.
- The grid virtualizes real DOM nodes (windowed by scroll position, not just `loading="lazy"`) — the
  operator's own worry about a thousand photos on screen eating memory.
- NOT built this pass: a multi-provider picker screen inside the widget (only one real provider exists);
  visual content search; voice-reachability beyond what the manifest's declared actions already give.

## V2-980-T15 (2026-12-24) — the search takes fields, never words

- **The class fixed:** the widget decided by the request's words where a declared field can carry the value. The
  connector parsed dates from a Spanish/English word table and used the leftover words as a literal label, so
  «las fotos de junio» searched the label «las fotos de» and found nothing, and «last summer» or «hace dos años»
  were not understood. Now `search` takes `from` / `to` (calendar days the model computes) and `label`; the
  connector's `find` filters by them and the parser is gone. A bare year typed in the card's box is read by its
  FORMAT. Refusals are codes with an English `detail` (`nothing_to_search`, `bad_date`, `bad_range`,
  `label_too_long`, `label_missing`, `no_more`, `picker_unavailable`, `connector_unavailable`).
- **No yes to nothing:** asked by voice, `pick` cannot open Google's window (a browser opens one only inside a tap):
  it answers `opens: on_tap` and the card shows «Open the picker» while the session is pending. `label_batch` is
  verified on `last_batch_label` (the store's last batch), no longer unreadable. An empty search says «no imported
  photo matches this filter», not «no photos imported yet».
- **Store v2:** `active_filter` is `{from, to, label}`; a v1 filter migrates in memory (`_migrate`).
- **Open, proposed to the Architect:** `pick` is read as «choose this photo» after a search (the model sent
  `pick {id}`); renaming it, and an act to open one photo large, wait for his yes.

### What it reads from the engine (seams)

`widgets.store` (its state; the connector's index lives in the same data dir) · `i18n.langs.words`
(`hints.photo`, `apps.photos_offer`) · `connectors.photos.service` (`status`, `start_session`, `poll_session`,
`list_page`, `years`, `find`, `last_batch`, `label_last_batch`) and, without it, `connectors.photos.store.filter_items`.
The card: `ctx.t`, `ctx.action`, `ctx.state`, `ctx.connect` (the picker inside his tap), `ctx.openConnector`, the
house bar. The engine reads from it: `view_data`, `apply_action`, `spec_call`, `ref_index`, `prompt_digest`, `tick`.
