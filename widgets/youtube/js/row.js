// youtube widget — THE ROW (V2-952 final design, 2026-12-10): the one row every list of videos wears — the queue, what
// he played, his own lists. [grip, only where he can reorder] · the picture (112px, 16:9, its length in a corner, what
// he watched along its foot; a tap plays it now) · the title on two lines over «channel · age» · ONE action icon at the
// end. Never a ⋮ (widgets/AGENTS.md, the phone). The grip drags the row: the finger moves it, the drop is ONE `onDrop`
// call with the row's place and the place it landed on — the caller turns that into its own single `move` action.
import { el, svgEl, thumbUrl, tt } from "./shared.js";
import { decorate } from "./watched.js";
import { GRIP_ICON } from "/frontend/app/lib/icons.js";

// `it` = the video row; `o` = {play, w?: its watched row, meta?: the line under the title, now?: the tinted «playing»
// row, grip?: it can be dragged, act?: {icon, label, run, cls?}}.
export function mediaRow(it, o){
  const row = el("div", "hb-yt-mrow" + (o.now ? " now" : ""));
  if(o.grip){
    const g = el("span", "hb-yt-grip");
    g.setAttribute("aria-label", tt("drag_to_move", null, "Arrastra para moverlo"));
    g.dataset.hbTip = g.getAttribute("aria-label");
    g.appendChild(svgEl(GRIP_ICON));
    row.appendChild(g);
  }
  const pic = el("button", "hb-yt-mrpic");
  pic.type = "button";
  pic.setAttribute("aria-label", tt("play_now", null, "Reproducir ahora"));
  const img = document.createElement("img");
  img.loading = "lazy"; img.alt = "";
  const src = thumbUrl(it.videoId);
  if(src) img.src = src;
  pic.appendChild(img);
  if(it.duration) pic.appendChild(el("span", "hb-yt-dur", it.duration));
  decorate(row, pic, o.w);
  const text = el("div", "hb-yt-mrtext");
  if(o.now) text.appendChild(el("span", "hb-yt-mrnow", tt("now_playing", null, "Reproduciendo")));
  text.appendChild(el("span", "hb-yt-mrtitle", it.title || it.url || "—"));
  const meta = o.meta != null ? o.meta : [it.channel, it.published].filter(Boolean).join(" · ");
  if(meta) text.appendChild(el("span", "hb-yt-mrmeta", meta));
  row.append(pic, text);
  if(o.act){
    const b = el("button", "hb-yt-mract " + (o.act.cls || ""));
    b.type = "button";
    b.setAttribute("aria-label", o.act.label); b.dataset.hbTip = o.act.label;
    b.appendChild(svgEl(o.act.icon));
    b.addEventListener("click", (e) => { e.stopPropagation(); o.act.run(b); });
    row.appendChild(b);
  }
  if(o.play){
    row.addEventListener("click", (e) => { if(!e.target.closest(".hb-yt-grip")) o.play(); });   // a drop never plays it
    pic.addEventListener("keydown", (e) => { if(e.key === "Enter"){ e.preventDefault(); e.stopPropagation(); o.play(); } });
  }
  return row;
}

// The drag of a list: every grip inside `box` moves its row with the finger (touch-action:none on the grip ONLY, so the
// list still scrolls under a thumb anywhere else); the drop calls `onDrop(from, to)` with 0-based places among the
// box's draggable rows, once, and only when the place changed. The rows are repainted by the store's answer.
export function dragRows(box, onDrop){
  const rows = () => [...box.querySelectorAll(":scope > .hb-yt-mrow")].filter((r) => r.querySelector(".hb-yt-grip"));
  let d = null;
  const end = (e, drop) => {
    if(!d) return;
    const {r, y0, from, h, n} = d;
    d = null;
    r.classList.remove("drag"); r.style.transform = "";
    if(!drop) return;
    const to = Math.max(0, Math.min(n - 1, from + Math.round((e.clientY - y0) / h)));
    if(to !== from) onDrop(from, to);
  };
  box.addEventListener("pointerdown", (e) => {
    const g = e.target.closest && e.target.closest(".hb-yt-grip");
    if(!g || !box.contains(g)) return;
    const all = rows(), r = g.closest(".hb-yt-mrow");
    const from = all.indexOf(r);
    if(from < 0) return;
    e.preventDefault();
    const gap = parseFloat(getComputedStyle(box).rowGap) || 0;
    d = {r, y0: e.clientY, from, n: all.length, h: (r.offsetHeight || 70) + gap};
    r.classList.add("drag");
    try{ g.setPointerCapture(e.pointerId); }catch(_){}
  });
  box.addEventListener("pointermove", (e) => { if(d) d.r.style.transform = "translateY(" + (e.clientY - d.y0) + "px)"; });
  box.addEventListener("pointerup", (e) => end(e, true));
  box.addEventListener("pointercancel", (e) => end(e, false));
}
