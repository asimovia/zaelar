// bar-order.js — THE ONE ORDER of the bottom bar's controls, read by the phone dock (mobile/app/shell/DockBar.js) and
// the desktop bar (components/WidgetRail.js). The two shells used to declare their bar each on its own and the desktop
// drifted from the phone (operator, 2026-12-10, build 206). One declaration now: each shell maps an id to its own
// element, skips an id it lacks, and puts every control it has that is not declared on a side into its menu.
//   left — from the EDGE to the centre · centre — the mic (it replaced the orb, V2-956 T7) · right — centre to EDGE
//   menu — the quick switches the ☰ carries on both shells
export const BAR = Object.freeze({
  left: Object.freeze(["menu", "chat", "bot"]),
  centre: "mic",
  right: Object.freeze(["spk", "uilock", "apps"]),
  menu: Object.freeze(["cam", "lock"]),
});

/** No side carries more than this; what a shell would put past it goes to its menu. */
export const MAX_A_SIDE = 4;

/** Where each id a shell offers sits: `{left, centre, right, menu}` of ids, in the declared order. An undeclared id
 *  goes to the menu after the declared menu ids, in the order the shell offered it. */
export function barSides(have, max = MAX_A_SIDE) {
  const ids = [...have], has = (id) => ids.includes(id);
  const left = BAR.left.filter(has), right = BAR.right.filter(has);
  const placed = new Set([...BAR.left, BAR.centre, ...BAR.right, ...BAR.menu]);
  const menu = [...BAR.menu.filter(has), ...left.slice(max), ...right.slice(max), ...ids.filter((id) => !placed.has(id))];
  return { left: left.slice(0, max), centre: has(BAR.centre) ? BAR.centre : null, right: right.slice(0, max), menu };
}
