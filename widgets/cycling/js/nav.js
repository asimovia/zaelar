// Cycling — where the card is. An address is the triple the store keeps in `ui`, `show` takes and the card reports:
// (view, ride|segment, part). ONE transition, `go`, whoever asks: a tap, the strip, or a view the brain pushed. Back
// is a stack of the addresses he came through; with none, a screen goes back to the parent it declares.
//
// The strip's tabs are declared here once: each screen says which tab it lives under (`tab`) and where back goes
// when he arrived from nowhere (`parent`). A screen enters by declaring its row, never with an `if`.
// An address's NAME is the bundle's `name_<address>` (§12.1): the strip, the live pages and the digest read the same
// key, so there is no table of names and no word for two things (a test holds it in every bundle).

export const TABS = [
  { view: "menu", key: "name_menu", fb: "Home" },
  { view: "history", key: "name_history", fb: "Rides" },
  { view: "segments", key: "name_segments", fb: "Segments" },
  { view: "stats", key: "name_stats", fb: "Stats" },
  { view: "setup", key: "name_setup", fb: "Setup", gear: true },
];

export const ADDRESSES = {
  menu: { tab: "menu" },
  history: { tab: "history", parent: "menu" },
  ride: { tab: "history", parent: "history", needs: "ride" },
  editor: { tab: "history", parent: "ride", needs: "ride" },
  segments: { tab: "segments", parent: "menu" },
  segment: { tab: "segments", parent: "segments", needs: "segment" },
  stats: { tab: "stats", parent: "menu" },
  setup: { tab: "setup", parent: "menu" },
  recording: { tab: null },              // the live ride is a mode: the strip hides
};

export function address(view, p = {}) {
  const v = ADDRESSES[view] ? view : "menu";
  return { view: v, ride: p.ride != null ? p.ride : null, segment: p.segment != null ? p.segment : null,
    part: p.part != null ? p.part : null };
}

export const keyOf = (a) => [a.view, a.ride, a.segment, a.part].join(":");

// The navigation state outlives every re-render a data push causes (module state of the widget).
export function makeNav() {
  const N = { at: address("menu"), stack: [], local: {} };
  N.go = (view, p = {}) => {
    const next = address(view, p);
    if (keyOf(next) === keyOf(N.at)) return false;
    const tabRoot = TABS.some((t) => t.view === next.view);
    // From the strip a section starts afresh; leaving a thing that no longer exists (a delete) REPLACES the address.
    N.stack = tabRoot && p.fromStrip ? [] : p.replace ? N.stack : [...N.stack, N.at].slice(-20);
    if (p.replace && N.stack.length && keyOf(N.stack[N.stack.length - 1]) === keyOf(next)) N.stack.pop();
    N.at = next;
    return true;
  };
  N.back = (fallback) => {
    const prev = N.stack.pop();
    N.at = prev || address(fallback || (ADDRESSES[N.at.view] || {}).parent || "menu", { ride: N.at.ride, segment: N.at.segment });
    return true;
  };
  N.reset = (a) => { N.at = a; N.stack = []; };
  return N;
}
