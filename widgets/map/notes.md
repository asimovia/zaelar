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
  centre is never a pin. The canvas owns full screen. 2026-12-21 INI-103-T7: `navigate` is the whole trip. The trip
  records the screen that asked (`guidance.dev`: the screen that tapped names itself through `ctx.screen`, a voice turn
  is the turn's screen); that screen takes its screen (`ctx.fullscreen`) and starts guiding by itself — no per-trip
  consent box, no Start tap. Another screen showing the same trip guides only on a tap there («Guide here»). The act is
  done when the asking screen reports `navigation=guiding` (`links` for walking, cycling and transit); `ready` no longer
  exists, so a prepared destination can never read as a trip under way. What stops it is reported as it is:
  `no_permission` (the platform refused), `no_position`, `no_route`, `location_off` (his `privacy.location` switch,
  checked in the engine in `directions` before any fix reaches a router). Repeating the order to the same destination,
  mode and origin keeps the trip and its id, and the trip moves to the screen asking now: the card repaints when
  `guidance.dev` changes, so the screen that no longer guides releases its GPS. The shared store holds the destination, trip id and asking screen
  alongside the previous pins. The screen sends a fix through the widget action at departure or off route; progress
  between requests is computed on the screen. Arrival, stop, hiding the map and leaving the card release the watcher.
  Returning to the same visible trip resumes its local watcher automatically. A new trip rejects requests for the
  previous one. Each turn is said once per step as he nears it (250 m, or as guidance starts): the screen words it
  and the internal `announce` action hands it to the out-of-turn mouth (`nucleo/pulse/say_soon`, ephemeral, never
  pushed or owed), keyed by trip, the route id the engine mints per calculation and step (a reroute's
  step 1, or another screen's, is another turn); a turn from a screen that no longer owns the trip is refused, and «Guide here» claims the
  trip by the same order. The route's voice is HIS setting (`muted`, top level of the map's store, not the trip's):
  `mute_guidance` / `unmute_guidance` — his words and the panel's 🔊 button take the same act — keep it across stop, a
  new destination, a reroute and a restart; an alert on the road (`kind: alert`) is never silenced. A turn handed to
  the mouth asserts it stands while his voice is on (`detail.asserts`, the card's own tell, `widgets/late_report`);
  his mute reports the contrary, and so does a trip that ends or is replaced (`apply_action`, the one place that
  sees the trip change; the same trip kept withdraws nothing), so every door that re-reads a line before it is said (`notice_ask.moot`) drops it
  (V2-980-T2). Limit, in the core: a run that already read the turn among the lines that ARRIVED may still carry it
  in its reply; the mute's receipt asks the model to say none. Limit: a slow act that starts on one trip and ends once another is under way may withdraw a
  valid turn of the new trip; its next turn is said. Limit: `late_report.retract` marks the whole widget, so his mute also
  withdraws a late report of the map still waiting; telling them apart needs the core, left as is. `report.fullscreen` is MEASURED after `ctx.fullscreen()` (the card's size
  against the window): `guiding` proves the guidance, not the full screen, which only a device run proves. Limit:
  with the phone locked the guidance pauses.
- The router is the installation's preference (`ZAELAR_MAP_ROUTER`, one of `navigation.ROUTERS`; an unknown name is
  ignored), the rest in their declared order as the fallback (CRIT-K46). Today only the public OSRM demo is declared.
- «Which one?» comes from the geocoder, never from his words: Nominatim returns up to five candidates with their
  prominence; a candidate that is another resolved place («name, locality») within 0.1 of the first's prominence is
  materially another destination, however near (no distance decides it), and `navigate` answers `ambiguous_destination` with the options as «name, locality». With one clear place
  the trip starts and the receipt says its name and locality. A geocoder that states no prominence (Photon, the city
  fallback) gives its first answer.
- The route starts at the road point nearest the fix it was asked from. A first fix off the road (indoors, a car
  park) guides from there: only moving away from that fix while off the road asks a new route, so snapping to the
  road never holds the start in «routing».
- The route ends at the last accessible road point. If it is more than 20 metres from the requested destination,
  the screen reports road_end and the straight-line gap instead of claiming arrival. Time and distance estimates
  cover the road only. GPS fixes used by the planner travel as structured points outside scalar action summaries.
- 2026-12-17 V2-976: Nominatim leads the geocoders because it ranks homonyms by prominence; a bare «Torre Eiffel»
  had resolved through Photon to a street of that name elsewhere. Each geocoder declares its least interval between
  calls (`travel.GEOCODERS`, Nominatim 1 s); one whose interval is running is skipped, never waited for, so a burst of
  places falls to Photon inside the deadline. Open: homonyms of similar prominence («Plaza Mayor») need proximity,
  which would send his area to a third party — not decided.

## 2026-12-22 — services in a busy engine, said states, one owner of «navegador» (INI-103-T7)

- A provider call may use the action's whole budget (`_TIMEOUT_S`, the widget pool's 8 s less a margin): each
  call opens a new TLS connection, and its handshake in a loaded engine measured 3.6–6.5 s while the same host
  answered a shell in 0.2 s. A cap of 2.5 s read a working service as down.
- A place service that never answered raises `navigation.Unreachable` (`places_unreachable`), never «no such
  place»; an empty answer is `unknown_place`. Each refusal carries `say` (`widgets.map.say_*`, ES and EN), so
  the turn says the state instead of the generic «the app didn't take it». The router tells «no route»
  (`no_route`) from «did not answer» (`router_unreachable`).
- The screen asks a router that did not answer once more by itself; a second miss or a real «no route» waits
  for him: a real «no route» is `no_route`, a service that missed twice is `router_down` on the report and
  said once through the out-of-turn mouth (`widgets.map.router_down`). Repeating the order (`guidance.asked`) re-arms a screen stuck short of guiding; one that guides
  keeps on.
- Homonyms are named just deep enough to tell apart (town, then province or region, then country), and each
  says more than the name they share.
- «el navegador» / «el GPS» is this map (its `aliases`, the shortcut grid); the web widget is «navegador web».

## 2026-12-23 — what he asks while driving has one owner (V2-980-T3)

- `repeat_turn` is a read: the next turn from the reported fields (`turn_in`, `maneuver`), said because he asks,
  with the route's voice off too; it never changes that voice. No trip says so (`say_no_route`); a trip with no
  turn yet returns the state `report.navigation` holds (`say_turn_not_known`).
- «How far is it» is read from `remaining_distance`, `remaining_time`, `arrival` and `road`, named in `usage`.
- `stop_navigation` is the one act that ends a trip. `clear` takes his pins off and keeps the trip; its end state,
  `report.places = 0`, counts his pins, never the destination a trip paints, so it is met over a trip.
- Photon labels a place by its own name first, then street, town and region: a park asked «in Madrid» no
  longer comes back as «Madrid». A town asked as a town still reads as the town.
- Limit, in the core: the route's voice is offered on `route` only (`on`), so his setting is not reached before a
  trip; offered everywhere, a bare «silencia» / «mute» with no route went to `mute_guidance` in es and en whatever the
  manifest said (desc, hint): the prompt's front line names which control a widget takes, never that a bare mute
  is his agent's. Once he mutes it on a route, it stays for every trip.
- Limit, in the core: «Para la navegación» right after starting a trip does not end it: 0 of 8 runs, measured
  twice (es, real model). The model calls `stop_navigation` (5/8; 8/8 when the stop named what it ends) and the stop
  reader (`asked.read`, STOP) refuses each call «not_requested» — bare, «para» also reads «for». «Stop the
  navigation» ended it 8/8, «Quita la navegación» 5/5; «¿se puede parar la navegación?» ended it 4/4, «esta
  navegación va fatal» 0/4. A stop that names what it ends (`stop.what`) was tried and taken out: no change. The
  panel's Stop is his hand and does not go by that reader. A second ask was not measured.
- Limit: a new trip with his mute on once came with an `unmute_guidance` he did not ask for (es, in a long
  conversation after a «vuelve a hablar»). Measured on a short one (go, «vuelve a hablar», «silencia», new trip):
  8/8 kept it in es and 8/8 in en, with or without a receipt that says the setting — so that receipt was not kept.

## 2026-12-23 V2-980-T4 · the driving view (first part, before the vector renderer)

- `set_view {driving|overview}`, offered on `route` only: how the guided trip is drawn, his for the trip (stored on
  `guidance.view`; repeating the order keeps it, a new trip, a new mode included, opens in `driving`). `set_mode` is
  how he travels; each description names the other. The card reports `report.view` and its switch takes the same act.
- `js/drive.js` holds the camera as numbers: his GPS course while moving (≥ 2.5 m/s), else the road's bearing at his
  projected point (`position().bearing`), never the compass; the zoom by speed and the turn ahead, his +/- an offset
  on top (this screen, this trip, not stored); the arrow's glide between fixes, a fix over 250 m away drawn at once,
  the same place again drawn at once. The card draws the glide frame by frame (`requestAnimationFrame`) only while
  it glides and the card is on screen; it reports the camera once each glide settles.
- A frame only slides: tiles, pins and the route are drawn into one layer on a fix, on a new level, or once a slide
  passes the tile drawn beyond each edge; between those, the layer moves by `transform` and his mark (made once)
  moves. Measured with a ~600 km route (6001 points), CPU slowed 4x, a fix a second: script per frame median 10.8 →
  0.1 ms (p95 14.1 → 0.5); per fix, its one whole drawing, 2 → 14.6 ms.
- The raster's zoom is a whole level held until the driving zoom is clearly past the next level's middle
  (`steadyZoom`, margin 0.25): a speed wavering at a level's edge does not repaint every tile. The margin holds the
  speed's level only; his +/- is added after it, so each tap moves exactly one level.
- His arrow is filled, edged in white, about 26 px; with no course yet it is the dot.
- On the raster view the map stays north up (its tiles do not turn): `driving` follows him at that zoom, rounded to a
  whole one, with the arrow on his course; `overview` frames the whole route and stops following.
- Limit: with no trip, «vista general» / «overview» was answered truthfully (no route to draw), after a `show` call
  carrying `view` and a refused `set_view` (es and en, once each).
- Limit, in the core: «take me to the Prado» was answered «You've arrived at the Prado Museum» (en) and «Listo, ya te
  he llevado al Museo del Prado» (es) as the trip started. The card reported `locating` then `guiding`, never
  `arrived`; the act was `met` on `guiding` and the line is the host's wording of that receipt (`said_by_receipt`,
  `conv.words.acted`), which reads «take me to X» + met as an arrival. Not the map's; left to its owner.

## 2026-12-23 V2-980-T5 · what is on the road ahead

- `roads.py` owns it. `SOURCES` is one row per public source (url, area, period, what it gives, its reader into ONE
  shape `{id, kind, road, way, points, since, until, active}`): DGT situations (DATEX II v3, every 3 min), DGT
  cameras (a day), Servei Català de Trànsit (every 3 min). Another country is one more row and its area.
- `KINDS` is one row per kind: hours drawn, hours said, and `loose` (said with its way unconfirmed). Stopped vehicle
  said 2 h / drawn 6 h; accident and obstacle 6 h / 24 h; congestion 1 h / 6 h; closure and closed lane while the
  source says active, said up to 30 days since their last version, drawn after; works, weather and the rest drawn
  only; fixed and section cameras said. Age is from the source's last version. `loose`: closure and fixed camera.
- A DGT record is read for what he must know first: a closed road, then its cause (a lane closed by a stopped vehicle
  is a stopped vehicle), then what it does to the lanes, then the rest.
- A stretch is read as from → to by name (the DGT's file gives `to` first) and told by its start: the matched point
  nearest him ahead; with its start behind and its end ahead he is inside it, said as such. With no named way, a
  stretch runs from → to. Of one kind within 300 m, the one that can be said wins, then the one whose source moved last.
- The sources are read at once within one 6 s budget, at most one read under way per source, which nobody waits
  for. One late or failed is told by its last good read with ITS hour while its row's `keep` allows (incidents
  15 min, cameras a week), else unread (said as no data); the answer's hour is its oldest read, never «now».
- An average speed camera is whole or nothing (`whole` in its kind's row): with one end off the route he is never
  measured by it, so it is neither drawn nor said.
- His position never reaches the disk: it lives in the process with its routes (`navigation._HERE`, trip → at,
  route, ahead), so neither `state.json` nor `history/` holds it and the beat saves nothing. The screen, the model
  and a worker's act all run in the one engine process (a worker's tool posts to `/api/worker/act`). It goes at
  arrival, at stop, with another trip and with his location off; after 15 min with no beat (`POSITION_S`) it
  answers nothing and goes. A restart loses it with the routes: the screen asks a new route and beats again.
- The answer's hour is its incidents' oldest read: a fixed camera needs no hour.
- Matching: his road (the item's road among the refs of the route's steps around it) AND within 100 m of the line.
  Measured on six real routes: the same road at 5-16 m median, 61 m at most; service roads and crossings at 5-53 m,
  set apart by their name. The other carriageway (its way against the route's bearing) is dropped. One kind within
  300 m of another is one item.
- Coverage: coarse outlines (±10 km). The DGT covers Spain except the Basque Country and Catalonia; the SCT covers
  Catalonia's incidents; Catalonia's and the Basque Country's cameras, and anything outside Spain, have no source.
  Each stretch without a source, or whose source did not answer, is a gap said as no data, never a clear road.
- Two doors, one reading: the guiding screen's heartbeat `road_beat` (internal) `{trip, route, at, dev}` (at the start,
  every 3 min, after a reroute; the position kept with the trip, gone when it ends, when he arrives — the screen's
  last beat `{ended}` — and when his location switch is off) and his question (no `at`: the
  last position, the list with its source and hour). With his location off it reads nothing. A route the process no
  longer holds (a restart) makes the screen ask a new one.
- The screen (`js/ahead.js`) draws the list and says each item once, about 2 km or a minute ahead whichever is
  farther, everything within 1 km of the first as one warning, through `announce` kind `alert` (his mute keeps
  alerts). A loose way is said as such («en tu carretera, sin sentido confirmado»); a fixed camera «en esta
  carretera».
- Measured live: DGT 3.2 MB read and parsed in ~1 s, cameras 2.1 MB in 0.6 s, SCT in 0.3 s; peak 10 MB; a route's
  match 20-30 ms after a 60-200 ms preparation, once per route (here, by `tracemalloc`; not yet on a 2 GB machine).
- Limits: SCT's «Creixent/Decreixent» needs the kilometre point along the route, which the router does not give: its
  way stays unconfirmed. Mobile cameras: no official source. Waze and Google: not used.

## 2026-12-24 V2-980-T6 · his places, saved from where he is and said on the way

- `learn` gains `here`. `here` takes the trip's last beat (`navigation.where_he_is`) only when
  he is stopped (the screen beats when he stops, under 1 m/s — read off his metres along the route over 5 s when the browser gives no speed, and unknown is never stopped —, at most every 15 s, and always when he moves again,
  over 2 m/s) or it is at most 20 s
  old (`FRESH_S`); otherwise refused and said as it is: no exact position right now, nothing saved (`here_unknown`; a
  stopped browser that sends no new fix is told the same, never «when you stop»); with no trip, refused and said (the engine's
  own `here` is rounded to ~1 km: no point to save). The place he asked for goes to disk; the trip's position stays
  in memory.
- With no name of his, the place takes the road's (`stop_on`, «Parada en la A-2»), numbered when taken («… 2»),
  never asked; no reverse geocoder (it would send his exact position to a third party). It keeps the way the route
  ran there (`way`), compared on the way with the route's (`roads._way`): the area across the motorway is not his.
- Whether a place is said on the way is his setting, its own act `place_voice` (class `set`, like `guidance_voice`:
  reversible, it changes nothing else of the place) — `tell_place` / `quiet_place`, by its saved id or its saved
  name; a name he has not saved is refused and said (`place_not_saved`). `learn` never sets it: a place saved with
  `here` is told, any other not until he asks; its receipt's `told_on_route` says which. Measured: a `tell` inside
  `learn` came false unasked in 4 of 56 calls, and the «did he ask?» reader, which sees only `widget.act` ids, gave
  «no me avises de X» to no name of an edit act (`place_alert` read it as `forget`).
- Open, until V2-980-T11 lands: the act ids say neither object nor effect, and the reader picks by id. «Guárdame esta
  área de servicio» reaches `learn` 0–1 of 8 (it goes to `archivos.save_document`); `save_place` / `forget_place` /
  `clear_shown` take it 8 of 8 with every negative still none. The rename goes in its own change, with the agenda's
  kept-names migration made one piece of `widgets/` for both — never a copy.
- Ahead (`beside.places`): a place with `tell` within 400 m of the line (`PLACE_M`; service areas lie 100–400 m off),
  ahead of him and not against his way is its own item (`kind: place`, its row in `KINDS` with its reach, 3 km);
  never within 500 m (`ENDS_M`) of the route's start, its end or his destination. Not a row of `SOURCES`: no gap, and
  T7 never avoids one. His question lists it as «his saved place «X»».
- The screen says it once, alone, about 3 km ahead, through `announce` kind `place` (`silenced_by: muted`): his mute
  keeps it quiet, never grouped with an alert.
- On the card each saved place has its notice toggle (`mapnotice`, `aria-pressed`, «Aviso al pasar: activado /
  desactivado»), which calls `tell_place` / `quiet_place` with its `placeId`: the way that always reaches. The two
  acts' `done_when` read the place's row (`tell` as asked), so quieting a quiet place is done, as `guidance_voice` is.
- Limits by voice, measured by text with the real model, both in the core's choice of act, not in the map: in
  Spanish «no me avises de la gasolinera» reaches no map act (0 of 4: it writes a rule, `set_rule`) and «avísame al
  pasar por casa de Ana» neither (0 of 4: `start_task`, or it asks where); in English «don't tell me about the petrol
  station» calls nothing (0 of 10), and «tell me when I pass Ana's house» calls `tell_place` 8 of 10 but answers
  «you've just passed Ana's house» in 7 of those 8, the receipt saying it is a setting for later trips.
- A place saved by its address or a pin carries no way (only `here` knows which way he was going): with its notice
  on it is said from either carriageway. His answer gives a place of his by its name and distance only.
- Stopped, the screen beats every 30 s and the engine takes a stop as where he is only while its last beat is at
  most 60 s old (`STOP_S`): a locked screen, and he drove off, is refused and said. A state beat that fails (a
  tunnel, or refused) is sent again: the first at once, then at most every 5 s, one at a time. The 30 s beats read no source before its period (a good
  read holds 180 s; a failed one is tried again after 30 s, as before).
- A place saved with `here` keeps its `way` (null off the line) and no address: its row in the saved list says «Guardado
  donde estabas» / «Saved where you were», so a wrong one is seen and removed or edited there. The road is not on the
  row (only in an auto name, «Parada en la A-9»).
- Limits by voice, measured by text with the real model: what was saved is not always heard (a success receipt
  carries no fixed line — the core keeps `say` for refusals — and about 8 of 35 answers to a `here` save said it is
  where he is); «guarda la casa de Ana» with no address, on a trip, saved his position under that name 2 of 16 times
  in English (0 of 8 in Spanish, one more try refused for a stale beat). The engine-wide fix (a success's own line)
  is written as a requirement of the new engine.
- Limit: with no trip a touch on the card that sends its own point is not built (the card has no way to the act
  today); written as a limit.
