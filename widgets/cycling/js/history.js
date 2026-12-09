// Cycling — «Rides», the second screen written mount-once on the kit (./kit.js). Every row comes from ONE read,
// `rides_page` (rides.py): a page of 20 by cursor, the filters (kind, year), the search and the sort run there, over
// every ride. Rows are keyed by ride id and grouped under month headers that carry the month's totals; «More» (or
// reaching it while scrolling) asks for the next page. The list and its scroll are kept when he comes back from a
// ride's page. A row's «⋯» opens a sheet with today's acts: rename, change bike, delete (asked twice). What makes it
// read again is ONE fact, `saved_rev` (rides.rev): it moves when a saved ride changes, never on a recording's batch;
// the ride being recorded takes its figures from the pushed state.

import { tt, txt, btn, confirmBtn, dash, fmtSec, fmtKm, date, topbar, icon } from "./util.js";
import { bikePicker } from "./bikes.js";
import { openSheet, closeSheet } from "./sheet.js";

const SIZE = 20;
const BOLT = [["p", "M13 2 4 14h7l-1 8 9-12h-7z"]];
// What the list shows (module state: it outlives the screen, so a return from a ride's page finds it as it was).
const L = { f: { q: "", kind: "", year: "", sort: "newest" }, rows: [], months: {}, years: [], next: null, matching: 0,
  gen: 0, busy: false, loaded: false, scroll: 0, rev: null, pushed: [], ctx: null, nav: null };

const fetchPage = (cursor) => L.ctx.action("rides_page", { cursor, ...L.f, year: L.f.year ? Number(L.f.year) : null });

// Pages from the first until `want` rows are held (a filter changed: one page; a ride changed: as many as were shown).
async function readFrom(want) {
  let rows = [], months = {}, next = null, r = null;
  do { r = await fetchPage(next); if (!r || !r.ok) return r; rows = rows.concat(r.rows || []); Object.assign(months, r.months); next = r.next; }
  while (next && rows.length < want);
  return { ...r, rows, months, next };
}

const take = (r) => Object.assign(L, { rows: r.rows, months: r.months, next: r.next, matching: r.matching || 0,
  years: r.years || [], loaded: true });

// A read asked while another is out wins: the older one's answer is dropped (`gen`).
async function reload(box, want = SIZE) {
  const gen = ++L.gen; L.busy = true; paint(box);
  const r = await readFrom(want);
  if (gen !== L.gen) return;
  L.busy = false; if (r && r.ok) take(r);
  paint(box);
}

async function more(box) {
  if (L.busy || !L.next) return;
  const gen = L.gen; L.busy = true; paint(box);
  const r = await fetchPage(L.next);
  if (gen !== L.gen) return;
  L.busy = false;
  if (r && r.ok) { L.rows = L.rows.concat(r.rows || []); Object.assign(L.months, r.months); L.next = r.next; }
  paint(box);
}

function mount(box, a) {
  L.ctx = a.ctx; L.nav = a.nav; L.pushed = a.d.rides || [];
  const h = box._h = { rows: new Map(), heads: new Map(), body: box.parentNode };
  // where he is in the list, kept while it is on screen (a host zeroes the scroller before the screen is unmounted)
  h.onScroll = () => { L.scroll = h.body.scrollTop; };
  if (h.body) h.body.addEventListener("scroll", h.onScroll, { passive: true });
  box.appendChild(topbar(tt("back", null, "Back"), () => a.nav.back("menu"), tt("name_history", null, "Rides")));
  const bar = txt("div", "cy-rfilters");
  h.q = document.createElement("input");
  h.q.type = "search"; h.q.className = "cy-rsearch"; h.q.value = L.f.q;
  h.q.placeholder = tt("search_rides", null, "Search by name or town");
  let t = null;
  h.q.oninput = () => { clearTimeout(t); t = setTimeout(() => { L.f.q = h.q.value.trim(); reload(box); }, 250); };
  bar.appendChild(h.q);
  const chips = txt("div", "cy-rchips"); chips.setAttribute("role", "group");
  h.kinds = [["", "kind_all", "All"], ["pedal", "kind_pedal", "Pedal"], ["electric", "kind_electric", "Electric"]].map(([k, key, fb]) => {
    const c = btn("cy-pill", tt(key, null, fb), () => { L.f.kind = k; reload(box); }); chips.appendChild(c); return [k, c];
  });
  bar.appendChild(chips);
  h.year = document.createElement("select"); h.year.className = "hb-select cy-ryear";
  h.year.onchange = () => { L.f.year = h.year.value; reload(box); };
  h.sort = document.createElement("select"); h.sort.className = "hb-select cy-rsort";
  for (const [v, key, fb] of [["newest", "sort_newest", "Newest"], ["longest", "sort_longest", "Longest"], ["fastest", "sort_fastest", "Fastest"]]) {
    const o = txt("option", null, tt(key, null, fb)); o.value = v; h.sort.appendChild(o);
  }
  h.sort.onchange = () => { L.f.sort = h.sort.value; reload(box); };
  const row2 = txt("div", "cy-rselects"); row2.appendChild(h.year); row2.appendChild(h.sort); bar.appendChild(row2);
  box.appendChild(bar);
  h.count = txt("div", "cy-muted cy-rcount"); box.appendChild(h.count);
  h.list = txt("div", "cy-rlist"); box.appendChild(h.list);
  h.more = btn("cy-btn2 cy-rmore", tt("more", null, "More"), () => more(box));
  box.appendChild(h.more);
  h.empty = txt("div", "cy-card cy-muted", ""); box.appendChild(h.empty);
  if (typeof IntersectionObserver === "function") {          // reaching «More» while scrolling asks for the next page
    h.io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) more(box); }, { root: box.parentNode, rootMargin: "200px" });
    h.io.observe(h.more);
  }
  h.restore = L.scroll;                                      // put back once the rows are there (paint)
  if (!L.loaded || L.rev !== a.d.saved_rev) { L.rev = a.d.saved_rev; reload(box, Math.max(SIZE, L.rows.length)); }
  else paint(box);
}

function update(box, a) {
  L.ctx = a.ctx; L.nav = a.nav; L.pushed = a.d.rides || [];
  if (a.d.saved_rev !== L.rev) { L.rev = a.d.saved_rev; reload(box, Math.max(SIZE, L.rows.length)); }
  else if (L.rows.some((r) => r.status === "active")) paint(box);      // the ride in flight: its figures from the push
}

function unmount(box) {
  const h = box._h;
  if (h && h.io) h.io.disconnect();
  if (h && h.body) h.body.removeEventListener("scroll", h.onScroll);
  box._h = null;
}

// A month's header: its name and its totals (`totals(db, "month")`, served with the page), patched in place.
function patchHead(head, key) {
  if (!head.firstChild) { head.appendChild(txt("strong")); head.appendChild(txt("span", "cy-muted")); }
  const m = L.months[key] || {};
  head.firstChild.textContent = date(key + "-15T12:00:00", { month: "long", year: "numeric" });
  // the month's sum is of ALL its rides: under a search or a kind it would sit above other rows, so only the name
  head.lastChild.hidden = !!(L.f.q || L.f.kind);
  head.lastChild.textContent = [tt("bike_rides", { n: m.rides || 0 }, "{n} rides"), fmtKm(m.km) + " km",
    fmtSec(m.time_sec || 0), "+" + (m.climb_m || 0) + " m"].join(" · ");
}

function rowNode(r, box) {
  const row = txt("div", "cy-rrow");
  const open = btn("cy-rowbtn cy-ropen", null, () => L.nav.go("ride", { ride: row._id }));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("class", "cy-rthumb"); svg.setAttribute("aria-hidden", "true");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); svg.appendChild(p);
  open.appendChild(svg);
  const t = txt("div", "cy-rtext"); t.appendChild(txt("strong", "cy-rtitle")); t.appendChild(txt("div", "cy-row-sub")); open.appendChild(t);
  const marks = txt("div", "cy-rmarks"); marks.appendChild(txt("span", "cy-rkind")); marks.appendChild(txt("span", "cy-pr-badge", "PR"));
  open.appendChild(marks);
  row.appendChild(open);
  row.appendChild(btn("cy-link cy-rmenu", "⋯", () => rowSheet(row._r, box), tt("ride_menu", null, "Ride options")));
  // the ride in flight has no «⋯»: it is ended from its own screen
  return row;
}

function patchRow(row, r) {
  row._id = r.id; row._r = r;
  const open = row.firstChild;
  open.firstChild.firstChild.setAttribute("d", r.path || "");
  const [title, sub] = open.children[1].children;
  title.textContent = r.name || date(r.started_at, { weekday: "short", day: "numeric", month: "short" });
  sub.textContent = [r.name ? date(r.started_at, { day: "numeric", month: "short" }) : "", r.locality || "",
    fmtKm(r.distance_km) + " km", r.moving_sec != null ? fmtSec(r.moving_sec) : r.duration_sec ? fmtSec(r.duration_sec) : dash]
    .filter(Boolean).join(" · ");
  const [kind, pr] = open.children[2].children;
  kind.textContent = ""; kind.title = r.kind ? tt("kind_" + r.kind, null, r.kind) : "";
  if (r.kind === "electric") kind.appendChild(icon(BOLT));
  kind.className = "cy-rkind cy-k-" + (r.kind || "none");
  pr.hidden = !r.pr;
  row.lastChild.hidden = r.status === "active";
}

// The list, patched: the same node for the same ride or month, in the read's order; what left the list goes.
function paint(box) {
  const h = box._h;
  if (!h) return;
  for (const [k, c] of h.kinds) c.className = "cy-pill" + (L.f.kind === k ? " is-on" : "");
  if (h.yearsDrawn !== L.years.join()) {
    h.yearsDrawn = L.years.join(); h.year.textContent = "";
    for (const y of [""].concat(L.years.map(String))) { const o = txt("option", null, y || tt("all_years", null, "All years")); o.value = y; h.year.appendChild(o); }
  }
  h.year.value = L.f.year; h.sort.value = L.f.sort;
  const keep = new Set();
  let month = null;
  for (const r of L.rows) {
    if (r.month && r.month !== month) {
      month = r.month; const k = "m:" + month; keep.add(k);
      let hd = h.heads.get(k); if (!hd) { hd = txt("div", "cy-rmonth"); h.heads.set(k, hd); }
      patchHead(hd, month);
      h.list.appendChild(hd);
    }
    let row = h.rows.get(r.id);
    if (!row) { row = rowNode(r, box); h.rows.set(r.id, row); }
    const live = r.status === "active" && L.pushed.find((x) => x.id === r.id);
    patchRow(row, live ? { ...r, distance_km: live.distance_km, duration_sec: live.duration_sec, moving_sec: null } : r); keep.add(r.id);
    h.list.appendChild(row);
  }
  for (const [id, n] of h.rows) if (!keep.has(id)) { n.remove(); h.rows.delete(id); }
  for (const [k, n] of h.heads) if (!keep.has(k)) { n.remove(); h.heads.delete(k); }
  h.count.textContent = L.loaded ? tt("bike_rides", { n: L.matching }, "{n} rides") : tt("loading", null, "Loading…");
  h.more.hidden = !L.next; h.more.disabled = L.busy;
  h.empty.hidden = !L.loaded || L.rows.length > 0;
  h.empty.textContent = L.f.q || L.f.kind || L.f.year ? tt("no_match", null, "No ride matches.") : tt("no_rides_yet", null, "No rides recorded yet.");
  if (h.restore != null && L.loaded && !L.busy) {
    const y = h.restore; h.restore = null; if (h.body) h.body.scrollTop = y;      // the rows are drawn: it fits
  }
}

// «⋯»: the acts a ride already has, on the ride he pointed at.
function rowSheet(r, box) {
  const ctx = L.ctx, root = box.closest ? box.closest(".hb-cycling") || box : box;
  const label = r.name || date(r.started_at, { weekday: "short", day: "numeric", month: "short" });
  openSheet(root, label, (body, close) => {
    const name = document.createElement("input");
    name.className = "hb-input"; name.value = r.name || ""; name.maxLength = 60; name.placeholder = tt("name_ph", null, "Name this ride");
    const ren = txt("div", "cy-rename"); ren.setAttribute("data-strip", "1");
    ren.appendChild(name);
    ren.appendChild(btn("cy-btn2", tt("save_name", null, "Save"), async () => {
      await ctx.action("rename_ride", { ride: String(r.id), name: name.value.trim() }); close(); }));
    body.appendChild(ren);
    const bk = txt("div", "cy-bikerow"); bk.setAttribute("data-strip", "1");
    bk.appendChild(txt("span", "cy-muted", tt("riding_on", null, "Bike")));
    bk.appendChild(bikePicker(L.bikes || {}, ctx, { ride: r.id, current: r.bike_id }));
    body.appendChild(bk);
    body.appendChild(confirmBtn("cy-btn2 cy-danger", tt("delete_ride", null, "Delete ride"), async () => {
      await ctx.action("delete_ride", { ride: String(r.id) }); closeSheet(); }));
  });
}

export const HISTORY = { mount: (box, a) => { L.bikes = a.d; mount(box, a); },
  update: (box, a) => { L.bikes = a.d; update(box, a); }, unmount };
