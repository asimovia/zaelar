// Capture gaps (2026-11-06) — what the viewer adds to a row of the new kinds, from structured fields only: a connector's
// sender, subject, result and cause (`connector`), which tier/provider served the row (`provider`), the pulse's period numbers
// (`pulse · beat`), and what a Brain Worker's model call was HANDED beside what it answered (`model_call`); an A2A step's op,
// direction, short peer, item and reason (`a2a`, V2-866); an act's receipt says what its effect was read back as (`done`,
// and `why` when the screen had nothing to do — F-A).
export const detailMeta = (d) => [
  d.platform && d.op && `${d.platform}:${d.op}`, d.from && `from ${d.from}`, d.subject && `«${d.subject}»`,
  d.attachments && `📎${d.attachments}`, d.files && `📎${d.files}`, d.ok === false && d.error && `⚠ ${d.error}`,
  d.provider && d.provider !== d.model && (d.model ? `via ${d.provider}` : d.provider), d.kind === "pulse" && d.ticks && `${d.ticks} ticks · avg ${d.avg_ms}ms · max ${d.max_ms}ms · ${d.slow} slow`,
  d.kind === "model_call" && d.tools && d.tools.length && `tools ${d.tools.join(",")}`,
  d.kind === "a2a" && [d.op, d.dir, d.peer && `peer ${d.peer}`, d.item, d.verbs && [].concat(d.verbs).join(","),
    d.reason, d.n != null && `n ${d.n}`].filter(Boolean).join(" · "),
  d.kind === "conv_effect" && typeof d.done === "string" && `done ${d.done}${d.why ? ` (${d.why})` : ""}`,
].filter(Boolean);
export const detailText = (d, text) => (d.kind === "model_call" && d.input ? `⇐ ${d.input}  ⇒ ${text}` : text);
