import { button, empty, list, row } from "kit"

export function render(root, data, host) {
  const line = (t) => row({ title: t.label || host.t("name_of_one"), detail: clock(t, data.now) },
    button({ label: host.t(t.ends_at ? "hold" : "go_on"), onPress: () => host.act(t.ends_at ? "pause" : "resume", { id: t.id }) }),
    button({ label: host.t("end"), onPress: () => host.act("stop", { id: t.id }) }))
  root.replaceChildren(data.timers.length ? list({}, ...data.timers.map(line)) : empty({ text: host.t("none") }))
}

function clock(t, now) {
  const left = t.ends_at ? Math.max(0, t.ends_at - now) : t.left
  return `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`
}
