// side/procesos/model.js — what each row of the «Procesos» column SAYS, with no DOM and no imports; the view paints it.

// The sub-tabs in his reading order: happening now, repeating, waiting for its moment. A task that ended is not one any
// more: it leaves the queue for his short-term memory (INI-078 Q-2), so there is no «done» tab.
export const SUBTABS = Object.freeze(["live", "recurring", "scheduled"].map((id) => {
  const k = "chat.sub" + id[0].toUpperCase() + id.slice(1);
  return { id, label: k, empty: k + "Empty" };
}));

export function dur(ms) {
  const s = Math.max(0, Math.round(ms / 1000)), m = Math.floor(s / 60);
  return s < 60 ? s + " s" : m < 60 ? m + " min" : Math.floor(m / 60) + " h " + (m % 60) + " min";
}

export function ago(ts, now, t) {           // `ts` in epoch seconds, like Python's time.time()
  if (!ts) return "";
  const s = Math.max(0, now / 1000 - Number(ts)), d = Math.floor(s / 86400);
  if (s < 60) return t("chat.agoNow");
  if (s < 3600) return t("chat.agoMinutes", { n: Math.floor(s / 60) });
  if (s < 86400) return t("chat.agoHours", { n: Math.floor(s / 3600) });
  return d === 1 ? t("chat.agoYesterday") : t("chat.agoDays", { n: d });
}

// The live row is the SAME row the orb's chips use, so the two cannot disagree about a running task. The table
// stores epoch SECONDS, the chip milliseconds.
export const taskToChip = (r) => ({
  id: r.id, session: r.session || "", title: r.title || r.goal || "", note: r.note || r.phase || "", num: r.num || null,
  queued: r.state === "pending",
  startedAt: r.started_at ? r.started_at * 1000 : null, pct: typeof r.pct === "number" ? r.pct : -1, stepTag: "",
  waiting: (r.state === "waiting" && r.waiting_for !== "reply") || r.waiting_on === "user", reply: r.waiting_for === "reply",
  paused: !!r.paused, internal: r.visible === false,
  silentS: typeof r.silent_s === "number" ? r.silent_s : 0, attempts: r.attempts || 0,
  scheduled: !!r.scheduled, fire: r.fire || 0,      // INI-090 S1 — a timed task, here only while it fires
});

// V2-608 F7 — the title holds still; what the worker does now goes under it (only when it adds something), and the
// facts after. The state belongs beside the title. V2-776 D5: the pulse's view (silent a minute or more, restarted N times).
export function liveView(task, now, t, lang) {
  const k = task.waiting ? 0 : task.reply ? 1 : task.paused ? 2 : task.queued ? 4 : 3;     // reply: INI-042 #26
  // INI-078 S3 — its #number, the one the agent names it by: «stop the 7» is the same task here and there
  const note = (task.note || "").trim(), at = task.startedAt;
  const title = (task.title || "").trim() || note || t("chat.working");
  const meta = [
    task.scheduled ? t("chat.procScheduledFire", { n: task.fire || 1 }) : "",   // ⏰ not something he just asked for
    task.stepTag || "",
    (typeof task.pct === "number" && task.pct >= 0 ? task.pct + "%" : ""),
    at ? t("chat.procElapsed", { t: dur(now - at) }) : "",
    at ? t("chat.procSince", { t: new Date(at).toLocaleTimeString(lang || "en", { hour: "2-digit", minute: "2-digit" }) }) : "",
    (task.silentS >= 60 ? t("chat.procSilent", { t: dur(task.silentS * 1000) }) : ""),
    (task.attempts > 0 ? t("chat.procRestarted", { n: task.attempts }) : ""),
  ].filter(Boolean);
  return { cls: "live " + ["waiting", "reply", "paused", "run", "queued"][k] + (task.scheduled ? " timed" : ""),
           glyph: task.scheduled ? "⏰" : ["⏳", "✉", "⏸", "●", "◌"][k],
           state: t(["chat.waitingYou", "chat.sentAwaitingReply", "chat.paused", "chat.running", "chat.queuedInLine"][k]),
           title: (task.num ? "#" + task.num + " " : "") + title,
           note: note && note !== title ? note : "", meta };
}

// A periodic or timed row: its cadence and its next moment — «will this still happen, and when». A timed task
// (INI-090 S1) says it by its #n, with its next ring read from its clock, until when it lives and what it last said.
export function schedView(task, t, lang) {
  const sch = task.schedule || {}, at = task.next_run || sch.next_run, next = at ? new Date(at * 1000) : null;
  const when = (d) => d.toLocaleString(lang || "en", { weekday: "short", hour: "2-digit", minute: "2-digit" });
  const last = (task.last_result || "").trim();
  const meta = [task.cadence || sch.display || "", next ? t("chat.taskNextRun", { t: when(next) }) : "",
    task.lives_until && task.scheduled && task.mode === "recurring" ? t("chat.taskUntil", { t: when(new Date(task.lives_until * 1000)) }) : "",
    last ? "«" + (last.length > 60 ? last.slice(0, 59) + "…" : last) + "»" : ""];
  const title = (task.scheduled && task.num ? "#" + task.num + " " : "") + (task.title || task.goal || task.id);
  return { cls: "sched", glyph: task.scheduled ? "⏰" : "⏱", title, meta: meta.filter(Boolean).join(" · ") };
}
