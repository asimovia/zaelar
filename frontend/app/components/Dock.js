// Dock.js — THE bottom dock of BOTH shells: every control around the MICROPHONE (operator, 2026-12-15: «déjalo igual que
// mobile, con su círculo… mismos efectos y comportamientos»). The phone mounts it as its dock (mobile/app/shell/DockBar.js),
// the desktop inside its bar (WidgetRail.js); each lends only what is its own — the ☰, the chat's door, the widgets'
// door, the phone's padlock and the desk's widget chips (`slot`). Where each control sits is the bar's ONE declaration
// (lib/bar-order.js); how much shows is the CONTAINER's width: a wide dock also carries the switches the narrow one
// leaves to the ☰ (`BAR.wide`: «only my voice», the camera), and `dockShows` tells the ☰ which it need not repeat.
//   · the MIC is the raised centre disc: lilac when live, grey when muted, red and slashed with no usable mic, amber and
//     crossed while media holds it, the cyan phone in call quality; it scales with his real level. Stopped → the big ⏻.
//   · when HE mutes it a ⏻ rises over it for 5 s (two taps to stop, his cost); opening the mic hides it. Both centre
//     faces are built ONCE and swapped by visibility (V2-124, node 4.19).
//   · the agent's voice is the bar on the dock's top edge (visualizer.js writes --lv), never his own level.
//   · a LONG PRESS says a control's name (a phone has no hover); a wheel or right click on 🔊 shows the volume.
// FREE MODE (INI-089): out of credit what THINKS aloud (`zm-thinks`) leaves, ⏻ is the centre and the way back to credit
// (`zm-free-only`) takes the left half. Glyphs are the shared icons (lib/icons.js); the styles are core/dock.css.
import { h, raw } from "../core/dom.js?v=2";
import * as store from "../core/store.js?v=2";
import * as session from "../services/session.js?v=3";
import * as api from "../services/api.js?v=2";
import * as mic from "../services/mic.js?v=1";
import { t } from "../core/i18n.js?v=1";
import * as power from "../services/power.js?v=1";
import * as mediaHold from "../services/media-hold.js?v=1";
import * as consent from "../services/ai-consent.js?v=1";   // V2-870: in the app the voice asks first
import * as wake from "../services/wake.js?v=1";
import { lockNote, pressLock } from "../services/voice-train.js?v=1";
import { voiceLock, lockWaits, lockTitleKey } from "../services/voice-lock.js?v=1";
import { lookCamera, setLookCamera, cameraLive, cameraProblem, CAMERA_PROBLEM } from "../presence/look-state.js?v=1";
import { CAMERA_ICON, CAMERA_OFF_ICON, VOICE_LOCK_ICON } from "../lib/icons.js?v=2";
import { onSounding, soundingNow } from "../widgets/state-reporter.js?v=1";
import { externalOut } from "../services/native-audio.js?v=1";
import { createSignal } from "../core/reactive.js?v=2";
import { problemTitleKey } from "../services/device-health.js?v=1";
import { creditAction, noCredit, noticeKind } from "../core/account-link.js?v=3";
import { accountHref, spendTicket, topUpSection } from "../core/account-door.js?v=1";
import { inNativeApp } from "../core/native.js?v=1";   // V2-870: no purchase path inside the app
import { volumeHands } from "./VolumeSlider.js?v=1";   // a wheel or right click on 🔊 shows the desk's level; a phone has its own buttons
import { BAR, barSides } from "../lib/bar-order.js?v=2";

const SW = `viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"`;
const MIC_ON  = `<svg ${SW}><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></svg>`;
const MIC_OFF = `<svg ${SW}><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/><path d="M4 4l16 16"/></svg>`;
const SPK_ON  = `<svg ${SW}><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>`;
const SPK_OFF = `<svg ${SW}><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="m22 9-6 6"/><path d="m16 9 6 6"/></svg>`;
const PWR     = `<svg ${SW}><path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/></svg>`;
const PHONE   = `<svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor" aria-hidden="true"><path d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25 11.4 11.4 0 0 0 3.6.57 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1z"/></svg>`;
const BOT     = `<svg ${SW}><path d="M12 8V4H8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M9 13v2"/><path d="M15 13v2"/></svg>`;

// The dock brings its own sheet (core/dock.css) wherever it is mounted, both shells alike; a page that links it keeps that one.
if (!document.querySelector('link[href*="core/dock.css"]')) document.head.append(Object.assign(document.createElement("link"),
  { rel: "stylesheet", href: new URL("../core/dock.css?v=1", import.meta.url).href }));

/** Lilac = on/live, grey = off/closed: the one language of every dock control. */
export const cls = (on) => "zm-ic" + (on ? " on" : " off");

/** The dock is wide enough for the `BAR.wide` switches (a container width, measured, never the screen's). */
export const WIDE_PX = 720;
const [dockWide, setDockWide] = createSignal(false);
/** Does the dock show this control now? The ☰ reads it so a switch is never in both places. */
export const dockShows = (id) => (BAR.wide.includes(id) ? dockWide() : [...BAR.left, ...BAR.right].includes(id));

// THE STOP AFTER HIS MUTE: a ⏻ over the mic for STOP_MS after HE mutes it, then hidden; opening the mic hides it.
const STOP_MS = 5000;
const [stopShown, setStopShown] = createSignal(false);
let _stopT = 0;
function offerStop(on) { clearTimeout(_stopT); setStopShown(on); if (on) _stopT = setTimeout(() => setStopShown(false), STOP_MS); }

// Something sounds on a Bluetooth output while he listens (V2-956 B): the audio is a call, and the mic says so.
const [_sounding, _setSounding] = createSignal(false);
onSounding(() => _setSounding(soundingNow().length > 0));
const inCall = () => !store.mediaHeld() && _sounding() && externalOut() && store.started() && mediaHold.listening();

/** `own`: the shell's controls by bar id (menu, chat, apps, uilock…); `slot`: what the shell puts beside the ☰ (the
 *  desk's widget chips); `extra`: the shell's own classes on the dock (the phone's lock). */
export function Dock({ own = {}, slot = null, extra = () => "" } = {}) {
  const micOn = () => mic.iconOpen(!!(session.tapParked && session.tapParked()));   // the 🎤 mirrors the wire (2026-11-18)
  api.getSettings().then((cfg) => {   // the wake-word state and the name, read once; SSE keeps them live afterwards
    const knob = (cfg.knobs || []).find((k) => k.key === "attention_mode");
    if (knob) store.setAttentionMode(knob.value === "wakeword" ? "smart" : knob.value);
    if (cfg.assistant_name) store.setAssistantName(cfg.assistant_name);
  }).catch(() => {});
  // A LONG PRESS says the control's name; the tap it ends in is swallowed. A control with its own hold opts out. A MOUSE
  // has no long press: hovering shows the same name as the pointer's tooltip.
  let lp = 0, said = false;
  const tip = h("div", { class: "zm-tip", role: "status" });
  const named = (e) => { const b = e.pointerType === "mouse" && e.target.closest && e.target.closest("button");
    if (b) b.title = b.getAttribute("aria-label") || ""; };
  const hold = (e) => { const b = e.pointerType !== "mouse" && e.target.closest && e.target.closest("button"); said = false; clearTimeout(lp);
    if (b && !b.dataset.hold) lp = setTimeout(() => { sayAt(tip, b, b.getAttribute("aria-label")); said = true; }, 450); };
  const let_go = () => { clearTimeout(lp); setTimeout(() => tip.classList.remove("show"), 900); };
  const mute = (by) => { mic.setMuted(true, by); offerStop(true); api.uiEvent("dock:mic", { state: "muted" }); };
  const camOn = () => lookCamera() || cameraLive();   // a live capture shows whatever its switch says
  const ctl = {
    ...own,
    // THE WAKE WORD. ON = he says the name once and keeps talking; OFF = always listening. The long press says the word.
    bot: h("button", {
      class: () => cls(wake.on()) + " zm-thinks", "data-ctl": "bot",
      "aria-label": () => t(wake.on() ? "mobile.wake_on" : "mobile.wake_off", { name: store.assistantName() }),
      onClick: () => wake.toggle(),
    }, raw(BOT)),
    // THE SPEAKER: lilac only while the agent's voice really comes out of THIS screen (V2-792 §9). Red = playback
    // failed: a tap recovers it inside the gesture, never mutes a speaker he cannot hear.
    spk: h("button", { ...volumeHands, "data-ctl": "spk",
      class: () => cls(store.agentLive() && !store.botMuted()) + (store.spkHealth().ok ? "" : " problem") + " zm-thinks",
      "aria-label": () => (!store.spkHealth().ok ? t(problemTitleKey("spk", store.spkHealth().reason))
        : store.botMuted() ? t("orb.speaker_muted") : t("orb.speaker_unmuted")),
      onClick: () => {
        if (!store.spkHealth().ok) { if (session.unlockAudio) session.unlockAudio(); return; }
        if (store.botMuted() && session.openSpeakerHere) consent.gate(() => session.openSpeakerHere("dock"));
        else session.toggleBotMute();
        api.uiEvent("dock:speaker", { state: store.botMuted() ? "muted" : "unmuted" });
      },
    }, () => raw(store.botMuted() ? SPK_OFF : SPK_ON)),
    // «ONLY MY VOICE» (V2-651): on with nothing enrolled TEACHES it (`pressLock`); grey at full strength while it waits.
    lock: h("button", {
      class: () => (lockWaits() ? "zm-ic off wait" : cls(voiceLock())) + " zm-thinks", "data-ctl": "lock",
      "aria-pressed": () => String(voiceLock() && !lockWaits()), "aria-label": () => t(lockTitleKey({ teaches: true })),
      onClick: () => pressLock("dock"),
    }, raw(VOICE_LOCK_ICON)),
    // THE CAMERA: the switch the face reads (presence/look-state.js); a refusal or a missing camera says why.
    cam: h("button", {
      class: () => cls(camOn()) + (lookCamera() && cameraProblem() ? " problem" : ""), "data-ctl": "cam",
      "aria-pressed": () => String(camOn()),
      "aria-label": () => (cameraProblem() && CAMERA_PROBLEM[cameraProblem()] ? t(CAMERA_PROBLEM[cameraProblem()])
        : !camOn() ? t("orb.camera_off") : cameraLive() ? t("orb.camera_live") : t("orb.camera_on")),
      onClick: () => setLookCamera(!camOn(), "dock"),
    }, () => raw(camOn() ? CAMERA_ICON : CAMERA_OFF_ICON)),
  };
  const at = barSides([...Object.keys(ctl), BAR.centre]);
  const seat = (id) => { ctl[id].dataset.bar = id; if (BAR.wide.includes(id)) ctl[id].dataset.wide = ""; return ctl[id]; };
  const watch = (el) => {
    el.addEventListener("click", (e) => { if (said) { said = false; e.stopPropagation(); e.preventDefault(); } }, true);
    const fit = () => setDockWide(el.clientWidth >= WIDE_PX);
    try { new ResizeObserver(fit).observe(el); } catch (_) { addEventListener("resize", fit); }
    requestAnimationFrame(fit);
  };
  return h("nav", { class: () => "zm-dock st-" + store.screenState() + (noCredit(store.energy()) ? " zm-free" : "")
      + (dockWide() ? " zm-wide" : "") + extra(), "aria-label": () => t("mobile.dock_label"), onPointerdown: hold, onPointerover: named,
    onPointerup: let_go, onPointercancel: let_go, onContextmenu: (e) => { if (!e.target.closest("[data-ctl=spk]")) e.preventDefault(); },
    ref: watch },
    // ── LEFT of the mic: the ☰ at the edge, the shell's slot, then the rest towards the centre; FREE: the way back to
    //    credit, only with the account KNOWN empty (V2-801) — Upgrade or Add credit, in the native app the account.
    h("div", { class: "zm-side zm-left" },
      ...at.left.slice(0, 1).map(seat), ...(slot ? [slot] : []), ...at.left.slice(1).map(seat),
      h("a", {
        class: () => "zm-topup zm-free-only" + (noticeKind(store.energy()) === "out" ? "" : " zm-hide"),
        href: () => (noticeKind(store.energy()) === "out" && accountHref(topUpSection())) || null,
        target: "_blank", rel: "noopener", onClick: () => { spendTicket(); api.uiEvent("energy:top_up", { where: "dock" }); },
      }, () => t(inNativeApp() ? "energy.free.account" : "energy.free." + creditAction(store.energy()))),
    ),
    h("span", { class: "zm-vbar zm-thinks", "aria-hidden": "true" }, h("i", { class: "a" }), h("i", { class: "b" })),
    // ── CENTRE: the MIC. Stopped → the big ⏻ and nothing else; both faces built once, swapped by visibility. ──
    h("div", { class: "zm-centre" },
      h("div", { class: () => "zm-vflash" + (store.voiceFlash().show ? " show" : "") }, () => store.voiceFlash().text),
      h("button", {
        class: () => "zm-popoff zm-thinks" + (stopShown() && store.screenState() !== "off" ? " show" : ""),
        "aria-label": () => t("mobile.orb_stop"), "aria-hidden": () => String(!stopShown()),
        onClick: () => { offerStop(false); power.setPower(true, "dock"); },
      }, raw(PWR)),
      // ⏻ — stopped: grey, a tap switches the agent on. FREE (INI-089, out of credit): lit, a tap switches it off.
      h("button", {
        class: () => "zm-ic zm-pwr " + (store.screenState() === "free" ? "on" : "pwr-off off")
          + (["off", "free"].includes(store.screenState()) ? "" : " zm-hide"),
        "aria-label": () => t("orb.power_" + store.screenState()),
        onClick: () => consent.gate(() => power.centreTap("dock")),
      }, raw(PWR)),
      h("button", {
        // RED and slashed with no usable microphone (a tap recovers it), never the grey of his own mute; the glyph, class
        // and tap read the WIRE (services/mic.js::iconOpen). Amber and crossed while media holds it (V2-956 B).
        class: () => cls(store.agentLive() && micOn()) + " zm-mic pwr-" + store.agentState()
          + (store.mediaHeld() ? " held" : store.micHealth().ok ? "" : " problem")
          + (inCall() ? " callq" : "") + (store.audioBlocked() ? " zm-blocked" : "")
          + (store.screenState() === "off" ? " zm-hide" : "") + " zm-thinks",
        "data-ctl": "mic", "data-bar": "mic",
        style: { "--vu": () => (store.agentLive() && mic.shownOpen() ? String(Math.min(1, store.micLevel() * 6)) : "0") },
        "aria-pressed": () => String(store.agentLive() && micOn()),
        "aria-label": () => (store.mediaHeld() ? t("orb.centre_held")
                             : !store.micHealth().ok && !micOn() ? t(problemTitleKey("mic", store.micHealth().reason))
                             : micOn() ? t("camera.mic_mute") : t("camera.mic_unmute")),
        onClick: () => {   // opening the mic by hand brings the voice to this surface; closing it is local
          if (store.mediaHeld()) { offerStop(false); consent.gate(() => mediaHold.listen("dock-mic")); return; }
          if (micOn()) return mute("dock");   // off wins
          offerStop(false);
          if (!store.micHealth().ok && session.recoverMic) { consent.gate(() => session.recoverMic("dock")); return; }
          if (session.openMicHere) consent.gate(() => session.openMicHere("dock"));
          else mic.setMuted(false, "dock");
          api.uiEvent("dock:mic", { state: store.micMuted() ? "muted" : "unmuted" });
        },
      }, () => raw(micOn() && !store.mediaHeld() ? MIC_ON : MIC_OFF), h("span", { class: "zm-callq", "aria-hidden": "true" }, raw(PHONE))),
      // What the mic's state means, in one line over the dock: held by media, in call quality, the red mic's reason, and
      // the voice training's sentence and its outcome.
      h("div", { class: () => "zm-micnote zm-thinks" + (store.mediaHeld() ? " held show" : inCall() ? " callq show"
          : store.micBlocked().show || lockNote() ? " show" : ""), role: "status" },
        () => (store.mediaHeld() ? t("mobile.mic_held_by_media") : inCall() ? t("mobile.mic_call")
          : store.micBlocked().show ? store.micBlocked().msg : lockNote()),
        h("small", null, () => (store.mediaHeld() ? t("mobile.mic_held_sub") : inCall() ? t("mobile.mic_call_sub") : ""))),
    ),
    // ── RIGHT of the mic: the speaker beside it, out to the widgets' door at the edge. ──
    h("div", { class: "zm-side zm-right" }, ...at.right.map(seat)),
  );
}

/** The long-press tip over control `b`, centred on it (exported for the phone's padlock, which holds on its own). */
export function sayAt(tip, b, text) {
  const r = b.getBoundingClientRect(); tip.textContent = text || "";
  tip.style.left = r.left + r.width / 2 + "px"; document.body.append(tip); tip.classList.add("show");
}
