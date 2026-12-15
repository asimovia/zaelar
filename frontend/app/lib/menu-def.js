// menu-def.js — THE ONE ☰ of both shells (operator, 2026-12-15: «unifica los menús de ajustes de mobile y desktop»): which
// entries, in what order, which shell carries one alone and which only a hosted account has. The phone draws it as its ☰
// page (mobile/app/shell/MenuSheet.js), the desktop as the popup over its bar's ☰ (components/BarMenu.js); each maps an
// id to its own door (a page on the phone, a panel on the desk), never a second list.
//   ROWS — the person and the setup, top to bottom; FOOT — what has nothing to do with the session.
//   QUICK — the switches at the foot of the ☰, each only while the dock does not show it (`Dock.dockShows`).
//   LAYOUT — the desk's four gestures over its widgets (V2-552), declared desk-only here and nowhere else.
export const ROWS = Object.freeze(["energy", "account", "face", "settings", "voice", "connectors", "devices"]);
export const FOOT = Object.freeze(["feedback", "logout"]);
export const QUICK = Object.freeze(["cam", "lock", "cap"]);
export const LAYOUT = Object.freeze(["hide", "show", "compact", "fit"]);

/** Entries ONE shell carries alone; every other entry is in both. */
export const ONLY = Object.freeze({ cap: "desk", hide: "desk", show: "desk", compact: "desk", fit: "desk" });
/** Entries only a hosted account has (a self-hosted engine has no account, no sign-in, no balance). */
export const CLOUD = Object.freeze(["energy", "account", "logout"]);
/** Entries that think aloud: out of credit they leave with the voice (INI-089). */
export const THINKS = Object.freeze(["voice", "lock", "cap"]);

/** The ids of `list` this shell shows now. `cloud`: a hosted account; `free`: out of credit; `docked(id)`: the dock
 *  carries it (a quick switch is never in both places). */
export function entries(list, shell, { cloud = false, free = false, docked = () => false } = {}) {
  return list.filter((id) => (!ONLY[id] || ONLY[id] === shell) && (cloud || !CLOUD.includes(id))
    && !(free && THINKS.includes(id)) && !(QUICK.includes(id) && docked(id)));
}
