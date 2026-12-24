export function amount(item, host) {
  return item.bought ? host.t("bought") : host.t("units", { n: item.count })
}
