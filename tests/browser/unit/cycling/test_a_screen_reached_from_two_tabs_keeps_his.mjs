// A screen reached from two sections (the segment editor: from a ride, or «redraw» from a segment) lives under the
// tab he came from; with nothing behind it, under its parent's. Disarm: `tabOf` reading only the address's own tab.
import assert from "node:assert/strict";
import { makeNav, tabOf, ADDRESSES } from "../../../../widgets/cycling/js/nav.js";

const N = makeNav();
N.go("segments"); N.go("segment", { segment: "seg_a" }); N.go("editor", { ride: 3 });
assert.equal(tabOf(N), "segments", "redraw from a segment stays under Segments");
const R = makeNav();
R.go("history"); R.go("ride", { ride: 3 }); R.go("editor", { ride: 3 });
assert.equal(tabOf(R), "history", "made from a ride stays under Rides");
const C = makeNav(); C.reset({ view: "editor", ride: 3, segment: null, part: null });
assert.equal(tabOf(C), "history", "with nothing behind it, its parent's tab");
const own = (n) => (ADDRESSES[n.at.view] || {}).tab;          // the disarmed reading
assert.notEqual(own(N), "segments", "disarmed: the address's own tab alone is not where he is");
console.log("ok");
