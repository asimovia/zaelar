// ============================================================================
// state-reporter.js — how a card's surface tells the engine what it SHOWS now (V2-884 C2, C10 A2/A3/A5).
//
// ONE module for the three hosts that build a card's `ctx` (the desktop card, the desktop activity rail and the
// phone's Deck): each mount makes one reporter and hands its `report` to the card as `ctx.state(patch, opts)`.
// The engine's door is `POST /widgets/{id}/state` (`widgets/state.py`); this side only says what it sees:
//
//   · a MOUNT is a surface — two tabs of one browser share the device id, so each mount draws its own id, counts
//     its own `n`, and starts with a FULL snapshot (a reload is a new mount). What it already said is remembered
//     HERE, per mount, so a card reopened on the same page says everything again (V2-884 1a audit P1-1);
//   · only CHANGES are sent, coalesced (≤ 100 ms), one POST in flight at a time; a failed or crossed POST makes the
//     next one a full snapshot (never a value lost because it was marked sent);
//   · a report carries the LAST revision the card has APPLIED (`ack`). The host notes the revision each data push
//     carries (`seen`); the card says when it has applied it and settled (`{applied: true}`) — only then does a
//     report ack it (A2). `{forget: [...]}` drops fields the card can no longer vouch for (a new player);
//   · a snapshot on `visibilitychange`, with `sendBeacon` on hide/`pagehide` (marked not visible), and on every
//     reopening of the event stream (`snapshotAll`, called by `services/sse.js`);
//   · a mount replaced by a newer tab that becomes visible again takes the screen back with a new mount (A3);
//   · `{hand: true}` says his hand was on the app's own control for this change — the only report the engine may
//     adopt as his order (an autoplay start or a browser's own revert never carries it);
//   · the answer carries the engine's facts for this screen: `report` resolves to them.
// `dispose()` ends the mount: nothing is sent after it. Nothing here knows a card's fields.
// ============================================================================

import { DEVICE } from "../services/api.js?v=2";

const COALESCE_MS = 100;
const _live = new Set();

// Media playback is reported independently of microphone intent. A reported field whose
// manifest declares a stop (`state.report.<field>.stop = {act, when}`, `state_decl.stop_of`) is at its `when`, on an
// app whose production contract takes the audio output (`runtime.output`, with its `suspend`: `producers.spec`).
// `tests/browser/unit/mobile/what_sounds_cases.json` pins both readers to the same cases.
const _soundCbs = new Set();
const _soundChanged = () => { for (const cb of _soundCbs) { try { cb(); } catch (_) {} } };
export function onSounding(cb) { _soundCbs.add(cb); return () => _soundCbs.delete(cb); }
export function soundingNow() { return [..._live].filter((r) => r.sounding); }
// What is IN USE here (INI-090 S6.3b, V2-969): a declared stop field at its `when` (a video, a ride, a slideshow), or a
// manifest not read yet; the engine holds on the same declaration (`state_render.in_use`), and here it keeps the tab's
// stream open, reopened even hidden (`services/presence.js`). No stop declared: never in use.
export function inUseNow() { return [..._live].filter((r) => r.inUse); }
// {field: when} of EVERY declared stop of a manifest, whatever its output. PURE.
export function liveStopsOf(man) {
  const rep = man && man.state && man.state.report, out = {};
  if (!rep || typeof rep !== "object") return out;
  for (const [f, sp] of Object.entries(rep)) if (sp && sp.stop && typeof sp.stop === "object" && sp.stop.act) out[f] = sp.stop.when;
  return out;
}
// {field: when} of a manifest's declared stops, on the audio output; {} when nothing of it sounds. PURE (pinned).
export function stopsOf(man) {
  const rt = man && man.runtime, rep = man && man.state && man.state.report, out = {};
  if (!rt || rt.output !== "audio" || !String(rt.suspend || "").trim() || !rep || typeof rep !== "object") return out;
  for (const [f, sp] of Object.entries(rep)) if (sp && sp.stop && typeof sp.stop === "object" && sp.stop.act) out[f] = sp.stop.when;
  return out;
}
export const soundsBy = (stops, report) => Object.entries(stops || {}).some(([f, when]) => report[f] !== undefined && report[f] === when);
const _stops = new Map();                                 // app → {audio, all: {field: when}} | "…" while it is read
function _stopsOf(base, wait = 1000) {
  if (_stops.has(base) && wait === 1000) return _stops.get(base);
  _stops.set(base, "…");
  Promise.resolve().then(() => fetch(`/widgets/${base}/manifest`))
    .then((r) => { if (!r || !r.ok) throw new Error(`HTTP ${r && r.status}`); return r.json(); })
    .then((man) => { const out = { audio: stopsOf(man), all: liveStopsOf(man) }; _stops.set(base, out);
      if (Object.keys(out.all).length) _soundChanged(); })
    .catch((e) => {
      console.warn(`[state-reporter] ${base}: manifest not read (${e && e.message}) — again in ${wait} ms`);
      const t = setTimeout(() => _stopsOf(base, Math.min(wait * 2, 30000)), wait); if (t && t.unref) t.unref();   // never keeps a process alive
    });
  return "…";
}
const _sounds = (base, last) => { const st = _stopsOf(base); return typeof st === "object" && soundsBy(st.audio, last); };
export const mayRun = (stops, report) => stops === null || soundsBy(stops, report);   // an unreported field: the engine's doubt
const _inUse = (base, last) => { const st = _stopsOf(base); return mayRun(typeof st === "object" ? st.all : null, last); };

function _onVisibility() {
  const hidden = document.visibilityState === "hidden";
  for (const r of _live) r._snapshot(hidden, !hidden);
}
function _onPageHide() { for (const r of _live) r._snapshot(true); }
if (typeof document !== "undefined" && !globalThis.__hbStateReporterBound) {
  globalThis.__hbStateReporterBound = true;
  document.addEventListener("visibilitychange", _onVisibility);
  globalThis.addEventListener && globalThis.addEventListener("pagehide", _onPageHide);
}

// The event stream reopened (a reconnect, an engine restart): every live mount says everything again.
export function flushSurfaces() { return Promise.all([..._live].map(r => r.flush())); }
export function snapshotAll() { for (const r of _live) r._snapshot(false); }

const _newMount = () => Math.random().toString(36).slice(2, 12);

// `baseId` is the app, `instance` the canvas id of this card (the app itself, or `app::x`).
export function stateReporter(baseId, instance, opts = {}) {
  const dev = opts.device || DEVICE;
  const post = opts.fetch || ((u, init) => fetch(u, init));
  const url = `/widgets/${baseId}/state`;
  let mount = _newMount(), n = 0, full = true, timer = null, seen = null, ack = null, waiters = [];
  let dead = false, flying = false, again = false, lastFacts = null, retaken = false, hand = false, revs = 0;
  const last = {}, pending = {}, forgot = new Set(), hostKeys = new Set();
  let drawn = null;                                      // the data object the host last handed the card

  const body = (beacon) => {
    n += 1;
    const patch = full ? { ...last } : { ...pending };
    for (const k of Object.keys(pending)) delete pending[k];
    const b = { instance: instance || baseId, dev, mount, n, full, ack, patch,
                visible: !beacon && (typeof document === "undefined" || document.visibilityState !== "hidden") };
    if (hand) b.hand = true;                             // his hand was on the app's own control (V2-884 1b)
    const hk = Object.keys(patch).filter((k) => hostKeys.has(k));
    if (hk.length) b.host = hk;                          // the host's own facts, named: the door refuses them unnamed
    if (forgot.size) { b.forget = [...forgot]; forgot.clear(); }   // apart from the patch: a new value never hides it
    full = false; hand = false;
    return b;
  };
  // Only the promises captured with a patch belong to its response.
  let sent = [], retries = 0, retryTimer;
  const settle = (facts, batch = waiters) => batch.splice(0).forEach(resolve => resolve(facts));

  const send = (beacon = false) => {
    clearTimeout(timer); clearTimeout(retryTimer); timer = retryTimer = null;
    if (dead) return settle(null);
    if (beacon) {
      try { if (typeof navigator !== "undefined" && navigator.sendBeacon) {
        navigator.sendBeacon(url, new Blob([JSON.stringify(body(true))], { type: "application/json" })); } } catch (_) {}
      return settle(null);
    }
    if (flying) { again = true; return; }                 // one POST in flight: the next one carries what piled up
    flying = true; sent = waiters; waiters = [];
    const b = body(false);
    Promise.resolve(post(url, { method: "POST", headers: { "Content-Type": "application/json" },
                                body: JSON.stringify(b), keepalive: true }))
      .then(async (r) => ({ status: r && r.status, out: r && r.json ? await r.json().catch(() => null) : null }))
      .catch(() => ({ status: 0, out: null }))
      .then(({ status, out }) => {
        flying = false;
        const ok = !status || (status >= 200 && status < 300);
        if (!ok || !out) full = true;                     // lost or refused: the next report says everything
        if (status === 409 && out && /replaced/.test(String(out.error || "")) && !retaken && !dead
            && (typeof document === "undefined" || document.visibilityState !== "hidden")) {
          retaken = true; mount = _newMount(); n = 0; full = true; again = true;   // the tab he looks at takes it back
        }
        lastFacts = ok && Array.isArray(out?.facts) ? out.facts : null;
        settle(lastFacts, sent);
        if (ok && out) retries = 0;
        else if (!dead && !again && !timer && (!status || status >= 500) && retries < 3)
          retryTimer = setTimeout(() => send(false), 300 * 2 ** retries++);
        if (again && !dead) { again = false; send(false); }
      });
  };
  const schedule = () => { if (!timer && !dead) timer = setTimeout(() => send(false), COALESCE_MS); };

  const rep = {
    get mount() { return mount; },
    // The card's one door: what it shows now. `{applied: true}` = the last pushed revision is applied and settled;
    // `{forget: [names]}` = fields it can no longer vouch for. Resolves to the engine's facts for this screen.
    report(patch, o = {}) {
      if (dead) return Promise.resolve(null);
      // `{of: data}` = said for THAT data: a timer or an observer a previous paint left armed speaks for data the
      // screen no longer shows, and must not land acked at the new revision (V2-884 step-5 audit P1-1)
      if (o.of && drawn && o.of !== drawn) return Promise.resolve(lastFacts);
      let changed = false;
      const wasSounding = _sounds(baseId, last), wasInUse = _inUse(baseId, last);
      for (const k of o.forget || []) {
        if (!o.host && hostKeys.has(k)) continue;         // nor can the card make the host's fact forgotten
        if (k in last) { delete last[k]; delete pending[k]; forgot.add(k); changed = true; }
      }
      for (const [k, v] of Object.entries(patch || {})) {
        if (!o.host && hostKeys.has(k)) continue;         // a host fact is the host's, never the card's (C7)
        if (v === undefined || v === null || last[k] === v) continue;
        last[k] = v; pending[k] = v; changed = true;
      }
      if (_sounds(baseId, last) !== wasSounding || _inUse(baseId, last) !== wasInUse) _soundChanged();
      // an applied revision is acked ONCE: a repaint over the revision already acked sends only what changed
      if (o.applied && seen && !(ack && ack.epoch === seen.epoch && ack.rev === seen.rev)) { ack = seen; full = true; changed = true; }
      if (o.hand && changed) hand = true;
      if (!changed && !full && !waiters.length)
        return flying ? new Promise(resolve => sent.push(resolve)) : Promise.resolve(lastFacts);
      const p = new Promise((res) => waiters.push(res));
      if (changed && (o.hand || o.applied)) {
        clearTimeout(timer);
        timer = setTimeout(() => send(false), 0);
      } else schedule();
      return p;
    },
    // The host: a data push carried revision `rev` ({epoch, rev}); the card has not applied it yet. `host` = the
    // fields the HOST shows from that data (`_host`, C7: a third-party page's address and title, every declared key
    // present): said by the host itself, never acking a revision for the card.
    get sounding() { return !dead && _sounds(baseId, last); },
    get inUse() { return !dead && _inUse(baseId, last); },
    get app() { return baseId; },
    // How many revisions this mount has been pushed: a card his turn changed is one that moved past a count kept.
    get revs() { return revs; },
    // The card's own action door, the one its buttons use: an order like his hand's.
    act(name) {
      return post(`/widgets/${baseId}/action`, { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: name, payload: {} }) }).then((r) => r.json()).catch(() => null);
    },
    seen(rev, host, data) {
      if (rev && rev.epoch && Number.isInteger(rev.rev) && !(seen && seen.epoch === rev.epoch && seen.rev === rev.rev)) revs += 1;
      if (rev && rev.epoch && Number.isInteger(rev.rev)) seen = rev;
      if (data && typeof data === "object") drawn = data;
      if (host && typeof host === "object") {
        Object.keys(host).forEach((k) => hostKeys.add(k));
        rep.report(host, { host: true });
      }
    },
    flush() {
      if (dead || !(timer || flying || retryTimer)) return Promise.resolve();
      if (flying && !timer && !again) return new Promise(resolve => sent.push(resolve));
      const ready = new Promise(resolve => waiters.push(resolve));
      send(false);
      return ready;
    },
    _snapshot(beacon, visibleAgain = false) {
      if (dead || !Object.keys(last).length) return;
      if (visibleAgain) retaken = false;
      full = true;
      if (beacon) send(true); else schedule();
    },
    dispose() { const was = !dead && _inUse(baseId, last); dead = true; clearTimeout(timer); clearTimeout(retryTimer); _live.delete(rep); settle(null); settle(null, sent); if (was) _soundChanged(); },
  };
  _live.add(rep);
  return rep;
}

// A host's one line per mount: the card (or rail) `w` gets a fresh reporter that has seen the data's revision.
export function mountState(w, baseId, id, data, opts) {
  if (w._rep) w._rep.dispose();
  w._rep = stateReporter(baseId, id, opts);
  refreshed(w, data);
  return w._rep;
}
// A host's one line per data push: the reporter learns the revision it brings and the host's own facts in it.
export function refreshed(w, data) { if (w && w._rep) w._rep.seen(data && data._rev, data && data._host, data); }
