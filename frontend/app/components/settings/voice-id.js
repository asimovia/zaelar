// Settings › Voice › Voice recognition — «Stick to my voice» and the voice it sticks to (V2-651 F1).
//
// Two controls, nothing else (operator, 2026-11-22): ONE switch «Only my voice | Everyone» — a MIRROR of the orb
// bar's, the SAME setting (services/voice-lock.js), applied at once — and ONE button that opens a guided wizard in
// place of the page: it lists the sentences, then asks for them one by one with a live level meter while the agent is
// paused, and ends on «Save your new voice» or «Cancel and start again». Nothing is kept unless he saves; cancelling
// keeps the old voice. The wizard's first screen also carries the reset («Do you want to delete your voice records?»).
import { t } from "../../core/i18n.js?v=1";
import { createEffect, createSignal } from "../../core/reactive.js?v=2";
import * as store from "../../core/store.js?v=2";
import { esc, row, group, page, btn } from "./layout.js?v=1";
import { voiceLock, voiceEnrolled, voiceLearnedAt, voiceTraining, voicePending, setVoiceLock, train, cancelTraining,
  keepTrained, discardTrained, forgetVoice } from "../../services/voice-lock.js?v=1";

const PHRASES = 4;
// The wizard's screen, kept here (not in the DOM) so a redraw of the panel lands on the same screen:
// null = the page · "intro" (the sentences) · "confirm" (delete the voice?) · "steps" · "done". `notice` = why the
// last attempt ended without a voice.
const [screen, setScreen] = createSignal(null);
const [notice, setNotice] = createSignal("");
export { screen as voiceIdScreen };

const phrase = (i) => t("config.voiceid.phrase_" + i);
const stateText = () => {
  if (!voiceEnrolled()) return t("config.voiceid.state_none");
  const at = voiceLearnedAt();
  return at ? t("config.voiceid.state_learned", { when: new Date(at).toLocaleString() }) : t("config.voiceid.state_learned_old");
};
// The step he is on: the sentence after the segments already learned (1-based, capped at the last one).
const stepNow = () => { const tr = voiceTraining(); return Math.min(((tr && tr.count) || 0) + 1, (tr && tr.need) || PHRASES); };
const seg = (on) =>
  `<div class="set-seg" role="radiogroup" aria-label="${esc(t("config.voiceid.lock"))}" data-set-live>` +
  `<button type="button" role="radio" class="set-seg-opt" data-lock="1" aria-checked="${on}">${esc(t("config.voiceid.lock_mine"))}</button>` +
  `<button type="button" role="radio" class="set-seg-opt" data-lock="0" aria-checked="${!on}">${esc(t("config.voiceid.lock_all"))}</button></div>`;

function wizardBody() {
  const s = screen();
  const bar = (...b) => `<div class="cf-vid-btns">${b.join("")}</div>`;
  if (s === "confirm") return `<div class="cf-vid-wiz" data-step="confirm"><h3 class="cf-vid-h">${esc(t("config.voiceid.forget_ask"))}</h3>` +
    bar(btn(t("config.voiceid.forget_yes"), { kind: "primary", cls: "cf-vid-forget-yes" }), btn(t("config.voiceid.back"), { cls: "cf-vid-back" })) + `</div>`;
  if (s === "steps") return `<div class="cf-vid-wiz" data-step="steps">` +
    `<p class="cf-vid-step">${esc(t("config.voiceid.step", { n: stepNow(), of: PHRASES }))}</p>` +
    `<p class="cf-vid-phrase">«${esc(phrase(stepNow()))}»</p>` +
    `<div class="cf-vid-meter" aria-hidden="true"><i></i></div><p class="set-hint">${esc(t("config.voiceid.listening"))}</p>` +
    bar(btn(t("config.voiceid.cancel"), { cls: "cf-vid-stop" })) + `</div>`;
  if (s === "done") return `<div class="cf-vid-wiz" data-step="done"><h3 class="cf-vid-h">${esc(t("config.voiceid.done"))}</h3>` +
    bar(btn(t("config.voiceid.save"), { kind: "primary", cls: "cf-vid-save" }), btn(t("config.voiceid.restart"), { cls: "cf-vid-restart" })) + `</div>`;
  // intro
  const n = notice();
  return `<div class="cf-vid-wiz" data-step="intro"><h3 class="cf-vid-h">${esc(t("config.voiceid.intro"))}</h3>` +
    `<ol class="cf-vid-list">${Array.from({ length: PHRASES }, (_, i) => `<li>${esc(phrase(i + 1))}</li>`).join("")}</ol>` +
    `<p class="set-hint">${esc(t("config.voiceid.intro_hint"))}</p>` +
    (n ? `<p class="set-hint cf-vid-notice">✗ ${esc(n)}</p>` : "") +
    bar(btn(t("config.voiceid.start"), { kind: "primary", cls: "cf-vid-start" }), btn(t("config.voiceid.cancel"), { cls: "cf-vid-back" }),
      voiceEnrolled() ? btn(t("config.voiceid.forget_btn"), { cls: "cf-vid-forget" }) : "") + `</div>`;
}

export function sec_voiceid() {
  const wiz = !!screen();
  return page({ id: "voiceid", crumb: [t("config.sec.voice"), t("config.sec.voiceid")], title: t("config.voiceid.title"),
    sub: wiz ? "" : t("config.voiceid.sub"),
    body: wiz ? `<div data-set-live>${wizardBody()}</div>` : group(
      row(t("config.voiceid.lock"), seg(voiceLock())) +
      row(t("config.voiceid.voice_title"), btn(t("config.voiceid.train_btn"), { cls: "cf-vid-train" }),
        `<span id="cf_vid_state">${esc(stateText())}</span>`), { attrs: "data-set-live" }) });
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
  function wire() {
    // the switch: applied at once; the bar's clicks move it too
    pg.querySelectorAll(".set-seg-opt").forEach((b) => { b.onclick = () => setVoiceLock(b.dataset.lock === "1", "settings"); });
    stops.push(createEffect(() => {
      const v = voiceLock();
      pg.querySelectorAll(".set-seg-opt").forEach((b) => b.setAttribute("aria-checked", String((b.dataset.lock === "1") === v)));
    }));
    stops.push(createEffect(() => { const txt = stateText(); const st = pg.querySelector("#cf_vid_state"); if (st) st.textContent = txt; }));
    on(".cf-vid-train", () => { setNotice(""); discardTrained(); go("intro"); });
    on(".cf-vid-back", () => { setNotice(""); go(null); });
    on(".cf-vid-forget", () => go("confirm"));
    on(".cf-vid-forget-yes", () => { forgetVoice(); setNotice(""); go(null); });
    on(".cf-vid-stop", () => cancelTraining());
    on(".cf-vid-save", () => { keepTrained(); go(null); });
    on(".cf-vid-restart", () => { discardTrained(); go("intro"); });
    on(".cf-vid-start", async () => {
      setNotice(""); go("steps");
      const r = await train();
      if (r.ok) { go("done"); return; }
      if (r.why === "stopped") { if (screen() === "steps") go(null); return; }
      setNotice(t("config.voiceid.train_fail_" + (r.why === "no_session" || r.why === "timeout" ? r.why : "other")));
      go("intro");
    });
    if (screen() === "steps") {
      // the sentence follows the learned segments; the meter follows the microphone
      const stepEl = pg.querySelector(".cf-vid-step"), phEl = pg.querySelector(".cf-vid-phrase"), bar = pg.querySelector(".cf-vid-meter i");
      stops.push(createEffect(() => {
        const n = stepNow();
        if (stepEl) stepEl.textContent = t("config.voiceid.step", { n, of: PHRASES });
        if (phEl) phEl.textContent = "«" + phrase(n) + "»";
      }));
      stops.push(createEffect(() => {
        const lv = store.micLevel() || 0;
        if (bar) bar.style.width = Math.round(Math.min(1, Math.sqrt(lv) * 2.5) * 100) + "%";
      }));
    }
    if (screen() === "done" && !voicePending()) setScreen(null);   // a pending voice dropped elsewhere: nothing to save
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
