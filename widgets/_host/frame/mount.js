// The page's side of a widget's frame: builds it, feeds it, and answers what it asks. Everything that comes from inside is what a
// screen says, never his hand (contract B7): the engine decides again on each act.
const COLOURS = {"--ground": "--hb-bg", "--soft": "--hb-bg-soft", "--ink": "--hb-ink", "--muted": "--hb-muted", "--line": "--hb-line", "--accent": "--hb-accent",
  "--on-accent": "--canvas", "--good": "--hb-ok", "--warn": "--hb-warn", "--risk": "--hb-risk"}
const frames = new Set()

// While he drags something of the page, no frame takes the pointer away from it.
const still = (on) => frames.forEach((f) => { f.style.pointerEvents = on ? "none" : "" })
addEventListener("pointerdown", () => still(true), true)
for (const kind of ["pointerup", "pointercancel", "blur"]) addEventListener(kind, () => still(false), true)

function theme() {
  const at = getComputedStyle(document.documentElement)
  const got = Object.fromEntries(Object.entries(COLOURS).map(([name, ours]) => [name, at.getPropertyValue(ours).trim()]))
  const ink = document.createElement("canvas").getContext("2d", { willReadFrequently: true })
  ink.fillStyle = got["--ground"] || "#fff"
  ink.fillRect(0, 0, 1, 1)
  const [r, g, b] = ink.getImageData(0, 0, 1, 1).data
  return { theme: got, dark: r * 0.3 + g * 0.6 + b * 0.1 < 128 }
}

// `parts`: { outer, inner } documents and the sentences by language. `answers`: what the page does for `act`, `state`, `open`, `close`…
export function mount(root, { outer, inner, words }, answers) {
  const f = document.createElement("iframe")
  const { port1: port, port2 } = new MessageChannel()
  f.setAttribute("sandbox", "allow-scripts")
  f.setAttribute("title", answers.title || "")
  f.style.cssText = "display:block;border:0;width:100%;height:100%;background:transparent;color-scheme:light"
  const lang = () => words[answers.lang()] ? answers.lang() : "en"
  let ready = false, data, wants = false
  const give = () => { if (ready && wants) port.postMessage({ ...theme(), lang: lang(), words: { ...words.en, ...words[lang()] }, data }) }
  port.onmessage = async ({ data: m }) => {
    if (m.ready) { ready = true; give(); return }
    if (m.painted || m.broke) { answers.painted?.(m); return }
    if (m.touch) { answers.touch?.(m, f); return }
    const doing = Object.hasOwn(answers, m.ask) && answers[m.ask]
    try {
      if (!doing) throw new Error(`the host has no \`${String(m.ask).slice(0, 20)}\` yet`)
      port.postMessage({ n: m.n, answer: await doing(m) })
    } catch (e) { port.postMessage({ n: m.n, failed: String(e?.message || e).slice(0, 300) }) }
  }
  f.srcdoc = outer
  f.onload = () => f.contentWindow?.postMessage(inner, "*", [port2])
  const seen = new MutationObserver(() => give())
  seen.observe(document.documentElement, { attributes: true })
  root.replaceChildren(f)
  frames.add(f)
  return {
    frame: f,
    paint(next) { data = next; wants = true; give() },
    gone() { seen.disconnect(); port.close(); frames.delete(f); f.remove() },
  }
}
