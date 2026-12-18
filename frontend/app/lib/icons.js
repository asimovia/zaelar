// Shared icon library — app-shell CHROME icons (TopBar, panels, modals), all drawn in the SAME visual language
// already established by Orb.js: viewBox 0 0 24 24, stroke="currentColor", stroke-width 2, round caps/joins.
// One icon = one string constant here, reused wherever that concept appears, instead of every component picking
// its own emoji/Unicode glyph (2026-07-22 frontend style pass — see zaelar-conventions.md §Frontend).
// Brand/platform marks (WhatsApp, Telegram…) are NOT here — those stay their real, authentic brand glyphs.
const S = 'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"';
// SOLID icons: own attribute set — the parser keeps the FIRST duplicate attribute, so S + a fill override stays hollow.
const SF = 'viewBox="0 0 24 24" fill="currentColor" stroke="none"';

// 🧠 memory — lived on the orb's upper lid until V2-623 moved the button to the TopBar (operator, 2026-09-08).
export const MEM_ICON = `<svg ${S}><path d="M12 4.5a3 3 0 0 0-3 3 3 3 0 0 0-1.3 5.7A3 3 0 0 0 8 16.5a3 3 0 0 0 4 2.6"/><path d="M12 4.5a3 3 0 0 1 3 3 3 3 0 0 1 1.3 5.7A3 3 0 0 1 16 16.5a3 3 0 0 1-4 2.6"/><path d="M12 4.5v15"/></svg>`;
// 🎤 the microphone, open and STOPPED — one glyph for every shell (the eye's lid and the dock drew a copy each, and the
// dock's copy lost the slash's class, V2-648). A stopped mic is CROSSED OUT: grey alone reads as «disabled». The slash
// keeps its class so a browser test can measure that it really renders (styles.css §.mic-slash).
export const MIC_OPEN_ICON = `<svg ${S}><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/></svg>`;
export const MIC_OFF_ICON = `<svg ${S}><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/><path class="mic-slash" d="m3.5 3.5 17 17"/></svg>`;
export const CLOSE_ICON = `<svg ${S}><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>`;
export const REFRESH_ICON = `<svg ${S}><path d="M3 12a9 9 0 0 1 15.3-6.4L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15.3 6.4L3 16"/><path d="M3 21v-5h5"/></svg>`;
export const TRASH_ICON = `<svg ${S}><path d="M3 6h18"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>`;
export const GEAR_ICON = `<svg ${S}><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`;
export const COMPASS_ICON = `<svg ${S}><circle cx="12" cy="12" r="10"/><path d="m16.24 7.76-1.804 5.411a2 2 0 0 1-1.264 1.264L7.76 16.24l1.804-5.411a2 2 0 0 1 1.264-1.264z"/></svg>`;
export const DOCS_ICON = `<svg ${S}><path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5z"/><path d="M14 2v6h6"/><path d="M9 13h6"/><path d="M9 17h6"/></svg>`;
export const KEY_ICON = `<svg ${S}><path d="m15.5 7.5 2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4"/><path d="m21.2 2.8-8.5 8.5"/><circle cx="7.5" cy="15.5" r="5.5"/></svg>`;
export const LOCK_ICON = `<svg ${S}><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`;
// the same padlock, open — the phone dock's screen lock while the screen is NOT locked (INI-090 S6.5).
export const UNLOCK_ICON = `<svg ${S}><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/></svg>`;
export const PIN_ICON = `<svg ${S}><path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/></svg>`;
export const CHEVRON_LEFT_ICON = `<svg ${S}><path d="m15 18-6-6 6-6"/></svg>`;
export const CHEVRON_RIGHT_ICON = `<svg ${S}><path d="m9 18 6-6-6-6"/></svg>`;
export const PLAY_ICON = `<svg ${SF}><path d="M6 4v16l14-8z"/></svg>`;
export const ZOOM_IN_ICON = `<svg ${S}><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/><path d="M11 8v6"/><path d="M8 11h6"/></svg>`;
export const ZOOM_OUT_ICON = `<svg ${S}><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/><path d="M8 11h6"/></svg>`;
export const FIT_ICON = `<svg ${S}><path d="M8 3H5a2 2 0 0 0-2 2v3"/><path d="M21 8V5a2 2 0 0 0-2-2h-3"/><path d="M3 16v3a2 2 0 0 0 2 2h3"/><path d="M16 21h3a2 2 0 0 0 2-2v-3"/></svg>`;
export const LIST_ICON = `<svg ${S}><path d="M8 6h13"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M3 6h.01"/><path d="M3 12h.01"/><path d="M3 18h.01"/></svg>`;
export const LINK_ICON = `<svg ${S}><path d="M9 17H7A5 5 0 0 1 7 7h2"/><path d="M15 7h2a5 5 0 1 1 0 10h-2"/><path d="M8 12h8"/></svg>`;
export const VOLUME_X_ICON = `<svg ${S}><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="m22 9-6 6"/><path d="m16 9 6 6"/></svg>`;
export const ACTIVITY_ICON = `<svg ${S}><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>`;
export const CLOCK_ICON = `<svg ${S}><circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 2"/></svg>`;
// V2-796 — the notices section of ⚙ Settings (Web Push on this browser).
export const BELL_ICON = `<svg ${S}><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>`;
export const BRAIN_ICON = `<svg ${S}><path d="M12 4.5a3 3 0 0 0-3 3 3 3 0 0 0-1.3 5.7A3 3 0 0 0 8 16.5a3 3 0 0 0 4 2.6"/><path d="M12 4.5a3 3 0 0 1 3 3 3 3 0 0 1 1.3 5.7A3 3 0 0 1 16 16.5a3 3 0 0 1-4 2.6"/><path d="M12 4.5v15"/></svg>`;
export const CPU_ICON = `<svg ${S}><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 2v2"/><path d="M15 2v2"/><path d="M9 20v2"/><path d="M15 20v2"/><path d="M20 9h2"/><path d="M20 15h2"/><path d="M2 9h2"/><path d="M2 15h2"/></svg>`;
export const DATABASE_ICON = `<svg ${S}><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5"/><path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6"/></svg>`;
export const CAMERA_ICON = `<svg ${S}><path d="m16 13 5.2 3.5a.5.5 0 0 0 .8-.4V7.9a.5.5 0 0 0-.8-.4L16 11"/><rect x="2" y="6" width="14" height="12" rx="2"/></svg>`;
// V2-651 F1 — the bar's camera switch when OFF (the same camera, slashed), and «Stick to my voice»: a speaking head.
export const CAMERA_OFF_ICON = `<svg ${S}><path d="m16 13 5.2 3.5a.5.5 0 0 0 .8-.4V7.9a.5.5 0 0 0-.8-.4L16 11"/><rect x="2" y="6" width="14" height="12" rx="2"/><path d="m2 2 20 20"/></svg>`;
export const VOICE_LOCK_ICON = `<svg ${S}><circle cx="9" cy="8" r="4"/><path d="M2 21v-1a6 6 0 0 1 12 0v1"/><path d="M17 6a4 4 0 0 1 0 6"/><path d="M20 3.5a8 8 0 0 1 0 11"/></svg>`;
export const MIC_ICON = `<svg ${S}><path d="M12 2a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v1a7 7 0 0 1-14 0v-1"/><path d="M12 18v4"/><path d="M8 22h8"/></svg>`;
// 📎 attach an IMAGE to a report (V2-695). A paperclip and not a picture frame on purpose: what the
// button does is ATTACH, and the file picker behind it already says «images only».
export const PAPERCLIP_ICON = `<svg ${S}><path d="M21.4 11.1 12.3 20.2a5.5 5.5 0 0 1-7.8-7.8l9.2-9.2a3.7 3.7 0 0 1 5.2 5.2l-9.1 9.2a1.8 1.8 0 0 1-2.6-2.6l8.5-8.5"/></svg>`;
export const SEARCH_ICON = `<svg ${S}><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/></svg>`;
export const MUSIC_ICON = `<svg ${S}><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>`;
// 🖥 the LOCAL DAEMON (V2-575) — a desktop computer, because that is literally what the icon is about:
// the machine in front of you, as opposed to the engine, which may be in a datacentre. Not SERVER_ICON
// (a rack) and not a plug: the question the user is answering is "is Zaelar connected to MY computer?".
export const DESKTOP_ICON = `<svg ${S}><rect x="2" y="4" width="20" height="12" rx="2"/><path d="M8 20h8"/><path d="M12 16v4"/></svg>`;
export const SERVER_ICON = `<svg ${S}><rect x="2" y="3" width="20" height="8" rx="2"/><rect x="2" y="13" width="20" height="8" rx="2"/><path d="M6 7h.01"/><path d="M6 17h.01"/></svg>`;
export const MOON_ICON = `<svg ${S}><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>`;
// The ☰ page's Energy row (2026-11-17): a bolt, the same charge the desktop battery stands for.
export const ZAP_ICON = `<svg ${S}><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></svg>`;
// The ☰ page's last row: sign out of this device (cloud only).
export const LOG_OUT_ICON = `<svg ${S}><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/></svg>`;
export const USER_ICON = `<svg ${S}><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`;
export const MESSAGE_SQUARE_ICON = `<svg ${S}><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M12 7v6"/><path d="M9 10h6"/></svg>`;
// V2-760 — the one-click «this went wrong» marker beside the feedback launcher (lucide thumbs-down).
// V2-766 — the thumbs-up, the same Lucide hand mirrored: «todo está yendo bien».
export const THUMBS_UP_ICON = `<svg ${S}><path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/></svg>`;
export const THUMBS_DOWN_ICON = `<svg ${S}><path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg>`;
// V2-761 — the APPS tab: a 3×3 grid of dots, the launcher every OS uses for «all my apps». Dots, not squares,
// on purpose: the widget rail's own buttons (show all / compact) are drawn with SQUARES and mean «arrange the
// cards», so the two must not read as the same thing.
export const APPS_ICON = `<svg ${S}>${[5, 12, 19].flatMap(y => [5, 12, 19].map(x =>
  `<circle cx="${x}" cy="${y}" r="1.9" fill="currentColor" stroke="none"/>`)).join("")}</svg>`;
// V2-761 — the Apps TAB: the classic «widgets» silhouette — three rounded tiles and one turned on its corner,
// SOLID. The operator asked for something that reads as «an app / a widget» at a glance; a solid silhouette
// also cannot be confused with the widget rail's arrange buttons, which are OUTLINED squares.
export const WIDGETS_ICON = `<svg viewBox="0 0 24 24" fill="currentColor" stroke="none">` +
  `<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/>` +
  `<rect x="13" y="13" width="8" height="8" rx="2"/>` +
  `<rect x="13.4" y="3.4" width="7.2" height="7.2" rx="1.8" transform="rotate(45 17 7)"/></svg>`;
export const SEND_ICON = `<svg ${S}><path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4 20-7z"/></svg>`;
// V2-831 T-12 — glyphs the widgets import (widgets/client_files.py serves them this one file): plug, people, transport.
export const PLUG_ICON = `<svg ${S}><path d="M9 2v6"/><path d="M15 2v6"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v5"/></svg>`;
export const CHECK_CHECK_ICON = `<svg ${S}><path d="M18 6 7 17l-5-5"/><path d="m22 10-7.5 7.5L13 16"/></svg>`;
export const USERS_ICON = `<svg ${S}><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`;
export const PLUS_ICON = `<svg ${S}><path d="M12 5v14"/><path d="M5 12h14"/></svg>`;
export const EDIT_ICON = `<svg ${S}><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>`;
export const PREV_ICON = `<svg ${S}><polygon points="19 20 9 12 19 4 19 20"/><line x1="5" y1="19" x2="5" y2="5"/></svg>`;
export const NEXT_ICON = `<svg ${S}><polygon points="5 4 15 12 5 20 5 4"/><line x1="19" y1="5" x2="19" y2="19"/></svg>`;
export const PAUSE_ICON = `<svg ${SF}><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>`;
export const VOLUME_UP_ICON = `<svg ${S}><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>`;
export const QUEUE_ICON = `<svg ${S}><path d="M3 6h13"/><path d="M3 12h9"/><path d="M3 18h9"/><path d="m16 13 5 3-5 3z"/></svg>`;
export const SHUFFLE_ICON = `<svg ${S}><path d="M16 3h5v5"/><path d="M4 20 21 3"/><path d="M21 16v5h-5"/><path d="m15 15 6 6"/><path d="M4 4l5 5"/></svg>`;
const _REPEAT = '<path d="m17 2 4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="m7 22-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/>';
export const REPEAT_ICON = `<svg ${S}>${_REPEAT}</svg>`;
export const REPEAT_ONE_ICON = `<svg ${S}>${_REPEAT}<path d="M11 10h1v4"/></svg>`;
export const GRIP_ICON = `<svg ${S}>${[6, 12, 18].map(y => `<circle cx="9" cy="${y}" r="1"/><circle cx="15" cy="${y}" r="1"/>`).join("")}</svg>`;
export const LIST_ADD_ICON = `<svg ${S}><path d="M3 6h12"/><path d="M3 12h12"/><path d="M3 18h8"/><path d="M18 14v8"/><path d="M14 18h8"/></svg>`;
const _HEART = '<path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.6l-1-1a5.5 5.5 0 0 0-7.8 7.8l1 1L12 21l7.8-7.8 1-1a5.5 5.5 0 0 0 0-7.6z"/>';
export const HEART_ICON = `<svg ${S}>${_HEART}</svg>`;
export const HEART_FILL_ICON = `<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${_HEART}</svg>`;
// Music card navigation (the responsive pass): home, a library shelf, more (⋯), up/down, and a sidebar toggle.
export const HOME_ICON = `<svg ${S}><path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/></svg>`;
export const LIBRARY_ICON = `<svg ${S}><path d="M4 4v16"/><path d="M9 4v16"/><path d="m14 4.5 5 15"/></svg>`;
// The bottom bar's ☰ (its menu) and 💬 (the conversation), the phone dock's drawings (lib/bar-order.js).
export const MENU_ICON = `<svg ${S}><path d="M4 7h16"/><path d="M4 12h16"/><path d="M4 17h16"/></svg>`;
export const CHAT_ICON = `<svg ${S}><path d="M21 11.5a8.38 8.38 0 0 1-8.5 8.4 9.06 9.06 0 0 1-4-.9L3 21l1.9-4.5a8.38 8.38 0 0 1-.9-4A8.5 8.5 0 0 1 12.5 4 8.38 8.38 0 0 1 21 11.5z"/></svg>`;
export const MORE_ICON = `<svg ${S}><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></svg>`;
export const CHEVRON_UP_ICON = `<svg ${S}><path d="m18 15-6-6-6 6"/></svg>`;
export const CHEVRON_DOWN_ICON = `<svg ${S}><path d="m6 9 6 6 6-6"/></svg>`;
export const SIDEBAR_ICON = `<svg ${S}><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/></svg>`;
// V2-928 — the agent's face (presence) on/off: a face, and the same face crossed out.
export const FACE_ICON = `<svg ${S}><circle cx="12" cy="12" r="9"/><circle cx="9" cy="10" r="1" fill="currentColor"/><circle cx="15" cy="10" r="1" fill="currentColor"/><path d="M8.5 14.5a4.5 4.5 0 0 0 7 0"/></svg>`;
export const FACE_OFF_ICON = `<svg ${S}><circle cx="12" cy="12" r="9"/><circle cx="9" cy="10" r="1" fill="currentColor"/><circle cx="15" cy="10" r="1" fill="currentColor"/><path d="M8.5 14.5a4.5 4.5 0 0 0 7 0"/><path class="face-slash" d="m4 4 16 16"/></svg>`;
// V2-952 — the media vocabulary (video and music widgets share these; table in widgets/ICONS.md).
export const CAPTIONS_ICON = `<svg ${S}><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M10 10.5a2 2 0 1 0 0 3"/><path d="M17 10.5a2 2 0 1 0 0 3"/></svg>`;
export const FULLSCREEN_ICON = `<svg ${S}><path d="M8 3H5a2 2 0 0 0-2 2v3"/><path d="M21 8V5a2 2 0 0 0-2-2h-3"/><path d="M3 16v3a2 2 0 0 0 2 2h3"/><path d="M16 21h3a2 2 0 0 0 2-2v-3"/></svg>`;
export const EYE_ICON = `<svg ${S}><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>`;
export const BAN_ICON = `<svg ${S}><circle cx="12" cy="12" r="10"/><path d="m4.9 4.9 14.2 14.2"/></svg>`;
export const AUTOPLAY_ICON = `<svg ${S}><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="m10 9 5 3-5 3z"/></svg>`;
export const QUEUE_ADD_ICON = `<svg ${S}><path d="M3 6h13"/><path d="M3 12h9"/><path d="M3 18h7"/><path d="M18 13v8"/><path d="M14 17h8"/></svg>`;
