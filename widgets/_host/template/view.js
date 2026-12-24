import { button, empty, list, row, toolbar } from "kit"
import { amount } from "./view/amount.js"

export function render(root, data, host) {
  const line = (item) => row(
    { title: item.name, detail: amount(item, host), onOpen: () => host.act("mark_bought", { id: item.id, bought: !item.bought }) },
    host.size === "compact" ? null : button({ label: host.t("remove"), onPress: () => host.act("remove_item", { id: item.id }) }),
  )
  root.replaceChildren(
    toolbar({ title: host.t("left_to_buy", { n: data.pending }) }, button({ label: host.t("clear"), onPress: () => host.act("clear_bought", {}) })),
    data.items.length ? list({}, ...data.items.map(line)) : empty({ text: host.t("nothing_yet") }),
  )
}
