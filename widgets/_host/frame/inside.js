// The host's side inside the frame: takes the port the page sends, paints, and gives the view its `host`. Nothing here is trusted by
// the page: a view that spoke straight to the port could say no more than this says.
export function start(render) {
  const root = document.getElementById("root")
  const waits = new Map()
  let port = null, last = null, words = {}, number = 0
  const size = () => innerWidth < SIZES.compact[1] ? "compact" : innerWidth < SIZES.medium[1] ? "medium" : "expanded"
  const ask = (what, body) => new Promise((done, fail) => {
    waits.set(++number, { done, fail })
    port.postMessage({ ask: what, n: number, ...body })
  })
  const t = (key, facts = {}) => {
    const said = words[key]
    if (said === undefined) return key
    const one = typeof said === "string" ? said : facts.n === 1 ? said.one : said.other
    return one.replace(/\{(\w+)\}/g, (all, name) => name in facts ? String(facts[name]) : all)
  }
  const host = {
    act: (name, fields = {}) => ask("act", { name, fields }),
    state: (fields) => ask("state", { fields }),
    pick: (what = {}) => ask("pick", { kind: String(what.kind || "") }),
    open: (url) => ask("open", { url: String(url) }),
    close: () => ask("close", {}),
    part: (name) => ({ do: (command, args = {}) => ask("part", { name, command, args }) }),
    t, lang: "en", size: size(),
  }

  // A paint replaces what was there: what he was typing, and where each list was, stay as they were.
  function paint() {
    if (!last) return
    const typing = document.activeElement?.dataset?.field === undefined ? null : document.activeElement
    const kept = typing && { name: typing.dataset.field, value: typing.value, from: typing.type === "text" ? typing.selectionStart : null }
    const at = [root, ...root.querySelectorAll(".k-list")].map((e) => e.scrollTop)
    host.size = size()
    document.documentElement.dataset.size = host.size
    try { render(root, last, host) } catch (e) { return port.postMessage({ broke: `${e?.name}: ${e?.message}`.slice(0, 300) }) }
    ;[root, ...root.querySelectorAll(".k-list")].forEach((e, i) => { if (at[i]) e.scrollTop = at[i] })
    const again = kept && [...root.querySelectorAll("[data-field]")].find((e) => e.dataset.field === kept.name)
    if (again) {
      again.value = kept.value
      again.focus({ preventScroll: true })
      if (kept.from !== null) again.setSelectionRange(kept.from, kept.from)
    }
    port.postMessage({ painted: host.size })
  }

  function heard({ data: m }) {
    if (m.theme) {
      for (const [name, colour] of Object.entries(m.theme)) document.documentElement.style.setProperty(name, colour)
      document.body.style.colorScheme = m.dark ? "dark" : "light"
    }
    if (m.words) { words = m.words; host.lang = document.documentElement.lang = m.lang }
    if ("data" in m) last = m.data
    if (m.words || "data" in m) paint()
    if (m.n) {
      const w = waits.get(m.n)
      waits.delete(m.n)
      if (w) "failed" in m ? w.fail(new Error(m.failed)) : w.done(m.answer)
    }
  }

  addEventListener("message", (e) => {
    if (port || e.source !== parent || !e.ports[0]) return
    port = e.ports[0]
    port.onmessage = heard
    port.postMessage({ ready: true })
  })
  function sideways(e) {
    for (; e && e !== document.body; e = e.parentElement) if (e.matches("input, canvas") || e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== "visible") return true
    return false
  }
  addEventListener("resize", () => { if (host.size !== size()) paint() })
  // A swipe over a widget is the desk's too: the page hears it, since a frame keeps its touches, and
  // whether what is under the finger moves sideways by itself.
  for (const kind of ["touchstart", "touchmove", "touchend", "touchcancel"]) {
    addEventListener(kind, (e) => {
      const p = e.changedTouches[0]
      port?.postMessage({ touch: kind, x: p.clientX, y: p.clientY, own: kind === "touchstart" && sideways(e.target) })
    }, { passive: true, capture: true })
  }
}
