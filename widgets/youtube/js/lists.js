// youtube widget — the boxes under the bar for the queue, the channels and the lists (their faces: queue.js,
// channel.js, listpage.js), and the paste-a-link row at the queue's foot.
// Part of the client split out of widget.js (refactor2710-12 T-03); widget.js stays the entry with render().
import { el, tt } from "./shared.js";

export function buildQueueBoxes(root, ctx, body){
  const listBox = el("div", "hb-yt-list");
  body.appendChild(listBox);
  const subsBox = el("div", "hb-yt-subs");             // V2-632: followed authors, OUR references
  body.appendChild(subsBox);
  const listsBox = el("div", "hb-yt-mylists");         // V2-632: saved lists
  body.appendChild(listsBox);
  const addRow = el("div", "hb-yt-addrow");
  const addInp = el("input", "hb-yt-addinp");
  addInp.placeholder = tt("add_ph", null, "Pega un enlace de YouTube o escribe un título…");
  const addBtn = el("button", "hb-yt-btn", tt("add", null, "＋ Añadir"));
  const doAdd = () => {
    const v = (addInp.value || "").trim();
    if(!v || !ctx || !ctx.action) return;
    addInp.value = "";
    ctx.action("add", {url: v});                       // the server tries link/id first, then searches by name
  };
  addBtn.addEventListener("click", doAdd);
  addInp.addEventListener("keydown", (e) => { if(e.key === "Enter") doAdd(); });
  addRow.appendChild(addInp); addRow.appendChild(addBtn);
  body.appendChild(addRow);
  return {listBox, subsBox, listsBox, addInp};
}
