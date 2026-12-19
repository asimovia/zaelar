// Settings › Voice › Voice recognition — «Stick to my voice» and the voice it sticks to (V2-651 F1).
//
// Two controls (operator, 2026-11-22): ONE switch «Only my voice | Everyone» — a MIRROR of the orb bar's, the SAME
// setting (services/voice-lock.js), applied at once — and the card of the learned voice (whether it is trained and
// since when) with ONE button, «Train my voice» / «Train again», plus a quiet «Delete my voice» that asks first.
// The button opens a guided wizard in place of the page, modelled on a phone's voice set-up (operator, 2026-11-23):
// the microphone first if his is off, the sentences, then each sentence once the listener is READY (a blinking «one
// moment» until then), with the live microphone drawn the whole time; it ends on «Save your new voice» or «Cancel and
// start again». Nothing is kept unless he saves; cancelling keeps the old voice.
import { t } from "../../core/i18n.js?v=1";
import { createEffect, createSignal } from "../../core/reactive.js?v=2";
import * as store from "../../core/store.js?v=2";
import * as consent from "../../services/ai-consent.js?v=1";
import * as mic from "../../services/mic.js?v=1";
import { esc, row, group, page, btn } from "./layout.js?v=1";
import { MIC_ICON, VOICE_LOCK_ICON } from "../../lib/icons.js?v=2";
import { voiceLock, voiceEnrolled, voiceLearnedAt, voiceTraining, voicePending, lockTitleKey, setVoiceLock, train, cancelTraining,
  keepTrained, discardTrained, forgetVoice } from "../../services/voice-lock.js?v=1";

const PHRASES = 4;
// The wizard's screen, kept here (not in the DOM) so a redraw of the panel lands on the same screen:
// null = the page · "mic" (his microphone is off) · "intro" (the sentences) · "confirm" (delete the voice?) ·
// "steps" · "done". `notice` = why the last attempt ended without a voice.
const [screen, setScreen] = createSignal(null);
const [notice, setNotice] = createSignal("");
export { screen as voiceIdScreen };

const phrase = (i) => t("config.voiceid.phrase_" + i);
const learnedText = () => {
  const at = voiceLearnedAt();
  if (!at) return t("config.voiceid.state_learned_old");
  let when;
  try {
    when = new Intl.DateTimeFormat(store.lang() || undefined, { day: "numeric", month: "long", hour: "numeric", minute: "2-digit" })
      .format(new Date(at));
  } catch (_) { when = new Date(at).toLocaleString(); }
  return t("config.voiceid.state_learned", { when });
};
// The step he is on: the sentence after the segments already learned (1-based, capped at the last one).
const stepNow = () => { const tr = voiceTraining(); return Math.min(((tr && tr.count) || 0) + 1, (tr && tr.need) || PHRASES); };
const getting = () => { const tr = voiceTraining(); return !tr || !tr.need; };     // need 0 = the listener is not ready
const seg = (on) =>
  `<div class="set-seg" role="radiogroup" aria-label="${esc(t("config.voiceid.lock"))}" data-set-live>` +
  `<button type="button" role="radio" class="set-seg-opt" data-lock="1" aria-describedby="cf_vid_status" aria-checked="${on}">${esc(t("config.voiceid.lock_mine"))}</button>` +
  `<button type="button" role="radio" class="set-seg-opt" data-lock="0" aria-checked="${!on}">${esc(t("config.voiceid.lock_all"))}</button></div>`;

function voiceCard() {
  const on = voiceEnrolled();
  return `<div class="cf-vid-card${on ? " is-on" : ""}" id="cf_vid_card">` +
    `<span class="cf-vid-badge" aria-hidden="true">${VOICE_LOCK_ICON}<i></i></span>` +
    `<div class="cf-vid-txt"><b>${esc(t(on ? "config.voiceid.state_on" : "config.voiceid.state_off"))}</b>` +
    `<span id="cf_vid_state">${esc(on ? learnedText() : t("config.voiceid.state_none"))}</span></div>` +
    btn(t(on ? "config.voiceid.train_again" : "config.voiceid.train_btn"), { kind: on ? "secondary" : "primary", cls: "cf-vid-train" }) +
    `</div>` + (on ? `<button type="button" class="cf-vid-link cf-vid-forget">${esc(t("config.voiceid.forget_btn"))}</button>` : "");
}

const micOrb = () => `<div class="cf-vid-orb" aria-hidden="true"><span class="cf-vid-halo"></span><span class="cf-vid-mic">${MIC_ICON}</span></div>`;
const dots = (n) => `<div class="cf-vid-dots" aria-hidden="true">${Array.from({ length: PHRASES }, (_, i) =>
  `<i class="${i + 1 < n ? "is-done" : i + 1 === n ? "is-now" : ""}"></i>`).join("")}</div>`;

function wizardBody() {
  const s = screen();
  const bar = (...b) => `<div class="cf-vid-btns">${b.join("")}</div>`;
  const wiz = (step, inner) => `<div class="cf-vid-wiz" data-step="${step}">${inner}</div>`;
  if (s === "confirm") return wiz("confirm", `<h3 class="cf-vid-h">${esc(t("config.voiceid.forget_ask"))}</h3>` +
    `<p class="set-hint">${esc(t("config.voiceid.forget_hint"))}</p>` +
    bar(btn(t("config.voiceid.forget_yes"), { kind: "primary", cls: "cf-vid-forget-yes" }), btn(t("config.voiceid.back"), { cls: "cf-vid-back" })));
  if (s === "mic") return wiz("mic", `<div class="cf-vid-orb is-off" aria-hidden="true"><span class="cf-vid-mic">${MIC_ICON}</span></div>` +
    `<h3 class="cf-vid-h">${esc(t("config.voiceid.mic_needed"))}</h3>` +
    bar(btn(t("config.voiceid.mic_on"), { kind: "primary", cls: "cf-vid-mic-on" }), btn(t("config.voiceid.cancel"), { cls: "cf-vid-back" })));
  if (s === "steps") {
    const wait = getting(), n = stepNow();
    return wiz("steps", dots(wait ? 0 : n) + micOrb() +
      `<p class="cf-vid-prompt${wait ? " is-wait" : ""}">${esc(t(wait ? "config.voiceid.wait" : "config.voiceid.say_now"))}</p>` +
      `<p class="cf-vid-phrase"${wait ? " hidden" : ""}>«${esc(phrase(n))}»</p>` +
      `<div class="cf-vid-meter" aria-hidden="true"><i></i></div>` +
      bar(btn(t("config.voiceid.cancel"), { cls: "cf-vid-stop" })));
  }
  if (s === "done") return wiz("done", `<div class="cf-vid-orb is-done" aria-hidden="true"><span class="cf-vid-mic">${VOICE_LOCK_ICON}</span></div>` +
    `<h3 class="cf-vid-h">${esc(t("config.voiceid.done"))}</h3>` +
    bar(btn(t("config.voiceid.save"), { kind: "primary", cls: "cf-vid-save" }), btn(t("config.voiceid.restart"), { cls: "cf-vid-restart" })));
  // intro
  const n = notice();
  return wiz("intro", `<h3 class="cf-vid-h">${esc(t("config.voiceid.intro"))}</h3>` +
    `<ol class="cf-vid-list">${Array.from({ length: PHRASES }, (_, i) => `<li>${esc(phrase(i + 1))}</li>`).join("")}</ol>` +
    `<p class="set-hint">${esc(t("config.voiceid.intro_hint"))}</p>` +
    (n ? `<p class="set-hint cf-vid-notice">${esc(n)}</p>` : "") +
    bar(btn(t("config.voiceid.start"), { kind: "primary", cls: "cf-vid-start" }), btn(t("config.voiceid.cancel"), { cls: "cf-vid-back" })));
}

export function sec_voiceid() {
  const wiz = !!screen();
  return page({ id: "voiceid", crumb: [t("config.sec.voice"), t("config.sec.voiceid")], title: t("config.voiceid.title"),
    sub: wiz ? "" : t("config.voiceid.sub"),
    body: wiz ? `<div data-set-live>${wizardBody()}</div>` :
      group(row(t("config.voiceid.lock"), seg(voiceLock()), '<span id="cf_vid_status" role="status"></span>'), { attrs: "data-set-live" }) +
      group(`<div class="cf-vid-voice">${voiceCard()}</div>`, { title: t("config.voiceid.voice_title"), attrs: "data-set-live" }) });
}

/** Wires the page; every screen of the wizard is a redraw of the page through `reset` (the panel's own render). */
export function wireVoiceId(pg, { reset } = {}) {
  if (!pg) return () => {};
  const redraw = () => {
    if (reset) { reset(); return; }
    if (!pg.isConnected) return;
    const fresh = document.createElement("div"); fresh.innerHTML = sec_voiceid();
    const next = fresh.firstElementChild; pg.replaceWith(next); stop(); pg = next; wire();
  };
  const go = (s) => { setScreen(s); redraw(); };
  const on = (sel, fn) => { const b = pg.querySelector(sel); if (b) b.onclick = fn; };
  let stops = [];
  const stop = () => { stops.forEach((s) => s()); stops = []; };
  const begin = async () => {
    setNotice(""); go("steps");
    const r = await train();
    if (r.ok) { go("done"); return; }
    if (r.why === "stopped") { if (screen() === "steps") go(null); return; }
    setNotice(t("config.voiceid.train_fail_" + (r.why === "no_session" || r.why === "timeout" ? r.why : "other")));
    go("intro");
  };
  const setup = () => { setNotice(""); discardTrained(); go(mic.muted() ? "mic" : "intro"); };
  function wire() {
    // the switch: applied at once; the bar's clicks move it too
    pg.querySelectorAll(".set-seg-opt").forEach((b) => { b.onclick = () => {
      if (!voiceEnrolled()) {
        if (b.dataset.lock === "1") setup();
        return;
      }
      setVoiceLock(b.dataset.lock === "1", "settings");
    }; });
    stops.push(createEffect(() => {
      const v = voiceLock();
      const status = pg.querySelector("#cf_vid_status");
      if (status) status.textContent = t(lockTitleKey());
      pg.querySelectorAll(".set-seg-opt").forEach((b) => b.setAttribute("aria-checked", String((b.dataset.lock === "1") === v)));
    }));
    // the card follows the kept voice (a voice learned or forgotten elsewhere redraws it)
    stops.push(createEffect(() => {
      voiceEnrolled(); voiceLearnedAt();
      const box = pg.querySelector(".cf-vid-voice");
      if (box && !screen()) { box.innerHTML = voiceCard(); wireCard(); }
    }));
    on(".cf-vid-back", () => { setNotice(""); go(null); });
    on(".cf-vid-forget-yes", () => { forgetVoice(); setNotice(""); go(null); });
    on(".cf-vid-mic-on", () => consent.gate(() => { mic.setMuted(false, "voiceid"); go("intro"); }));
    on(".cf-vid-stop", () => cancelTraining());
    on(".cf-vid-save", () => { keepTrained(); go(null); });
    on(".cf-vid-restart", () => { discardTrained(); go("intro"); });
    on(".cf-vid-start", () => { if (mic.muted()) go("mic"); else consent.gate(begin); });
    if (screen() === "steps") {
      // the sentence follows the learned segments once the listener is ready; the microphone is drawn all along
      const wiz = pg.querySelector(".cf-vid-wiz");
      stops.push(createEffect(() => {
        const wait = getting(), n = stepNow();
        if (!wiz) return;
        const pr = wiz.querySelector(".cf-vid-prompt"), ph = wiz.querySelector(".cf-vid-phrase"), d = wiz.querySelector(".cf-vid-dots");
        if (pr) { pr.textContent = t(wait ? "config.voiceid.wait" : "config.voiceid.say_now"); pr.classList.toggle("is-wait", wait); }
        if (ph) { ph.hidden = wait; ph.textContent = "«" + phrase(n) + "»"; }
        if (d) d.outerHTML = dots(wait ? 0 : n);
      }));
      const fill = pg.querySelector(".cf-vid-meter i"), halo = pg.querySelector(".cf-vid-halo");
      stops.push(createEffect(() => {
        const lv = Math.min(1, Math.sqrt(store.micLevel() || 0) * 2.5);
        if (fill) fill.style.width = Math.round(lv * 100) + "%";
        if (halo) halo.style.transform = `scale(${(1 + lv * 0.6).toFixed(3)})`;
      }));
    }
    if (screen() === "done" && !voicePending()) setScreen(null);   // a pending voice dropped elsewhere: nothing to save
  }
  function wireCard() {
    on(".cf-vid-train", setup);
    on(".cf-vid-forget", () => go("confirm"));
  }
  wire();
  // The effects end with the page: the panel redraws by replacing its HTML. Leaving the page for good drops an
  // unsaved voice and stops a training under way (the old voice stays).
  const gone = new MutationObserver(() => {
    if (pg.isConnected) return;
    stop(); gone.disconnect();
    setTimeout(() => {
      if (document.querySelector('[data-settings-page="voiceid"]')) return;   // redrawn, still here
      cancelTraining(); discardTrained(); setScreen(null); setNotice("");
    }, 0);
  });
  if (pg.parentNode) gone.observe(document.body, { childList: true, subtree: true });
  return () => { stop(); gone.disconnect(); };
}
