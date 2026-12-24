import { button, list, picture, row, toolbar } from "kit"

export function render(root, data, host) {
  host.state({ message: data.letter ? data.letter.id : null })
  const line = (m) => row({ title: m.from, detail: m.subject, onOpen: () => host.act("open_message", { id: m.id }) })
  const unread = data.messages.filter((m) => m.unread).length
  root.replaceChildren(
    toolbar({ title: host.t("unread", { n: unread }) }, button({ label: host.t("send"), onPress: () => host.part("commit").do("ask", {}) })),
    list({}, ...data.messages.map(line)),
    ...(data.pictures || []).map((blob) => picture({ blob })),
  )
}
