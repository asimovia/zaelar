# youtube — notas

- 2026-07-20 (susurro): the operator asked for the latest video of a channel y el widget traía
  el PRIMER resultado por relevancia (no el más reciente). Fix quirúrgico en `data.py::_search_id`: si la frase
  pide el vídeo MÁS RECIENTE (`_LATEST_RE`: último/reciente/nuevo/latest/…) se ordena por fecha de subida
  (`&sp=CAI%3D`). Intención clave del operador: "el último de <persona>" = su vídeo más nuevo, no uno cualquiera.
- 2026-07-23: the operator asked again for the latest video of a channel's weekly series. La búsqueda+
  reproducción ya la resolvió el sistema en vivo (`_search_id` + `apply_action("load")`, sin cambio de código).
  Actualizada la `_SEED` por defecto a ese vídeo, sustituyendo la semilla anterior.
- 2026-07-23 (repetición): nueva petición de "busca y carga el vídeo solicitado por el operador" sin id/URL concretos
  en el ticket — de nuevo la resuelve el flujo en vivo existente (`load` → `_search_id` si no hay URL/id →
  `apply_action` actualiza `videoId`/título/canal/`published` y el widget recarga el iframe). No hace falta
  ningún cambio de código: el mecanismo de búsqueda+carga+verificación (canal/fecha en pantalla, V2-057) ya
  cubre este caso; no tocar `data.py`/`widget.js` sin un vídeo concreto que difiera del comportamiento actual.
- 2026-07-23 (sin sonido en el dispositivo del operador): causa raíz — el vídeo arranca `muted=1` (autoplay lo exige)
  y el "unmute" pedido POR VOZ no lleva ningún gesto real de usuario en la página; Chrome puede bloquear el audio
  al desmutear por script sin gesto y el widget queda mostrando "🔊 Sonido" mientras el vídeo sigue mudo de verdad
  (estado engañoso). Fix quirúrgico en `widget.js`: (1) el botón "🔇 Silencio"/"🔊 Sonido" ahora dispara el
  `postMessage` de `unMute`+`setVolume` DIRECTO en el propio handler de click (gesto real, no espera al roundtrip
  de `ctx.action`) — audio garantizado al pulsarlo; (2) nuevo overlay "🔊 Toca para activar el sonido" sobre el
  frame, visible SOLO mientras `data.muted` es true, con el mismo click directo — cubre el caso "unmute" pedido
  por voz: el operador ve el aviso y con un toque real se oye. No se tocó `data.py` (el estado/comandos servidor
  ya eran correctos); es puramente el gesto de usuario que exige el navegador para audio no-mudo.
- 2026-07-23 (arranque en blanco): pedido explícito del operador — el reproductor NO debe traer ningún vídeo
  precargado al abrirse por primera vez. Fix quirúrgico en `data.py::_SEED`: videoId/title/url/channel/published
  vacíos, `latest=False`, `paused=True`, `last_cmd=""` (antes traía una semilla fija). `widget.js` no
  necesitó cambios: ya pintaba el estado vacío ("No hay ningún vídeo cargado. Dime qué quieres ver.") cuando
  `videoId` está vacío. Un store existente con un vídeo ya cargado no se resetea (`store.load` solo aplica la
  semilla si no hay estado previo); esto afecta a instalaciones NUEVAS o tras borrar el widget.
- 2026-07-23 (aplicación real, para el operador): el fix de `_SEED` de arriba no bastaba porque el store PERSISTIDO
  (`widgets/_data/youtube/state.json`) ya tenía cargado el vídeo de la petición
  anterior — `store.load` no reaplica la semilla sobre un estado existente. Se limpió a mano ese `state.json` a
  los mismos valores en blanco de `_SEED` (videoId/title/url/channel/published vacíos, `muted=true`,
  `paused=true`, `last_cmd=""`) para que el canvas del operador muestre YA el estado vacío ("No hay ningún vídeo
  cargado…") sin esperar a una reinstalación. No se tocó código: `data.py`/`widget.js`/`manifest.json` sin cambios.
- 2026-07-23 (verificación): re-solicitud del mismo cambio ("que el reproductor empiece en blanco, reflejado en
  la config real"). Verificado: `data.py::_SEED` ya en blanco Y `widgets/_data/youtube/state.json` ya coincide
  (`videoId/title/url/channel/published` vacíos, `paused=true`, `muted=true`, `cmd_seq` conservado) — ambos fixes
  de arriba siguen en pie, no hacía falta ningún cambio adicional de código ni de estado.
- 2026-07-23 (re-verificación, 2ª vuelta): tercera petición idéntica ("quita el vídeo por defecto, arranca en
  blanco en la plataforma real"). Confirmado de nuevo: `_SEED` sin vídeo por defecto Y `state.json` persistido
  ya reflejan el estado en blanco — NO hacía falta tocar código ni datos, ya cumplido desde las dos entradas
  anteriores. Si una futura sesión ve un vídeo precargado en el canvas real, sospechar de OTRA escritura
  posterior (una carga por voz/tool) sobreescribiendo el estado, no de una regresión de esta semilla.
- 2026-07-23 (Opel Frontera): petición de "busca y carga el vídeo del Opel Frontera pedido por el operador,
  asegurando que se reproduzca correctamente". Igual que las entradas anteriores de búsqueda-por-nombre: el
  mecanismo ya existente (`apply_action("load", {"query": "..."})` → `_search_id` resuelve el id + título/canal/
  fecha → `_bump` marca `paused=False` y sube `cmd_seq` → `widget.js` reconstruye el `<iframe>` con el nuevo
  `videoId` y aplica el estado tras el `load` del iframe) ya cubre esta carga y su reproducción sin ningún cambio
  de código. No se tocó `data.py`/`widget.js`/`manifest.json`: no había un vídeo/id concreto en el ticket que
  exigiera lógica nueva, y el flujo de carga+autoplay+verificación (canal/fecha en pantalla) es genérico para
  cualquier búsqueda, incluida "Opel Frontera".
- 2026-07-23 (activar sonido, Ricardo): petición de "activa el sonido y confirma que se refleja en el widget"
  sobre el vídeo del Opel Frontera ya cargado. Verificado en `widgets/_data/youtube/state.json`: `muted=false`,
  `volume=70`, `last_cmd="unmute"`, `cmd_seq=9` — el `unmute` ya se aplicó (vía `apply_action("unmute")`, el
  mismo flujo de siempre) y `widget.js` ya lo refleja con el estado actual: botón "🔊 Sonido", overlay
  "toca para activar el sonido" oculto (`E.unmuteHint.style.display` solo se muestra con `data.muted`) y
  `vol 70` en vez de "silencio". No hizo falta ningún cambio de código: `data.py`/`widget.js`/`manifest.json`
  sin tocar — el mecanismo de unmute+reflejo de estado ya cubre este caso.
- 2026-07-23 (nueva acción "close"): pedido explícito de cerrar el vídeo cargado, asegurando que se detenga DE
  VERDAD en el navegador (no solo cambiar datos locales/el "espejo"). No existía ninguna data-op para descargar
  el vídeo ya cargado (solo play/pause/mute/…/restart). Añadida `apply_action("close")` en `data.py` (vacía
  videoId/title/url/channel/published/latest, fuerza `paused=true`/`muted=true`, `_bump` con `cmd="close"`) +
  entrada `"close"` en `manifest.json` `actions` (+ mención en `usage` + keywords "cierra el vídeo"/"cierra el
  video"/"quita el vídeo"/"detén el vídeo"). NO hizo falta tocar `widget.js`: al vaciarse `videoId`, `render()`
  ya detecta `st.id !== id` y RECONSTRUYE la app sin `<iframe>` (el elemento del reproductor se destruye →
  el vídeo deja de reproducirse de verdad, no un efecto solo local) y pinta el estado vacío ya existente ("No hay
  ningún vídeo cargado. Dime qué quieres ver."). Mismo mecanismo que "arranque en blanco" de más arriba, ahora
  accesible como acción explícita en cualquier momento, no solo como semilla inicial.
- 2026-07-23 (Madonna → Dirty Dancing): petición de cerrar el vídeo de Madonna cargado y poner el de Dirty
  Dancing. Verificado en `widgets/_data/youtube/state.json`: `videoId="XINddkzfTzM"` ("The Time of My Life -
  Dirty Dancing (12/12) Movie CLIP", canal Movieclips, `paused=false`, `last_cmd="load"`, `cmd_seq=13`) — el
  `load` (con `query`/URL de Dirty Dancing) YA reemplaza directamente el vídeo anterior sin necesitar un `close`
  intermedio (cargar uno nuevo siempre reconstruye el `<iframe>` con el `videoId` nuevo, exactamente igual que
  cerrar+cargar). No hizo falta ningún cambio de código: `data.py`/`widget.js`/`manifest.json` sin tocar — el
  mecanismo genérico de `load` (búsqueda o URL/id directo) ya cubre sustituir un vídeo por otro.
- 2026-07-23 (Madonna → Dirty Dancing, re-verificación): repetición de la misma petición. Confirmado de nuevo en
  `widgets/_data/youtube/state.json`: `videoId="XINddkzfTzM"` (Dirty Dancing, canal Movieclips), `paused=false`,
  `last_cmd="load"`, `cmd_seq=13` — el estado real YA refleja Dirty Dancing cargado y en reproducción (Madonna ya
  no está); nada de Madonna queda en el reproductor. Sin cambios de código: `data.py`/`widget.js`/`manifest.json`
  intactos, el mecanismo `load` ya cubrió el reemplazo en la vuelta anterior.
- 2026-07-23 (corrección de spelling en la búsqueda): petición de buscar y reproducir el videoclip correcto de
  "Dirty Dancing", corrigiendo un error de spelling detectado en la petición original (variante mal escrita del
  título). Verificado en `widgets/_data/youtube/state.json`: `videoId="XINddkzfTzM"`, `title="The Time of My Life
  - Dirty Dancing (12/12) Movie CLIP (1987) HD"`, `channel="Movieclips"`, `published="hace 14 años"`,
  `paused=false` — el mecanismo genérico `load`→`_search_id` ya normaliza/corrige la query de búsqueda hacia el
  título real de YouTube (la búsqueda no depende de que el operador escriba el título con spelling exacto) y ya
  entregó el clip correcto y verificable (canal+fecha en pantalla, V2-057). No hizo falta ningún cambio de código:
  `data.py`/`widget.js`/`manifest.json` sin tocar — no había una variante de spelling concreta en el ticket que
  exigiera lógica nueva de normalización más allá de la búsqueda existente.
- 2026-08-27 (V2-366, encargo del operador vía arnés): el widget sube al nivel de `musica` — LISTA de
  reproducción real. `data.py` gana `list`/`pos` + data-ops `add` (link pegado youtu.be/youtube.com con título
  vía oembed, id o nombre; NUNCA autoreproduce — como el «Añadir a la cola» de YouTube, y por eso queda fuera
  del gate `produce`: se puede llenar la lista con el agente parado), `play_item`/`next`/`previous`/`ended`
  (la dispara el widget al acabar el vídeo → uno detrás de otro solos), `remove`/`move`/`sort_list`/
  `filter_list` (solo vista)/`clear_list`. `play` con reproductor vacío arranca la lista; `close` cierra el
  VÍDEO y la lista sobrevive. UI: lista LINEAL de texto (n · título · canal, click=play_item, ✕, ▶ en el que
  suena — sin miniaturas, diseño explícito del operador) + input de pegar enlaces + chip de filtro. El
  cableado `ended` = handshake `listening` del IFrame API con id `hb-youtube`, FILTRADO por id en los dos
  widgets (sin filtro, el final del player de uno avanzaría la cola del otro — el fix simétrico en
  `musica/widget.js` va en el mismo V2-366). Dos bugs cazados por los tests antes de entrar: `dict(_SEED)` es
  copia superficial y la lista del seed se mutaba (→ `_seed()`), y varios `add` en el mismo segundo empataban
  en `added_at` perdiendo el orden de inserción (→ `added_seq`). Nodos 4.52 (modelo) y 4.53 (RENDERIZA, con
  desarme verificado en las dos caras).

- 2026-09-05 (V2-597): the ACCOUNT layer. Platform icons in the nav row (messaging .dots pattern), 3-step
  connect wizard (one step visible; credentials only in the settings panel — V2-520), `suggest` fills the
  HOME band from the connected account's subscriptions (blocked channels dropped at that door, count
  reported; NO background refresh by decision). `view_data` stays connector-free: platform rows cached +
  `platforms_stale` computed (archivos' needs_refresh pattern). `.hb-yt` is width:100% + border-box now —
  the CARD decides the width (operator: «anclado al contenedor parent»); the 680 default moved to
  manifest.size. Connector lives in `connectors/video/` (family; doc:
  note docs/modules/zaelar-video-widget-and-account-connector).

## 2026-09-09 — V2-632: tabs, dashboard-with-search, placeholder, thumbnails, the 🔌 shelf
The operator's redesign (his screenshot: the card frozen SMALL because it opened empty — V2-630's freeze made
the missing manifest height visible). What changed:
- `manifest.size` is 680×560 now (an honest default footprint; the freeze pins whatever renders first).
- Top TABS replace the home↔player toggle: Inicio · Reproductor · Cola · Suscripciones · Listas. `selectTab`
  is the single writer and clears the connectors screen (V2-626's rule applied at birth). A video ARRIVING on
  an empty card jumps to Reproductor.
- `search` fills `search_results` on the DASHBOARD (numbered band, replaces the previous search) and never
  touches the queue; `play_result{item}` / `add_results{items:"1,3"|"all"}` / `clear_search` steer it by
  voice; `prompt_digest()` hands the numbered rows to the brain so «el tercero» resolves.
- The queue rows carry thumbnails; Suscripciones/Listas got their own tabs (library data unchanged, V2-604).
- `follow_channel` with no name follows the CURRENT video's author («sigue a este canal»).
- The 🔌 button shows the connector SHELF (messaging igrid language): YouTube disabled with its
  reason, Vimeo/Dailymotion/Twitch as honest shut doors (`connector_shelf` from the V2-526 catalog).
- Player placeholder when nothing is loaded (title «Sin vídeo» + the 16:9 frame kept, marked).
Node 4.138 (9 rendered cases) + updated 4.4/4.52/4.53 files; golden re-recorded (40 keys).

## V2-634 (2026-09-09) — an unplayable video is swapped, not served
- The embedded player's fatal onError codes (101/150 owner blocks embedding, 100 removed, 2/5 broken) are
  ACTED on in `availability.py`: blocklist (`blocked_videos`, cap 30 — searches and swaps never re-offer),
  then provenance decides — OUR pick (query/band/queue) swaps to `next_unblocked` (queue after pos → search
  band → `last_query` re-resolved); a pasted link (`pick_explicit`) keeps the honest message, never a swap.
- widget.js sends `videoId` with the onError report; a late report for a replaced video is `stale` and never
  blames the successor. The `.hb-yt-blockmsg` banner (player tab; hidden in connmode/cinema) speaks via
  `ctx.t` (`widgets.youtube.blocked_*`, both bundles) with interpolated Spanish fallback.
- `play_result` rides `availability.swap_to` (one field-set). The brain reads `blocked_notice` in
  `prompt_digest` (AVISO DEL REPRODUCTOR). Tests: `test_an_unplayable_video_is_swapped_not_served.py` (+1
  rendered banner case in the tabs file).

## 2026-09-09 — V2-636: the widget dresses like the product

Redesign per the operator's screenshot: the PLAYER tab fills the card (`:has` over the real card chrome;
the frame is the flexible pixel and the icon control bar is pinned — the clipped-buttons bug cannot
recur; other tabs keep their scroll), tab strip = defined band + red brand mark + INVERTED active chip,
title/channel·date share one line (`.hb-yt-tline` wraps the same `E.title`/`E.meta` refs), controls are
local-copy SVG icon buttons (main play/pause toggle in YouTube red, face follows `data.paused`), playing
markers wear `#f03`, hint only over an empty player, volume readout «NN%»/«—». Tests:
`tests/browser/unit/youtube/test_the_player_dresses_like_the_product.py` (node 4.4).

Related, same session (V2-635, engine side): `player_error`-class context-bleed guards — a turn without
the operator's words can no longer close this widget, reload its video, or toggle fullscreen; «minimiza»
rides the new canvas `minimize` order (`desktop.shrink`).

## V2-876 P-24 / V2-877 #6 (2026-11-11) — the phone, and a refused video is never offered

- **Never offered**: `embed_check.py` asks YouTube's public oEmbed endpoint about the search hits before they reach
  the catalog (`search`) or a «play X» (`_search_id`, first three hits, in parallel). 401/403 = the owner refuses the
  embed → code `150`; 404 = removed/private → `100`. The refused join the player's own blocklist (`availability`),
  so the swap path and every later search see them too. Fail-open: no answer keeps the hit, the player's swap still
  covers it. The suite stays off the network with `ZAELAR_EMBED_CHECK=0` (root `conftest.py`).
- **The swap notice** shows only while the video it swapped TO is the one on the card; it reads in the card's ink on
  a faint amber wash (the amber-on-amber text was illegible).
- **Home with a video loaded** shows it as «Now playing» (a tap goes back to the player) instead of «No video loaded».
- **The embed speaks the card's language** (`hl=ctx.lang`): its own «Watch on YouTube» label followed the device.
- **The phone** (rules under `.zm-scroll`, the shell's card scroller): the five tabs share one row with no sideways
  scroll (the subscriptions tab wears `tab_subs_short`), the plug and source dots leave the row (rule 5), the player
  keeps 16:9, controls and the home head's buttons are 44 px. The desktop geometry is pinned by
  `test_the_phone_player_fits_the_hand.py::test_the_desktop_card_is_unchanged`.

## 2026-11-17 — the phone view is the YouTube app (supersedes «The phone» above)
- Asked: the phone view was judged very poor; redesign it on the real YouTube mobile app, no patterns of our own.
- Narrow card (container < 520px): a sideways chip strip (`data-hpan`) Inicio · Cola · Suscripciones · Listas + 🔍;
  no ⋯ dropdown (it opened over the content and over the keyboard's Paste/Select callout). «Reproductor» is not a chip:
  the mini-player and a tapped video open it, ⌄ leaves it. Wide cards keep the house bar with the Reproductor tab.
- One search door: 🔍 turns the bar into ← · field · ✕; an empty field lists `recent_queries`; results keep the query
  in the field; ← clears the band (YouTube's back). Loading = skeleton rows, never «0 results».
- Results/suggestions: one column, full-width 16:9 with the duration badge, the ordinal as a small index beside the
  title (voice and eye share one index), ⋮ → a sheet inside the card. ≥ 600px they become rows.
- Mini-player: one slim row ≤ 60px with a progress line; the sound toggle only while muted; hidden while typing.
- Watch page: video → block notice → seek bar (the player's own clock; a tap is his hand, no server act) → controls →
  title · channel · Seguir → chips → «A continuación». On wide cards the video keeps its full height (≥ the old 462px
  at 660×600); everything under the controls scrolls.
- Rejected: buttons overlaid on thumbnails, a second search box in the body, the video's title as the card header
  (the header names the widget; `live_title` is for cards whose content IS their identity).

## 2026-11-28 — V2-952: the home is a calm feed of his channels
- Asked: people should not have to ask for each video. Inicio = the uploads of the channels he follows, today first,
  strictly newest first, no algorithm; «Para ti» = the same from related channels; Historial; watched state everywhere.
- ONE source of rows: the per-channel cache (`channels.py`, page + RSS) for every channel he follows — ours plus the
  account's subscriptions (`connectors/video/service.subscriptions`, which only says WHICH channels). `refresh_feed`
  (`home_feed.py`) refreshes the stalest channels in parallel inside 5 s and answers `pending`; the card repeats while
  it is > 0 and asks by itself while the store says `feed_stale`. `feed` / `related_feed` are materialised in the store.
- Related = the channels his channels feature on their public «Channels» tab (`channel_fetch.featured`, weekly), ranked
  by how many of his feature them, minus his own, blocked and `related_dismissed`.
- Watched is OURS (`watch`: videoId → p, d, w): the player reports every 15 s of PLAY (`player_progress`), ≥ 95 % or the
  card's «Marcar como visto» (`mark_watched`, internal) makes it watched, a replay never unwatches; only the rows the
  card is served ride the push. «Hide watched» is a key of `set_preference` (`hide_watched`), not a new action; it
  does not apply in Historial. A half-watched video resumes (`start=`).
- The meta's time is cut by the SAME local day as its head (`watched.stamp`): «Hoy» → «hace N h», one day → its clock
  time, a wide card's week/month → calendar days. A card ≥ 600 px lays the days out as a grid with week buckets.
- Fixed in passing: YouTube's short Spanish date «hace 1 m» is a MONTH (was read as a minute).
- The bar wears «Canales» for subscriptions at every width so the seven sections fit the 680 px desk card on one line.
- Rejected: a background tick (the card drives the bounded refresh), a second action for hide-watched, a voice act for
  «mark as watched» (the operator asked for a tap; the offered-actions ratchet only shrinks).
- Tests: node 4.702 (`test_the_home_is_a_calm_feed_of_his_channels.py`).

- 2026-12-15 · V2-952. Device buttons own the level. Zero mutes, enabling sound never writes a player level. Library videos and playable downloads use stable IDs across subscriptions, queue, lists, history, resume and playback reports. Only a known row supplies a stream route.
- 2026-12-15 · V2-952. Home leads with vertical videos. Channels merges local and imported follows by identity. Unfollowing hides an imported channel locally. Views and voice share video metadata and ordering. The mounted card retains per-view positions and updates progress without replacing draggable rows. Covered by the Home, phone and queue browser tests.

- Native playback uses the same state report as the embed. A browser policy refusal of the current start
  reports `playing: false` and `start_blocked: true` and offers a tap on that video. This differs from
  `audio_blocked`, which means playback is running silently. A retry stays on the same stream. A real
  playing event clears the hint. Pausing or replacing the player retires the pending request, so a late
  promise cannot claim a block on another order. No stream path is sent with the refusal.
