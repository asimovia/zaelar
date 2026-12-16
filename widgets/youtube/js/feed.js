// youtube widget — THE FEED ITEM (2026-11-17, the YouTube app's own): search results and suggestions as ONE column of
// full-width 16:9 pictures with the duration in a corner, then the ordinal (small, muted: voice and eye share one index
// — «pon el tercero»), the title on two lines, «channel · age» and ONE action at the end: «Save to…» (sheet.js), never
// a ⋮ (V2-952). A container 600px and wider turns the same item into a row, picture left (style_phone.js). Loading is
// skeleton items, never «0 results».
import { el, thumbUrl } from "./shared.js";
import { saveBtn } from "./sheet.js";
import { decorate } from "./watched.js";

// `it` = a row of the band; `n` = its 1-based ordinal or 0; `o` = {play, w?: its watched row,
// meta?: the line under the title, face?: the channel's avatar element}.
export function feedItem(root, it, n, o){
  const item = el("div", "hb-yt-item");
  item.dataset.video = it.videoId || "";
  item.tabIndex = 0;                                    // the row plays on Enter; «Save to…» is the one control inside it
  const pic = el("div", "hb-yt-ithumb");
  const img = document.createElement("img");
  img.loading = "lazy"; img.alt = "";
  const src = thumbUrl(it.videoId);
  if(src) img.src = src;
  pic.appendChild(img);
  if(it.duration) pic.appendChild(el("span", "hb-yt-dur", it.duration));
  decorate(item, pic, o.w);                             // V2-952: what he watched of it, on the picture
  const text = el("div", "hb-yt-itext");
  const title = el("div", "hb-yt-ititle");
  if(n) title.appendChild(el("span", "hb-yt-rnum", String(n)));
  title.appendChild(document.createTextNode(it.title || "—"));
  text.appendChild(title);
  const sub = o.meta != null ? o.meta : [it.channel, it.published].filter(Boolean).join(" · ");
  if(sub) text.appendChild(el("div", "hb-yt-imeta", sub));
  if(o.face){ item.classList.add("hb-yt-hasav"); item.appendChild(o.face); }   // the channel's face, the app's own row
  item.append(pic, text);
  if(it.videoId) item.appendChild(saveBtn(it.videoId, "hb-yt-isave"));
  item.addEventListener("click", o.play);
  item.addEventListener("keydown", (e) => { if(e.key === "Enter" && e.target === item) o.play(); });
  return item;
}

// While a search is in flight: grey items in the shape of what is coming.
export function skeleton(n){
  const box = el("div", "hb-yt-feed hb-yt-skels");
  box.setAttribute("aria-busy", "true");
  for(let i = 0; i < n; i++){
    const item = el("div", "hb-yt-item hb-yt-skel");
    const text = el("div", "hb-yt-itext");
    text.append(el("div", "hb-yt-iline"), el("div", "hb-yt-iline short"));
    item.append(el("div", "hb-yt-ithumb"), text);
    box.appendChild(item);
  }
  return box;
}
