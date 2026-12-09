// Cycling — the rides screen (`history`): every ride, one row each, newest first.

import { tt, txt, btn, confirmBtn, dash, fmtSec, fmtKm, date, topbar } from "./util.js";

// Every ride, as the source's list: the day, one line of figures, the town and the heart rate under it.
export function renderHistory(el, d, ctx, nav) {
  el.appendChild(topbar(tt("back", null, "Back"), () => nav.back("menu"), tt("rides", null, "Rides")));
  const list = txt("div", "cy-list");
  for (const r of d.rides || []) {
    const row = txt("div", "cy-hist");
    row.appendChild(txt("div", "cy-hist-time", date(r.started_at, { day: "numeric", month: "short" })));
    const body = btn("cy-rowbtn", null, () => nav.go("ride", { ride: r.id }));
    body.appendChild(txt("div", "cy-hist-desc", (r.name ? r.name + " · " : "") + fmtKm(r.distance_km || 0) + " km · " + fmtSec(r.duration_sec || 0) +
      " · " + (r.avg_speed_kmh ? Number(r.avg_speed_kmh).toFixed(1) : dash) + " km/h"));
    body.appendChild(txt("div", "cy-muted", (r.locality ? r.locality + " · " : "") + tt("hr_line", { avg: r.avg_hr || dash, max: r.max_hr || dash }, "HR avg {avg} · max {max}")));
    row.appendChild(body);
    row.appendChild(r.status === "active" ? txt("span", "cy-hist-on", tt("active", null, "active")) : txt("span"));
    row.appendChild(r.status !== "active" ? confirmBtn("cy-link cy-danger", "🗑", () => ctx.action("delete_ride", { ride: String(r.id) }), tt("delete_ride", null, "Delete ride")) : txt("span"));
    list.appendChild(row);
  }
  if (!(d.rides || []).length) list.appendChild(txt("div", "cy-card cy-muted", tt("no_rides_yet", null, "No rides recorded yet.")));
  el.appendChild(list);
}
