// Cycling — his bikes: the BIKES screen (list, add, edit, delete and what happens to its rides), the bike picker the
// ride and its page use, and the kind of each attempt: pedal and electric in two colours of the categorical range,
// with a legend (a word and ⚡ beside the colour, never the colour alone) and the «only the same kind» switch.

import { tt, txt, btn, confirmBtn } from "./util.js";

export const KINDS = ["pedal", "electric"];

export function kindLabel(kind) {
  return kind === "electric" ? tt("kind_electric", null, "Electric") : kind === "pedal" ? tt("kind_pedal", null, "Pedal")
    : tt("kind_none", null, "Unassigned");
}
export function kindClass(kind) { return "cy-k-" + (KINDS.includes(kind) ? kind : "none"); }
export function kindMark(kind) { return kind === "electric" ? "⚡" : ""; }
export const marked = (kind, words) => (kindMark(kind) ? kindMark(kind) + " " : "") + words;   // «⚡ Volt»

export function legend(el) {
  const row = txt("div", "cy-legend");
  for (const k of [...KINDS, null]) {
    const it = txt("span", "cy-legend-it " + kindClass(k));
    it.appendChild(txt("i", "cy-kdot"));
    it.appendChild(txt("span", null, marked(k, kindLabel(k))));
    row.appendChild(it);
  }
  el.appendChild(row);
}

// One ride option (`set_option`) as a switch: the same act wherever it is shown. Returns its box.
export function optionToggle(el, key, label, ctx) {
  const lab = txt("label", "cy-toggle"), box = document.createElement("input");
  box.type = "checkbox"; box.onchange = () => ctx.action("set_option", { key, value: box.checked });
  lab.appendChild(box); lab.appendChild(txt("span", null, label)); el.appendChild(lab);
  return box;
}

export function compareToggle(el, d, ctx) {
  const kind = d.bike ? kindLabel(d.bike.kind).toLowerCase() : "";
  optionToggle(el, "same_kind", d.bike ? tt("same_kind_of", { kind }, "Compare me only with {kind} rides")
    : tt("same_kind", null, "Compare me only with the same kind of bike"), ctx).checked = !!d.same_kind;
}

// A select of his bikes; `ride` set = that saved ride's bike, else the bike in use (and the running ride's).
export function bikePicker(d, ctx, { ride = null, current = null } = {}) {
  const sel = document.createElement("select");
  sel.className = "hb-select cy-bikesel";
  const opt = (v, label) => { const o = txt("option", null, label); o.value = v; sel.appendChild(o); };
  opt("", tt("kind_none", null, "Unassigned"));
  for (const b of d.bikes || []) opt(String(b.id), marked(b.kind, b.name));
  sel.value = current != null ? String(current) : "";
  sel.onchange = () => ctx.action("set_bike", sel.value
    ? { bike: sel.value, ...(ride != null ? { ride: String(ride) } : {}) }
    : { unassigned: true, ...(ride != null ? { ride: String(ride) } : {}) });
  return sel;
}

function kindSelect(value) {
  const s = document.createElement("select");
  s.className = "hb-select";
  for (const k of KINDS) { const o = txt("option", null, kindLabel(k)); o.value = k; s.appendChild(o); }
  s.value = value || "pedal";
  return s;
}

// A name already in use is said in his language, under the form that asked (the model's `note` is never shown).
function taken(box, r) {
  if (!r || r.error !== "name_taken") return false;
  box.appendChild(txt("div", "cy-note cy-warn", tt("bike_name_taken", { name: r.name }, "A bike is already called «{name}».")));
  return true;
}

function bikeRow(b, d, ctx, st, redraw) {
  const row = txt("div", "cy-card cy-bike " + kindClass(b.kind));
  if (st.edit === b.id) {
    const name = document.createElement("input");
    name.className = "hb-input"; name.value = b.name; name.maxLength = 40;
    name.placeholder = tt("bike_name", null, "Bike name");
    const kind = kindSelect(b.kind);
    row.appendChild(name); row.appendChild(kind);
    row.appendChild(btn("hb-btn hb-btn--primary hb-btn--sm", tt("save_name", null, "Save"), async () => {
      const r = await ctx.action("edit_bike", { bike: String(b.id), name: name.value.trim(), kind: kind.value });
      if (taken(row, r)) return;
      st.edit = null; redraw();
    }));
    row.appendChild(btn("hb-btn hb-btn--secondary hb-btn--sm", tt("cancel", null, "Cancel"), () => { st.edit = null; redraw(); }));
    return row;
  }
  const top = txt("div", "cy-row-top");
  top.appendChild(txt("i", "cy-kdot"));
  top.appendChild(txt("b", null, b.name));
  top.appendChild(txt("span", "cy-muted", marked(b.kind, kindLabel(b.kind))));
  top.appendChild(txt("span", "cy-muted", tt("bike_rides", { n: b.rides || 0 }, "{n} rides")));
  if (d.bike && d.bike.id === b.id) top.appendChild(txt("span", "hb-badge hb-badge--accent", tt("in_use", null, "in use")));
  row.appendChild(top);
  const acts = txt("div", "cy-chips");
  if (!(d.bike && d.bike.id === b.id)) acts.appendChild(btn("hb-btn hb-btn--secondary hb-btn--sm", tt("use_bike", null, "Ride this one"), () => ctx.action("set_bike", { bike: String(b.id) })));
  acts.appendChild(btn("hb-btn hb-btn--ghost hb-btn--sm", tt("rename", null, "Edit"), () => { st.edit = b.id; redraw(); }));
  if (!b.rides) {
    acts.appendChild(confirmBtn("hb-btn hb-btn--danger hb-btn--sm", tt("delete_bike", null, "Delete"), () => ctx.action("delete_bike", { bike: String(b.id) })));
  } else if (st.del !== b.id) {
    acts.appendChild(btn("hb-btn hb-btn--danger hb-btn--sm", tt("delete_bike", null, "Delete"), () => { st.del = b.id; redraw(); }));
  }
  row.appendChild(acts);
  if (st.del === b.id && b.rides) {
    // Its rides are kept: he says whether they become unassigned or move to another bike.
    const ask = txt("div", "cy-card");
    ask.appendChild(txt("div", "cy-note cy-left", tt("bike_has_rides", { n: b.rides }, "This bike has {n} rides. What happens to them?")));
    const ch = txt("div", "cy-chips");
    const done = () => { st.del = null; redraw(); };
    ch.appendChild(btn("hb-btn hb-btn--danger hb-btn--sm", tt("rides_unassign", null, "Leave them unassigned"),
      async () => { await ctx.action("delete_bike", { bike: String(b.id), rides: "unassign" }); done(); }));
    for (const o of (d.bikes || []).filter((x) => x.id !== b.id)) {
      ch.appendChild(btn("hb-btn hb-btn--secondary hb-btn--sm", tt("rides_move", { name: o.name }, "Move them to {name}"),
        async () => { await ctx.action("delete_bike", { bike: String(b.id), rides: "move", to: String(o.id) }); done(); }));
    }
    ch.appendChild(btn("hb-btn hb-btn--ghost hb-btn--sm", tt("cancel", null, "Cancel"), done));
    ask.appendChild(ch);
    row.appendChild(ask);
  }
  return row;
}

// Setup's «Bikes» part: built once; on each push a bike's row is drawn again only when what it shows changed (its
// figures, the bike in use, the edit or delete he opened on it), the add form and the legend never.
export function bikesPart(el, ctx) {
  const st = { edit: null, del: null, d: {}, sig: new Map() };
  const list = txt("div", "cy-list"); el.appendChild(list);
  const none = txt("div", "cy-card cy-muted", tt("no_bikes", null, "No bikes yet: add the ones you ride.")); list.appendChild(none);
  const unassigned = txt("div", "cy-note cy-left"); el.appendChild(unassigned);
  const add = txt("div", "cy-card");
  add.appendChild(txt("h3", "cy-h3 cy-flush", tt("add_bike", null, "Add a bike")));
  const row = txt("div", "cy-addrow");
  const name = document.createElement("input");
  name.className = "hb-input"; name.maxLength = 40; name.placeholder = tt("bike_name", null, "Bike name");
  const kind = kindSelect("pedal");
  row.appendChild(name); row.appendChild(kind);
  row.appendChild(btn("hb-btn hb-btn--primary", tt("add", null, "Add"), async () => {
    if (!name.value.trim()) return;
    if (!taken(add, await ctx.action("add_bike", { name: name.value.trim(), kind: kind.value }))) name.value = "";
  }));
  add.appendChild(row); el.appendChild(add);
  const leg = txt("div", "cy-card cy-kinds"); legend(leg); el.appendChild(leg);
  const patch = (d) => {
    st.d = d;
    const bikes = d.bikes || [], seen = new Set();
    for (const b of bikes) {
      const sig = JSON.stringify([b, d.bike && d.bike.id, st.edit === b.id, st.del === b.id, st.del === b.id && bikes.map((x) => x.name)]);
      const was = st.sig.get(b.id);
      if (!was || was.sig !== sig) {
        const node = bikeRow(b, d, ctx, st, () => patch(st.d));
        if (was) was.node.replaceWith(node); else list.appendChild(node);
        st.sig.set(b.id, { sig, node });
      }
      list.appendChild(st.sig.get(b.id).node); seen.add(b.id);
    }
    for (const [id, x] of st.sig) if (!seen.has(id)) { x.node.remove(); st.sig.delete(id); }
    none.hidden = !!bikes.length;
    unassigned.textContent = d.unassigned_rides ? tt("unassigned_n", { n: d.unassigned_rides }, "{n} rides have no bike: open one to set it.") : "";
    unassigned.hidden = !d.unassigned_rides;
  };
  return patch;
}
