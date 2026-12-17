# map — notes

- 2026-09-26 · Built for the operator's demo script («Find me three things I might enjoy doing this weekend» →
  «Show them on a map»); before it the agent said «I don't have a map widget».
- The built-in map uses the shared widget store. Each workspace keeps its own saved places, travel preferences,
  pins and latest provider report. The temporary pins and the saved collection both expose `placeId`.
  Clearing the map resets the pins and trip. Saved names and aliases remain available offline until forgotten.
- Save by pin id, supplied coordinates or address. Updating a saved place requires its saved id. Names and aliases
  match exactly after Unicode normalization, case folding and spacing. A stale id is never sent to a geocoder.
- Photon, Nominatim and Open-Meteo share a deadline. An explicit provider check uses public sample locations.
  It records only the provider, outcome, duration and check time. The screen draws OpenStreetMap tiles.
- The travel mode and optional starting point determine external links. Driving guidance uses the active device
  location. A mode or origin change replaces the current trip and invalidates earlier route requests.
  Walking, cycling and public transport offer external directions without car estimates.
- The view fits every pin and re-fits on resize (one ResizeObserver per card). Pins and rows select through
  ctx.action("select").
- 2026-11-11 V2-877 #8 / V2-876 P-41: the base map is ALWAYS drawn — empty, it opens on `area` (his `here`, rounded, from `view_data`) or the world, with the request in a note over it. Zoom +/− at the bottom-right corner (44pt); one-finger pan with pointer events, the view marked `[data-hpan]` so the phone deck leaves the swipe to it and still pages from the screen edge (V2-124). The camera survives data pushes and resets when the places change. Attribution is OpenStreetMap's (the CARTO line was stale since the tiles moved).
- 2026-11-11 V2-879 O1: `show`/`add` take `rows` — the results sheet's rows by number, title or "all" — resolved
  server-side in `sheet.py` from the sheet's own data, each row's link kept. Over a sheet on screen or still filling,
  a free place is kept only when it is a row of it or he named it (`nucleo.his_words`); the model's own places are
  refused with what the sheet holds, nothing painted. `fills: [rows, places]` lets the one funnel
  (`widgets/empty_act.py`) judge a call that carries only modifiers (`title`, `near`) as filling nothing.
- Navigation by car accepts an existing pin id, an address, coordinates or a shared map link. A link's camera
  centre is never a pin. The canvas owns full screen. Navigation opens on the destination and requires a per-trip routing provider opt-in and Start GPS
  on the device that should guide. The shared store holds the destination and trip id alongside the previous pins.
  Only the requesting screen follows the live position. It sends a fix through the widget action for OSRM routing
  at departure or off route. Progress between requests is computed on the screen. Arrival, stop, hiding the map
  and leaving the card release the watcher. Returning to the same visible trip resumes its local watcher automatically. A new trip rejects requests for the previous one.
- The route ends at the last accessible road point. If it is more than 20 metres from the requested destination,
  the screen reports road_end and the straight-line gap instead of claiming arrival. Time and distance estimates
  cover the road only. GPS fixes used by the planner travel as structured points outside scalar action summaries.
- 2026-12-17 V2-976: Nominatim leads the geocoders because it ranks homonyms by prominence; a bare «Torre Eiffel»
  had resolved through Photon to a street of that name elsewhere. Each geocoder declares its least interval between
  calls (`travel.GEOCODERS`, Nominatim 1 s); one whose interval is running is skipped, never waited for, so a burst of
  places falls to Photon inside the deadline. Open: homonyms of similar prominence («Plaza Mayor») need proximity,
  which would send his area to a third party — not decided.
