# contactos — decision log

Read before editing; append after.

- 2026-09-01 · V2-541 · Born. ONE directory for every identity (person/place/company) — the operator's direct
  order: a favourite restaurant IS an entry here with `favorite` as a flag, never a per-kind list (the generated
  `restaurantes-favoritos-operador` widget was deleted the same day so only this one exists). Record shape
  follows the V2-523 plan (kind, parentId nesting, freeform group labels) so the eventual memory/state
  integration is a projection, not a rewrite.
- 2026-09-01 · The VIEW is an action from birth (`show_view`/`show_contact`, witness counter + `_VIEW_TTL_S`
  server-side) — the agenda's V2-540 lesson applied before the incident instead of after. `show_view` also
  RETURNS the matches (`result.matches`) so «¿cuál es mi restaurante favorito en Barcelona?» is one call.
- 2026-09-01 · `add_contact` dedups by normalized name+city (update, never duplicate — the V2-208 family);
  a nameless add is an ERROR that teaches the retry shape (V2-473: the write does not invent).
- 2026-09-01 · Group matching is containment over accent-stripped forms, both directions
  («fontanero» ↔ «fontaneros») — never a synonym table (no-hardcoded-understanding rule).

## 2026-09-04 — prompt_digest (V2-576)
The card publishes its contents to the turn prompt while open (refs.prompt_digest seam): counts,
view filter, rows. Born from the favourites session where the voice answered from stale memory
against the visible list and confabulated a view explanation. See CLAUDE.md decision V2-576.

## 2026-09-17 — V2-715 · the directory ORGANISES ITSELF, and a platform is a FILTER

His redesign order, with the card open on 2 688 contacts. Four things, and the first three are one idea:

1. **Two bars, counting the window.** «La barra del sistema parece un espacio desaprovechado… me vuelves a
   repetir un icono de contactos, el nombre de contactos.» The brand disc and the content title came off
   (the canvas header already says «Contactos»), the kind tab strip came off with them, and what is left is
   ONE bar: search · provider icons · plug. The house standard was amended, not broken — see
   note `docs/conventions/zaelar-widget-header-standard` §AMENDMENT.
2. **The rail is DERIVED.** «Un contacto nunca va a ser un lugar, con lo cual eso no tiene ningún sentido
   ahí… en la barra lateral es donde vayamos a desarrollar de forma dinámica todo lo que tenemos.» Kinds,
   labels, cities and the hidden shelf are TALLIED from the rows on screen; a section with nothing in it is
   not drawn, and a single kind is not a classification. The count lives on its row — «Todos (2 688)».
3. **A source icon FILTERS.** His own correction of the V2-699 shape he had asked for. Belonging is both
   halves — where the row came from AND where he can reach the person (`model.source_matches`) — so somebody
   typed here and later matched to a Telegram account IS a Telegram contact. An unlinked source keeps
   opening the connectors screen: there is nothing to filter and «conéctalo» is the only useful answer.
4. **The record grew.** `phones` / `emails`, several per entry, each with a free label; `phone`/`email` stay
   as the PRIMARY and `model.normalize` keeps the two in step in both directions, because four modules
   outside this widget read the scalar. Schema v1 → v2, migrated lazily and ROW BY ROW inside its own `try`
   (a raising migration degrades to the seed, which here is an empty address book).

Also: the LIST is capped at 120 rows with «ver más» (his directory is 2 688 and every row used to become a
DOM node on every keystroke); the hidden shelf became reachable and undoable; `link_contact` got a control
(it had existed with no button since V2-541); and `show_connectors` was added so the plug has a voice (renamed `show_sources` on 2026-10-04,
when connecting moved to the ⚙ Conectores section).

⚠️ **`show_view` had carried `kind` and `source` since V2-714 and `widget.js` read NEITHER** — the spoken
answer filtered and the card did not, which is the two-surfaces-disagreeing failure `prompt_digest` exists
to prevent. Found by a test, not by reading.

⚠️ **A click and a sentence are not the same filter.** A rail click means «show me THIS» and replaces the
whole selection; «mi restaurante favorito en Barcelona» is group + city + favourites at once. The first cut
of the rail was single-axis and broke exactly that case — the card holds all of them now, and only a click
clears the others.

**2026-10-05 — flags, categories and the way back.** An entry carries FLAGS (`model.FLAGS`: favorite, closed,
blocked, vip) — a STATE, apart from how it is filed (`groups`) and what it is (`kind`); `favorite` keeps its own
boolean because four modules read it, and `set_flag favorite` writes that field. A CATEGORY («personal»,
«restaurante») is a label said in a field of its own (`model.with_category`), and a place said by what it is
(`kind: "restaurante"`) is a place, no longer a person. `remove_contact` keeps the row in a bounded trash and
`restore_contact` brings it back with its id, withdrawing a Google deletion still queued for it. A pushed `kind`
is normalised on the server, because the card compares it literally («empresa» showed everything).

## Visible selection and membership

The detail view reports the local directory ID it painted. Resolve merged IDs before comparing
the selection. Two people can share a name and a previous paint can still be on screen.

A group can be addressable even when its roster is unavailable. The producer owns the evidence
for a complete read. Keep prior contacts on partial reads. A retained union supports an exact
count only when a complete enumeration covers it. Schema 6 invalidates unsupported certainty
on older imported groups without dropping their members or requiring a network refresh.

The members action reports a confirmed total separately from its bounded sample. A hidden or
missing row prevents confirmation. An unknown total must never be read as zero.

Group names can change or coincide across services. Only a source and its stable chat identifier
can link an imported roster to a directory row. Ambiguous old rows keep their data without
certifying membership. A local deletion, fold or restore cannot prove a remote membership change.

## 2026-12-22 — every read carries the row's id (INI-103-T5)

Every row a read hands the model — the record of one person, each of several, the short rows of a long
list and the digest — carries `[contactId <id>]` (`model.ref`), the field this widget's acts name a row
by. A read that gave a name and not the id left the model only a field the contract refuses. A
`show_view` the card cannot verify (`done_when_unreadable`) is said as asked, never as a card opened
(CRIT-CT18). Guard: `tests/browser/unit/contactos/test_a_read_person_carries_the_id_its_acts_ask.py`.

Its acts ask in the same words: `show_contact`'s `contactId` is «the one the read brings in brackets, never a
name». A verified screen act is said in plain past words (`acted_navigation`, «Ya tienes {card} en pantalla»),
and what an act answered (the opened card's phone) backs a figure the way a read's answer does
(`conversation/manager/act.py` keeps its evidence), so it is never cut to «I'll look that figure up».
