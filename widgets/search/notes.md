# search — decisions
- 2026-11-11 V2-877 #12: no request (opened from the catalog) = empty card, nothing fetched; no place in the words = his state (`here`, then `location`) or an honest question — never a constant town; the header ends («Done») and a 15 s deadline says the search did not finish.

## 2026-12-24 · review for the next core (V2-980-T15)

- Fixed: the second weather source looked the place up in Spanish for every speaker; it asks in his language.
- What a person asks of it: none of it is his to drive. It has no act, the conversation answers weather and web questions with
  its own search, and nothing in the engine opens it with a request (only the developer console,
  `window.zaelar.show('search', …)`). It fetches by itself (wttr.in, open-meteo, duckduckgo) outside the engine's one
  search door (`search/`) and outside `widgets.access`, with no `uses`. Proposed, not done: retire it, or make it the
  live view of the engine's search door. Its plain-text path still reads Spanish words (`WEATHER_KW`, «en X»).
- Seams (4 modules): `connectors.outcome` (every fetch reports), `i18n.runtime`, `widgets.say`, `memory.api` (his
  place, from his state).
