// Cycling — what the ride's page changes of the ride (V2-961 P4b). Trim: the charts' scrubber marks a start and/or an
// end in TIME (the series' `t`, moved onto the ride's clock), sent as the stretch to keep, and «Cut» asks once in place like any
// destructive button; the engine cuts and works the figures and segment times out again (`trim_ride`), and the page
// reads again by itself when the saved rides move. Export: the ride's FULL track as a GPX file, offered only where the
// host can hand a file over — a desktop browser (`device.details()`); on a phone the hand-off is not proven.

import { tt, txt, btn, confirmBtn, fmtSec } from "./util.js";

const ERR = { saved_before_trim: () => tt("trim_old", null, "This ride was saved before its pauses were kept: it cannot be cut."),
  too_short: () => tt("trim_short", null, "That would leave less than a minute."),
  nothing_to_cut: () => tt("trim_nothing", null, "Mark a start or an end first."),
  nothing_to_restore: () => tt("trim_none", null, "Nothing to put back.") };
const said = (res, ok) => (res && res.ok ? ok() : (ERR[res && res.error] || (() => (res && res.error) || ""))());

// h: the page's handles (h.i is the scrubber's row, h.C the columns); a: the screen's args.
export function trimBar(box, det, h, a) {
  const C = h.C, rows = det.series || [], T = h.trim = { from: null, to: null };
  const c = txt("div", "cy-card cy-trim"), line = txt("div", "cy-trim-line"), note = txt("div", "cy-note cy-left");
  c.appendChild(txt("h3", "cy-h3 cy-flush", tt("trim", null, "Trim the ride")));
  const show = () => {
    line.textContent = tt("trim_from_to", { a: T.from == null ? "—" : fmtSec(T.from), b: T.to == null ? "—" : fmtSec(T.to) }, "Start {a} · End {b}");
    cut.disabled = T.from == null && T.to == null;
  };
  const here = () => (rows[h.i || 0] || [])[C.t];
  const row = txt("div", "cy-trim-row");
  row.appendChild(btn("cy-btn2", tt("trim_start", null, "Start here"), () => { T.from = here(); if (T.to != null && T.to <= T.from) T.to = null; show(); }));
  row.appendChild(btn("cy-btn2", tt("trim_end", null, "End here"), () => { T.to = here(); if (T.from != null && T.from >= T.to) T.from = null; show(); }));
  const cut = confirmBtn("cy-cta cy-danger", tt("trim_cut", null, "Cut"), async () => {
    cut.disabled = true;
    const off = det.t_from_start_s || 0;                                         // the series' t=0 on the ride's clock
    const res = await a.ctx.action("trim_ride", { ride: String(det.ride.id), ...(T.from != null ? { from_s: T.from + off } : {}),
      ...(T.to != null ? { to_s: T.to + off } : {}) });
    note.textContent = said(res, () => tt("trim_done", null, "Cut. Figures and segment times worked out again."));
    T.from = T.to = null; show();
  });
  row.appendChild(cut);
  c.appendChild(line); c.appendChild(row);
  if (det.restorable) c.appendChild(confirmBtn("cy-btn2", tt("trim_restore", null, "Undo the cuts"), async () => {     // the way back
    note.textContent = said(await a.ctx.action("restore_ride", { ride: String(det.ride.id) }), () => tt("trim_restored", null, "Back as it was saved."));
  }));
  note.textContent = tt("trim_note", null, "Its figures and segment times are worked out again: a record can appear or go. The ride as it was saved can be put back.");
  c.appendChild(note);
  show();
  box.appendChild(c);
}

// The one place that decides whether the host can hand a file over: today a desktop browser by its details; when the
// host declares it (the device door), this line reads that instead.
const handsFilesOver = (info) => !!info && info.platform === "web" && info.form === "desktop";

export async function gpxButton(box, det, a) {
  const info = await Promise.resolve(a.ctx.device && a.ctx.device()).then((d) => d && d.details && d.details()).catch(() => null);
  if (!handsFilesOver(info)) return;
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
