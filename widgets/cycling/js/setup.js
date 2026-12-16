// Cycling — «Setup» (V2-961 §3.7), ONE kit screen at (setup, part): bikes · heart · zones · options, switched in place
// by the kit's one strip. Every part is built once and patched on each push. The zone form and the strap panel are
// the ones the home's sheets open too (one of each). The options are ONE act, `set_option {key, value}`, the same
// from his hand and his voice. The heart-rate test reads the strap through the device door; that session belongs to
// the module (`S.test`, ./ride.js), never to this screen's mount.

import { tt, txt, btn, topbar } from "./util.js";
import { tabs } from "./kit.js";
import { bikesPart, optionToggle } from "./bikes.js";
import { testHeart, stopHeartTest, strapName } from "./ride.js";

export const PARTS = ["bikes", "heart", "zones", "options"];
const LABEL = { bikes: ["bikes", "Bikes"], heart: ["su_heart", "Heart rate"], zones: ["su_zones", "Zones"], options: ["su_options", "Options"] };
const OPTIONS = [["same_kind", "su_same_kind", "Compare me only with the same kind of bike"],
  ["auto_pause", "su_auto_pause", "Pause the ride by itself while I stand still"],
  ["ghost_auto", "su_ghost_auto", "Turn to the ghost when I enter a segment"]];

// The heart-rate source this phone uses: the phone app remembers the strap, the widget the name it was given.
const STRAP_KEY = "hb-cycling-strap";
export { strapName };
const keepStrapName = (n) => { try { localStorage.setItem(STRAP_KEY, n); } catch (_) { /* storage blocked */ } };

// The zone: the numbers and the three presets. The age shown is the one the zones were worked out from, as the
// engine says it (zone.defaults.age): one number, wherever the card shows his age. Returns its patch(d).
export function zonePanel(body, ctx) {
  const sub = txt("div", "cy-muted"); body.appendChild(sub);
  const vals = txt("div", "cy-zone-vals");
  const num = (label, key) => {
    const f = txt("label", "cy-zone-val"); f.appendChild(txt("span", "cy-lbl", label));
    const i = document.createElement("input"); i.type = "number"; i.inputMode = "numeric";
    i.onchange = () => { const v = parseInt(i.value, 10); if (v) ctx.action("set_zone", { [key]: v }); };
    f.appendChild(i); vals.appendChild(f); return i;
  };
  const min = num(tt("zone_min", null, "Min"), "min"), max = num(tt("zone_max", null, "Max"), "max"), age = num(tt("age", null, "Age"), "age");
  body.appendChild(vals);
  const pre = txt("div", "cy-presets"); body.appendChild(pre);
  const pills = [["z2", "Z2 Endurance"], ["z3", "Z3 Tempo"], ["z4", "Z4 Threshold"]].map(([k, fb]) => {
    const p = btn("cy-pill", tt(k, null, fb), () => ctx.action("set_zone", { zone: k })); pre.appendChild(p); return [k, p];
  });
  return (d) => {
    const z = d.zone || {}, def = z.defaults || {};
    sub.hidden = !(def.age && def.hr_max);                // no age yet: the line waits for it, never a dash
    sub.textContent = sub.hidden ? "" : tt("zone_sub", { age: def.age, max: def.hr_max }, "Age {age} · HR max {max} bpm");
    for (const [i, v] of [[min, z.min], [max, z.max], [age, def.age]]) if (document.activeElement !== i) i.value = v != null ? String(v) : "";
    for (const [k, p] of pills) p.className = "cy-pill" + (def[k] && def[k].min === z.min && def[k].max === z.max ? " is-on" : "");
  };
}

// The strap: which one, change it (a scan through the device door), and — here — test it with the live bpm.
export function strapPanel(body, ctx, dev, onPicked, test) {
  body.textContent = "";
  const hr = dev && dev.sensors && dev.sensors.heart_rate;
  if (!(hr && hr.available)) { body.appendChild(txt("div", "cy-note cy-left", tt("strap_phone", null, "The strap connects through the phone app."))); return; }
  const saved = hr.saved_strap ? strapName() || tt("strap_saved_unnamed", null, "a saved strap") : "";
  body.appendChild(txt("div", "cy-note cy-left", saved ? tt("strap_is", { name: saved }, "Heart rate from {name}") : tt("strap_none", null, "No heart-rate strap chosen")));
  const box = txt("div", "cy-chips");
  body.appendChild(btn("cy-btn2", saved ? tt("strap_change", null, "Change") : tt("connect_strap", null, "Choose strap"), () => pickStrap(ctx, box, onPicked)));
  if (saved && test) {
    const bpm = txt("div", "cy-note cy-su-bpm");
    body.appendChild(btn("cy-btn2", tt("su_test", null, "Test: show my heart rate"), () => test(bpm)));
    body.appendChild(bpm);
  }
  body.appendChild(box);
}

async function pickStrap(ctx, box, onPicked) {
  const dev = await ctx.device();
  if (!dev.heartRateStraps) return;
  box.textContent = "";
  box.appendChild(txt("div", "cy-note", tt("looking", null, "Looking for your strap… put it on and wake it.")));
  const r = await dev.heartRateStraps(8);
  box.textContent = "";
  if (r.error || !r.straps.length) { box.appendChild(txt("div", "cy-note", tt("no_strap", null, "No heart-rate strap found. Check it is on, or that your watch is broadcasting heart rate."))); return; }
  if (r.straps.length > 1) box.appendChild(txt("div", "cy-note", tt("strap_pick", null, "Several sources found: choose the one to use.")));
  for (const s of r.straps) {
    box.appendChild(btn("hb-btn hb-btn--secondary", s.name, async () => {
      await r.pick(s.id); keepStrapName(s.name); box.textContent = "";
      box.appendChild(txt("div", "cy-note", tt("strap_saved", { name: s.name }, "{name} will be used for your heart rate.")));
      onPicked();
    }));
  }
}

function heart(host, h) {
  const read = () => Promise.resolve(h.a.ctx.device()).then((dev) => dev.details()).then((i) => draw(i || {})).catch(() => draw({}));
  const say = (node, k, fb, v) => { node.textContent = tt(k, v, fb); };
  const test = (node) => {
    say(node, "su_testing", "Listening to the strap…");
    const END = { busy: ["su_test_busy", "A ride is reading the strap: its heart rate is on the live ride."],
      ended: ["su_test_ended", "Test over: the strap works."] };
    testHeart(h.a.ctx, (bpm) => say(node, "su_bpm", "♥ {bpm} bpm", { bpm }),
      (err) => say(node, ...(END[err] || ["su_test_none", "No heart rate from the strap yet."])));
  };
  const draw = (dev) => strapPanel(host, h.a.ctx, dev, read, test);
  read();
}

function options(host, ctx) {
  const boxes = OPTIONS.map(([key, k, fb]) => [key, optionToggle(host, key, tt(k, null, fb), ctx)]);
  return (d) => { for (const [key, box] of boxes) box.checked = !!(d.options || {})[key]; };
}

export const SETUP = {
  inPlace: true,
  mount(box, a) {
    const h = box._h = { a, patch: {} };
    box.appendChild(topbar(tt("back", null, "Back"), () => a.nav.back("menu"), tt("name_setup", null, "Setup")));
    h.strip = txt("div", "cy-ptabs"); h.strip.setAttribute("data-strip", "1"); box.appendChild(h.strip);
    h.parts = {};
    for (const p of PARTS) { h.parts[p] = txt("div", "cy-list cy-su-" + p); box.appendChild(h.parts[p]); }
    h.patch.bikes = bikesPart(h.parts.bikes, a.ctx);
    heart(h.parts.heart, h);
    const z = txt("div", "cy-card"); h.parts.zones.appendChild(z); h.patch.zones = zonePanel(z, a.ctx);
    const o = txt("div", "cy-card"); h.parts.options.appendChild(o); h.patch.options = options(o, a.ctx);
    SETUP.update(box, a);
  },
  update(box, a) {
    const h = box._h, p = PARTS.includes(a.part) ? a.part : "bikes";
    h.a = a;
    tabs(h.strip, PARTS.map((id) => ({ id, base: "cy-ptab", label: tt(LABEL[id][0], null, LABEL[id][1]) })), p,
      (id) => a.nav.go("setup", { part: id, replace: true }));
    for (const id of PARTS) h.parts[id].hidden = id !== p;
    for (const f of Object.values(h.patch)) f(a.d);
    a.shown = p;
  },
  unmount(box) { stopHeartTest(); box._h = null; box.textContent = ""; },
};
