// DockBar.js — every control, at the bottom, around the MICROPHONE (the mobile counterpart of the desktop's bar).
// The thumb reaches the bottom third, so this bar is the ONLY fixed chrome and --dock-h the one geometry the shell
// knows: every card and page ends at its top edge; on iOS it pads itself with the safe area (styles.css).
// COMPOSITION (V2-956 T7, operator 2026-12-02/03, artifact v4): ☰ menu · 💬 chat · 🤖 wake word | 🎤 MIC | 🔊 speaker ·
// 🔒 screen lock · ▦ widgets — three a side sharing the full width. The mic is in the centre because it is what he
// controls; there is NO orb and NO fixed ⏻ in the dock:
//   · the agent's voice is the BAR on the dock's top edge (a short stub at rest, its two lines open from the centre
//     with the level the visualiser already computes — services/visualizer.js `barEl`), never his own level;
//   · stopping: when HE mutes the mic a ⏻ rises over it for 5 s (two taps to stop, his cost); with the agent stopped
//     the centre is the big ⏻. Both faces are built ONCE and swapped by visibility (V2-124's lesson, node 4.19);
//   · the camera and «only my voice» are quick switches at the foot of the ☰ page (MenuSheet.js);
//   · the PADLOCK (INI-090 S6.5, operator 2026-12-10) locks the screen as it is: lit, deaf to touch, media playing
//     (ui-lock.js). A 1 s hold locks and unlocks — a ring fills around it while held; a short tap only says so.
// Before: ≡ · 💬 · «Stick to my voice» · 🤖 | ORB | 🎤 · 🔊 · 📷 · ▦ (2026-11-18), the orb being the switch (2026-08-18).
// Mic and speaker stay here because the voice belongs to ONE device and the hand that opens them takes it there, and
// muting your mic is a privacy gesture that must take one tap. The mic is the ONE mic indicator (P-19). A long press on
// any control says its name (P-13). Glyphs are the desktop Orb.js's, byte for byte (the host-contract test).
// FREE MODE (INI-089): out of credit what THINKS aloud (`zm-thinks`) leaves, ⏻ is the centre and the way back to credit
// (`zm-free-only`) takes the left half, mirroring the padlock; one class swaps them (styles.css), and back by itself.

import { h, raw } from "../../../app/core/dom.js?v=2";
import * as store from "../../../app/core/store.js?v=2";
import * as session from "../../../app/services/session.js?v=3";
import * as api from "../../../app/services/api.js?v=2";
import * as mic from "../../../app/services/mic.js?v=1";
import { t } from "../../../app/core/i18n.js?v=1";
import * as power from "../../../app/services/power.js?v=1";
import * as mediaHold from "../../../app/services/media-hold.js?v=1";
import { ProcessCount } from "../../../app/components/ProcessCount.js?v=1";
import * as consent from "./ai-consent.js?v=1";   // V2-870: in the app the voice asks first
import { appsOpen, setAppsOpen } from "./AppsPane.js?v=2";
import { APPS_ICON, LOCK_ICON, UNLOCK_ICON } from "../../../app/lib/icons.js?v=2";
import { onSounding, soundingNow } from "../../../app/widgets/state-reporter.js?v=1";
import { externalOut } from "../../../app/services/native-audio.js?v=1";
import { lockNote } from "./voice-train.js?v=1";
import { uiLocked, setUiLocked, holdPress } from "./ui-lock.js?v=1";
import { createSignal } from "../../../app/core/reactive.js?v=2";
import { problemTitleKey } from "../../../app/services/device-health.js?v=1";
import * as wake from "./wake.js?v=1";
import { connectorsOpen } from "./ConnectorsSheet.js?v=1";
import { accountOpen } from "./AccountSheet.js?v=1";
import { creditAction, noCredit, noticeKind } from "../../../app/core/account-link.js?v=3";
import { accountHref, spendTicket, topUpSection } from "../../../app/core/account-door.js?v=1";
import { inNativeApp } from "../../../app/core/native.js?v=1";   // V2-870: no purchase path inside the app
import { barSides } from "../../../app/lib/bar-order.js?v=1";   // the ONE order of the bar, read by the desktop too

const SW = `viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"`;
const MIC_ON  = `<svg ${SW}><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></svg>`;
const MIC_OFF = `<svg ${SW}><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/><path d="M4 4l16 16"/></svg>`;
const CHAT    = `<svg ${SW}><path d="M21 11.5a8.38 8.38 0 0 1-8.5 8.4 9.06 9.06 0 0 1-4-.9L3 21l1.9-4.5a8.38 8.38 0 0 1-.9-4A8.5 8.5 0 0 1 12.5 4 8.38 8.38 0 0 1 21 11.5z"/></svg>`;
// SPEAKER is the desktop's drawing, byte for byte (Orb.js SPK_ON/SPK_OFF); APPS is the desk's launcher glyph (lib/icons.js).
const SPK_ON  = `<svg ${SW}><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>`;
const SPK_OFF = `<svg ${SW}><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="m22 9-6 6"/><path d="m16 9 6 6"/></svg>`;
// MENU (2026-10-25, operator): the main menu is the classic three bars — a gear promised «settings» and opened the
// account, the energy and everything else; settings are now one row inside it.
const MENU    = `<svg ${SW}><path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h16"/></svg>`;
const PWR     = `<svg ${SW}><path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/></svg>`;
// The desktop orb bar's 🤖 (Orb.js BOT_ICON), drawn here at the dock's size: blue = wake-word mode, grey = always on.
const PHONE   = `<svg viewBox="0 0 24 24" width="13" height="13" fill="currentColor" aria-hidden="true"><path d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25 11.4 11.4 0 0 0 3.6.57 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1z"/></svg>`;
const BOT     = `<svg ${SW}><path d="M12 8V4H8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2"/><path d="M20 14h2"/><path d="M9 13v2"/><path d="M15 13v2"/></svg>`;

// BLUE = on/live, pale GREY = off/closed. Same language as the desktop's lid icons.
const cls = (on) => "zm-ic" + (on ? " on" : " off");

// THE STOP AFTER HIS MUTE (T7): a ⏻ over the mic for STOP_MS after HE mutes it, then hidden; opening the mic hides it.
const STOP_MS = 5000;
const [stopShown, setStopShown] = createSignal(false);
let _stopT = 0;
function offerStop(on) { clearTimeout(_stopT); setStopShown(on); if (on) _stopT = setTimeout(() => setStopShown(false), STOP_MS); }

// Something sounds on a Bluetooth output while he listens (V2-956 B): the audio is a call, and the mic says so.
const [_sounding, _setSounding] = createSignal(false);
onSounding(() => _setSounding(soundingNow().length > 0));
const inCall = () => !store.mediaHeld() && _sounding() && externalOut() && store.started() && mediaHold.listening();

export function DockBar() {
  const micOn = () => mic.iconOpen(!!(session.tapParked && session.tapParked()));   // the 🎤 mirrors the wire (2026-11-18)
  // The wake-word state and the name are read once here, as the desktop orb does; SSE keeps them live afterwards.
  api.getSettings().then((cfg) => {
    const knob = (cfg.knobs || []).find((k) => k.key === "attention_mode");
    if (knob) store.setAttentionMode(knob.value === "wakeword" ? "smart" : knob.value);
    if (cfg.assistant_name) store.setAssistantName(cfg.assistant_name);
  }).catch(() => {});
  // A LONG PRESS says the control's name (P-13: a phone has no hover); the tap it ends in is swallowed.
  let lp = 0, said = false;
  const tip = h("div", { class: "zm-tip", role: "status" });
  const say = (b, text) => { const r = b.getBoundingClientRect(); tip.textContent = text || "";
    tip.style.left = r.left + r.width / 2 + "px"; document.body.append(tip); tip.classList.add("show"); };
  // The padlock's hold is its own (a 1 s ring): the name tip would cut across it, and swallow nothing it needs to.
  const hold = (e) => { const b = e.target.closest && e.target.closest("button"); said = false; clearTimeout(lp);
    if (b && b.dataset.ctl !== "uilock") lp = setTimeout(() => { say(b, b.getAttribute("aria-label")); said = true; }, 450); };
  const let_go = () => { clearTimeout(lp); setTimeout(() => tip.classList.remove("show"), 900); };
  // THE PADLOCK (INI-090 S6.5): a 1 s hold locks and unlocks; a short tap says how. ⏻ off unlocks (ui-lock.js).
  let keyEl = null;
  const key = holdPress({
    onDone: () => { const was = uiLocked(); const now = setUiLocked(!was, "dock");
      if (!was && !now && keyEl) say(keyEl, t("mobile.uilock_needs_agent"));
      setTimeout(() => tip.classList.remove("show"), 1500); },
    onShort: () => { if (keyEl) { say(keyEl, t(uiLocked() ? "mobile.uilock_hold_unlock" : "mobile.uilock_hold_lock"));
      setTimeout(() => tip.classList.remove("show"), 1500); } },
  });
  // the stop by his mute, and the mic that opens again hides it
  const mute = () => { mic.setMuted(true, "dock"); offerStop(true); api.uiEvent("mobile:mic", { state: "muted" }); };
  // THE CONTROLS around the mic, by id; where each sits is the bar's one declaration (lib/bar-order.js).
  const ctl = {
    // The ☰ is the person and the setup (account, settings, voice, connectors — MenuSheet.js), never the agent's work.
    menu: h("button", {
      class: () => cls(store.mobileMenuOpen() || store.mobileSettingsOpen() || store.mobileFeedbackOpen()
                       || connectorsOpen() || accountOpen()) + " zm-menu",
      "aria-label": () => t("mobile.menu"),
      onClick: () => { const v = !store.mobileMenuOpen(); store.setMobileMenuOpen(v); api.uiEvent("mobile:menu", { state: v ? "open" : "close" }); },
    }, raw(MENU)),
    // V2-822 — the chat carries the live count of RUNNING PROCESSES (ProcessCount.js, the same component and number
    // as the desktop's bar): since the unified menu (2026-11-16) the processes are the chat's second tab, as on the
    // desktop's wall, so the count rides the button that opens them. With processes running it opens on that tab.
    chat: h("button", {
      class: () => cls(store.chatOpen()) + " zm-chat zm-thinks",
      "aria-label": () => (store.liveProcessCount() > 0
        ? t("mobile.chat_processes", { n: store.liveProcessCount() }) : t("camera.chat_title")),
      onClick: () => {
        const v = !store.chatOpen();
        if (v) store.setChatTab(store.liveProcessCount() > 0 && store.chatTab() === "procesos" ? "procesos" : "chat");
        store.setChatOpen(v); api.uiEvent("mobile:chat", { state: v ? "open" : "close" });
      },
    }, raw(CHAT), ProcessCount({ as: "span" })),
    // THE WAKE WORD (2026-11-16). ON (blue) = he says the name once and keeps talking; OFF (grey) = always listening.
    // The long press says the word itself, with today's name — the one question this button raises.
    bot: h("button", {
      class: () => cls(wake.on()) + " zm-thinks", "data-ctl": "bot",
      "aria-label": () => (wake.on() ? t("mobile.wake_on", { name: store.assistantName() })
                                     : t("mobile.wake_off", { name: store.assistantName() })),
      onClick: () => wake.toggle(),
    }, raw(BOT)),
    // THE SPEAKER, back in the dock (operator, 2026-10-24). Opening it by hand brings the voice here, like the mic.
    spk: h("button", {
      // Lilac only while the agent's voice really comes out of THIS screen (V2-792 §9): with the agent stopped or
      // the voice on another screen nothing is said here, whatever the toggle underneath says.
      class: () => cls(store.agentLive() && !store.botMuted()) + " zm-thinks",
      "aria-label": () => (store.botMuted() ? t("orb.speaker_muted") : t("orb.speaker_unmuted")),
      onClick: () => {
        if (store.botMuted() && session.openSpeakerHere) consent.gate(() => session.openSpeakerHere("dock"));
        else session.toggleBotMute();
        api.uiEvent("mobile:speaker", { state: store.botMuted() ? "muted" : "unmuted" });
      },
    }, () => raw(store.botMuted() ? SPK_OFF : SPK_ON)),
    // THE PADLOCK (INI-090 S6.5): the screen lock. Open and grey = touches act; closed and lit = the screen is locked
    // (lit, deaf to touch, media playing). Held 1 s it switches — the ring around it fills while held. It is the one
    // control above the lock's veil, and it does not think aloud: it stays in the free dock.
    uilock: h("button", {
      class: () => cls(uiLocked()) + " zm-uilock" + (key.holding() ? " holding" : ""), "data-ctl": "uilock",
      style: { "--zm-hold": key.ms + "ms" },
      "aria-pressed": () => String(uiLocked()),
      "aria-label": () => t(uiLocked() ? "mobile.uilock_on" : "mobile.uilock_off"),
      ref: (el) => (keyEl = el), ...key.handlers,
    }, () => raw(uiLocked() ? LOCK_ICON : UNLOCK_ICON)),
    apps: h("button", {
      class: () => cls(appsOpen()), "data-ctl": "apps",
      "aria-label": () => t("mobile.apps"),
      onClick: () => { const v = !appsOpen(); setAppsOpen(v); api.uiEvent("mobile:apps", { state: v ? "open" : "close" }); },
    }, raw(APPS_ICON)),
  };
  const at = barSides([...Object.keys(ctl), "mic"]);
  const seat = (id) => { ctl[id].dataset.bar = id; return ctl[id]; };   // `data-bar` names where the order put it
  return h("nav", { class: () => "zm-dock st-" + store.screenState() + (noCredit(store.energy()) ? " zm-free" : "")
      + (uiLocked() ? " zm-locked" : ""), "aria-label": () => t("mobile.dock_label"), onPointerdown: hold, onPointerup: let_go,
    onPointercancel: let_go, onContextmenu: (e) => e.preventDefault(),
    ref: (el) => el.addEventListener("click", (e) => { if (said) { said = false; e.stopPropagation(); e.preventDefault(); } }, true) },

    // ── LEFT of the mic: the menu, the conversation, and the wake word (free: the menu and the way back to credit) ──
    h("div", { class: "zm-side" },
      ...at.left.map(seat),
      // FREE: the way back to credit, only with the account KNOWN empty (V2-801), centred between ☰ and ⏻ (2026-12-10);
      // it says Upgrade or Add credit (`creditAction`), and in the native app (no purchase path, V2-870) the account.
      h("a", {
        class: () => "zm-topup zm-free-only" + (noticeKind(store.energy()) === "out" ? "" : " zm-hide"),
        href: () => (noticeKind(store.energy()) === "out" && accountHref(topUpSection())) || null,
        target: "_blank", rel: "noopener", onClick: () => { spendTicket(); api.uiEvent("energy:top_up", { where: "dock" }); },
      }, () => t(inNativeApp() ? "energy.free.account" : "energy.free." + creditAction(store.energy()))),
    ),

    // ── THE BAR: the agent's voice on the dock's top edge (visualizer.js writes --lv). Hidden with the agent off. ──
    h("span", { class: "zm-vbar zm-thinks", "aria-hidden": "true" }, h("i", { class: "a" }), h("i", { class: "b" })),

    // ── CENTRE: the MIC (V2-956 T7). Stopped → the big ⏻ and nothing else. BOTH faces are built ONCE and swapped by
    //    VISIBILITY — never `() => cond ? a : b`, which mints new nodes on every change (V2-124, node 4.19). ──
    h("div", { class: "zm-centre" },
      // The transient "🗣 <voice>" flash after cycling the voice from the menu — the only feedback that it took.
      h("div", { class: () => "zm-vflash" + (store.voiceFlash().show ? " show" : "") }, () => store.voiceFlash().text),
      // ⏻ over the mic for 5 s after HIS mute — the one stop of a running agent on the phone (two taps, his cost).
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
        // 2026-11-16 — `problem`: no usable microphone (permission, device, a dead track, no agent in the room). RED and
        // slashed, never the grey of his own mute; a tap recovers it (`session.recoverMic`) instead of toggling.
        // 2026-11-18 — the mirror (services/mic.js::iconOpen): the glyph, class and tap read the WIRE, never the
        // switch alone — a sending mic is drawn open even under a closed switch or a fault.
        // V2-956 B: the media switched it off — amber and crossed, it blinks three times; a tap turns it on (call
        // quality: the lilac mic wears the cyan phone). The agent's transit states and V2-573's blocked audio ride it
        // too: it is the centre now, where the orb wore them.
        class: () => cls(store.agentLive() && micOn()) + " zm-mic pwr-" + store.agentState()
          + (store.mediaHeld() ? " held" : store.micHealth().ok ? "" : " problem")
          + (inCall() ? " callq" : "") + (store.audioBlocked() ? " zm-blocked" : "")
          + (store.screenState() === "off" ? " zm-hide" : "") + " zm-thinks",
        // `data-ctl="mic"` is what the CAPTURE GLOW is scoped to, the same marker the desktop orb bar uses.
        "data-ctl": "mic", "data-bar": "mic",
        // The icon IS the level meter (2026-08-10): it scales with the REAL mic RMS through a CSS custom property, so
        // it costs no re-render; with the mic muted or the agent stopped there is no level, so nothing moves.
        style: { "--vu": () => (store.agentLive() && mic.shownOpen() ? String(Math.min(1, store.micLevel() * 6)) : "0") },
        "aria-label": () => (store.mediaHeld() ? t("orb.centre_held")
                             : !store.micHealth().ok && !micOn() ? t(problemTitleKey("mic", store.micHealth().reason))
                             : micOn() ? t("camera.mic_mute") : t("camera.mic_unmute")),
        // Opening the mic by hand brings the voice to this surface (session.openMicHere); closing it is local.
        onClick: () => {
          if (store.mediaHeld()) { offerStop(false); consent.gate(() => mediaHold.listen("dock-mic")); api.uiEvent("mobile:mic", { state: "listen_during_media" }); return; }
          if (micOn()) return mute();   // off wins
          offerStop(false);
          if (!store.micHealth().ok && session.recoverMic) {
            api.uiEvent("mobile:mic", { state: "recover", reason: store.micHealth().reason });
            consent.gate(() => session.recoverMic("dock")); return;
          }
          if (session.openMicHere) consent.gate(() => session.openMicHere("dock"));
          else mic.setMuted(false, "dock");
          api.uiEvent("mobile:mic", { state: store.micMuted() ? "muted" : "unmuted" });
        },
      }, () => raw(micOn() && !store.mediaHeld() ? MIC_ON : MIC_OFF), h("span", { class: "zm-callq", "aria-hidden": "true" }, raw(PHONE))),
      // What the mic's state means, in one line over the dock: held by media (and what a tap does), in call quality,
      // the red mic's reason, and the voice training's sentence and its outcome (voz a tope R3).
      h("div", { class: () => "zm-micnote zm-thinks" + (store.mediaHeld() ? " held show" : inCall() ? " callq show"
          : store.micBlocked().show || lockNote() ? " show" : ""), role: "status" },
        () => (store.mediaHeld() ? t("mobile.mic_held_by_media") : inCall() ? t("mobile.mic_call")
          : store.micBlocked().show ? store.micBlocked().msg : lockNote()),
        h("small", null, () => (store.mediaHeld() ? t("mobile.mic_held_sub") : inCall() ? t("mobile.mic_call_sub") : ""))),
    ),

    // ── RIGHT of the mic: the speaker, the padlock, and the widgets ──
    h("div", { class: "zm-side" },
      ...at.right.map(seat),
    ),
  );
}
