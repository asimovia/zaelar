// Cycling — one ride's page: the route on the map, its figures, the analysis (moving time, climb), heart-rate and
// elevation profiles, the 1-km splits, the segments it crossed (with the PR delta), and the GPS gaps it has with the
// way to rebuild them along real roads. Its data comes from the `ride_detail` action (the card cannot fetch).

import { tt, txt, btn, dash, fmtSec, fmtKm, date, rideTitle, titleBar, stat, sparkline } from "./util.js";
import { tileMap } from "./map.js";
import { bikePicker } from "./bikes.js";

const card = (title) => { const c = txt("div", "cy-card"); if (title) c.appendChild(txt("h3", "cy-h3 cy-flush", title)); return c; };

export function renderDetail(el, det, ctx, nav, d = {}) {
  const r = det.ride;
  el.appendChild(titleBar(nav, () => nav.back("history"), { value: r.name, shown: rideTitle(r) }, tt("name_ph", null, "Name this ride"),
    (name) => ctx.action("rename_ride", { ride: String(r.id), name }),
    async () => { await ctx.action("delete_ride", { ride: String(r.id) }); nav.go("history", { replace: true }); }, tt("delete_ride", null, "Delete ride")));
  const sub = [date(r.started_at, { weekday: "long", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })];
  if (r.locality) sub.push(r.locality);
  if (r.weather_temp_c != null) sub.push(Math.round(r.weather_temp_c) + "°C");
  el.appendChild(txt("div", "cy-subtitle", sub.join(" · ")));

  if (det.route && det.route.length) {
    const mc = txt("div", "cy-card cy-mapcard"), box = txt("div", "cy-mapbox cy-mapbox-ride");
    mc.appendChild(box);
    el.appendChild(mc);
    const pts = det.route.map((p) => [p[0], p[1]]);
    tileMap(box, { lines: [{ pts, cls: "cy-route" }], dots: [{ at: pts[0], cls: "cy-start" }, { at: pts[pts.length - 1], cls: "cy-fin" }], fitTo: pts },
      "ride:" + r.id + ":" + pts.length);
  } else {
    el.appendChild(txt("div", "cy-card cy-muted", tt("no_gps", null, "No GPS data")));
  }

  const p1 = card();
  const g = txt("div", "cy-stats");
  g.appendChild(stat(fmtSec(r.duration_sec || 0), tt("time", null, "TIME")));
  g.appendChild(stat(fmtKm(r.distance_km || 0), tt("dist_km", null, "DIST. (km)")));
  g.appendChild(stat(r.avg_speed_kmh != null ? Number(r.avg_speed_kmh).toFixed(2) : dash, tt("avg_kmh", null, "AVG (km/h)")));
  g.appendChild(stat(r.max_speed_kmh != null ? Number(r.max_speed_kmh).toFixed(2) : dash, tt("max_kmh", null, "MAX (km/h)")));
  g.appendChild(stat(r.avg_hr ? String(r.avg_hr) : dash, tt("hr_avg", null, "♥ AVG")));
  g.appendChild(stat(r.max_hr ? String(r.max_hr) : dash, tt("hr_max", null, "♥ MAX")));
  p1.appendChild(g);
  if (det.trackpoint_count) {
    p1.appendChild(txt("div", "cy-note cy-left", tt("tps", { n: det.trackpoint_count }, "Trackpoints: {n}") +
      (det.reconstructed_count ? " · " + tt("tps_rebuilt", { n: det.reconstructed_count }, "{n} rebuilt") : "")));
  }
  const bk = txt("div", "cy-bikerow");                      // the bike this ride was on; «unassigned» until he says
  bk.setAttribute("data-strip", "1");
  bk.appendChild(txt("span", "cy-muted", tt("riding_on", null, "Bike")));
  bk.appendChild(bikePicker(d, ctx, { ride: r.id, current: r.bike_id }));
  p1.appendChild(bk);
  el.appendChild(p1);

  if (det.stats) {
    const p2 = card(tt("analysis", null, "Analysis"));
    const g2 = txt("div", "cy-stats");
    g2.appendChild(stat(fmtSec(det.stats.moving_time_sec || 0), tt("moving", null, "MOVING TIME")));
    g2.appendChild(stat((det.stats.elevation_gain_m || 0) + " m", tt("elev_up", null, "CLIMB +")));
    g2.appendChild(stat((det.stats.elevation_loss_m || 0) + " m", tt("elev_down", null, "DESCENT −")));
    p2.appendChild(g2);
    if ((det.hr || []).length > 1) {
      p2.appendChild(txt("div", "cy-lbl", tt("hr_profile", null, "Heart rate")));
      p2.appendChild(sparkline(det.hr, "cy-spark-hr"));
    }
    if ((det.elevation || []).length > 1) {
      p2.appendChild(txt("div", "cy-lbl", tt("elev_profile", null, "Elevation")));
      p2.appendChild(sparkline(det.elevation, "cy-spark-elev"));
    }
    el.appendChild(p2);
  }

  if ((det.splits || []).length) {
    const p3 = card(tt("splits", null, "Splits · every km"));
    const ul = txt("div", "cy-splits");
    for (const s of det.splits) {
      const li = txt("div", "cy-split");
      li.appendChild(txt("span", "cy-split-n", tt("split_km", { n: s.idx }, "{n} km")));
      li.appendChild(txt("span", "cy-split-t", fmtSec(s.duration_sec)));
      li.appendChild(txt("span", "cy-split-s", s.avg_speed_kmh + " km/h"));
      li.appendChild(txt("span", "cy-muted", s.elevation_gain_m ? "+" + s.elevation_gain_m + "m" : ""));
      li.appendChild(txt("span", "cy-muted", s.avg_hr ? "♥ " + s.avg_hr : ""));
      ul.appendChild(li);
    }
    p3.appendChild(ul);
    el.appendChild(p3);
  }

  const p4 = card(tt("segs_in_ride", null, "Segments on this ride"));
  if ((det.attempts || []).length) {
    const segs = txt("div", "cy-rsegs");
    p4.appendChild(segs);
    for (const a of det.attempts) {
      const row = btn("cy-rowbtn cy-rseg", null, () => nav.go("segment", { segment: a.segment_id }));
      const top = txt("div", "cy-row-top");
      top.appendChild(txt("strong", null, a.segment_name || tt("segment", null, "Segment")));
      if (a.is_pr) top.appendChild(txt("span", "cy-pr-badge", tt("pr_badge", null, "🏆 PR")));
      row.appendChild(top);
      const bits = [fmtSec(a.time_sec)];
      if (a.distance_m) bits.push((a.distance_m / 1000).toFixed(2) + " km");
      if (a.avg_speed_kmh) bits.push(a.avg_speed_kmh + " km/h");
      if (a.avg_hr) bits.push("♥ " + a.avg_hr);
      if (a.pr_time_sec && a.time_sec !== a.pr_time_sec) bits.push("Δ " + (a.time_sec > a.pr_time_sec ? "+" : "−") + fmtSec(Math.abs(a.time_sec - a.pr_time_sec)));
      row.appendChild(txt("div", "cy-row-sub", bits.join(" · ")));
      segs.appendChild(row);
    }
  } else {
    p4.appendChild(txt("div", "cy-muted", tt("no_segs_in_ride", null, "You did not ride through any known segment on this ride.")));
  }
  el.appendChild(p4);

  if (det.trackpoint_count) {
    const p5 = card(tt("gaps", null, "GPS gaps"));
    p5.appendChild(txt("div", "cy-note cy-left", tt("gaps_help", null,
      "If the phone slept or its app was closed, the GPS has holes. This rebuilds the lost stretches along real roads.")));
    const gaps = det.gaps || [];
    p5.appendChild(txt("div", "cy-note cy-left", tt("gaps_found", { n: gaps.length }, "{n} gap(s) over 30 s")));
    for (const gp of gaps.slice(0, 5)) p5.appendChild(txt("div", "cy-muted", "· " + tt("gap_line", { t: fmtSec(gp.gap_sec) }, "{t} without readings")));
    if (nav.local.recon) {
      const rr = nav.local.recon;
      p5.appendChild(txt("div", "cy-note cy-left", tt("recon_done", { f: rr.gaps_filled, n: rr.gaps_found, p: rr.trackpoints_inserted,
        km: ((rr.distance_added_m || 0) / 1000).toFixed(2) }, "Rebuilt {f}/{n} · {p} virtual points · +{km} km")));
    }
    const b = btn("cy-cta", nav.local.reconBusy ? tt("rebuilding", null, "Rebuilding…") : tt("rebuild", null, "Rebuild and save"), async () => {
      nav.local.reconBusy = true; nav.repaint();
      const res = await ctx.action("reconstruct_gaps", { ride: String(r.id) });
      nav.local.reconBusy = false; nav.local.recon = res && res.ok ? res : null;
      nav.repaint();                               // the page reads again when the saved ride moves (`rides_rev`)
    });
    b.disabled = !gaps.length || !!nav.local.reconBusy;
    const gr = txt("div", "cy-gaprow"); gr.appendChild(b);
    p5.appendChild(gr);
    el.appendChild(p5);
  }

  el.appendChild(btn("cy-btn2", tt("make_segment", null, "Create a segment from this ride"), () => nav.go("editor", { ride: r.id })));
}
