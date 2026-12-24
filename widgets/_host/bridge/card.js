import { mount } from "/widgets/_host/mount.js"

// One frame for each card on the canvas. The canvas paints a card by calling `render` again: the frame stays, and takes the data.
const mounted = new WeakMap()

// A frame keeps his press: its card comes to the front when the frame takes the focus. Only the card hears it: it opens no microphone.
addEventListener("blur", () => {
  const f = document.activeElement
  if (f?.dataset?.widget === "contract") f.closest(".hb-win")?.dispatchEvent(new PointerEvent("pointerdown"))
})

// The phone's deck turns its pages by a swipe: one made over the frame is told to it on
// what holds the frame (a frame by itself is never the deck's), as if the frame had let it by.
const EDGE = 22
let told = false
function touch(m, f) {
  const box = f.getBoundingClientRect(), at = { clientX: box.left + m.x, clientY: box.top + m.y }
  if (m.touch === "touchstart") told = typeof Touch === "function" && (!m.own || at.clientX <= EDGE || at.clientX >= innerWidth - EDGE)
  if (!told) return
  const on = f.parentElement, t = new Touch({ identifier: 1, target: on, ...at }), over = m.touch === "touchend" || m.touch === "touchcancel"
  on.dispatchEvent(new TouchEvent(m.touch, { bubbles: true, touches: over ? [] : [t], changedTouches: [t] }))
}

export function render(el, data, ctx) {
  let m = mounted.get(el)
  if (!m || !m.frame.isConnected) {
    m?.gone()
    el.style.height = "100%"
    m = mount(el, PARTS, {
      title: PARTS.titles[ctx.lang] || PARTS.titles.en,
      lang: () => ctx.lang,
      act: ({ name, fields }) => ctx.action(String(name), fields),
      close: () => ctx.close(),
      touch,
      painted: (m) => { if (m.broke) console.error(`widget ${PARTS.titles.en}: ${String(m.broke).slice(0, 300)}`) },
    })
    m.frame.dataset.widget = "contract"
    mounted.set(el, m)
  }
  m.paint(data)
}
