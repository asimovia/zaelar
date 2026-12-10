// Cycling — «Segments» (V2-961 §3.4), ONE kit screen at (segments, part). Its parts are the list of his segments and
// «New segment» (the ride to draw one on), switched in place by the kit's one strip. Both come from internal reads over
// EVERY segment or ride, paged by cursor: `segments_page` (segment_page.py: sorted there; each PR, latest time and
// count as he is compared now) and `rides_page` with `long_enough` (rides.py). Rows are keyed by id and patched. What
// makes them read again is ONE fact, `saved_rev`; a push that brings no new one patches nothing. Redrawing a segment
// lands on «New segment» with the segment kept (`nav.local.redoSeg`): the list is not offered then.

import { tt, txt, btn, dash, fmtSec, fmtKm, fmtDelta, date, topbar } from "./util.js";
import { tabs } from "./kit.js";

export const PARTS = ["list", "new"];
const LABEL = { list: () => tt("your_segments", null, "Your segments"), new: () => tt("new_segment", null, "New segment") };
const SORTS = [["ridden", "sort_ridden", "Most ridden"], ["newest", "sort_newest", "Newest"], ["longest", "sort_longest", "Longest"]];
const SIZE = 20;
const blank = () => ({ rows: [], next: null, total: 0, loaded: false, busy: false, gen: 0 });
// What the lists hold (module state: a return from a segment's page finds them as they were).
const L = { sort: "ridden", lists: { list: blank(), new: blank() }, rev: null, ctx: null, nav: null };
const fetchOf = (p, cursor) => (p === "list" ? L.ctx.action("segments_page", { cursor, sort: L.sort })
  : L.ctx.action("rides_page", { cursor, long_enough: true }));

// Pages from the first until as many rows as were shown are held; a read asked while another is out wins (`gen`).
async function readAgain(h, p) {
  const s = L.lists[p], gen = ++s.gen, want = Math.max(SIZE, s.rows.length);
  s.busy = true; paint(h, p);
  let rows = [], next = null, r = null;
  do { r = await fetchOf(p, next); if (!r || !r.ok) break; rows = rows.concat(r.rows || []); next = r.next; }
  while (next && rows.length < want);
  if (gen !== s.gen) return;
  s.busy = false;
  if (r && r.ok) Object.assign(s, { rows, next, total: r.total != null ? r.total : r.matching || 0, loaded: true });
  paint(h, p);
}

async function moreOf(h, p) {
  const s = L.lists[p];
  if (s.busy || !s.next) return;
  const gen = s.gen; s.busy = true; paint(h, p);
  const r = await fetchOf(p, s.next);
  if (gen !== s.gen) return;
  s.busy = false;
  if (r && r.ok) { s.rows = s.rows.concat(r.rows || []); s.next = r.next; }
  paint(h, p);
}

function segNode() {
  const n = btn("cy-rowbtn cy-card cy-hrow cy-segrow", null, () => L.nav.go("segment", { segment: n._id }));
  const top = txt("div", "cy-row-top"); top.appendChild(txt("strong", "cy-hseg-n")); top.appendChild(txt("span", "cy-hseg-d"));
  n.appendChild(top); n.appendChild(txt("div", "cy-row-sub"));
  return n;
}

function patchSeg(n, s) {
  n._id = s.id;
  const [top, sub] = n.children, dl = s.last_delta_sec;
  top.children[0].textContent = s.name || tt("segment", null, "Segment");
  top.children[1].textContent = dl == null ? "" : dl <= 0 ? tt("pr_badge", null, "🏆 PR") : "+" + fmtDelta(dl);
  top.children[1].className = "cy-hseg-d" + (dl != null && dl <= 0 ? " is-pr" : "");
  sub.textContent = [fmtKm((s.distance_m || 0) / 1000) + " km", s.grade_pct != null ? s.grade_pct + " %" : "",
    tt("pr_short", { t: s.pr_time_sec ? fmtSec(s.pr_time_sec) : dash }, "PR {t}"),
    tt("n_attempts", { n: s.attempts || 0 }, "{n} attempts")].filter(Boolean).join(" · ");
}

function rideNode() {
  const n = btn("cy-rowbtn cy-card cy-hrow", null, () => L.nav.go("editor", { ride: n._id }));
  const body = txt("div"); body.appendChild(txt("strong")); body.appendChild(txt("div", "cy-row-sub"));
  n.appendChild(body); n.appendChild(txt("span", "cy-muted", "→"));
  return n;
}

function patchRide(n, r) {
  n._id = r.id;
  const [title, sub] = n.firstChild.children;
  title.textContent = r.name || date(r.started_at, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  sub.textContent = [r.name ? date(r.started_at, { day: "numeric", month: "short" }) : "", r.locality || "",
    fmtKm(r.distance_km) + " km", fmtSec(r.moving_sec != null ? r.moving_sec : r.duration_sec)].filter(Boolean).join(" · ");
}

const ROW = { list: [segNode, patchSeg], new: [rideNode, patchRide] };

function section(h, p, box) {
  const u = h.ui[p] = { rows: new Map() };
  if (p === "list") {
    const chips = txt("div", "cy-rchips"); chips.setAttribute("role", "group");
    u.sorts = SORTS.map(([k, key, fb]) => {
      const c = btn("cy-pill", tt(key, null, fb), () => { L.sort = k; readAgain(h, "list"); }); chips.appendChild(c); return [k, c];
    });
    box.appendChild(chips);
  } else {
    box.appendChild(txt("div", "cy-card cy-muted", tt("pick_help", null,
      "Choose an earlier ride to mark the segment's start and end on it. Rides under 1 minute or 500 m are left out (they are usually tests).")));
  }
  u.count = txt("div", "cy-muted cy-rcount"); box.appendChild(u.count);
  u.list = txt("div", "cy-list"); box.appendChild(u.list);
  u.more = btn("cy-btn2 cy-rmore", tt("more", null, "More"), () => moreOf(h, p)); box.appendChild(u.more);
  u.empty = txt("div", "cy-card cy-muted"); box.appendChild(u.empty);
}

function paint(h, p) {
  const u = h.ui[p], s = L.lists[p], [make, patch] = ROW[p];
  if (u.sorts) for (const [k, c] of u.sorts) c.className = "cy-pill" + (L.sort === k ? " is-on" : "");
  const keep = new Set();
  for (const r of s.rows) {
    let n = u.rows.get(r.id);
    if (!n) { n = make(); u.rows.set(r.id, n); }
    patch(n, r); keep.add(r.id); u.list.appendChild(n);
  }
  for (const [id, n] of u.rows) if (!keep.has(id)) { n.remove(); u.rows.delete(id); }
  // «Loading…» only while there is nothing to count: a new revision keeps the count it had until its read lands
  u.count.textContent = !s.loaded && !s.rows.length ? tt("loading", null, "Loading…") : p === "list"
    ? tt("n_segments", { n: s.total }, "{n} segments") : tt("bike_rides", { n: s.total }, "{n} rides");
  u.more.hidden = !s.next; u.more.disabled = s.busy;
  u.empty.hidden = !s.loaded || s.rows.length > 0;
  u.empty.textContent = p === "list" ? tt("no_segments", null, "No segments yet: create one from a ride.")
    : tt("no_rides_for_seg", null, "No ride long enough yet.");
}

function header(h, a, redo) {
  if (h.redo === redo) return;
  h.redo = redo; h.head.textContent = "";
  h.head.appendChild(topbar(tt("back", null, "Back"), () => a.nav.back(redo ? "segment" : "menu"),
    redo ? tt("redo_path", null, "Redo the path") : tt("name_segments", null, "Segments")));
}

export const SEGMENTS = {
  inPlace: true,
  mount(box, a) {
    const h = box._h = { ui: {}, sec: {}, redo: undefined };
    h.head = txt("div"); box.appendChild(h.head);
    h.parts = txt("div", "cy-ptabs"); h.parts.setAttribute("data-strip", "1"); box.appendChild(h.parts);
    for (const p of PARTS) { h.sec[p] = txt("div", "cy-sg-sec"); section(h, p, h.sec[p]); box.appendChild(h.sec[p]); }
    SEGMENTS.update(box, a);
  },
  update(box, a) {
    const h = box._h, redo = a.nav.local.redoSeg || null;
    L.ctx = a.ctx; L.nav = a.nav;
    header(h, a, redo);
    const p = redo ? "new" : PARTS.includes(a.part) ? a.part : "list";
    tabs(h.parts, PARTS.map((id) => ({ id, base: "cy-ptab", label: LABEL[id]() })), p,
      (id) => a.nav.go("segments", { part: id, replace: true }));
    h.parts.hidden = !!redo;
    for (const k of PARTS) h.sec[k].hidden = k !== p;
    if (a.d.saved_rev !== L.rev) {               // the saved things moved: what is out or held is read again
      L.rev = a.d.saved_rev;
      for (const k of PARTS) Object.assign(L.lists[k], { loaded: false, busy: false, gen: L.lists[k].gen + 1 });
    }
    if (!L.lists[p].loaded && !L.lists[p].busy) readAgain(h, p); else paint(h, p);
    a.shown = "";
  },
  unmount(box) { box._h = null; box.textContent = ""; },
};
