// BarMenu — the desktop bar's ☰: a short list that opens upward and carries every control the bar does not show on a
// side (lib/bar-order.js: the declared quick switches first, then whatever the shell has that is not declared). The
// controls are MOVED in, never rebuilt, so each keeps its handler and its live face; a row shows the control and the
// name its own tooltip already says. A row SHOWS ONLY WHAT ITS CONTROL SHOWS: whatever hides a control (out of credit,
// INI-089; a control with no use on this install) hides its row — one rule, read off the control, never a list here.
// A click outside, Escape or the ☰ again closes it.
import { t } from "../core/i18n.js?v=1";
import { MENU_ICON } from "../lib/icons.js?v=1";

export const BAR_MENU_CSS = `
  #wrail .wr-menu.on{color:var(--hb-accent,#9B7CFF);background:color-mix(in srgb,var(--hb-accent,#9B7CFF) 16%,transparent)}
  .wr-pop{position:fixed;bottom:calc(var(--wrail-h,58px) + 6px);z-index:9003;display:none;flex-direction:column;gap:2px;
    min-width:220px;max-width:340px;padding:6px;box-sizing:border-box;border-radius:var(--hb-r-m,10px);
    background:var(--hb-sidebar,#0E1014);border:1px solid var(--hb-line,rgba(255,255,255,.10));
    box-shadow:0 -6px 24px rgba(0,0,0,.35)}
  .wr-pop.open{display:flex}
  .wr-pop .wr-prow{display:flex;align-items:center;gap:10px;padding:2px 12px 2px 0;border-radius:var(--hb-r-s,8px);cursor:pointer;
    font:500 13px/1.2 var(--sans,system-ui);color:var(--hb-ink,#F2F4F7)}
  .wr-pop .wr-prow:hover{background:var(--hb-hover,#242A34)}
  .wr-pop .wr-prow button{width:40px;height:40px;flex:none;border:0;border-radius:var(--hb-r-s,8px);background:transparent;
    color:var(--hb-muted,#A7AFBC);display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}
  .wr-pop .wr-prow button svg{width:20px;height:20px}
  .wr-pop .wr-prow button.on{color:var(--hb-accent,#AE90FF)}
  .wr-pop .wr-prow button:disabled{opacity:.35;cursor:default}
  .wr-pop .wr-prow button[hidden],.wr-pop .wr-prow[hidden]{display:none}
`;

/** `{ button, fill(controls) }` — the ☰ for the bar's left edge, and the door that puts the bar's leftovers in it. */
export function BarMenu() {
  const button = document.createElement("button"); button.className = "wr-menu"; button.innerHTML = MENU_ICON;
  const pop = document.createElement("div"); pop.className = "wr-pop"; pop.setAttribute("role", "menu");
  const label = (b) => b.getAttribute("aria-label") || b.title || "";
  const shown = (b) => b.isConnected && getComputedStyle(b).display !== "none";
  const paint = () => pop.querySelectorAll(".wr-prow").forEach((r) => {
    const name = label(r.firstChild), off = !shown(r.firstChild);
    if (r.lastChild.textContent !== name) r.lastChild.textContent = name;
    if (r.hidden !== off) r.hidden = off; });   // written only on a change: the watch below must not wake itself
  const setOpen = (on) => {
    pop.classList.toggle("open", on); button.classList.toggle("on", on);
    if (!on) return;
    if (!pop.isConnected) document.body.append(pop);
    paint(); pop.style.left = Math.max(8, button.getBoundingClientRect().left) + "px";
  };
  button.onclick = (e) => { e.stopPropagation(); setOpen(!pop.classList.contains("open")); };
  // A row is the control and its name; a click on the name presses the control, and a press repaints the names
  // (a switch's tooltip says its new state).
  pop.addEventListener("click", (e) => {
    const row = e.target.closest(".wr-prow"); if (!row) return;
    e.stopPropagation();
    if (!shown(row.firstChild)) return;   // a hidden control is never pressed through its row
    if (e.target.closest("button") !== row.firstChild) row.firstChild.click();
    setTimeout(paint, 0);
  });
  document.addEventListener("click", (e) => { if (!pop.contains(e.target)) setOpen(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") setOpen(false); });
  // What hides a control is a class on the page (the body's, out of credit) or on the control itself: repaint on both.
  try { const mo = new MutationObserver(paint);
        mo.observe(document.body, { attributes: true, attributeFilter: ["class"] });
        mo.observe(pop, { attributes: true, subtree: true, attributeFilter: ["hidden"] }); } catch (_) {}
  const fill = (controls) => {
    pop.replaceChildren(...controls.map((b) => {
      const row = document.createElement("div"); row.className = "wr-prow"; row.setAttribute("role", "menuitem");
      row.append(b, document.createElement("span"));
      return row;
    }));
    button.hidden = !controls.length;
    if (!pop.isConnected) document.body.append(pop);   // in the page from the first fill: its controls stay findable
    paint();
  };
  const titles = () => { button.title = t("rail.menu"); button.setAttribute("aria-label", t("rail.menu")); };
  titles(); setTimeout(titles, 800);   // the i18n bundle loads async
  return { button, fill };
}
