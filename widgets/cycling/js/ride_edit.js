// Cycling — what the ride's page changes of the ride (V2-961 P4b). Trim: the charts' scrubber marks a start and/or an
// end in TIME (the series' `t`), sent as the seconds cut off each end, and «Cut» asks once in place like any
// destructive button; the engine cuts and works the figures and segment times out again (`trim_ride`), and the page
// reads again by itself when the saved rides move. Export: the ride's FULL track as a GPX file, offered only where the
// host can hand a file over — a desktop browser (`device.details()`); on a phone the hand-off is not proven.

import { tt, txt, btn, confirmBtn, fmtSec } from "./util.js";

const ERR = { saved_before_trim: () => tt("trim_old", null, "This ride was saved before its pauses were kept: it cannot be cut."),
  too_short: () => tt("trim_short", null, "That would leave less than a minute."),
  nothing_to_cut: () => tt("trim_nothing", null, "Mark a start or an end first.") };

// h: the page's handles (h.i is the scrubber's row, h.C the columns); a: the screen's args.
export function trimBar(box, det, h, a) {
  const C = h.C, rows = det.series || [], T = h.trim = { from: null, to: null };
  const c = txt("div", "cy-card cy-trim"), line = txt("div", "cy-trim-line"), note = txt("div", "cy-note cy-left");
  c.appendChild(txt("h3", "cy-h3 cy-flush", tt("trim", null, "Trim the ride")));
  const said = () => {
    line.textContent = tt("trim_from_to", { a: T.from == null ? "—" : fmtSec(T.from), b: T.to == null ? "—" : fmtSec(T.to) }, "Start {a} · End {b}");
    cut.disabled = T.from == null && T.to == null;
  };
  const here = () => (rows[h.i || 0] || [])[C.t];
  const row = txt("div", "cy-trim-row");
  row.appendChild(btn("cy-btn2", tt("trim_start", null, "Start here"), () => { T.from = here(); if (T.to != null && T.to <= T.from) T.to = null; said(); }));
  row.appendChild(btn("cy-btn2", tt("trim_end", null, "End here"), () => { T.to = here(); if (T.from != null && T.from >= T.to) T.from = null; said(); }));
  const cut = confirmBtn("cy-cta cy-danger", tt("trim_cut", null, "Cut"), async () => {
    cut.disabled = true;
    const last = (rows[rows.length - 1] || [])[C.t] || 0;
    const res = await a.ctx.action("trim_ride", { ride: String(det.ride.id), cut_start_s: T.from || 0, cut_end_s: T.to != null ? last - T.to : 0 });
    note.textContent = res && res.ok ? tt("trim_done", null, "Cut. Figures and segment times worked out again.")
      : (ERR[res && res.error] || (() => (res && res.error) || ""))();
    T.from = T.to = null; said();
  });
  row.appendChild(cut);
  c.appendChild(line); c.appendChild(row);
  note.textContent = tt("trim_note", null, "Its figures and segment times are worked out again: a record can appear or go. The original track is kept.");
  c.appendChild(note);
  said();
  box.appendChild(c);
}

export async function gpxButton(box, det, a) {
  const info = await Promise.resolve(a.ctx.device && a.ctx.device()).then((d) => d && d.details && d.details()).catch(() => null);
  if (!info || info.platform !== "web" || info.form !== "desktop") return;        // only where a file can be handed over
  box.appendChild(btn("cy-btn2", tt("export_gpx", null, "Export GPX"), async () => {
    const r = await a.ctx.action("ride_gpx", { ride: String(det.ride.id) });
    if (!r || !r.ok) return;
    const url = URL.createObjectURL(new Blob([r.gpx], { type: "application/gpx+xml" }));
    const link = document.createElement("a");
    link.href = url; link.download = (r.name || "ride").replace(/[^\p{L}\p{N} _-]+/gu, "").trim() + ".gpx";
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }));
}
