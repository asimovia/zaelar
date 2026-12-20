- 2026-11-13 V2-901: created by porting the cycling area of the person's previous product so it works the same inside the agent:
  heart-rate zone setup, ride recording (GPS + strap heart rate + altitude through the device bridge, 5-s countdown,
  pause/resume, save or discard), trackpoints per ride, stats and 1-km splits, ride history with names and the town,
  ride page (route, splits, heart-rate and elevation profiles, segments crossed, GPS gaps), segments (create from a
  ride, rename, redo the path, recalculate, delete, PR, attempts), and the live ghost rider.
- Decisions:
  - `screens: shared`, the same claim pattern as `activity`: ONE screen reads the sensors (the phone app, or the screen
    where he tapped Start); a desktop never starts reading because of a request made elsewhere. Samples arrive in
    batches every 5 s (the missed ones in one batch when the locked phone comes back), deduplicated by `seq`.
  - The source's per-fix GPS pipeline (accuracy 30 m / 20 m while calibrating, 80 km/h outlier, 6-s window blended
    60/40 with the GPS speed, low-pass 0.65, persist every >5 s) runs in `recorder.py`, sample by sample in time
    order, so a batch handed over late gives the same ride. A pause is an interval of TIME, not a flag.
  - Trackpoints live in `store.data_dir("cycling")/rides/<id>.jsonl`, never in `state.json` (rewritten every save).
  - The maths are ported 1:1 with JavaScript rounding (`engine.jround`, half up). The live trace for the map is
    thinned (a point every ≥ 8 m, ≤ 1,500) instead of every fix.
  - Maps are OSM tiles as plain `<img>` with an SVG overlay (approach copied from `widgets/map`, not imported). No
    network from widget.js: details come through internal read actions (`ride_detail`, `segment_detail`).
  - The ghost runs in data.py on every accepted fix (so every screen and the voice see the same race); the rivals'
    per-second positions are computed in the widget (`js/ghost.js`).
  - Network only in actions, bounded: Open-Meteo (ride temperature, readiness window), Nominatim (town, ≥ 1.1 s
    apart), OSRM (a blackout rebuilt along the road; one routed gap per batch, the rest counted straight).
- Deliberate differences from the source (each one a bug or a host constraint):
  - A blackout's distance is counted ONCE (the source added the routed/straight stretch AND the direct step).
  - A saved ride keeps its average and max heart rate and climb (the source left them empty on save).
  - Deleting a ride gives its segments' PR back to the best remaining attempt (the source kept a deleted ride's PR).
  - The ride's temperature reads Open-Meteo's local hours with their UTC offset (the source compared them as UTC).
  - A heart rate older than 15 s is not «now» (the source kept showing the strap's last value).
  - No screen wake lock, no IndexedDB queue, no haptics: the native bridge keeps recording with the screen locked
    and buffers what the widget missed. Toasts are events said once on the screen that sees them.
  - Discard is one action with `confirm` (the voice asks); on the widget it is the source's two-step overlay.
- Known limits / phase I (V2-902): the food light needs the meals of a diet widget, through the core (it says «not
  available yet»; the legs light runs the source's own rule since 2026-11-27); not in the catalogue and «ride» still routes to Activity; the
  two catalogue ratchets that need a row for a new widget; no Apple Health export of a ride.
- 2026-11-13: naming (operator): in user-facing strings and docs this is a «widget», never «app», «card» or «tarjeta»; «phone app» is the native phone application and stays.
- 2026-11-27 V2-901 brought onto `main` (the 13-nov port had never merged), adapted to today's widget contract:
  every offered action has its end state (`done_when`, or `done_when_unreadable` with why) and is `direct` except
  `reconstruct_gaps` (several road-routing calls: a worker's); a `protocol` block (collections `rides`/`segments`,
  targets `view`/`ride`/`segment`, every handler one class); `show` confirms on the PAINTED view (`report.view`);
  a built-in (its folder under `widgets/`, `paths.shipped`). The report's screen field is `screen` (was `view`),
  so actions can be screen-scoped: what is done looking at a ride (rename, delete, rebuild gaps) or a segment
  (rename, delete, redo, recalc) is offered `on` that page, discard and the ghost's segment while recording, the
  zone and «ready to ride?» on the menu — the widgets index every turn pays for stays under its ceiling; start,
  pause, resume, stop, show and create_segment stay global. Fixed against the source and against Activity:
  - Start's pre-flight asks for a real GPS fix (10 s), as the source did, and says «not allowed» and «no signal»
    apart; a screen with no GPS at all says so. Before, only the capability was checked.
  - The recorder token survives reloads in local storage. A screen starts its sensors before claiming a ride.
    Claims and sample batches carry the recording ID. On replacement the screen waits for sensor release,
    and callbacks and receipts from the previous queue cannot write to or drain the new queue.
    Native samples carry the recording identity across view reloads. The device bridge consumes that field locally
    and skips other recordings even when their times overlap. Older bridges only expose the session start time,
    so they cannot recover samples from before a reload with the same certainty. Both screen and recorder
    exclude samples older than ride creation.
  - A batch the engine did not take (no coverage on the road, a thrown request) is kept and sent with the next one,
    also in `localStorage` (`hb-cycling-queue`, ≤ 20,000 samples) so a reload of the web view does not lose it — the
    role of the source's IndexedDB queue. Dropped when the ride is over.
  - Saving says what the source said: «🏆 N PR · M segment(s) matched» (or «Ride saved»); discarding says so.
  - The heart-rate panel shows the source in use by name with «Change» (the name is the phone's, shared with
    its own `localStorage` key `hb-cycling-strap`), and with several sources in range asks which one.
- Heart rate from a Garmin watch: there is NO Garmin integration (V2-902 D2: never Garmin's unofficial sign-in). A
  Garmin in «Broadcast Heart Rate» advertises the standard Bluetooth Heart Rate Service (0x180D), which the phone
  app reads as it reads a chest strap. On the watch (the menu path varies by model): hold UP/MENU → Settings →
  Health & Wellness (older: Sensors & Accessories) → Wrist Heart Rate → Broadcast Heart Rate; many models also
  have «Broadcast Heart Rate» in the Controls menu, and «Broadcast During Activity» to broadcast whenever an
  activity runs on the watch. ⚠️ Older models broadcast over ANT+ only, which an iPhone cannot read: such a watch
  never appears in the list. MEASURED live 2026-11-16 on the shared bridge (Activity): a Garmin Vivosmart 5 in
  broadcast over BLE 0x180D, the app in the background. Cycling reads it through the same `ctx.device()` door, no
  device code of its own. Start the broadcast, then «Choose strap» → pick
  the watch by its name. With a strap AND the watch in range both are listed: pick one; with none chosen the phone takes the
  first it finds. The watch must keep broadcasting for the whole ride (it uses its own battery; an activity started
  on the watch also broadcasts if «Broadcast During Activity» is on).
- STORE FORMAT (an importer writes exactly this; `DB_VERSION = 2` since 2026-11-27). `store.load("cycling")` →
  `state.json`: `{"_v": 2, "status": "idle", "current": null, "zone": {"min", "max", "age"}, "sessions": [...],
  "segments": [...], "attempts": [...], "bikes": [...], "bike_pref": {"current": <bike id|null>, "same_kind": true},
  "next_id": {"session": N, "segment": N, "attempt": N, "bike": N}, "ui": {...}, "readiness": null}`.
  - bike (v2): `id` (int), `name` (≤ 40), `kind` ("pedal" | "electric"), `created_at` (ISO). `bike_pref.current` is the
    bike in use (new rides start on it); `same_kind` the «compare me only with the same kind» switch.
  - session: `id` (int), `started_at`/`ended_at` (ISO UTC `YYYY-MM-DDTHH:MM:SS.mmmZ`), `status` ("done";
    "active" only for the one being recorded), `duration_sec` (riding time), `distance_km`, `avg_speed_kmh`,
    `max_speed_kmh`, `avg_hr`, `max_hr`, `elevation_gain_m`, `hr_zone_min`, `hr_zone_max`, `notes`, `name`,
    `weather_temp_c`, `locality`, `start_lat`, `start_lng`, `bike_id` (v2: a bike's id, or null = «unassigned») (null where unknown; a done ride with `start_lat` and no
    `locality`/`weather_temp_c` is filled once by `enrich`).
  - segment: `id`, `name`, `distance_m`, `start_lat`, `start_lng`, `end_lat`, `end_lng`, `polyline` ([[lat, lng],…]
    or null), `ele_gain_m`, `pr_time_sec`, `pr_session_id`, `pr_at`, `attempts` (count), `source`, `created_at`.
  - attempt: `id`, `segment_id`, `session_id`, `started_at`, `ended_at`, `time_sec`, `is_pr` (1/0), `avg_hr`,
    `max_hr`, `avg_speed_kmh`, `max_speed_kmh`, `distance_m`.
  - trackpoints: `store.data_dir("cycling")/rides/<session id>.jsonl`, one JSON object per line, time order:
    `ts` (ISO as above), `lat`, `lng`, `speed_kmh`, `heart_rate`, `distance_km`, `altitude_m`, `accuracy_m`,
    `source` ("gps" | "reconstructed").
  - `next_id` must stay above every id used. After an import, `recalc_segment` on each segment (or importing the
    attempts as they were) gives the PRs; every id is the widget's own (no user ids).
- Still open (decision, not code): «ride/bike/bici» still route to Activity (its `kinds` keep `cycling`); Cycling
  answers «cycling, my rides, segments, ghost». Who answers «start my ride» is the operator's call.
- 2026-11-27 (operator's corrections): cycling is its own widget, never mixed with Activity (its strap name has its own
  key, `hb-cycling-strap`); running, daily activity and diet will be separate widgets. The ghost view shows the heart
  rate: the source's ghost column had speed, average, time in segment and segment distance only, so a ♥ figure was
  added there, and outside a segment (or with no segments) the ghost view keeps a strip of time, distance, speed
  and heart rate. Voice is declared in the manifest only: «open the bike widget» is `show` and starts nothing;
  «start the stopwatch» with this widget open is `start`, never the kitchen timer (keyword `stopwatch`, which the
  timer does not declare). Measured BY TEXT on an isolated engine from this tree (real models, ES and EN): open,
  start (with the countdown), pause, resume, figures, save, history, last ride, segments, discard — each reached
  this widget. A COLD «start the stopwatch» with nothing about a bike said goes to the timer: right without context.
  `discard` stays global (offered with no screen report: a phone in a pocket); a ride's or a segment's edits, and
  `create_segment`, are offered on their page.
- 2026-11-27 full-port audit against the source, screen by screen: menu (zone, readiness, rides | segments, strap),
  ride (control / map / ghost, countdown, save/discard overlay), history, ride page (map, stats, analysis, splits,
  segments crossed, gaps and their rebuild), segment picker, editor (mark start/end snapped to the ride, highlighted
  path, distance and climb, reset, save), ranking, segment page (hero figures, map, recalc, redo, best three,
  attempts) — all present. The LEGS light now runs the rule the source wrote into its model prompt (`judge_legs`:
  under 12 h a ride over 30 min or 15 km is loaded; two rides inside 24 h or a hard one — 2 h or 50 km, the two
  words the source left to the model — is red; else recovered). Still not here, each for a reason: the FOOD light
  (meals live in a diet widget to come), haptics (the device bridge has none), the source's «Analyse gaps» button
  (the gaps are found when the ride's page opens), Garmin LiveTrack (a stub in the source too).
- 2026-11-27: `reconstruct_gaps` is `direct` too — ONE call that ends in itself (bounded road-route reads, it writes
  only that ride's own track, nothing leaves), so the manager runs it. As work it had to be offered globally as a
  task, and it is offered on the ride's page only (`test_a_task_is_never_started_in_two_places`).
- 2026-11-27 his bikes (operator): two bikes, a pedal one (the only one until about July) and an electric one since;
  comparing a pedal ride with an electric one is not fair. A BIKES screen (name + kind, add, edit, delete — a bike
  with rides asks first: leave them unassigned or move them to another bike), the bike of each ride (`bike_id`,
  shown and changed on the recording screen and the ride's page; «unassigned» allowed), the bike in use (new rides
  start on it; «today I'm on the electric» = `set_bike` with kind electric, the running ride's too). The ghost's
  rivals, the segment's ranking and its PR take the kind of each attempt's ride: pedal `--hb-c-teal`, electric
  `--hb-c-amber` with ⚡ beside it, unassigned `--hb-c-grey`, with a legend; «compare me only with the same kind»
  (on by default, stored in `bike_pref.same_kind`) narrows them to the kind of the bike in use — the live ghost judges
  a finish against that kind's PR (`bikes.segments_for`). Store v2: `bikes`, `bike_pref`, `bike_id` per ride; v1 rides
  open unassigned. The ghost's data (`segment_ghost`, `pr_paths`) moved from data.py to ghost.py and `thin` to
  engine.py, to keep data.py under its shape.
- 2026-12-15 — A ride on no bike has an unknown class and ENTERS every same-kind comparison; no bike is deduced for its day. One filter, `bikes.same_class`, read by the ranking, the PR, the passes (`compared`), the ghost and a ride's page (V2-961 C: a segment ridden only without a bike read «PR –, 0» while its passes said 3).
- 2026-12-15 — ONE address per page (V2-961 H+I): the live pages are views of their own, `show` view data|map|ghost, declared once (types, the `view` target, `report.screen`, the acts' `on`); the card keeps them as `recording` + part inside and reports the page itself. An old `recording` + part is taken silently, never declared. Named «Ghost» but declared only as a part, the model called `view: ghost` first and was refused.
- 2026-12-16 — `start` never answers ok for a clock it leaves off: on a paused ride it is the ride going on (resume), on a held ride it refuses and names the choice (save · discard · continue). Measured: EN «continue the ride» sent `start` to a paused ride, got «already running», and the ride stayed paused. `start` with a zone, bike or name on a ride already on (running, paused or held) ignores them silently, as before: they belong to a new ride.
- 2026-12-06 — The ghost is an accessory of the recording: its steps on the sample path and in the view run through `ghost.aside` (a failure is logged and yields no rivals / no path; the batch, the distance and the track are kept). No rival to race — none of the kind in use, an unassigned bike, a segment nobody rode — is a normal state, never an error.
- 2026-12-06 — The look is the source app's, screen by screen (structure, hierarchy, sizes), in this theme's tokens: each source colour maps to the token with the same role (`--cy-*` aliases on the root, `js/styles*.js`), never to its hex. Phone first; the wider faces are container queries on the card (`hbcyc`). The ride fills the height the card is given (root `min-height:100%`, flex panes, sticky actions): no viewport units, nothing fixed. The countdown and the save question are the only thing drawn while they are up. Kept from here, not in the source: heart rate in the ghost column, the strip outside a segment, bike-kind colours with their legend, the bike row, the age field.
- The card's frame (V2-961 P0+P1a): the ROOT is the host's box and holds no control of its own — one frame with a
  strip of tabs (`role="tablist"`, a rail on a card ≥ 1024 px) and a body (`data-hb-scroller`) every screen draws in.
  A host stylesheet that reshapes a box holding controls (the phone shell's touch floor wraps one) once sent the home's
  rides, segments and strap to a clipped second column. Screens are declared once (`SCREENS` in widget.js, their tab
  and back parent in `js/nav.js`); `js/kit.js` mounts a screen once and patches it, and a screen not yet written that
  way runs through ONE legacy adapter (clear and paint) whose count only goes down. Back is a stack of addresses. The
  sensor session stays the module's (`S` in `js/ride.js`), never a screen's. Client modules sit flat in `js/` — the
  engine serves `widgets/<id>/js/<name>.js` with no sub-folder.
  The root is `height:100%` so the body is the box that scrolls on every host (`ctx.top()` and the voice's scroll act
  on it). A screen's box never gets a definite height while it holds controls directly (it would be wrapped into
  columns the same way). Leaving a thing that no longer exists (a delete) REPLACES its address in the back stack.
- The home (V2-961 P1b) is the first mount-once screen (`js/home.js`): its nodes are built once and a push patches
  their text and visibility (a fixed slot per row: one last ride, three segments, seven day-bars). Start (64 px) with
  three chips (bike, heart-rate source, GPS), the zone in ONE line, «Ready to ride?» (a light without data is
  hidden), this week, the last ride, the three most-ridden segments with their latest time against the PR. With no
  ride: one sentence and Start. The zone, bike, strap and GPS settings live in sheets (`js/sheet.js`): absolute
  inside the root with the scrim, never fixed; a sheet closes when the screen changes. Control heights are `height`,
  not `min-height` (the phone shell floors every control's min-height with a stronger selector). «All segments →»
  opens `segments`, which now lists every segment above «Create segment».
- What a period adds up to is ONE function, `totals(db, period)` (`totals.py`: week Monday–Sunday in local time,
  month, year; saved rides only; the span before comes with it). `view_data()["week"]` is its week; the stats screen
  reads the other periods from it.
- The age the zones are worked out from is said by the engine (`zone.defaults.age`, 30 when unset): the zone line and
  its field show that ONE number. (The field read the raw stored age while the line used the client's own default —
  one value decided twice.) The top-level `zone.age` stays the stored value: `set_zone` answers it to the voice.
- A ride in flight: opening the card, or a start, lands on the live ride; he may leave it (its back) without stopping
  anything — the sensors are the module's, started from `render` — and every other screen carries the pill
  «Recording · Return to ride».
- «Local time» in `totals` is HIS zone: its owner is the engine's settings (`config/settings.py` `user_zone`: the zone
  his screen says, applied to the process `TZ`), so `astimezone()` reads it — the same clock the agenda reads. The
  week's first day has no owner in the engine yet (the agenda holds its own Monday too): Monday, kept in ONE place
  (`totals.WEEK_STARTS`, read only by `week_start`); the day an owner exists, the widget reads it from there.

## The list of rides (V2-961 P2)

- ONE read, `rides_page` (rides.py), serves the list: filters (kind, year), search (name or town, folded) and sort
  (newest, longest, fastest) run there over every ride, 20 a page, by cursor. The cursor is the sort key of the last
  row and ends in the ride's id, so two rides that tie are never lost at a page boundary.
- The pushed state carries only the newest 20 rides and `rides_total`: it is sent with every 5-s batch of a ride,
  and nothing on the card reads further back than that (the home reads the newest, a page reads its own detail).
- Month headers group the list only in time order and carry `totals(db, "month")`: the home's week and the list's
  months are the same sum.
- A row's thumbnail (an SVG path in a 100×100 box) and its moving time are derived from the track and cached in
  `rides/<id>.thumb.json`, stamped with the track file's mtime and size; deleting a ride deletes it.
- What makes the card read again is ONE fact, `saved_rev` (rides.rev, in the pushed state): a digest of the saved
  rides, their segment times and the bikes' kinds. It moves when a saved ride is created, changed or deleted, never on
  a batch of the ride being recorded. The list and a ride's or segment's page read it; nothing calls a reload by hand.
  The ride being recorded takes its figures from the pushed row, and has no thumbnail until it is saved.
- The screen keeps its rows and filters in module state and its scroll from the body's `scroll` event while mounted
  (a host zeroes the scroller before the screen is unmounted), so a return from a ride's page shows the list where he
  left it, without asking again unless `saved_rev` moved.
- Under a search or a kind the month header says only the month's name: its sum is of all the month's rides.
- Known limits, each with its phase: `enrich` (town and temperature) walks the same 20, so an
  imported ride older than them gets no town and the search by town misses it until it is enriched another way.


## The ride being recorded (V2-961 P3a)

- The ride being recorded is ONE screen (`js/live.js`, address `recording`), mounted once while it stays on. Its
  three pages (data, map, ghost) are its `part`: a tap on the page strip (`role=tablist`, in the frame outside the
  scroller, built by the kit's one `tabs()`, like the section strip) shows another page in place, never remounts the
  screen and adds nothing to back; back goes to the home. Pages turn only by their tab, never by a swipe.
- Stop is held for a second (`HOLD_MS`) before the end question: a hold guards a stray touch. An activation with no
  pointer (`detail === 0`: keyboard, switch control, screen reader) has no stray touch and asks straight away.
- A 5-s push patches text, classes and positions: the speed figure, the heart-rate card, the ghost's bar, his mark
  and the rivals' dots stay the same nodes. The map takes a NEW view only when he has not panned and has ridden out
  of the middle 30 % of the box, or the zoom changed; otherwise his trace and dot are moved in place. A new view
  (`tileMap` in `js/map.js`, the one map piece) keeps the tiles it still shows, keyed by z/x/y, adds the ones that
  enter and removes the ones that leave: no tile on screen is reloaded.
- The countdown and the end question cover the screen under its Back row; nothing else of it is drawn meanwhile.
- The sensor session stays in `js/ride.js` (`S`), never in the screen.
- The recorder's guard is the replay (`tests/browser/unit/cycling/replay/`): a made-up ride with a pause, a GPS loss
  and a segment, played through `start` (called directly, not through the card's Start and its GPS pre-flight),
  `claim`, `samples`, `pause`, `resume` and `stop`, saves exactly `golden.json` (figures and a digest of the saved
  track). A screen change never rewrites it; a recorder change that moves it says so and rewrites it in its own PR.
- Lap, the stale speed and the unfinished ride came in P3b (below).
- After a pan the map stops following him until a zoom is tapped.

## The recorder pauses itself and marks laps (V2-961 P3b)

- Auto-pause lives in `recorder.py`, an option of the ride read at its start (`bike_pref.auto_pause`, the one prefs
  block; default OFF until P7 brings its switch, and the default is decided then). Standing still (the raw speed under 1 km/h) for 10 s opens a pause that starts at the 10th
  second; moving at 3 km/h closes it. It is an interval of TIME like his own pauses, so one late batch gives the same
  ride as many. The pause row's shape is the recorder's (`is_auto_paused`, `claim_pause`): a pause he made never
  closes by moving, and «pause» said while auto-paused makes the pause his. No Setup switch yet (P7).
- A lap (`lap`, offered from every screen like `pause`: scoped to `recording` it was not served from another one) is a mark in time (`cur.laps`). The live row shows the lap running
  (number, riding time); what each lap covered (riding time without pauses, distance from the trackpoints) is worked
  out ONCE at the save into the ride's `laps`, so a batch that arrives after the mark lands in the right lap.
- The pushed row carries `fix_age_s` (seconds since the last fix was taken), `idle_s` (since the last sample of any
  kind), `last_sample_ms`, `auto_paused`, `lap`, and the recorder's own limits (`stale_after_s`, `batch_max`: the
  card and the replay read them, nothing decides them twice). A fix older than the limit is not «now»: the card
  shows the speed as 0 dimmed (L0, §12.6), the digest says the speed is not available.
- (Replaced in L0 by §12.5: the unfinished face is gone; see «L0a» below.) A save from a screen that does not record
  the ride, after `UNFINISHED_S` of nothing, still ends it at its last sample (`recorder.end_ms`); the owner's save
  (it flushes first) and a save with no screen behind it (the voice) keep the clock. Limit: the engine cannot tell a
  locked phone from a dead one.
- Announcements are kinds in the ride's `events` (`lap`, `auto_pause`, `auto_resume`), shown by the toast and seen by
  the voice; whether they are spoken is the host's.
- Nothing that changes per batch is written into a saved ride: laps are written at the save, `saved_rev` does not move
  while a ride records.
- The replay's golden carries both: options off (main's figures) and on (auto-pause, a lap).

## One saved ride's page (V2-961 P4a)

- ONE kit screen (`js/ride_page.js`, mount once) at the ride's address `(ride, part)`; no new screen value. Its
  sections are the `part`: figures · charts · splits · segments, switched in place by the kit's `tabs()` (the
  address follows, back is not added). The map stays on top; a section is drawn the first time it is seen, and the
  page draws again only when its read is new (the saved rides moved: `saved_rev`). While that new read is out the
  page keeps what it has (`load()` serves the last read; «gone» only when a read says so).
- ONE read, `ride_detail` → `ride_page.detail`: the ride as one series of rows (≤ 400, every k-th point: a peak
  between two kept rows is in the figures, not on the chart) whose columns the read names in `cols`; the card
  resolves its indexes from it once. The charts, the map's colour (five bands of the ride's own values; grey: no
  reading) and the scrubber read the same rows, so a row index is one instant everywhere; a chart's line breaks
  where a row has no value. Time in zone counts a heart-rate reading until the next one, never across a GPS gap
  (`E.GAP_THRESHOLD_SEC`) nor a pause (no samples). The saved `laps` are read here first (under the splits).
- `js/charts.js` is the card's one chart builder: a line over distance with a cursor; `at(i)` moves the cursor and
  rewrites the value, never the line. One scrubber over the three charts moves the map's cursor (`tileMap(...).cursor`).
- Segments crossed: time, Δ to the PR and his position; with «only the same kind» on, among rides of THIS ride's
  kind (never the bike in use today: the kinds are not compared); each is drawn on the map from its place on the
  series.
- The time-in-zone bar is the live screen's zone bar (one atom, segments placed by left and width), here each zone's
  share of the time.

## Trim and export (V2-961 P4b)

- The save keeps the ride's `timeline` (start, end, pauses closed at the end, lap marks, the recorder's distance and
  top speed), written once. ONE function works a saved ride's figures out of it (`recorder.figures`, run with the
  stats and the segments by `actions._derive`): the save runs it, and so does a trim.
- `trim_ride` speaks in TIME: the stretch to KEEP, `from_s`/`to_s`, in seconds of RIDING (pauses out) — the one
  clock of everything the widget shows of a ride: its `duration_sec`, the laps, the page's series `t` (`ride_page.secs`),
  the scrubber's marks, its `read_query`. A negative value counts back from the end. `ride_edit.at` turns those seconds
  into an instant (the inverse of `recorder.elapsed_s`: a start on a pause lands after it, an end before it). Every
  way a cut is said is a copy, never a sum («the first two minutes» from_s 120, «the last ten» from_s -600, «minutes
  20 to 35» 1200/2100). Measured by text ES+EN: a cut counted on the wall clock, a length nothing else showed, was
  cut from the riding time the model had in mind. The question says the stretch kept and the length, from the same
  `at` («Keep 32:00–42:00 of 42:07 of «…»?», `confirm_values`), so a wrong stretch is heard before the yes. A refusal
  about the stretch says how it is given. The timeline and the trackpoints are cut (the running distance rebased),
  the ride's segment times leave and it is ranked again (a record can appear or go), and `_derive` runs.
  `saved_rev` moves by
  itself. The original track is kept once in `<id>.orig.jsonl` (a second trim never overwrites it), the original
  timeline once in `timeline_orig`; both go with the ride.
- The way back: `restore_ride` (confirmed; the page's «Undo the cuts» while the ride's original timeline AND kept track are there) puts the
  original track and timeline back, drops the ride's segment times and runs the same `_derive`, then removes both
  originals: the ride is exactly as it was saved. Twice is harmless (the second has nothing to restore). This is what
  makes a wrong cut cost nothing, whoever asked for it.
- The running distance at an instant has one owner, `recorder.km_at`: laps and trims read it.
- A cut start moves `started_at` (anything that names a ride by its date follows the cut ride).
- A cut start keeps the ride's old town and temperature: `enrich` only fills what is empty.
- The track is rewritten before the rides are saved: a crash in between leaves a cut track with the old timeline;
  the original is safe and `restore_ride` puts it back.
- After a trim the top speed is the highest STORED sample between the cuts (one every 5 s): the recorder's own top
  speed, taken over every fix, is kept only when nothing was cut.
- A ride saved before the timeline was kept (or brought in without one) gets one when it is first cut (L0b, below).
  It says so; nothing is guessed.
- Confirmation: `confirm: true` (level «sensitive»); the conversation asks when the order is in doubt, and the card's
  Cut asks once in place. The page marks a start and an end with the charts' scrubber.
- Export GPX: the FULL track (every stored point, with altitude and heart rate), through the internal `ride_gpx`, saved
  as a file by the browser. Offered only where `device.details()` says a desktop browser. Limit: on the phone (the
  shell and the native app) handing a file over is not proven (V2-961 §9), so the button does not show there.


## Segments: the list and a segment's page (V2-961 P5a)

- The segments are READ, never carried: the pushed state keeps the home's three most-ridden (`segments`, from
  `segment_page.top`) and how many there are (`segments_total`), whatever their number. The list is ONE internal read,
  `segments_page` (a page of 20 by cursor, sorted in `segment_page.py` over every segment: most ridden, newest,
  longest); a segment's page is `segment_detail` (`segment_page.detail`). The order of the list is also the order of
  the resolver's index and of the widget's read.
- Every PR, latest time and count is as he is compared now (`bikes.compared`), and a ranking is `bikes.ranking` — the
  attempts of one kind (every one with the switch off), fastest first, the earlier on a tie — the ONE order: the PR
  is its first row, `best_of_kind` reads it, the page lists it. The page's PR names its reference: the kind he compares
  with or every bike, and the day. The trend is his times in the order he rode them, each with its place.
- `saved_rev` is the one fact every list and page reads again on: saved rides, their segment times, the segments
  (their path left out of the digest), the bikes' kinds and the comparison (the bike in use, the switch).
- `js/segments_list.js`: ONE kit screen at (segments, part): the list and «New segment» (the rides long enough to draw
  on, `rides_page` with `long_enough`), switched by the kit's strip; rows keyed by id and patched; a newer revision
  reads again while the rows stay. «Redo the path» lands on «New segment» with the segment kept (`nav.local.redoSeg`).
- `js/segment_page.js`: ONE kit screen at (segment, part): figures, the PR's reference, the map and its acts (rename and
  delete in the title, recount, redraw) on top; the ranking (with the comparison switch) and the trend (the one chart
  builder and its scrubber) as parts.
- The widget's read (`read_query`) lists the segments as records (id, name, length, PR, count; 40, in the list's
  order) beside the rides: measured by text, with only the rides in it «open the lighthouse climb segment» was told
  there was no such segment.
- A segment's time is ELAPSED time between its two points (`engine.py`), on purpose: a timed stretch is a race, so a
  stop in the middle of a climb is part of it (with riding time a pause would be free and win PRs), and it is what the
  ghost compares live. A ride's length is riding time; a segment's time is not, and is not moved.


## Segments: drawn and redrawn in the ride's km (V2-961 P5b)

- ONE km of a ride: `segments.along` over the placed and timed points (`segments.located`). The ride's page charts,
  the editor's profile and a stretch said by voice count in it, so «from kilometre 3 to 5.2» is the figure he sees.
  `segments.cut` takes a stretch by two km (each end the first point at or past it, to the metre). There is no
  lat/lng snap any more: on a loop it could land on the wrong pass.
- `create_segment` and `redo_segment` take `from_km`/`to_km` only. The editor sends exactly what a voice act sends.
  A segment keeps the ride it was drawn on (`ride`). A redraw with no ride counts on that one, or on the PR's ride when
  that one is gone (`segments.drawn_on`; a segment's page offers «Redo the path» straight on it).
- A create or a redraw ranks every earlier ride through `backfill_segment_attempts`. That is the matcher and the
  attempt a saved ride records, the same owner that ranks at the save. The result says it in figures:
  - `times_ranked`;
  - `pr_time_sec`;
  - `pr_before_sec`;
  - `pr_changed`.

  It lands on the segment's page, part ranking (`bikes.ranking`, through `segment_detail`). The legacy ranking screen
  and its client filter by kind are gone.
- ONE naming rule (`names.pick`) for every row said by name — a ride, a segment, a bike: the row whose name IS
  what was said (case and accents aside) wins over a longer one; with none, the one row holding every word of it as a
  WORD (never a piece of one: «ayer» is not in «Playera», «1» not in «Stretch 12»); several are `ambiguous` with the
  candidates, never the first in store order. A name given that matches nothing is nothing: a bike's kind is read
  only when no name was given.
- One row per name (`names.taken`, the same fold) where the name is the ONLY handle: segments (create, rename,
  redraw) and bikes (add, edit) refuse `name_taken`, naming the row that has it. Rides are not under it: they are
  said by name, town, day or «last», are born unnamed and repeat («Morning ride»), so the question with candidates
  is their answer.
- A refusal is a WORD (`name_taken`, `too_short`, `ride_not_found`…) the card says in his language; the guidance
  for the model rides in `note`, which no screen shows.
- The km of a profile and of a cut is summed between the stored points (`segments.along`); the ride's saved
  distance is the recorder's running sum over every fix, so a profile may end a little short of it (5.09 on a ride
  that says 5.17). A `to_km` past the end takes the last point.
- `segments.ranking` is the ONE order (time, then the earlier); `bikes.ranking` keeps one kind of it, and
  `refresh_segment_pr` takes its head.
- `js/segment_editor.js` is ONE kit screen at (editor, ride). It reads `segment_track` (the ride as [km, lat, lng, alt],
  ≤ 1000 rows) once, and again only when `saved_rev` moves. The marks are km, placed by a tap on the profile (the one
  chart builder, with `band` shading the stretch) or on the map (`tileMap`), and nudged ±10 m. A push patches nothing.
- `saved_rev` (was `rides_rev`) is hashed once per write of the store (`rides.saved_rev` on `store.version`). A batch
  of the ride being recorded is a write, so the digest is computed once per batch, never per reader.

## Stats (V2-961 P6)

- ONE kit screen at (stats, part), the strip's fourth section; its part is the period: week, month, year, all.
- ONE internal read, `stats` (stats.py): every total and the period before is `totals.totals` (the home's week and
  the rides list's months read it too; `all` has no period before); bars of km per sub-period (a week's or a month's
  days, a year's months, every year); the split by bike kind (`bikes.session_kind`, «none» for a ride without one);
  time in zone (`ride_page.zones_of`, the hole rule `E.GAP_THRESHOLD_SEC`); records — longest, most climb, fastest
  average over RIDING time (`duration_sec`; a stored average from another clock is not read); the segments whose PR
  (the head of `segments.ranking`) a ride of the period holds; weeks ridden in a row (ending this week or last) and the
  best run. Nothing estimated: no calories, no score.
- Cost: one pass over the saved rides per period; the zones need each ride's track, read once per saved version of
  the ride (`_ZONES`); the whole answer is kept per `saved_rev`, period, day and age (`_MEMO`). With hundreds of rides,
  the first read of «all» reads every track once; after that a period switch or a push costs a dictionary lookup.
- The screen reads a period once, again only when `saved_rev` moves; a read that is out keeps the figures shown.
- The voice: `read_query` OPENS with the same totals (`stats.said`: each period with the one before, this year by
  month, every year, weeks in a row), built from `totals.totals` and the streak only — no track is read for a voice
  read; the zones are the screen's. The rides that follow are there to name a ride, and their header says totals are
  above, never the sum of those rows. `show` takes `stats` with its period as `part` (a value set: the parts the
  screens declare), and the card reports `part`.
- OPEN (the core's, not closed by P6): opening Stats ON the asked period. Measured 6 of 16 by text: the model sends
  `show {view: stats}` with no `part`, or `{range: …}`; the door's refusal names no field to use and no values, and the
  retry drops the period. Class: a door refusal does not name the field and its values. Not fixed here by a field
  alias, a required `part` or a guess from the last read. Two holes left for the `data.py` split: `part` is one flat
  set, so a part of another view passes the door (closed in P7: `told.PARTS`); and `show`'s end state reads `report.screen` only (a `{part?}`
  clause would become «report.part present» for a plain `show`).
- A hidden node takes no room: ONE rule, `.hb-cycling [hidden]{display:none !important}`, in place of a list of
  classes (a hidden bar column or zone row kept its place).
- The bars (`charts.bars`) and the zone share (`charts.zoneShare`) are one atom each: the home's week and a ride's page
  draw with them too.

## P7a — Setup and the ride options (V2-961 §3.7)

- «Setup» is ONE kit screen at (setup, part): bikes · heart · zones · options, switched in place by the kit's strip
  (`js/setup.js`). The bikes screen it replaces was the last one on the clear-and-paint adapter: the count is 0 and
  the adapter is gone from `js/kit.js`. The bikes part keeps its rows on a push and redraws only a row that changed.
- What the widget tells the model (`read_query`, `prompt_digest`, `confirm_values`) is `told.py`; `data.py`
  re-exports it for the host. His age has one reader, `ride_page.age`. Each view's parts are `told.PARTS`, read against
  the screens' JS by a test; `show` refuses a part of another view naming that view's parts.
- Every act on ONE saved ride or segment finds it through `names.on_row` (one refusal when the name names nothing).
- The ride options are ONE act, `set_option {key, value}`, over `bikes.OPTIONS` (same_kind, auto_pause, ghost_auto),
  kept in the one prefs block (`bike_pref`); the hand's switches and the voice send the same act, and `set_compare` is
  gone. Auto-pause stays off by default and is read by a ride at its start. «Ghost opens by itself» turns the live ride
  to its ghost page when he enters a segment (once per entry). An unknown key is refused naming the keys; a call with
  no value (or one that is not true/false) is refused (`value_missing`) and changes nothing. The model is told every
  option as it stands, in the digest and the read, from `bikes.OPTIONS` (a new option needs no line in `told.py`).
  The act table is read off the handlers' names (`a_<act>`); a test holds it equal to the manifest's acts.
- The heart-rate source: chosen and changed through the device door (the home's strap sheet is the same panel); its
  test shows the live bpm in a session the module holds (`ride.S.test`), stopped when he leaves Setup (a ride that
  starts takes the card to the live ride, so Setup goes too). A session that arrives after its test ended, or once a
  ride reads the strap, is stopped, never kept by nobody. After 30 s the test says it is over.
- OPEN — units (km/mi): not in P7, and Setup shows no units row (no switch for something that does not happen).
  Class: a figure is formatted in several places, not by one owner per quantity (distance, speed, climb). Counted
  on P7a: 12 JS files (64 formatting sites: `live.js` 10, `ride_page.js` 14, `stats.js` 7, `home.js` 6…), the
  digest and the read (`told.py`, 4), the Stats lines (`stats.py`, 4), `data.py` (1), 16 UI strings with a unit in
  each language bundle and 10 manifest lines. A piece of its own after P8.
- Spoken announcements: the need is the core's — a widget's event, said aloud outside a turn, through one host door
  (what, how urgent, can it wait for silence). Evidence that it has no owner yet: the voice primitive
  (`voice_mouth.passage`) and the out-of-turn notices (`pulse/notices.notify`) exist, and the one widget that speaks
  (`documento`) builds its own walk on them; doing the same here would be the door solved in one widget. So no switch
  is shown: the ride's events stay kinds in `events`, shown by the toast.


## P7b — the voice list, measured once (V2-961)

- **P7b measured: non-live acts pass except the ones listed; live acts failed rule 1 (2 turns) and rule 2 (1 turn)
  and are OPEN until the §12 rework is measured.** P7b is not passed: it is measured and open.
- **The whole EN column below is void**: its sandbox was installed in Spanish (the harness clicked «Español (España)»
  first for both languages), so English was said to a Spanish install. ES stands. Every EN cell is re-run with L2's
  measure.
- Every non-internal act, by text, with the real models, on a sandbox engine of this tree: ES and EN (install language =
  turn language), 4 runs per act and language (one from another screen, one loose naming for a row act), on a seeded
  store (21 rides, 3 segments, 2 bikes). Marks read from the acts that ran. The table, the wrong turns and their owner
  are in the PR; the turn-by-turn evidence stays outside the repo. Runs were NOT isolated: a question left open by
  one run (discard's) reached the next one.
- Fixed here (the widget's):
  - What a ride answers to is ONE list, `data.ride_names` (name · town · day · label), read by `resolve_ride` and
    declared as `also` in `ref_index`, the index the core resolves a spoken reference against. Before, the core knew
    only the full label and refused «Night spin» or «the Reus ride» (`not_a_row`) before the model retried by id.
    Segments and bikes are named only by their name, which is their label: they did not share the class.
  - A trim's result says the length LEFT (`length`) and the one before (`was`); it said the old one as the new.
  - A zone preset has one reader, `actions.zone_key`, for `start` and `set_zone`: «3» is z3, an unknown preset is
    refused naming the zones. `start` used to read only «z3» and start on his own zone in silence.
  - Every end state reads what the card reports: `rename_ride` and `add_bike` named a collection the card does not
    declare, so a rename that worked was told as not confirmed. A test reads each `done_when` against the view.
  - A sentence naming `readiness` in `usage` was tried and taken out: it repeated the act's `desc` and did not move
    the measure (1 of 8 ran the act; the other 7 answered the weather, right, through the general search).
- The live-ride acts (pause, resume, lap, stop, discard, ghost_select, show of the live parts, «how am I doing») are
  OPEN: rule 1 failed twice («close this lap and start another» → stop + start; «scrap this ride» → stop +
  delete_ride), rule 2 once («Paused.» with no act). They are judged by the measure after the §12 rework (L2).

## Open limits (the widget's final state after P7b)

- Opening Stats ON a period: the core's door refusal does not name the field and its values (P6).
- A file handed over on the phone (GPX export) is not proven, so the button shows on a desktop browser only (P4b).
- Units (km/mi): one owner per quantity does not exist yet (P7a).
- The live acts are OPEN (P7b: rule 1 failed twice, rule 2 once) until the §12 rework is measured.
- A trim takes a bound outside the ride in silence («the first 3 minutes» was sent with `to_s: -1` and cut 181 s):
  a bound that is not inside the ride is to be refused (with §12.10, same file).
- Whether this widget owns a weather read (`readiness`) or reads the house's weather: a question for the operator,
  not a defect; until then `readiness` is the home's light, by hand.
- For L2's measure: each run starts with nothing pending, and an EN install asks in EN (the discard question came
  in Spanish on EN runs: the sandbox or the door reading the wrong pack, to be found first).
- Needs outside the widget: spoken announcements through one host door (P7a); the food light needs a diet widget's
  meals (V2-902); «ride» still routes to Activity; a turn that confuses stop with discard or lap, a refused call
  answered by another road, and «done» with no act are the core's (P7b table).
## L0a — a ride is never lost, and the live ride fits the phone (V2-961 §12.5–12.7)

- The queue goes in pieces the engine takes WHOLE: `samples` refuses a batch over `recorder.BATCH_MAX` (500) whole,
  naming the size, and takes nothing (it used to take the first 5,000 and answer ok). The screen sends pieces of the
  size the live row says (`batch_max`), splits again if refused, and forgets a piece only when the engine says it took
  it; no answer or an error keeps it, in order, for the next beat. A ride that is over (`ride_over`) or recorded by
  another screen takes what was held for it. One flush at a time. The copy kept in storage for a reload is the last
  20,000 samples; the queue in memory is whole.
- The owner token lives in the screen's own storage (`localStorage`, not `sessionStorage`): a new page or a new start
  of the phone app is still the owner, and the owner re-attaches by itself (no tap, no question) — the ride goes on
  being recorded. What the widget cannot guarantee by itself: that the phone app's web view keeps its storage across
  starts (an OS that clears website data, or a reinstall, makes the phone a viewer: the ride is then ended by Stop like
  any other), and the samples the native session took while the web view was gone (whether the bridge hands them to
  the new session is the phone app's — a need of §12.8). Not verified on a real phone.
- The unfinished face is removed. A screen that does not record the ride is a viewer with ONE state line where the
  segment bar goes: «No data since 17:42» once nothing has come for longer than a fix is «now», else where it is
  recorded; its controls are the normal ones (Stop's save/discard question stays as today; the end flow is L2). On the
  recording screen the line says «No GPS» (warning colour) when its fix is not «now».
- No dashes: every figure is a number — 0 before the start and standing still, 0 dimmed when the fix is not «now»;
  no strap, no heart card (and no heart cell in the map's and ghost's strips); with no reference the ghost shows no gap.
- The live ride does not scroll. The frame is rows: page strip · state line · the page (takes what is left) · controls,
  a row of the FRAME outside the scroller (56 px). The data page sizes its figures to its box (container units on the
  speed card and the page); below 360 px of page the four figures go in one row. The bike picker left the page (it is
  in Setup, and by voice). The test is 4.784: the phone shell's geometry with its bar and dock, 375×667 and 393×852,
  ES and EN, each live page with a strap, a bike and a segment on — red on the code before L0 (the body scrolled
  288 px at 375×667 and the controls covered the figures).
- On the reading (#706): «already taken» is a fact about the RIDE, never a counter of the process that sent it —
  per kind, a sample is new when its time is after the last one taken of that kind (`recorder.take`, `last_of`).
  The phone app's counter starts again at 1 with its process; with the old rule (`seq` ≤ `last_seq`) a re-attached
  phone sent, the engine answered ok taking nothing, and the screen forgot it. The screen sorts its queue by time
  before it cuts pieces (a kept copy from a reload is put in front of the live samples).
- Standing is not lost GPS: the phone sends no position while it does not move 5 m, so silence alone says nothing.
  The recorder says which it is (`still`): its last fix under the speed that ends an auto-pause → standing (0,
  undimmed, no line; the digest says «standing still»); a moving last fix gone stale → «No GPS».
- On a wide card the frame is the strip's rail beside a column (`.cy-main`, from `kit.frame`) that holds the body;
  a screen's own rows (the pill, the live pages, the state line, the controls) go in that column, never in the frame.
- The heart card (L0c, amends §12.6): it follows «a strap is chosen on the recording phone» (the phone app's
  `saved_strap`, carried by every `claim` with the name the widget gave it) OR «bpm is arriving» — never bpm alone.
  Chosen and silent: «Looking for <name>»; none chosen: no card, no heart cell; bpm arriving: the number. The
  digest says the same three states. When the device door relays the strap's own state (looking · connected ·
  lost · Bluetooth off), the card reads it; until then it infers from bpm (§12.8 need).
- Limits of L0a, one line each:
  - A piece the engine answers with an error stays at the head of the queue for ever (before, it was dropped). Right
    for a network failure; for a sample the engine cannot read it stops the ride's feed. The engine should skip one
    unreadable sample and say how many, never fail the batch (carried by L0b).
  - Two pages of one browser share the token (it was per tab): both re-attach and both read the position; the
    browser's samples carry no counter, and the rule by time takes one of two equal samples.
  - Re-attaching still restarts the native session; what the native side held is handed over only at the next
    lock/unlock or the stop. A sample arriving live just after the screen comes back can move the door's «last seen»
    mark before the drain runs (a §12.8 need of the device door).
  - A phone that lost its token and saves before 10 min of silence keeps the clock running to the tap (unchanged).
  - The bike picker left the live page: the bike of the ride in flight changes from Setup or by voice (`set_bike`).
  - The activity widget keeps a per-process counter as «already taken» (`widgets/activity/data.py`): same class,
    not touched here.

## L0b — a ride is saved from where he starts moving to where he stops (V2-961 §12.10)

- The rule, read in ONE place (`recorder.still_ends`): minutes are counted over the ride's CLOCK (its timeline's
  start to end) from each end inward — a phone that does not move sends no position, so the first fix stands for any
  time before it and the last fix for any time after (a ten-minute silent stop before the save is cut; so is «start
  pressed in the garage»). A minute MOVED when he ends it 30 m (`STILL_NET_M`) or more from where it began, or when
  two fixes in a row inside it are that far from its start (150 m out and back is riding; one spike is not); else it
  is still — net distance, never the path (GPS drift walks, it does not travel), from time and position only, so an
  imported ride with no speed is cut the same. The ride begins at the mark of the first minute that moved and ends at
  the mark after the last one: a still end is cut by whole minutes (60 s, `STILL_WINDOW_S`, is the rule's resolution
  and its minimum). It never raises; in doubt (the two ends overlap) nothing is cut.
- Limit: a stretch ridden with no GPS at an end is cut as still (it has no track and no distance either);
  `restore_ride` gives it back.
- The save never depends on the cut: `a_stop` saves the ride FIRST and cuts after (`_cut_still`); a cut that fails
  leaves the ride saved and uncut, and the result says so (`still_cut.error: not_cut`).
- The cut IS a trim (`ride_edit.trim(still=True)`): at every save by itself, with no question, and on a saved ride
  by `trim_ride {ride, still: true}` (its question says the stretch kept, from the same instants). The result says
  it in figures (`still_cut`: start and end cut, `restore_ride` puts it back).
- Inner stops are not this rule's: only the two ends are read. Whether a stop in the middle is riding time is the
  pauses' business (his pause, or the auto-pause). Two ways to say «not moving» stand side by side, written as a
  known pair: the live auto-pause reads the device's speed, this rule reads position after the fact.
- A ride with no timeline gets one when it is first cut (`ride_edit.made`): its clock from its row, its laps' marks,
  no pauses (none are known, and the result says so: its riding time is its clock). Its row as it was is kept once
  (`row_orig`) with the original track, and `restore_ride` gives both back byte for byte. Because its riding time
  becomes its clock, it can GROW: the question before the yes and the result both say the riding time it had and
  the one it will have (`had`/`will`, `was`/`length`). A row with no start or end has no clock (`no_clock`).
- `still` and `from_s`/`to_s` together are refused (`still_or_stretch`); a still cut with nothing to cut is refused
  dry, before any question (`would_refuse`).
- Said, not solved: every ride with a standing end now keeps a second copy of its track for good (the original a
  restore needs). The card's «saved» notice does not say the amount cut yet; the ride page shows «trimmed» and its
  undo without the figure (goes with L2, which touches that screen).
- A trim bound not inside the ride is refused (`outside_ride`, with the ride's length), never clamped in silence.
- The samples door skips a sample it cannot read (no kind, or no finite time) and says how many (`skipped`); a
  batch is never failed for one (#706 N1).
- Why a saved ride had no timeline: there is ONE save path (`a_stop`) and it writes the timeline whoever saves —
  the phone that records, another screen after the silence, the voice (tested). A ride without one was saved by a
  build from before the timeline was kept.

## L1 — one name per address, and voice reaches every page during a ride (V2-961 §12.1, §12.3)

- An address's name is the bundle's `name_<address>` (menu, history, segments, stats, setup, data, map, ghost): the
  section strip, the live page strip and the digest read that key, so there is no table of names and no synonym
  table. Home is «Inicio» / «Home»; «Rodar» / «Riding» names only the live data page. A test holds that no two
  addresses share a name in any bundle.
- The live screen has no bar and no title of its own: the page strip names the page, the state line says the state.
  Home leads that strip (decided by the orchestrator: a ride always has a touch exit). It is the same strip and the
  same `tabs()`, a way out that leaves the ride recording, never the selected tab; the pill on every other screen
  brings him back to the page he left. At 375 px in Spanish four labelled tabs do not fit («Fantasma» is cut), so
  Home shows its icon alone with its name as the tab's accessible label; the strip's gap is the small one.
- `show` names its address ids as a value set (`types.view`, held equal to the screens the card reports): a name
  («home») is refused naming them, never guessed. With a ride on, `part` alone opens that live page
  (`actions.view_of`, the one answer the door and the end state read: `told.spec_call` renders «the card shows it»
  over the screen the door opens).
- Every turn the digest names the sections from the bundle (`show <view>`) and the page on screen
  (what the card reports, else the last address it was sent to) and, while riding, the three live pages (`show` view). The manifest
  keeps the ids and what each screen holds, never a copy of a name; the section screens' titles read the same
  `name_<address>` key. The segments he is inside, numbered, come with L3.
- The names test reads the JS sources for the keys the strip, the live pages and the section titles use: a FOURTH
  reader added with another key is not seen by it (the bundle has no other key with an address's word except the
  week's «rides» count and the ride page's own «Segments» part, which name other things).
- With no ride on, a live page (`show view map`) says no ride is being recorded (`no_ride`), not «no such page».
- §12.3 measured (by text, ES and EN, the card in front, a ride recording): navigation ES 10/12, EN 9/12 — every miss
  is the core's shortcut answering «abre el mapa» / «open the map» by the Map widget's name with no model call
  (5 turns); without them 10/10 and 9/9, Ghost 3/3 in each. Pause ES 6/6, EN 5/6; resume ES 6/6, EN 5/6; lap ES 5/6
  («cierra esta vuelta y empieza otra» ran stop then start: L2), EN 5/6. The Ghost misses of the earlier pass were
  the harness: a miss left the Map widget in front of the next runs, so the cycling digest was not in their prompts.
  Not passed: Map by those words is the core's, lap by «vuelta» is L2's.
- `ghost_select` chooses which segment the ghost races; it opens no page (the Ghost page is `show view ghost`).
- For L2 (noted, not built):
  - `stop` with nothing recorded saves a 0 km ride; with nothing recorded there is nothing to save — the end choice
    discards it and the result says the ride was not kept.
  - Home in the live strip becomes a BUTTON that leaves, not a tab that is never selected, with the widget's own
    sections icon, not a house (the host's bar has a house that means another thing).
  - The digest names the live CONTROLS by their button labels in his language, with their acts, exactly as it names
    the pages (the Spanish Lap button says «Vuelta», and nothing tells the model that word on this screen is `lap`);
    the lap measure is repeated with that word. Until then laps go by touch, never by voice: «vuelta» may end the ride.
## Moving time has one owner, and the average is over it

- Moving is a speed at or over `engine.MOVING_KMH` (3 km/h): the number at which the recorder's auto-pause ends and
  `recorder.still` stops calling a fix standing (`AUTO_MOVE_KMH` reads it). A step between two fixes counts its
  seconds as moving when BOTH say he moved — the speed its positions give over the step and, when the fix carries
  one, its own speed (the lower of the two, `engine.moving_s`). A still phone sends no fix, so a stop is one long
  step its positions call still; drift while standing moves the positions and the fix's own speed calls it still.
- ONE counting, `engine.moving_time`: a track step by step, inside the ride's clock only — no step before its start
  or after its end, no second of a pause (he pressed it: not riding, even rolling the bike). The live ride adds its
  new steps with it at each batch (from the last point kept), the save and a trim count the whole track with it, so
  live and saved agree; a hole (a tunnel) is a step like any other. `moving_sec ≤ duration_sec` by construction.
- One figure, read: the ride's page (Moving), the list, the digest, the read, the home's last ride, the Stats
  record (the ride's own average) and the totals' riding time all read the ride's `moving_sec`; the thumbnail cache
  keeps the path only. The average is distance over moving time (`engine.avg_kmh`).
- The ride's TIME, said and shown, is its moving time («how long did I ride»). `duration_sec` is its CLOCK (pauses
  out): what a trim counts positions on, named «clock» where it must appear. The ride's page keeps its two (Moving,
  Total), no third. A ride with no track to read it from counts its clock in the totals.
- Still ends (30 m in a minute) answer another question — did he go anywhere — not a second «moving»: a minute walked
  at 2.5 km/h stays in the ride and is not moving time.
- An imported ride whose fixes carry no speed: its positions decide.
- A ride saved before this gets its moving time from its track on read, by this counting (store migration 3; an old
  thumbnail cache is never read for it), and the store is written once right then. A restore of a ride that had no
  timeline puts its row back and works its moving time out again.
- The migration never raises: the host's store answers a raising migration with the seed, and the next write would
  save that over his rides. Each ride is worked out inside its own guard; one that cannot be keeps its row untouched
  (said in the log) and the others go on. A ride none of whose track moved has `moving_sec` None, never 0: the totals
  count its clock.
- A ride in flight across an update (its live row made before the count, no `moving_s`) counts it once from its track
  at its next batch; from then on, its new steps.
- With auto-pause on and off the average differs by about 1 %: the pauses' seconds and the metres rolled inside them
  leave both figures. One counting, different input.
- A rollback to the previous build is safe (it reads `avg_speed_kmh` and ignores `moving_sec`), but the averages it
  shows stay over moving time.
- On the track shaped like a measured ride (20 min riding, then a standing tail), the average is 21.7 km/h before
  the still-ends cut and 21.7 after it (1195 s moving both times; its clock said 12.6). The replayed ride: 23.1 km/h
  with auto-pause off, 23.3 on (an auto-pause cuts the moving step that ends it).

## The average over the moving steps' own km (store migration 4)

- The average is the km covered in the moving steps over their seconds (`engine.moving` returns both, one set of
  steps). The ride's distance is unchanged: it still counts every step, drift while standing included, so saved
  distances, the totals and segment matching do not move.
- Why: the distance over the moving time divided two figures counted by two rules; a ride of hours of drift and tens
  of seconds of riding showed tens of km/h. Now the average is never above the ride's top speed.
- Migration 4 works every saved ride's average out again from its track, each in its own guard as migration 3.
  Normal rides move by a few tenths of a km/h (the replay: −0.2). «Never above the top speed» holds on the tested
  rides, not by construction: the top speed is the filtered display speed, the average comes from positions.
- Measured and open, its own class: **the distance counts drift while standing.** The recorder's step rule adds the
  metres of every step, so a long stop in the middle of a ride with auto-pause off adds its drift to the ride's
  distance (a dry run on a real store: a ride of 0.57 km, most of it standing drift). The still-ends cut removes it
  at both ends of a new ride; the middle is not solved here. The shown distance stays the ride's distance — the km the
  segments, laps, splits and totals are cut by.

## L2 — stop ends nothing: the ride is held and ONE choice is asked (V2-961 §12.4)

- `stop` (held for a second, or voice) holds the clock — the pause, his (an auto-pause becomes his, so moving never
  ends it) — and sets `held`. That one state is what every screen and the digest read: the recorder, a viewer and
  the voice see the same choice, Save · Discard · Continue. It is the pause with three buttons, not a new face.
- Continue (also «cancel» the stop) is the act `resume`, not a new one: the clock back on, `held` gone. `save` saves with no further
  question and lands on the ride's page (`ui` = ride); from a running ride it is stop + save in one. `discard` keeps
  its one question (the host's `confirm`); nothing is saved or discarded until he answers.
- A misheard «stop» now costs one word, never a saved ride. A lap never ends, holds or saves.
- Save never loses what was recorded: a ride with a track is saved, moving or not, with distance or not (a walk; a
  trainer with the phone on the bars: 0 km, `moving_sec` None, he can delete it). Only a ride that holds NOTHING —
  no distance and no trackpoint on disk (every fix or heart rate kept is a trackpoint) — is not kept: `save` drops it
  and says `saved: false` with why, a word of its own, so the reply cannot read as a save.
- The saved notice says the still-ends cut in figures («Standing cut: 1:20 at the start, 14:00 at the end»), on the
  ride's page where the save lands.
- While held there is no saved row: `delete_ride` refuses the ride being recorded («discard it instead»), so P7b's EN
  road «discard → stop + delete_ride» is closed by construction (tested by id and by «last»).
- Home in the live strip is a BUTTON that leaves, before the three page tabs, wearing the widget's own icon (the
  bike): the house is the host's, for the system.
- The digest names the live controls by the labels on his screen (the same bundle keys the buttons read, symbols
  left out) with their acts; held, it says the choice is open and names its three answers.
- The viewer (a screen that does not record) gets the same flow from `held`; its Save ends the ride at its last
  sample, as before.
- Measured by text (6 runs per act and language, a ride recording with samples flowing, only the cycling card open,
  the EN sandbox asserted EN before the first turn): save in one 6/6 · 6/6, lap (its button's word and others) 6/6 ·
  6/6, pause 6/6 · 6/6, stop → save 5/6 · 6/6, stop → continue 3/6 · 5/6, resume 5/6 · 6/6, stop → discard → «no»
  2/6 · 3/6. A lap never ended, held or saved a ride; nothing was discarded or deleted unasked.
- Open, the core's (V2-964): a «no» to the host's own discard question reaches the model, which ran `save` on it 4
  times in 12 (`resume` in others), though the held digest says a «no» there calls nothing. And a bare «stop» /
  «para» is taken by the core as stopping its own speech («Stopped», no act) before any widget hears it.

## Voice and tool verification

The manifest owns the arguments, public acts and internal calls. The address tests compare all handlers with the
manifest, check the public protocol and render every public end state through the circuit. These are contract tests.
They do not measure whether a spoken request reaches the intended act.

- `show` checks the surface's `report.screen`, `report.row_id` and `report.part`. A detail page reports the id
  from the rendered row and the selected tab, including its default. Both stay empty while the detail is missing.
  `report.shown` keeps the human label for display only. A live page is a screen with an empty part. A segment on the ghost page
  also requires the selected segment id, resolved by the same picker as `ghost_select`.
- `start` accepts a zone preset or explicit bpm bounds. `pause`, `resume`, `lap` and `stop` read the recorder's
  pause, running and held flags or lap count. `save` requires idle and the original recording id on the saved
  ride page. A pending flush or empty recording cannot confirm it. `discard` requires idle, the menu and the
  count left after removing the active row. An empty save and a discard leave identical persisted data.
- `set_zone`, `set_option`, `set_bike`, `add_bike`, `edit_bike` and `delete_bike` read the corresponding change
  in settings, bikes or rides. `readiness` reads the cached result.
- `rename_ride`, `trim_ride`, `restore_ride`, `create_segment`, `redo_segment`, `rename_segment` and
  `delete_segment` read the saved revision. Redrawing may change the source ride and name. `delete_ride`
  reads the ride count. `recalc_segment` and `reconstruct_gaps` require their own completed work and a new count.
- The screen owns `claim`, `samples`, `ride_detail`, `rides_page`, `segments_page`, `stats`, `segment_track`,
  `segment_detail`, `ride_gpx` and `enrich`. Voice reaches these reads and sensor operations through the widget.
