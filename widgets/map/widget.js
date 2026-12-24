// Map: the places data.py located, pinned and numbered over OpenStreetMap tiles, with the list beneath.
//
// No map library and no fetch: the tiles are plain <img> elements (the same way the image viewer shows remote
// pictures), positioned with Web-Mercator arithmetic. The view FITS every pin, and re-fits when the card changes
// shape — a drag, maximize, or the chat docking beside it — through one ResizeObserver per card. A pin or a row
// goes through ctx.action("select"), the same door as the voice. Place names come from outside: textContent only.

import {injectStyles} from "./js/styles.js";
import {glyph, planner} from "./js/planner.js";
import {follow, marker, overlay} from "./js/guidance.js";
import {course, glider, steadyZoom, zoomFor} from "./js/drive.js";

const TILE = 256;
// The view switch shows the view it goes to: the whole route (a path between two ends) or the driving arrow.
const VIEW_GLYPH = {overview: "M6 19a2 2 0 1 0 0-4a2 2 0 1 0 0 4M18 9a2 2 0 1 0 0-4a2 2 0 1 0 0 4M8 17h6a3 3 0 0 0 0-6h-4a3 3 0 0 1 0-6h6",
                    driving: "M12 3l7 18-7-4-7 4z"};
// OpenStreetMap's own tiles, no key. CARTO's basemaps (used until 2026-09-28) started answering EVERY tile with an
// «API KEY REQUIRED» image — measured in the demo pass that day: the map card showed only that watermark.
const TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";

let _T = null;
function tt(key, params, fb){
  try{
    if(_T){ const s=_T("widgets.map."+key, params); if(s && s!=="widgets.map."+key) return s; }
  }catch(_){}
  let s = fb;
  if(params) for(const k in params) s = s.split("{"+k+"}").join(String(params[k]));
  return s;
}
function txt(tag, cls, s){ const e=document.createElement(tag); if(cls)e.className=cls; if(s!=null)e.textContent=s; return e; }

// Web Mercator: degrees → world pixels at zoom z.
function project(lat, lon, z){
  const n = TILE * Math.pow(2, z);
  const s = Math.sin(Math.max(-85, Math.min(85, lat)) * Math.PI / 180);
  return { x: (lon + 180) / 360 * n, y: (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n };
}

// The deepest zoom at which every pin fits the box with a margin; one pin sits at street level.
export function fit(places, w, h, pad = 48){
  if(!places.length) return { z: 2, cx: 0, cy: 0 };
  let z = places.length === 1 ? 15 : 17;
  for(; z > 1; z--){
    const pts = places.map(p => project(p.lat, p.lon, z));
    const xs = pts.map(p => p.x), ys = pts.map(p => p.y);
    if(Math.max(...xs) - Math.min(...xs) <= w - 2 * pad && Math.max(...ys) - Math.min(...ys) <= h - 2 * pad){
      return { z, cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2 };
    }
  }
  const p = project(places[0].lat, places[0].lon, 1);
  return { z: 1, cx: p.x, cy: p.y };
}

// Where the camera starts: every pin fitted; with no pin, his area at city level, else the whole world.
export function home(places, area, w, h){
  if(places.length) return fit(places, w, h);
  if(area && typeof area.lat === "number" && typeof area.lon === "number"){
    const p = project(area.lat, area.lon, 11); return { z: 11, cx: p.x, cy: p.y };
  }
  const z = w > 700 ? 3 : 2, n = TILE * Math.pow(2, z);
  return { z, cx: n / 2, cy: n / 2 };
}

// Drawn into `layer` (the part a glide slides), sized by `view`; `pad` px of tiles beyond each edge.
function drawMap(view, places, selected, ctx, cam, layer = view, pad = 0){
  // Retain every tile still in view. Use the unwrapped column because one world can appear twice.
  const tiles = new Map(Array.from(layer.querySelectorAll(".maptile"), img => [img.dataset.tile, img]));
  layer.querySelectorAll(".mappin,.maptrack").forEach(n => n.remove());
  const w = view.clientWidth || 600, h = view.clientHeight || 360;
  const { z, cx, cy } = cam;
  const ox = cx - w / 2, oy = cy - h / 2;             // world pixel at the view's top-left
  const max = Math.pow(2, z);
  const tx0 = Math.floor((ox - pad) / TILE), ty0 = Math.floor((oy - pad) / TILE);
  const tx1 = Math.floor((ox + w + pad) / TILE), ty1 = Math.floor((oy + h + pad) / TILE);
  for(let tx = tx0; tx <= tx1; tx++){
    for(let ty = ty0; ty <= ty1; ty++){
      if(ty < 0 || ty >= max) continue;
      const key = [z,tx,ty].join("/");
      let img = tiles.get(key);
      if(!img){
        const wx = ((tx % max) + max) % max;
        img = document.createElement("img");
        img.dataset.tile = key;
        img.className = "maptile"; img.alt = ""; img.loading = "lazy"; img.decoding = "async";
        img.src = TILES.replace("{z}", z).replace("{x}", wx).replace("{y}", ty);
        layer.insertBefore(img, layer.firstChild);
      }
      tiles.delete(key);
      img.style.left = Math.round(tx * TILE - ox) + "px"; img.style.top = Math.round(ty * TILE - oy) + "px";
    }
  }
  tiles.forEach(img => img.remove());
  places.forEach((p, i) => {
    const pt = project(p.lat, p.lon, z);
    const pin = document.createElement("button");
    pin.type = "button";
    pin.className = "mappin" + (selected === i + 1 ? " is-on" : "");
    pin.style.left = Math.round(pt.x - ox) + "px"; pin.style.top = Math.round(pt.y - oy) + "px";
    pin.title = p.name;
    pin.setAttribute("aria-label", `${i + 1}. ${p.name}`);
    const badge = txt("b", null, String(i + 1));
    if(p.trip) badge.replaceChildren(glyph("M5 22V3h14l-4 5 4 5H5"));
    pin.appendChild(badge);
    pin.appendChild(document.createElement("i"));
    if(!p.id) pin.disabled = true;
    pin.onclick = () => { try{ ctx && ctx.action && ctx.action("select", { placeId: String(p.id || "") }); }catch(_){} };
    layer.appendChild(pin);
  });
  // The attribution stays on the view, fixed and always visible, whatever the layer slides.
  if(!view.querySelector(":scope > .mapattr")) view.appendChild(txt("div", "mapattr", "© OpenStreetMap"));
}

export function render(el, data, ctx){
  _T = (ctx && typeof ctx.t === "function") ? ctx.t : null;
  injectStyles();
  el._hbMapData = data;
  // Repeating the order re-arms a screen stuck short of guiding (no route, no position); one that guides keeps on.
  const shown = el.querySelector(".mapguide")?.dataset.phase, asked = el._hbMapAsked !== data?.guidance?.asked;
  el._hbMapAsked = data?.guidance?.asked;
  if(el._hbMapStop && el._hbMapTrip === data?.guidance?.trip && el._hbMapDev === data?.guidance?.dev && shown
     && !(asked && !/^(guiding|arrived|road_end|links)$/.test(shown))){
    planner(el,data,ctx,tt);
    el._hbMapReport();
    return;
  }
  el._hbMapTrip = data?.guidance?.trip;
  el._hbMapDev = data?.guidance?.dev;    // the trip moved to another screen: this one paints it afresh
  if(el._hbMapStop) el._hbMapStop();
  el._hbMapStop = null;
  el.className = "hb-map";
  el.dataset.phase = "idle";
  const keepServices = el.querySelector(".mapplanner[open] .mapservice[open]") && !el._hbMapStop;
  el.textContent = "";
  const d = data || {};
  planner(el,d,ctx,tt);
  if(keepServices && !d.guidance){
    el.querySelector(".mapplanner").open = true;
    el.querySelector(".mapservice").open = true;
  }
  const places = d.guidance ? [d.guidance] : pinsOf(d);     // painted; `report.places` counts HIS pins, a trip's or not

  const view = txt("div", "mapview");
  view.setAttribute("data-hpan", "");
  el.appendChild(view);
  const layer = txt("div", "maplayer");   // tiles, pins and route: drawn on a fix, slid between fixes
  view.appendChild(layer);
  const pad = d.guidance ? TILE : 0;
  let drawnCam = null, placeMark = () => {};
  if(!places.length){
    view.appendChild(txt("div", "mapnote", tt("empty", null, "Search for a destination or ask by voice.")));
  }
  const selected = d.guidance ? 1 : Number(d.selected) || 0;

  // The CAMERA: where the map looks and how close. It starts at `home` and is HIS once he pans or zooms — kept on
  // the element across the re-renders a data push causes, dropped when the set of places changes.
  const key = places.map(p => `${p.lat},${p.lon}`).join("|");
  if(el._hbMapKey !== key){ el._hbMapKey = key; el._hbMapCam = null; }
  const cam = () => el._hbMapCam || frame(places);
  const frame = (places) => {     // the places (or the route) fitted beside the panel
    const w = view.clientWidth || 600, h = view.clientHeight || 360;
    const sheet = el.querySelector(".mapresults,.mapguide");
    if(!sheet) return home(places,d.area,w,h);
    const top = d.guidance || w >= 600 ? 72 : Math.min(120,h/3);
    const bottom = Math.min(sheet.offsetHeight + 24,h*.45);
    const right = w >= 300 ? 52 : 0;
    const c = fit(places,w-right,Math.max(96,h-top-bottom),34);
    return {...c,cx:c.cx+right/2,cy:c.cy+(bottom-top)/2};
  };
  let fix, path, following = true, phase = d.guidance ? "locating" : "idle", maneuver = "", full = false, trip = {};
  let marks = [], paint = () => {}, shownView = "", offset = 0, framed = false, level = null, drawn = null, frameId = 0;
  const glide = glider();   // the view drawn now, and his +/- on top of the driving zoom (this trip, this screen)
  const toView = (next) => {        // driving follows him; overview frames the whole route, north up
    if(next === shownView) return;
    shownView = next; following = next === "driving";
    el.dataset.view = next;
    framed = false;
    const flip = el.querySelector(".mapview-switch"), other = next === "driving" ? "overview" : "driving";
    if(flip){
      const label = tt("view_" + other, null, other === "overview" ? "Overview" : "Driving view");
      flip.title = label; flip.setAttribute("aria-label", label); flip.replaceChildren(glyph(VIEW_GLYPH[other]));
    }
    if(fix) paint(fix, path);
  };
  const frameRoute = () => {        // the whole route in view, a few dozen of its points are enough to fit it
    const step = Math.max(1, Math.floor(path.length / 64));
    el._hbMapCam = frame(path.filter((_, i) => i % step === 0 || i === path.length - 1).map(([lon, lat]) => ({lat, lon})));
    framed = true;
  };
  const report = () => {            // the route's voice as the latest order says it (a push of the same trip lands here)
    if(d.guidance) toView(el._hbMapData?.guidance?.view === "overview" ? "overview" : "driving");
    const muted = !!el._hbMapData?.muted, panel = el.querySelector(".mapguide");
    const voice = panel && panel.querySelector(".mapvoice");
    if(panel) panel.dataset.muted = muted;
    if(voice){ voice.textContent = muted ? "🔇" : "🔊"; voice.setAttribute("aria-label", tt(muted ? "unmute_guidance" : "mute_guidance", null, muted ? "Unmute directions" : "Mute directions")); }
    reportShown(ctx, pinsOf(el._hbMapData || d), d.guidance ? 0 : selected, view.clientWidth ? cam().z : null, phase, maneuver, full, trip, muted,
      shownView || "driving");
  };
  const pixelAt = c => (lat, lon) => {
    const p = project(lat, lon, c.z);
    return [p.x - c.cx + view.clientWidth/2, p.y - c.cy + view.clientHeight/2];
  };
  const relayout = () => {          // the whole drawing: tiles, pins, the route; his mark on top
    const c = cam();
    el.classList.toggle("mapshort", view.clientHeight < 470);
    drawMap(view, places, selected, ctx, c, layer, pad);
    if(fix) overlay(layer, path || [], pixelAt(c), marks);
    layer.style.transform = "";
    drawnCam = c;
    placeMark(c);
  };

  const ctl = txt("div", "mapctl");
  const zoomBy = (dz) => {
    if(d.guidance && following && shownView === "driving" && fix){ offset += dz; paint(fix, path); report(); return; }
    const c = cam(), z = Math.max(1, Math.min(18, c.z + dz)), f = Math.pow(2, z - c.z);
    el._hbMapCam = { z, cx: c.cx * f, cy: c.cy * f };
    relayout();
    report();
  };
  [["+", 1, tt("zoom_in", null, "Zoom in")], [String.fromCharCode(0x2212), -1, tt("zoom_out", null, "Zoom out")]].forEach(([g, dz, label]) => {
    const b = txt("button", null, g); b.type = "button"; b.title = label; b.setAttribute("aria-label", label);
    b.onclick = (e) => { e.stopPropagation(); zoomBy(dz); };
    b.onpointerdown = (e) => e.stopPropagation();
    ctl.appendChild(b);
  });
  view.appendChild(ctl);

  // One-finger PAN (pointer events: mouse and touch alike). A tap still reaches a pin: under 6px it is no drag.
  let drag = null;
  view.onpointerdown = (e) => { if(e.target.closest(".mappin")) return; drag = { x: e.clientX, y: e.clientY, c: cam(), moved: false };
    try{ view.setPointerCapture(e.pointerId); }catch(_){} };
  view.onpointermove = (e) => {
    if(!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if(!drag.moved && Math.hypot(dx, dy) < 6) return;
    following = false;
    drag.moved = true; view.classList.add("is-drag");
    el._hbMapCam = { z: drag.c.z, cx: drag.c.cx - dx, cy: drag.c.cy - dy };
    relayout();
  };
  view.onpointerup = view.onpointercancel = () => { drag = null; view.classList.remove("is-drag"); };

  if(d.guidance){
    const mark = marker(view);
    placeMark = c => {                // his mark where the glide has him, in the camera now on screen
      const at = drawn || fix;
      if(!at) return mark(null);
      const [x, y] = pixelAt(c)(at.lat, at.lon);
      mark(x, y, drawn ? drawn.course : course(fix, fix.road));
    };
    // Where the camera looks for a pose: on him while it follows (the speed's level, held by its margin, then his
    // +/- on top: each tap one level), else where it is.
    const aimAt = (pose) => {
      if(shownView === "overview"){ if(!framed && path && path.length > 1) frameRoute(); return cam(); }
      if(!following) return cam();
      level = steadyZoom(level, zoomFor(fix.speed, fix.toTurn));
      const z = Math.max(1, Math.min(18, level + offset)), p = project(pose.lat, pose.lon, z);
      return {z, cx: p.x, cy: p.y};
    };
    // A frame only slides: the layer moves with `transform` and his mark moves. The whole drawing waits for a fix,
    // a new level, or a slide past the tiles drawn beyond the edges.
    const frameAt = (pose, whole = false) => {
      const c = aimAt(pose), was = drawnCam;
      drawn = pose;
      el._hbMapCam = c;
      if(whole || !was || c.z !== was.z || Math.abs(c.cx - was.cx) > pad - 32 || Math.abs(c.cy - was.cy) > pad - 32){
        relayout();
      }else{
        layer.style.transform = `translate(${was.cx - c.cx}px,${was.cy - c.cy}px)`;
        placeMark(c);
      }
      if(pose.done) report();         // the camera it settled on is what the state says (its zoom), once per glide
    };
    const step = (now) => {         // frames only while it glides, the card is on screen and the trip is drawn
      frameId = 0;
      const pose = glide.at(now);
      if(!pose || !view.isConnected) return;
      frameAt(pose);
      if(!pose.done && !document.hidden) frameId = requestAnimationFrame(step);
    };
    paint = (position, points) => {   // a fix: the whole drawing once, where the glide starts; frames slide from there
      fix = position; path = points;
      const now = performance.now();
      glide.fix({lat: fix.lat, lon: fix.lon, course: course(fix, fix.road)}, now);
      frameAt(glide.at(now), true);
      if(!frameId) frameId = requestAnimationFrame(step);
    };
    const center = txt("button","mapcenter");
    center.append(glyph("M12 2v3M12 19v3M2 12h3M19 12h3M12 5a7 7 0 1 1 0 14a7 7 0 1 1 0-14M12 10a2 2 0 1 1 0 4a2 2 0 1 1 0-4"));
    center.type = "button";
    center.setAttribute("aria-label", tt("center",null,"Follow position"));
    center.onpointerdown = e => e.stopPropagation();
    center.onclick = () => { following = shownView === "driving"; if(fix) paint(fix,path); };
    const flip = txt("button", "mapview-switch");
    flip.type = "button";
    flip.onpointerdown = e => e.stopPropagation();   // his tap takes the same door as his words
    flip.onclick = () => Promise.resolve(ctx.action("set_view", {view: shownView === "driving" ? "overview" : "driving"})).catch(() => {});
    if(!d.guidance.mode || d.guidance.mode === "driving") ctl.prepend(flip, center);
    el._hbMapReport = report;
    el._hbMapStop = follow(view,d.guidance,ctx,tt,paint,(next, cue, shown = {}) => {
      if(phase === next && maneuver === cue && JSON.stringify(trip) === JSON.stringify(shown)) return;
      phase = next;
      maneuver = cue;
      trip = shown;
      report();
    }, () => render(el, {...el._hbMapData, guidance:null}, ctx),
    () => { full = el.offsetWidth >= innerWidth * 0.95 && el.offsetHeight >= innerHeight * 0.8; report(); },
    items => { marks = items; relayout(); });
  }else if(places.length){
    const results = txt("section", "mapresults");
    if(d.title) results.appendChild(txt("div","maptitle",String(d.title)));
    const list = txt("div", "maplist");
    places.forEach((p, i) => {
      const row = txt("button", "maprow" + (selected === i + 1 ? " is-on" : ""));
      row.type = "button";
      row.appendChild(txt("b", null, `${i + 1}.`));
      const body = document.createElement("div");
      body.appendChild(txt("span", null, p.name));
      const sub = [p.address, p.note].filter(Boolean).join(" · ");
      if(sub) body.appendChild(txt("small", null, sub));
      row.appendChild(body);
      row.onclick = () => { try{ ctx && ctx.action && ctx.action("select", { placeId: String(p.id || "") }); }catch(_){} };
      list.appendChild(row);
    });
    results.appendChild(list);
    el.appendChild(results);
    const pin = places[selected-1];
    if(pin && pin.id){
      const go = txt("button","mapgo hb-btn",tt("drive",null,"Go here"));
      go.type = "button";
      go.onclick = async () => ctx.action("navigate",{placeId:pin.id,
        ...(typeof ctx.screen === "function" ? {dev: await Promise.resolve(ctx.screen()).catch(() => "")} : {})});
      results.appendChild(go);
    }
  }

  // Lay out once the card has a size, and again whenever it changes shape.
  try{ if(el._hbMapRO) el._hbMapRO.disconnect(); }catch(_){}
  if(typeof ResizeObserver === "function"){
    let last = "";
    el._hbMapRO = new ResizeObserver(() => {
      const k = `${view.clientWidth}x${view.clientHeight}`;
      if(k !== last){ last = k; relayout(); report(); }
    });
    el._hbMapRO.observe(view);
  }
  relayout();
  report();   // a resize can refit the zoom
}

// V2-884 — what the map SHOWS, said through the host's one door after every paint with the revision it applied: how
// many places are pinned, the one picked (by name, "" = none) and how close it looks (his hand on +/−).
// A map with no size (minimised, hidden) fits its camera to a size it guessed: its zoom is unknown then (`null`, plan
// estado-UI V6), never a zoom nobody asked for.
const TRIP = ["destination", "turn_in", "road", "remaining_distance", "remaining_time", "arrival"];
// A trip says everything its panel shows (`guidance.show`'s object: destination, the next turn and how far, the road,
// distance and time left, the arrival), so the engine can answer whatever he asks about it; a field off the panel rests.
function pinsOf(d){ return (Array.isArray(d?.places) ? d.places : []).filter(p => typeof p.lat === "number" && typeof p.lon === "number"); }
function reportShown(ctx, places, selected, z, navigation, maneuver, fullscreen = false, trip = {}, muted = false, view = "driving"){
  if(!ctx || typeof ctx.state !== "function") return;
  const pick = places[selected - 1], zoom = z === null ? {} : {zoom: Math.max(1, Math.min(18, Math.round(Number(z) || 1)))};
  try{ Promise.resolve(ctx.state({places: Math.min(places.length, 99), selected: pick ? String(pick.name || "").slice(0, 40) : "",
    navigation, maneuver, muted, view, fullscreen, screen: trip.destination || navigation !== "idle" ? "route" : "places", ...TRIP.reduce((o, k) => ({...o, [k]:String(trip[k] || "").slice(0, 60)}), {}), ...zoom}, {applied: true, ...(z === null ? {forget: ["zoom"]} : {})})).catch(()=>{}); }catch(_){}
}
