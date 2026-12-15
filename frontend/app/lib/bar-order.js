// bar-order.js — THE ONE ORDER of the bottom bar's controls, read by the one dock both shells mount
// (components/Dock.js; the phone's mobile/app/shell/DockBar.js, the desktop's components/WidgetRail.js). Each id maps
// to its element; an id a shell lacks is skipped, and a control it has that is declared nowhere goes to its ☰.
//   left — from the EDGE to the centre · centre — the mic (it replaced the orb, V2-956 T7) · right — centre to EDGE
//   wide — the switches only a WIDE dock carries (its container ≥ `Dock.WIDE_PX`): «only my voice» beside the wake word,
//          the camera beside the speaker (operator, 2026-12-15); a narrow dock leaves them to the ☰'s quick switches.
export const BAR = Object.freeze({
  left: Object.freeze(["menu", "chat", "bot", "lock"]),
  centre: "mic",
  right: Object.freeze(["spk", "cam", "uilock", "apps"]),
  wide: Object.freeze(["lock", "cam"]),
});

/** No side carries more than this; what a shell would put past it goes to its menu. */
export const MAX_A_SIDE = 4;

/** Where each id a shell offers sits: `{left, centre, right, menu}` of ids, in the declared order. An undeclared id
 *  goes to the menu, in the order the shell offered it. */
export function barSides(have, max = MAX_A_SIDE) {
  const ids = [...have], has = (id) => ids.includes(id);
  const left = BAR.left.filter(has), right = BAR.right.filter(has);
  const placed = new Set([...BAR.left, BAR.centre, ...BAR.right]);
  const menu = [...left.slice(max), ...right.slice(max), ...ids.filter((id) => !placed.has(id))];
  return { left: left.slice(0, max), centre: has(BAR.centre) ? BAR.centre : null, right: right.slice(0, max), menu };
}
