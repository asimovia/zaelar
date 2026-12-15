// VoicePicker.js — the agent's voice, chosen among the voices the configured TTS provider offers in the active
// language (`GET /api/voices`, its `rows`). ONE module for both shells: the phone's Voice page
// (mobile/app/shell/VoiceSheet.js) and the desktop's ⚙ › Voice. A tap marks a voice; the sticky bar's «Use this
// voice» saves it through the one door (services/voice-choice.js, the voice command's too), the ✓ moves to it and the
// bar says the next thing it says uses it; its ▶ plays the marked voice's short sample (`/api/test-voice`, cached). The list is its own scroller and the bar its foot, so nothing scrolls under
// the bar. Built afresh each time a surface opens, so it always reads the catalog, the current voice in view.
import { h, raw } from "../core/dom.js?v=2";
import { createSignal } from "../core/reactive.js?v=2";
import { t } from "../core/i18n.js?v=1";
import * as api from "../services/api.js?v=2";
import { chooseVoice } from "../services/voice-choice.js?v=1";

const CHECK = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>`;
const PLAY = `<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true"><path d="M8 5.5v13l11-6.5z"/></svg>`;
const SEXES = [["", "voice.picker.all"], ["f", "voice.picker.female"], ["m", "voice.picker.male"]];

export function VoicePicker() {
  const [cat, setCat] = createSignal(null);                    // the /api/voices answer; null while it loads
  const [sex, setSex] = createSignal("");
  const [mark, setMark] = createSignal("");                    // the voice tapped (the current one until then)
  const [said, setSaid] = createSignal({ k: "", name: "" });   // the bar's line: "", saving, done, failed
  let list;
  api.voices().then((d) => {   // the voice speaking now opens in view, centred in the list (the list is its scroller)
    setCat(d || {}); setMark((d || {}).voice || "");
    const r = list.querySelector(".vp-row[aria-checked='true']");
    if (r) list.scrollTop = r.offsetTop - (list.clientHeight - r.offsetHeight) / 2;
  });
  const rows = () => (cat() || {}).rows || [];
  const nameOf = (id) => (rows().find((r) => r.voice === id) || {}).name || "";
  let audio = null;
  async function listen() {   // the marked voice's sample (cached server-side), played on this device
    const id = mark(), name = nameOf(id);
    setSaid({ k: "listening", name });
    try { const b = await api.testVoice(id); if (audio) audio.pause(); audio = new Audio(URL.createObjectURL(b)); await audio.play(); setSaid({ k: "", name }); }
    catch (e) { setSaid({ k: e && e.status === 429 ? "cap" : "nosample", name }); }
  }
  async function use() {
    const id = mark(), name = nameOf(id);
    setSaid({ k: "saving", name });
    const ok = await chooseVoice(id);
    if (ok) setCat((c) => ({ ...c, voice: id }));
    setSaid({ k: ok ? "done" : "failed", name });
  }
  const row = (r) => h("button", {
    class: () => "vp-row" + (mark() === r.voice ? " is-marked" : ""), role: "radio", "data-voice": r.voice,
    "aria-checked": () => String(mark() === r.voice), onClick: () => { setMark(r.voice); setSaid({ k: "", name: "" }); } },
    h("span", { class: "vp-dot", "aria-hidden": "true" }),
    h("span", { class: "vp-t" }, h("b", null, r.name), r.where ? h("small", null, r.where) : null),
    () => (cat() || {}).voice === r.voice ? h("span", { class: "vp-now" }, raw(CHECK), t("voice.picker.current")) : null);
  return h("div", { class: "vp" },
    h("p", { class: "vp-from" }, () => (cat() ? [h("b", null, [cat().provider_name, cat().language].filter(Boolean).join(" · ")),
      h("span", null, t("voice.picker.count", { n: rows().length }))] : t("voice.picker.loading"))),
    () => rows().some((r) => r.gender) ? h("div", { class: "hb-tabs vp-sex", role: "tablist" },
      ...SEXES.map(([g, k]) => h("button", { class: () => "hb-tab" + (sex() === g ? " is-on" : ""), role: "tab",
        "aria-selected": () => String(sex() === g), onClick: () => setSex(g) }, () => t(k)))) : null,
    h("div", { class: "vp-list", role: "radiogroup", ref: (el) => { list = el; } }, () => (cat() && !rows().length
      ? h("p", { class: "vp-none" }, t("voice.picker.none"))
      : rows().filter((r) => !sex() || r.gender === sex()).map(row))),
    h("div", { class: "vp-bar" },
      h("span", { class: () => "vp-said " + said().k, role: "status", "aria-live": "polite" },
        () => (said().k ? t("voice.picker." + said().k, { name: said().name }) : "")),
      h("button", { class: "hb-btn hb-btn--secondary vp-play", onClick: listen, disabled: () => !mark() || said().k === "listening" },
        raw(PLAY), () => t("voice.picker.listen")),
      h("button", { class: "hb-btn hb-btn--primary vp-use", onClick: use,
        disabled: () => !mark() || mark() === (cat() || {}).voice || said().k === "saving" }, () => t("voice.picker.use"))));
}
