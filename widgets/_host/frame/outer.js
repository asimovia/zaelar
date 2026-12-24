addEventListener("message", (e) => {
  if (e.source !== parent || !e.ports[0]) return
  const f = document.createElement("iframe")
  f.setAttribute("sandbox", "allow-scripts")
  f.srcdoc = e.data
  let loads = 0
  f.onload = () => {
    if (++loads === 1) f.contentWindow.postMessage(null, "*", [e.ports[0]])
    else f.remove()                            // it went somewhere else: it is not the widget any more
  }
  document.body.append(f)
}, { once: true })
