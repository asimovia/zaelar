// mobile-surfaces.js — THE CANONICAL LIST of the phone shell's native surfaces (same role as app/core/system-surfaces.js):
// main.js mounts from here, so there is never a second list. A different list from the desktop's, by design: a phone is
// for USING the agent, so the camera unit, the activity honeycomb, the config and debug panels stay on the desk; the
// eye collapses to a dock of three a side (DockBar.js: ≡ · chat · widgets | ORB | mic · speaker · wake word), N cards to one deck of
// full-screen cards (Deck.js), and every other surface is a full-screen PAGE (Page.js, V2-876 D-A). Modal, full-bleed
// desktop surfaces are REUSED verbatim (BootOverlay, LanguageOnboarding, Alert…): forking a first-run gate is how two
// shells disagree about whether onboarding happened. Fields: id · comp · target ("deck" | "body") · phase ("scaffold"
// = load-bearing order | "overlay") · label · shared (the desktop's component, imported as-is).

import { Alert } from "../../../app/components/Alert.js?v=2";
import { BootOverlay } from "../../../app/components/BootOverlay.js?v=4";
import { LanguageOnboarding } from "../../../app/components/LanguageOnboarding.js?v=1";
import { UpdateSurface } from "../../../app/update/UpdateSurface.js?v=1";
import { EnergyNotice } from "../../../app/components/EnergyNotice.js?v=1";
import { EnergyLow } from "../../../app/components/EnergyLow.js?v=1";
import { Veil } from "../../../app/components/Veil.js?v=1";
import { ElsewhereChips } from "../../../app/components/ElsewhereChips.js?v=1";
import { ChatSheet } from "./ChatSheet.js?v=1";
import { DockBar } from "./DockBar.js?v=4";
import { MenuSheet } from "./MenuSheet.js?v=2";
import { SettingsSheet } from "./SettingsSheet.js?v=2";
import { InstallBanner } from "./InstallBanner.js?v=1";
import { HostNotice } from "../../../app/components/HostNotice.js?v=2";
import { FeedbackSheet } from "./FeedbackSheet.js?v=2";
import { EnergyLine } from "./EnergyLine.js?v=1";
import { AiConsentSheet } from "./AiConsentSheet.js?v=1";
import { AppsPane } from "./AppsPane.js?v=2";
import { ConnectorsSheet } from "./ConnectorsSheet.js?v=1";
import { AccountSheet } from "./AccountSheet.js?v=1";
import { DevicesSheet } from "./DevicesSheet.js?v=1";
import { PresenceSheet } from "./PresenceSheet.js?v=1";
import { PresenceLayer } from "../../../app/presence/PresenceLayer.js?v=1";
import { UiLockOverlay } from "./ui-lock.js?v=1";

// The face is seen only on the home: a card or a page in front of it covers it whole, so it stops drawing (V2-928 T11).
const faceCovered = () => !document.querySelector(".zm-home.live") || !!document.querySelector(".zm-page.open");

export const MOBILE_SURFACES = [
  // ── V2-928 T11 — the agent's face behind the home and the cards, the desktop's own layer (target "deck": main.js puts
  //    it between the backdrop and the stage, so it never covers a card nor catches a touch) ──
  { id: "presence", comp: () => PresenceLayer({ covered: faceCovered }), target: "deck", phase: "scaffold", label: "The agent's face behind the deck (V2-928) and the camera it looks at him with (T10: look-state.js lookCamera — Settings, the voice camera_on/off, the ● Camera badge)", shared: true },
  // ── the bar that owns every control ──
  { id: "dock",     comp: DockBar,     target: "body", phase: "scaffold", label: "Bottom dock (≡ · chat · widgets · ORB · mic · speaker · wake word)", shared: false },
  // NO CAPTIONS BAND (V2-573, operator: «deactivate subtitles. dont want icon for that»). It was the second
  // scaffold surface and it is GONE from the phone, together with its 📝 button in the dock. Deleting the LINE is
  // the whole removal — which is the point of this file existing: a surface nobody mounts cannot half-exist.
  // The desktop's captions are untouched.
  // ── PAGES: full screen from the status bar to the dock, one open at a time (main.js), never stacked ──
  { id: "chat",     comp: ChatSheet,      target: "body", phase: "overlay", label: "Chat page: chat · processes (the agent's work, the desktop wall's first two tabs)", shared: false },
  { id: "menu",     comp: MenuSheet,      target: "body", phase: "overlay", label: "☰ page: energy · account · physical display · settings · voice · connectors · devices · feedback · log out · build", shared: false },
  { id: "apps",     comp: AppsPane,       target: "body", phase: "overlay", label: "Widgets page: every widget, its icon, name and one line", shared: false },
  { id: "settings", comp: SettingsSheet,  target: "body", phase: "overlay", label: "Settings page (language · theme · speaker · wake word · notifications · permissions)", shared: false },
  { id: "feedback", comp: FeedbackSheet,  target: "body", phase: "overlay", label: "Feedback page (a row of the ☰ page)", shared: false },
  { id: "connectors", comp: ConnectorsSheet, target: "body", phase: "overlay", label: "Connectors page (a row of the ☰ page; the desktop chat wall's list)", shared: false },
  { id: "presence-page", comp: PresenceSheet, target: "body", phase: "overlay", label: "Presence page (a row of Settings): the agent's face, chosen and tuned", shared: false },
  { id: "devices",  comp: DevicesSheet,   target: "body", phase: "overlay", label: "Devices page (a row of the ☰ page): this phone and his computer, read only", shared: false },
  { id: "account",  comp: AccountSheet,   target: "body", phase: "overlay", label: "My account page (a row of the ☰ page): account area · profile · plans · invoices · delete", shared: false },
  // ── V2-870 — inside the native app: the yes to the AI services, asked before the first turn ──
  { id: "ai-consent", comp: AiConsentSheet, target: "body", phase: "overlay", label: "AI services consent (native app only)", shared: false },
  // ── the Energy left, a thin line along the top edge (cloud only) ──
  { id: "energy-line", comp: EnergyLine,  target: "body", phase: "overlay", label: "Energy left, along the top edge", shared: false },
  // ── V2-796 — «install the app» / «turn on notifications»: the phone has to be REACHABLE for a notice ──
  { id: "install",    comp: InstallBanner,   target: "body", phase: "overlay", label: "Install the PWA, then allow notifications", shared: false },
  // ── the one line the HOST may show about the account (HostNotice.js: asked of the origin, drawn as it comes) ──
  { id: "host-notice", comp: HostNotice,    target: "body", phase: "overlay", label: "The host's account notice, with its one action", shared: true },
  // ── SHARED WITH THE DESKTOP, imported verbatim (their CSS lives in app/core/shared-surfaces.css) ──
  { id: "alert",           comp: Alert,             target: "body", phase: "overlay", label: "Hard notice banner", shared: true },
  { id: "boot",            comp: BootOverlay,       target: "body", phase: "overlay", label: "Startup loader (the one loader, V2-881)", shared: true },
  { id: "lang-onboarding", comp: LanguageOnboarding, target: "body", phase: "overlay", label: "First-run language onboarding", shared: true },
  // V2-553 — the update bar. An installed PWA is the surface most likely to be running code from days ago,
  // so it is the one that most needs to be told. Bar only: the phone's build number is the last line of the
  // ☰ page (MenuSheet.js), not a badge over the dock.
  { id: "update",          comp: () => UpdateSurface({ badge: false, reloadOnReturn: true }), target: "body", phase: "overlay", label: "«New version — reload» bar; back from the background onto a newer frontend, the phone reloads itself", shared: true },
  // V2-785 — out of Energy, on screen, with the top-up button (the voice alone used to say it).
  { id: "energy-notice",   comp: EnergyNotice,  target: "body", phase: "overlay", label: "Out of Energy + top up", shared: true },
  // 2026-11-19 — under 5 % of the cycle's Energy: a small card before the stop, never a modal.
  { id: "energy-low",      comp: EnergyLow,     target: "body", phase: "overlay", label: "Low Energy warning", shared: true },
  // V2-881 — ONE veil: the agent stopped, the engine asleep, or the voice on another device — one face at a time, and
  // its one button wakes, switches on and brings the voice here (it replaced the phone's own «your voice is on the
  // computer» notice, and the desktop's separate stopped-agent veil).
  { id: "veil",            comp: Veil,          target: "body", phase: "overlay", label: "Stopped / asleep / voice on another device — one veil", shared: true },
  // INI-090 S6.5 — the screen lock's veil: transparent, above every surface, it swallows every touch while the dock's
  // padlock (the one control above it) holds the screen locked (its z-index is over every shell surface).
  { id: "uilock",          comp: UiLockOverlay, target: "body", phase: "overlay", label: "Screen lock veil: the screen lit, touches swallowed, media playing; the dock's padlock (1 s hold) is the key", shared: false },
  // V2-792 — what the agent did on the OTHER screen, one tap away (a report opened on the computer, a video there).
  { id: "elsewhere",       comp: ElsewhereChips, target: "body", phase: "overlay", label: "Opened on another screen — open here", shared: true },
];

const _IDS = new Set(MOBILE_SURFACES.map((s) => s.id));
export function isMobileSurface(id) { return _IDS.has(String(id || "")); }
