// js/group.js — An open GROUP: the tabs (Chat · Members · Files) over the one platform-agnostic model `data.group`
// (groups.py), and its two non-chat panes. WhatsApp and Telegram are this same view with each platform's details
// (`SCREEN`): what a member's second line shows and how the admin mark reads. The Chat tab is the thread itself.
// SECURITY: names come from the platform (untrusted) — textContent only.
import { tt } from "./state.js";
import { el } from "./dom.js";
import { fmtWhen, mediaBlock } from "./media.js";

// One entry per platform screen: adding a platform's group screen is one entry here.
const SCREEN = {
  whatsapp: {
    sub: m => m.phone ? "+" + m.phone : "",
    admin: a => a ? tt("group_admin", null, "Admin del grupo") : "",
  },
  telegram: {
    sub: m => m.handle ? "@" + m.handle : (m.phone ? "+" + m.phone : ""),
    admin: a => a === "owner" ? tt("group_owner", null, "propietario") : (a ? tt("group_admin_short", null, "admin") : ""),
  },
};
const screenOf = p => SCREEN[p] || SCREEN.whatsapp;

export const TABS = [["chat", "Chat"], ["members", "Miembros"], ["files", "Archivos"]];

// The tab strip: a click is the same `open {tab}` a voice order sends, so both land on one server state.
export function groupTabs(group, ctx){
  const bar = el("div", "gtabs");
  TABS.forEach(([id, label])=>{
    const n = id === "members" ? group.members.length : (id === "files" ? group.files.length : 0);
    const b = el("button", "gtab" + (group.tab === id ? " on" : ""), tt("group_tab_" + id, null, label) + (n ? " · " + n : ""));
    b.onclick = ()=>{ if(group.tab !== id){ ctx.top && ctx.top(); ctx.action("open", {tab: id}); } };
    bar.appendChild(b);
  });
  return bar;
}

function initials(name){
  const w = String(name || "").trim().split(/\s+/).filter(x => /^\p{L}/u.test(x));
  if(!w.length) return "👤";
  return ((w[0] || "?")[0] + (w.length > 1 ? w[w.length - 1][0] : "")).toUpperCase();
}

export function membersPane(group){
  const box = el("div", "tl gpane");
  box.dataset.scrollKey = "group:members:" + group.platform + ":" + group.id;
  const sc = screenOf(group.platform);
  if(!group.members.length){
    const why = group.members_error ? tt("members_error", null, "No han llegado los miembros: ") + group.members_error
      : (group.members_known ? tt("members_none", null, "Sin miembros visibles")
        : tt("members_loading", null, "Pidiendo los miembros…"));
    box.appendChild(el("div", "empty", why));
    return box;
  }
  box.appendChild(el("div", "ghead", group.members.length + " " + tt("members_count", null, "miembros")));
  group.members.forEach(m=>{
    const row = el("div", "gmem");
    const name = m.name || sc.sub(m) || tt("member_unknown", null, "Sin nombre");
    row.appendChild(el("span", "gava", initials(name)));
    const txt = el("div", "gtxt");
    txt.appendChild(el("div", "gname", name));
    const sub = m.name ? sc.sub(m) : "";
    if(sub) txt.appendChild(el("div", "gsub", sub));
    row.appendChild(txt);
    const adm = sc.admin(m.admin);
    if(adm) row.appendChild(el("span", "gadm", adm));
    box.appendChild(row);
  });
  return box;
}

export function filesPane(group){
  const box = el("div", "tl gpane");
  box.dataset.scrollKey = "group:files:" + group.platform + ":" + group.id;
  if(!group.files.length){
    box.appendChild(el("div", "empty", tt("files_none", null, "Ningún archivo en lo que tengo guardado de este grupo")));
    return box;
  }
  const grid = el("div", "gfiles");
  group.files.forEach(f=>{
    const cell = el("div", "gfile" + (f.type === "image" || f.type === "video" ? " vis" : ""));
    const media = mediaBlock({media: [f], mediaType: f.type}, "");
    if(!media) return;
    cell.appendChild(media);
    cell.appendChild(el("div", "gsub", [f.from, fmtWhen(f.ts)].filter(Boolean).join(" · ")));
    grid.appendChild(cell);
  });
  box.appendChild(grid);
  return box;
}

// The group screen's own rules, design-system tokens first; the platform accent marks the open tab.
export const GROUP_CSS = `
  .hb-msg .gtabs{display:flex;gap:var(--sp-1,4px);padding:var(--sp-1,4px) 0;border-bottom:1px solid var(--hb-line,#e3e8f0);flex:0 0 auto}
  .hb-msg .gtab{flex:1 1 0;border:0;border-bottom:2px solid transparent;background:transparent;cursor:pointer;
    padding:var(--sp-2,8px) var(--sp-1,4px);font-size:var(--fs-ui,14px);color:var(--hb-muted,#5b6b82)}
  .hb-msg .gtab:hover{background:var(--hb-hover,#eef3f9)}
  .hb-msg .gtab.on{color:var(--hb-ink,#0d1622);font-weight:600;border-bottom-color:var(--hb-accent,#3D6FE0)}
  .hb-msg .plat-whatsapp .gtab.on{border-bottom-color:#16B8A6}
  .hb-msg .plat-telegram .gtab.on{border-bottom-color:#2AABEE}
  .hb-msg .ghead{font-size:var(--fs-micro,12px);color:var(--hb-muted-2,#7d8a9c);padding:var(--sp-2,8px) 2px}
  .hb-msg .gmem{display:flex;gap:var(--sp-2,8px);align-items:center;padding:var(--sp-2,8px) 2px;border-bottom:1px solid var(--hb-line-subtle,#eef1f6)}
  .hb-msg .gava{flex:0 0 auto;width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;
    font-size:var(--fs-micro,12px);font-weight:600;color:var(--hb-muted,#3a4757);background:var(--hb-hover,#eef3f9)}
  .hb-msg .gtxt{flex:1 1 auto;min-width:0}
  .hb-msg .gname{font-size:var(--fs-ui,14px);color:var(--hb-ink,#0d1622);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-msg .gsub{font-size:var(--fs-micro,12px);color:var(--hb-muted-2,#7d8a9c);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .hb-msg .gadm{flex:0 0 auto;font-size:11px;padding:1px var(--sp-2,8px);border-radius:var(--hb-r-s,8px);border:1px solid var(--hb-line,#e3e8f0);color:var(--hb-muted,#5b6b82)}
  .hb-msg .plat-whatsapp .gadm{color:#0f766e;border-color:#16B8A6}
  .hb-msg .plat-telegram .gadm{color:#1d7fb8;border-color:#2AABEE}
  .hb-msg .gfiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:var(--sp-2,8px);padding:var(--sp-2,8px) 0}
  .hb-msg .gfile{min-width:0}
  .hb-msg .gfile .matt,.hb-msg .gfile .mvid{width:100%;max-width:none;max-height:none;aspect-ratio:1/1;object-fit:cover;border-radius:var(--hb-r-s,8px)}
`;
