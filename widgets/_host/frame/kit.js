// What a view draws with. Every piece is `name(props, ...children)` and gives an element; colours are the theme's variables.
const el = (tag, name, ...children) => {
  const e = document.createElement(tag)
  if (name) e.className = name
  e.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false))
  return e
}
const text = (tag, name, said) => said === undefined || said === null || said === "" ? null : el(tag, name, String(said))

export function button({ label, icon, onPress, main } = {}) {
  const b = el("button", main ? "k-button k-main" : "k-button", text("span", "k-icon", icon), text("span", "", label))
  b.type = "button"
  // One press is one act: until it answers, the button takes no other.
  b.onclick = async (e) => {
    e.stopPropagation()
    if (!onPress || b.disabled) return
    b.disabled = true
    try { await onPress() } finally { b.disabled = false }
  }
  return b
}

export function list(_props, ...children) {
  const e = el("div", "k-list", ...children)
  e.setAttribute("role", "list")
  return e
}

export function row({ title, detail, picture: shown, onOpen } = {}, ...children) {
  const words = el("div", "k-words", text("div", "k-title", title), text("div", "k-detail", detail))
  const e = el("div", "k-row", shown ? picture({ blob: shown, alt: "" }) : null, words, children.length ? el("div", "k-buttons", ...children) : null)
  e.setAttribute("role", "listitem")
  if (onOpen) opens(words, onOpen)
  return e
}

function opens(e, onOpen) {
  e.classList.add("k-open")
  e.setAttribute("role", "button")
  e.tabIndex = 0
  e.onclick = () => onOpen()
  e.onkeydown = (k) => { if (k.key === "Enter" || k.key === " ") { k.preventDefault(); onOpen() } }
}

export function toolbar({ title } = {}, ...children) {
  return el("div", "k-toolbar", text("div", "k-title", title), el("div", "k-buttons", ...children))
}

export function sheet({ title, onClose } = {}, ...children) {
  const shut = onClose ? button({ icon: "✕", onPress: onClose }) : null
  const e = el("div", "k-sheet", toolbar({ title }, shut), el("div", "k-list", ...children))
  e.setAttribute("role", "dialog")
  return e
}

export function chips({ options, value, onPick } = {}) {
  return el("div", "k-chips", (options || []).map((o) => {
    const b = button({ label: o.label, onPress: () => onPick && onPick(o.value), main: o.value === value })
    b.setAttribute("aria-pressed", String(o.value === value))
    return b
  }))
}

export function field({ label, value, kind, onDone } = {}) {
  const input = el("input", "k-input")
  input.type = { number: "number", date: "date" }[kind] || "text"
  input.value = value ?? ""
  input.dataset.field = label || ""
  input.onchange = () => onDone && onDone(kind === "number" ? (input.value === "" ? null : Number(input.value)) : input.value)
  return el("label", "k-field", text("span", "k-detail", label), input)
}

export function skeleton({ rows } = {}) {
  const e = el("div", "k-list", Array.from({ length: rows || 3 }, () => el("div", "k-row k-wait")))
  e.setAttribute("aria-busy", "true")
  return e
}

export function empty({ text: said } = {}, ...children) {
  return el("div", "k-empty", text("div", "", said), ...children)
}

const drawn = new Map()                        // a blob's address, made once: the same picture painted again is not another
export function picture({ blob, alt } = {}) {
  const e = el("img", "k-picture")
  e.alt = alt || ""
  if (blob instanceof Blob) {
    if (!drawn.has(blob)) drawn.set(blob, URL.createObjectURL(blob))
    e.src = drawn.get(blob)
  }
  return e
}
