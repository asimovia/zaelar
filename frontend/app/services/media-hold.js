// media-hold.js — in the phone app, the media switches the mic off: his rule set (operator 2026-11-28, V2-956 §3 B).
//
// WHY (measured on his iPhone with AirPods, V2-956 §2): while the page holds a live voice session (capture + WebRTC),
// WebKit turns the headset into a hands-free call — mono, 24 kHz, ducked — for EVERY sound, music included; and inside
// this app the media and any capture fight for one audio session. Only a closed voice gives the stereo back.
//
// THE RULES, one piece (iOS app, sound on a Bluetooth or car output, audiovisual media on a card):
//   1. Media starts and the conversation is over (the agent silent) → the voice closes and the mic is SHOWN off
//      (`held`: crossed and blinking, «suena un vídeo, te lo he silenciado»). The media plays in full quality.
//   2. His tap on the mic (or the orb) → it listens (`listen`); the media keeps playing, in call mode, and he sees it.
//      What his capture paused by itself is played again once through the card's own door.
//   3. His choice is kept for this app session: on stays on for the next tracks; HIS mute during media brings the
//      default back. The standing preference is his rule row `listen_during_media` (set by voice), never a constant.
//   4. Media ends (or the output leaves Bluetooth) → the voice comes back with his mic as it was before the media.
//   5. His mute outside media is his: nothing here ever undoes it. The switch is written only by HIS tap (it opens the
//      mic he asked to talk with) and at the media's end (his pre-media switch, back as it was).
// EVERY CYCLE IS THE SAME (V2-956, «only the first time», 2026-12-03): his mute during media leaves the switch closed,
// so a tap that only reopened the voice came up muted, read as «his mute during media» again and was held at once —
// the mic could be opened once per media. The tap now opens the switch it needs; the media's end puts back the one
// he had before the media, so neither his tap nor his mute inside the media outlives it.
//
// The phone app's own wake-word ear stays OFF while media plays (measured: started under WebKit's playback it put the
// headset back in the call profile, V2-956 §2.8); `earStart` waits for a design measured with real media.
// THE COST, said: with the mic off during media nothing hears him until his tap or his rule; with «listen» on a car's
// speaker the mic also hears the music. Notices still arrive by the engine's road for a screen with no voice. The
// phone's speaker, a browser and the desktop never reach this: only the app installs it.
import * as store from "../core/store.js?v=2";
import * as api from "./api.js?v=2";
import * as session from "./session.js?v=3";
import * as mic from "./mic.js?v=1";
import { createEffect, createSignal } from "../core/reactive.js?v=2";
import { onSounding, soundingNow } from "../widgets/state-reporter.js?v=1";
import { externalOut } from "./native-audio.js?v=1";
import * as wake from "./wakeword.js?v=1";

// The ring a tap opens: the attention window the engine gives a directed turn by default (sse.js `_attnWinS`), so a tap
// with no words lets the voice close again as a spoken turn would.
const TAP_WINDOW_S = 12;
// The stop is asynchronous (the room's disconnect, the warm mic's own window): what is still open after this is a leak.
const RELEASE_AFTER_MS = 1500;
// A capture started by his tap pauses WebKit's player within this window (measured): what it paused plays again once.
const REPLAY_MS = 4000;

// Only HIS pause or the end lets the voice back: a player that pauses for a moment by itself (a route switch, a new
// video in the queue, an ad's hand-over — measured: «playing» false 90 ms after the A2DP route, back within seconds)
// never reopens the voice into the call profile. A pause longer than this is his. Buffering and seeks never say
// «not playing» (the players report only play, pause and end).
const STOPPED_MS = 8000;

const [sounding, setSounding] = createSignal(false);   // the one notion: widgets/state-reporter.js `soundingNow`
let _stopT = null;
let _ring = false;       // a tap waits for its voice, then opens the ring
// His tap during media, kept for THIS app session only (it survives tracks, not a relaunch): the standing preference
// lives only in the rule row, so what the agent says about itself stays true after a restart (Advisor, V2-956).
let _listenSession = false;
let _ruleListen = false; // his rule `listen_during_media` (rules table), read at install and when the page returns
let _replay = null;
let _installed = false;
// His mic switch when this media began (null: no media episode): what the media's end puts back (rule 4).
let _pre = null;
let _endT = null;

let _spoken = null;      // {done, now}: what the phone's ear heard from the name on, while the voice comes up
let _earOn = false, _earWired = false, _earT = null, _earHeard = false;
const _ear = () => { const b = globalThis.ZaelarNative && globalThis.ZaelarNative.audio; return b && typeof b.listen === "function" ? b : null; };
const _lang = () => { const l = String((store.lang && store.lang()) || "en"); return l === "es" ? "es-ES" : l; };   // as session-lk's ear

function earStart() {
  const b = _ear(), mode = store.attentionMode();
  if (!b || _earOn || (mode !== "smart" && mode !== "wakeword")) {
    if (!_earOn) _log("phone ear not armed: " + (!b ? "this app build has none" : "wake word off"), "ear_off");
    return;
  }
  _earOn = true; _earHeard = false;
  if (!_earWired) {
    _earWired = true;
    b.onHeard(heard);
    b.onEarStopped((e) => { _earOn = false; _log("phone ear stopped: " + ((e && e.why) || ""), "ear_down"); });
  }
  Promise.resolve(b.listen(_lang())).then((r) => {
    if (!r || !r.ok) _earOn = false;
    _log("phone ear: " + ((r && r.why) || "unavailable"), r && r.ok ? "ear_on" : "ear_off");
  }, () => { _earOn = false; });
}
function earStop() {
  clearTimeout(_earT);
  if (!_earOn) return;
  _earOn = false;
  const b = _ear(); if (b) Promise.resolve(b.stopListening()).catch(() => {});
}

/** A text the phone's ear heard: the name while held is the tap; after it, the rest of his sentence. Exported for the test. */
export function heard(e) {
  const text = String((e && e.text) || "").trim();
  if (!text) return;
  if (_spoken) {                                    // the rest of the sentence, while the voice comes up
    if (e.final) { _spoken.done = (_spoken.done + " " + text).trim(); _spoken.now = ""; } else _spoken.now = text;
    return;
  }
  if (!_earHeard) { _earHeard = true; _log("phone ear hears", "ear_hears"); }   // proof it runs; his words stay out
  if (!store.mediaHeld()) return;
  if (!wake.spotIn(text, wake.wakeNames(store.assistantName && store.assistantName()))) {
    if (e.final) _log("phone ear: a sentence without the name (" + text.split(/\s+/).length + " words)", "ear_no_name");
    return;
  }
  _log("phone ear: the name", "ear_woke");
  _spoken = e.final ? { done: text, now: "" } : { done: "", now: text };
  talk("wake");
}

/** What the ear has heard from the name on, not yet handed to the voice (the test reads it). */
export function spokenSoFar() { return _spoken ? (_spoken.done + " " + _spoken.now).trim() : ""; }

const _log = (text, state) => { try { api.clientLog("🎵 voice and media", { text, state }); } catch (_) {} };

function _begin() { if (_pre === null) _pre = !!store.micMuted(); }
// The media is over (stopped for STOPPED_MS, or the output left Bluetooth): his pre-media switch comes back.
function _end(why) {
  clearTimeout(_endT); _endT = null;
  if (_pre === null) return;
  const was = _pre; _pre = null;
  if (!!store.micMuted() !== was) { mic.setMuted(was, "media-ended"); _log("media over (" + why + "): the mic as before it", "restored"); }
}

function hold() {
  _begin();
  store.setMediaHeld(true);
  // The phone's ear stays OFF while media plays (measured 2026-11-28 on his iPhone: its capture, started while WebKit
  // plays, put the headset back in the call profile for minutes). To talk during music, a tap on the orb; the wake word
  // works whenever nothing plays. `earStart` waits for a design measured with real media (V2-953).
  _log("voice closed while media plays on Bluetooth", "held");
  try { Promise.resolve(session.stop()).catch(() => {}); } catch (_) {}
  // Measured 2026-11-28: with the session down, a capture of the headset's mic stayed alive and held the call profile
  // for minutes. Any capture still open after the stop is closed (the app's glue knows every one the page opened).
  setTimeout(() => {
    const b = globalThis.ZaelarNative && globalThis.ZaelarNative.audio;
    if (!store.mediaHeld() || !b || typeof b.releaseCaptures !== "function") return;
    const left = b.releaseCaptures();
    if (left && left.length) _log("captures still open after the stop, closed: " + left.length, "captures_closed");
  }, RELEASE_AFTER_MS);
}

function release(why, ended = false) {
  earStop(); _spoken = null;
  store.setMediaHeld(false);
  if (ended) _end(why);
  _log("voice back: " + why, "released");
  try { Promise.resolve(session.start()).catch(() => {}); } catch (_) {}
}

/** The mic (or the orb) tapped while the media holds it: it listens, the media KEEPS PLAYING (in call mode — his
 *  choice, shown), and the choice holds for the next tracks of this app session. Exported for the test. */
export function listen(where = "dock") {
  _begin();
  _listenSession = true;
  // His tap is the one to talk: the switch opens with it. His mute in an earlier cycle closed it, and a voice that came
  // up muted read as «his mute during media» and was held again at once (disarm: drop this and the 2nd cycle is red).
  if (store.micMuted()) mic.setMuted(false, "media-listen");
  _ring = true;
  _replay = { reps: soundingNow(), until: Date.now() + REPLAY_MS };   // a new capture may pause WebKit's player (measured)
  if (where !== "wake") { earStop(); _spoken = null; }
  // The name was heard: the ear keeps the rest of his sentence until the voice is up — or, if it never comes up, for
  // one window (the cause of this ceiling: a refused start must not leave the phone's mic open behind the music).
  else { clearTimeout(_earT); _earT = setTimeout(() => { if (!store.started()) { earStop(); _spoken = null; } }, TAP_WINDOW_S * 1000); }
  store.setMediaHeld(false);
  _log("mic on during media (" + where + ")", "listen");
  try { Promise.resolve(session.start()).catch(() => {}); } catch (_) {}
}
/** The orb's tap while held does what the mic's does. */
export const talk = listen;

// What his capture paused by itself is played again ONCE, through the card's own door: without it the player stays
// paused and the rule would read «the media ended» (measured: each new capture pauses the YouTube player).
function _replayPaused() {
  if (!_replay) return;
  if (Date.now() > _replay.until) { _replay = null; return; }
  const left = [];
  for (const r of _replay.reps) {
    if (!r.sounding && typeof r.act === "function") { try { Promise.resolve(r.act("resume")).catch(() => {}); } catch (_) {} _log("played again after the capture", "replay"); }
    else left.push(r);
  }
  _replay = left.length ? { reps: left, until: _replay.until } : null;
}

/** Listen during media? His standing rule (`listen_during_media`, a rules row he sets by voice) or this session's tap. */
export function listening() { return _ruleListen || _listenSession; }

// The trace: one line each time the state the rule reads changes — what plays and from which card, the output, the
// conversation — so a session export says why the voice was or was not held, never only that it was.
let _why = "";
function _trace() {
  const apps = soundingNow().map((r) => r.app).join("+") || "none";
  const conv = store.botSpeaking() ? "agent speaking" : store.attentionHit() ? "listening" : "quiet";
  const w = `playing:${apps} out:${externalOut() ? "bluetooth" : "phone"} voice:${store.started() ? "open" : "closed"}`
    + ` held:${store.mediaHeld() ? "yes" : "no"} listen:${listening() ? "yes" : "no"} ${conv}`;
  if (w !== _why) { _why = w; _log(w, "state"); }
}

/** One decision, re-read on every change of what it reads. Exported for the test. */
export function decide() {
  _trace();
  if (store.powerOff()) { earStop(); _spoken = null; _pre = null; clearTimeout(_endT); _endT = null; if (store.mediaHeld()) store.setMediaHeld(false); return; }
  if (store.mediaHeld()) {
    if (!externalOut()) { clearTimeout(_stopT); _stopT = null; release("output changed", true); return; }
    if (listening()) { clearTimeout(_stopT); _stopT = null; release("his rule: listen"); return; }
    if (sounding()) { clearTimeout(_stopT); _stopT = null; }
    else if (!_stopT) _stopT = setTimeout(() => { _stopT = null; if (store.mediaHeld() && !sounding()) release("media stopped", true); }, STOPPED_MS);
    return;
  }
  // Listening through the media (his tap): its end is read the same way, and puts his switch back the same way.
  if (_pre !== null) {
    if (sounding() && externalOut()) { clearTimeout(_endT); _endT = null; }
    else if (!externalOut()) _end("output changed");
    else if (!_endT) _endT = setTimeout(() => { _endT = null; if (!store.mediaHeld() && !sounding()) _end("media stopped"); }, STOPPED_MS);
  }
  if (!store.started()) return;
  // HIS mute during media turns the default back on: the next moment of media holds the voice again. A mute outside
  // media is his and nothing here ever writes it (the hold never calls `mic.setMuted`).
  if (_listenSession && store.micMuted() && sounding() && externalOut()) { _listenSession = false; _log("muted during media: the default again", "default"); }
  if (_ring) {                        // the voice a tap asked for is here: open the ring
    _ring = false;
    earStop();                        // one capture at a time: the voice hears him from here
    const said = spokenSoFar();
    _spoken = null;
    if (said && session.sendWake) session.sendWake({ phase: "spot", text: "", before: said, parked: true });
    store.pulseAttentionHit(TAP_WINDOW_S);
  }
  _replayPaused();
  if (listening()) return;            // he wants to be heard during media: the call mode is his choice
  if (store.botSpeaking()) return;    // the agent's own words keep the voice; then it closes (the ring is not waited)
  if (sounding() && externalOut()) hold();
}

/** His standing rule, from the one rules table: a row of his (`source: user`) wins over the factory default. */
export function ruleFrom(res) {
  const rows = [];
  for (const g of (res && res.groups) || []) for (const r of g.rows || []) if (r.key === "listen_during_media" && r.active !== false) rows.push(r);
  const mine = rows.filter((r) => r.source === "user").sort((a, b) => (b.created_at || 0) - (a.created_at || 0))[0];
  const row = mine || rows.find((r) => r.source === "default");
  return !!(row && row.value === true);
}
/** Read his rule again (install, the page coming back, a rules change). Resolves once applied. */
export function refreshRule() { return readRule(); }
function readRule() {
  if (!api.getRules) return Promise.resolve();
  return Promise.resolve(api.getRules()).then((res) => {
    const v = ruleFrom(res);
    if (v !== _ruleListen) { _ruleListen = v; _log("his rule: " + (v ? "listen during media" : "mic off during media"), "rule"); decide(); }
  }).catch(() => {});
}

/** Only the phone app calls this (mobile main.js): a browser and the desktop keep their voice. */
export function install() {
  if (_installed) return false;
  _installed = true;
  onSounding(() => setSounding(soundingNow().length > 0));
  setSounding(soundingNow().length > 0);
  readRule();
  try { document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") readRule(); }); } catch (_) {}
  createEffect(() => {
    store.powerOff(); store.mediaHeld(); store.started(); store.botSpeaking(); store.attentionHit(); store.micMuted();
    sounding(); externalOut();
    decide();
  });
  return true;
}
