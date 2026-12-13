// youtube widget — module-lived state the client parts share (refactor2710-12 T-03). The module loads once, so
// these survive re-renders; ONE exported object because an ES import is a read-only binding.
export const Y = {
  // The playlist plays one after another because the PLAYER tells us the video ENDED (YouTube IFrame API over
  // postMessage, `listening` handshake — same mechanism musica uses). The handler filters by the handshake `id`:
  // both this widget and musica's hidden audio player listen on the same window, and without the filter one
  // player's ending would advance the OTHER's queue.
  ytEnded: null,
  ytError: null,   // V2-401: the player refusing to play (onError) is reported back, never swallowed
  ytQuality: null, // V2-604: the quality levels the video really HAS, reported back once per video
  ytLoaded: "",    // V2-873: the video the embed last DELIVERED (its own word), "" until it says
  swapTo: "", swapAt: 0,   // a video loaded into the mounted embed, until it delivers it (frame.js swapVideo)
  qSeen: "",       // last videoId whose levels were reported (infoDelivery repeats several times a second)
  // V2-791 — the SOUND the player really has. `muted` in the store is what was ORDERED; whether the browser let a
  // cross-origin player be unmuted without a gesture is only known from the player's own `infoDelivery.muted`.
  soundAsked: 0,   // when an unMute was last posted: a player still muted inside this grace is not yet a verdict
  soundOnStart: null,   // V2-968 C6: the order whose sound is applied when the player it started says it plays
  plNow: null,     // the current player element, for the one-shot gesture unlock
  unlockArmed: false,   // the card the one-shot unlock listens on (false = none)
  // Module-lived screen state (the module loads once, so it survives re-renders — the messaging pattern):
  // null = normal faces · {view:"shelf"} = the video SOURCES. Connecting one is the ⚙ Conectores section's job.
  screen: null,
  // V2-632 — the active TAB. Module-lived like _screen; "" = derive from data at build (video → player,
  // none → inicio). selectTab is the ONLY writer and also clears _screen (the V2-626 rule: choosing a surface
  // is ONE state transition — a connectors screen left open would silently sit on top of the chosen tab).
  tab: "",
  // V2-742 — the last `show_tab` order this card has already obeyed. A SEQUENCE and not a flag:
  // he can ask for the same face twice in a row, and a flag the card consumed cannot fire again.
  gotoSeq: 0,
  syncAsked: 0,         // last time this card asked for a platform re-sync (guards against loops)
  connErr: "", connErrTip: "",          // why a source on the shelf cannot open — never a stale stored one (V2-582)
  // i18n seam (V2-613 / V2-694): `ctx.t`, set by render().
  T: null,
  // Module-lived like _tab: which channel page this page-life has already refreshed («cada vez que entremos …
  // lanzar un pequeño query de actualización»), what is loading right now, and the last sync ask.
  chEntered: "",        // id of the channel page refreshed since he last walked in
  chBusy: "",           // "" | "refresh" | "more" | "tab" — drives the loader lines
  chSyncAsked: 0,
  // The phone pass (2026-11-17): he is typing into the bar's search (the recents show, the mini-player hides); the
  // section the watch page's ⌄ goes back to; the player's own clock (`infoDelivery` / <video>), painted by onTime.
  searching: false, prev: "", tcur: 0, tdur: 0, onTime: null, seekDrag: -1,
  // V2-884 — the facts the engine answered (the protocol's own state lives in `/frontend/app/lib/player-report.js`).
  facts: [], paintHint: null, armUnlock: null, handAt: 0,
  // INI-042 #53 — what the PLAYER says it is doing, from its own events (never what was ordered): the controls' faces
  // read these. pstate "" = it has not said yet · unstarted · playing · paused · buffering · ended · cued · error;
  // pmuted/pvol null = not said. `paintControls` repaints the bars when one changes.
  pstate: "", pmuted: null, pvol: null, paintControls: null,
  // V2-952 — the calm feed: a refresh in flight and when it was last asked, how many rows each list paints, his
  // language for dates, the position last reported, the home repainter.
  feedBusy: false, feedAsked: 0, feedN: {}, lang: "", prog: null, repaintHome: null,
  // V2-952 T7 — the queue face's repainter (Cola ↔ Reproducidos), and the search field put away over live results.
  repaintQueue: null, fieldOff: false,
};
