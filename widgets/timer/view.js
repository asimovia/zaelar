import { button, empty, list, row } from "kit"

const STARTS = [60, 300, 600]
let ticking = 0

export function render(root, data, host) {
  clearInterval(ticking)
  if (!data.timers.length) {
    root.replaceChildren(empty({ text: host.t("none") }, line(STARTS.map((s) =>
      button({ label: host.t("minutes", { n: s / 60 }), onPress: () => host.act("set_timer", { seconds: s }) })))))
    return
  }
  const began = Date.now() / 1000
  const now = () => data.now + Date.now() / 1000 - began
  const faces = data.timers.map((t) => face(t, host, data.timers.length === 1))
  const tick = () => faces.forEach((f) => { f.clock.textContent = written(left(f.timer, now())) })
  root.replaceChildren(faces.length === 1 ? faces[0].whole : list({}, ...faces.map((f) => f.whole)))
  tick()
  ticking = setInterval(tick, 250)
}

function face(timer, host, alone) {
  const clock = document.createElement("div")
  clock.style.cssText = `font-weight:700;font-variant-numeric:tabular-nums;line-height:1.1;color:var(${timer.ends_at ? "--ink" : "--muted"});`
    + (alone ? `font-size:${host.size === "compact" ? 64 : 104}px` : "font-size:34px")
  const name = timer.label || host.t("name_of_one")
  const buttons = [
    button({ label: host.t(timer.ends_at ? "hold" : "go_on"), main: true, onPress: () => host.act(timer.ends_at ? "pause" : "resume", { id: timer.id }) }),
    button({ label: host.t("more"), onPress: () => host.act("add_time", { id: timer.id, seconds: 60 }) }),
    button({ label: host.t("end"), onPress: () => host.act("stop", { id: timer.id }) }),
  ]
  if (!alone) {
    const whole = row({ title: name }, ...buttons)
    whole.prepend(clock)
    return { timer, clock, whole }
  }
  const whole = empty({ text: name }, clock, line(buttons))
  if (host.size === "compact") whole.style.cssText = "padding:8px;gap:8px"
  return { timer, clock, whole }
}

function line(buttons) {
  const e = document.createElement("div")
  e.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;justify-content:center"
  e.append(...buttons)
  return e
}

function left(t, now) {
  return t.ends_at ? Math.max(0, Math.ceil(t.ends_at - now)) : t.left
}

function written(s) {
  const two = (n) => String(n).padStart(2, "0")
  const hours = Math.floor(s / 3600)
  return (hours ? `${hours}:${two(Math.floor(s / 60) % 60)}` : String(Math.floor(s / 60))) + `:${two(s % 60)}`
}
