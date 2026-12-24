// The live track belongs to the screen that asked for the trip: it opens the map full screen and guides by itself
// (INI-103-T7). Another screen showing the same trip guides only on a tap there. Only the fix used to ask for a
// route leaves the screen, and the engine refuses it while his location switch is off.
import {glyph, routeLinks} from "./planner.js";
import {course} from "./drive.js";
import {roadAhead} from "./ahead.js";

const metres = 111320;
function segment([x,y], [u,v], reference) {
  const scale = metres * Math.cos(reference * Math.PI / 180);
  const dx = (u-x)*scale, dy = (v-y)*metres;
  return {x,y,scale,dx,dy,length:Math.hypot(dx,dy)};
}

// Accumulate distances backwards, so progress and distance to the next turn share one projection.
function road(result) {
  const segments = [];
  let remaining = 0;
  for(let i = result.steps.length-2; i >= 0; i--){
    const line = result.steps[i].points, end = remaining;
    for(let j = line.length-2; j >= 0; j--){
      const s = segment(line[j], line[j+1], line[j][1]);
      if(!s.length) continue;
      segments.push({...s, remaining, end, next:result.steps[i+1], step:i+1});
      remaining += s.length;
    }
  }
  return {segments:segments.reverse(), total:remaining, duration:result.duration, gap:result.road_end_gap_m,
          roads:result.steps.map(step => step.name || ""),
          path:result.steps.flatMap(step => step.points)};
}

function position(route, fix) {
  let nearest = Infinity, at;
  // At a crossing or on a retraced road a fix can project onto several legs. Prefer
  // the next reachable stretch, allowing a little backtracking for GPS noise.
  const prior = route.progress;
  const noise = Math.max(6, fix.accuracy || 0);
  for(const s of route.segments){
    const x = (fix.lon-s.x)*s.scale, y = (fix.lat-s.y)*metres;
    const t = Math.max(0, Math.min(1, (x*s.dx + y*s.dy)/(s.length*s.length)));
    const distance = Math.hypot(x-t*s.dx, y-t*s.dy);
    const left = s.remaining + (1-t)*s.length;
    const backward = prior ? Math.max(0, left-prior.left-noise) : 0;
    const score = distance + backward + (prior ? Math.abs(left-prior.left)*0.001 : 0);
    if(score >= nearest) continue;
    nearest = score;
    at = {distance, left, turn:left-s.end, next:s.next, step:s.step, bearing:(Math.atan2(s.dx, s.dy)*180/Math.PI+360)%360};
  }
  return at;
}

const turns = {
  "left": ["←", "left", "Turn left"],
  "right": ["→", "right", "Turn right"],
  "slight left": ["↖", "slight_left", "Bear left"],
  "slight right": ["↗", "slight_right", "Bear right"],
  "sharp left": ["↙", "sharp_left", "Turn sharply left"],
  "sharp right": ["↘", "sharp_right", "Turn sharply right"],
  "uturn": ["↶", "uturn", "Make a U-turn"],
  "straight": ["↑", "straight", "Continue straight"],
};
function instruction(next, t){
  if(next.type === "arrive") return ["⚑", t("destination", null, "Destination")];
  const [arrow, key, fallback] = Object.hasOwn(turns,next.modifier) ? turns[next.modifier] : ["•","next","Next maneuver"];
  const cue = next.exit ? t("exit", {n:next.exit}, "Exit {n}") : t(key, null, fallback);
  return [next.exit ? "⟳" : arrow, [cue,next.name].filter(Boolean).join(" · ")];
}
function distance(m, lang){
  return new Intl.NumberFormat(lang || "en", {style:"unit", unit:m >= 1000 ? "kilometer" : "meter",
    maximumFractionDigits:m >= 1000 ? 1 : 0}).format(m >= 1000 ? m/1000 : m);
}

const paths = {
  "→":"M6 21v-9q0-5 5-5h10m-5-5 5 5-5 5",
  "←":"M18 21v-9q0-5-5-5H3m5-5-5 5 5 5",
  "↑":"M12 21V3M5 10l7-7 7 7",
  "↗":"M6 21v-6L18 3M10 3h8v8",
  "↖":"M18 21v-6L6 3M14 3H6v8",
  "↙":"M18 21V4L5 17m0-8v8h8",
  "↘":"M6 21V4l13 13m0-8v8h-8",
  "↶":"M19 21V9a7 7 0 0 0-14 0v8m-4-4 4 4 4-4",
  "⟳":"M12 22v-5a7 7 0 1 1 7-7h4m-4-4 4 4-4 4",
  "•":"M12 5a7 7 0 1 1 0 14a7 7 0 1 1 0-14",
  "⚑":"M5 22V3h14l-4 5 4 5H5"
};

function metric(parent,tag,label){
  const item = document.createElement("div"), value = document.createElement(tag), caption = document.createElement("small");
  caption.textContent = label;
  item.append(value,caption);
  parent.append(item);
  return value;
}

export function follow(view, target, ctx, t, paint, report, stopped, covered, mark){
  const panel = document.createElement("section"), line = document.createElement("strong");
  panel.className = "mapguide";
  line.setAttribute("role","status");
  const detail = document.createElement("small");
  const turn = document.createElement("div"), range = document.createElement("b"), sign = document.createElement("span");
  turn.className = "mapmaneuver";
  turn.append(sign,range,line);
  const arrival = document.createElement("div");
  arrival.className = "maparrival";
  const eta = metric(arrival,"time",t("eta",null,"Arrival"));
  const remaining = metric(arrival,"b",t("remaining",null,"Remaining"));
  const length = metric(arrival,"b",t("distance",null,"Distance"));
  const actions = document.createElement("div");
  actions.className = "mapactions";
  panel.append(turn,detail,actions,arrival);
  view.before(panel);
  const button = (label, action) => {
    const b = document.createElement("button");
    b.className = "hb-btn hb-btn--secondary"; b.type = "button"; b.textContent = label; b.onclick = action; actions.append(b);
    return b;
  };
  let closed = false, release, watcher, route, pending = false, latest, lastRequest = 0, generation = 0, retried;
  const told = new Set(); let revision = "", screen = "";   // the steps said on THIS route (the engine's id): a reroute starts anew
  const ahead = roadAhead(ctx, target, t, mark, () => { route = null; lastRequest = 0; });
  const live = () => !closed && view.isConnected && !document.hidden && view.clientWidth > 0;
  const halt = () => {
    generation++;
    if(release) release();
    release = null;
    clearInterval(watcher);
    pending = false;
  };
  // Keep the route only while this same trip remains mounted.
  const pause = () => {
    halt();
    locate();
    watcher = setInterval(() => {
      if(!view.isConnected) dispose();
      else if(live()) start();
    }, 500);
  };
  const dispose = () => { closed = true; halt(); };
  // What the screen shows of the trip is ONE object: it paints the panel and it is the state the engine reads.
  const show = (phase, title, summary = "", maneuver = "", trip = {}) => {
    panel.dataset.phase = phase;
    view.parentElement.dataset.phase = phase;
    if(phase === "guiding") arrival.append(voice,stop);
    else actions.append(voice,stop);
    if(line.textContent !== title) line.textContent = title;
    detail.textContent = [title === target.name ? "" : target.name, summary].filter(Boolean).join(" · ");
    const named = String(target.name || "");      // a destination given as coordinates has no name: never a position
    report(phase,maneuver,{destination:/^\s*-?[\d.]+\s*,\s*-?[\d.]+\s*$/.test(named) ? "" : named, ...trip});
  };
  // Each state the voice says as it is: without permission, without a position, without a route, switch off.
  const wait = (phase, label) => {
    halt();
    show(phase,label);
    resume.hidden = !driving;
  };
  const unavailable = () => wait("no_route",t("no_route",null,"Route unavailable"));
  // The route service that missed twice is its own state, on the screen and said once: never «no route».
  const down = () => {
    const line = t("router_down",null,"The route service isn't answering. Ask me again to retry.");
    wait("router_down",line);
    Promise.resolve(ctx.action("announce", {trip:target.trip, route:`down:${lastRequest}`, step:0, dev:screen,
      text:line})).catch(() => {});
  };
  const fixNeeded = (error) => error === "denied"
    ? wait("no_permission",t("no_permission",null,"Location is not allowed for Zaelar on this device"))
    : wait("no_position",t("gps",null,"Location unavailable"));
  const switchedOff = () => wait("location_off",t("location_off",null,"Location is off in Zaelar's privacy settings"));
  const locate = () => show("locating",t("locating",null,"Waiting for GPS"));
  // A router that never answered is asked once more by itself; a second miss, or a real «no route», waits for him.
  const failed = (error, run) => {
    pending = false;
    if(error === "location_off") return switchedOff();
    if(error === "no_route") return unavailable();
    if(retried) return down();
    retried = true; lastRequest = 0;
    setTimeout(() => { if(run === generation && latest) update(latest); }, 2000);
  };
  const update = async (fix) => {
    if(!live()) return;
    if(!fix || fix.error) return fixNeeded(fix && fix.error);
    latest = fix;
    if(fix.accuracy > 50) return locate();
    if(pending) return;
    const at = route && position(route,fix), off = Math.max(45,(fix.accuracy || 0)*2);
    // Off the road at the fix the route was asked from (a building, a car park): the route starts at the nearest
    // road point, so guidance starts there; only moving away from that fix while off the road asks a new one.
    const moved = !route?.from || Math.hypot((fix.lon-route.from.lon)*metres*Math.cos(fix.lat*Math.PI/180),
      (fix.lat-route.from.lat)*metres) > off;
    if(!at || (at.distance > off && moved)){
      show("routing",t("routing",null,"Finding a route"));
      paint(fix, []);
      if(Date.now() - lastRequest < 12000) return;
      lastRequest = Date.now();
      pending = true;
      const run = generation;
      try{
        const result = await ctx.action("directions", {trip:target.trip, origin:{lat:fix.lat,lon:fix.lon}});
        if(run !== generation) return;
        if(!live()) return pause();
        pending = false;
        if(!result || !result.ok) return failed(result?.error, run);
        retried = false;
        route = road(result);
        route.from = {lat:fix.lat, lon:fix.lon};
        revision = result.route; told.clear();
        if(!route.total) return unavailable();
        if(latest.accuracy > 50) return locate();
        return update(latest);
      }catch(error){ if(run === generation) live() ? failed("", run) : pause(); }
      return;
    }
    // Anchor the noise allowance to the furthest fix. Small backwards steps must not accumulate.
    if(!route.progress || at.left < route.progress.left) route.progress = at;
    paint({...fix, road:at.bearing, toTurn:at.turn}, route.path);   // the road's way and the turn ahead set the camera
    if(at.left < 20 && at.distance < 20){
      halt();
      ahead.end(screen);                       // arrived: his last position leaves the trip
      if(route.gap > 20){
        return show("road_end",t("road_end",null,"End of car route"),
          t("gap",{distance:distance(route.gap,ctx.lang)},"Destination {distance} away"));
      }
      return show("arrived",t("arrived",null,"Arrived"));
    }
    const minutes = Math.ceil(route.duration * at.left / route.total / 60);
    const [arrow, maneuver] = instruction(at.next,t);
    if(sign.dataset.arrow !== arrow){
      sign.dataset.arrow = arrow;
      sign.replaceChildren(glyph(paths[arrow]));
    }
    const arrivalTime = new Date(Date.now() + route.duration * at.left / route.total * 1000);
    const trip = {turn_in:distance(at.turn, ctx.lang), remaining_distance:distance(at.left,ctx.lang),
      remaining_time:minutes < 60 ? t("minutes",{n:minutes},"{n} min")
        : t("hours",{hours:Math.floor(minutes/60),minutes:minutes%60},"{hours} h {minutes} min"),
      arrival:arrivalTime.toLocaleTimeString(ctx.lang, {hour:"2-digit",minute:"2-digit",hourCycle:"h23"}),
      road:route.roads[at.step-1] || ""};
    range.textContent = trip.turn_in;
    eta.dateTime = arrivalTime.toISOString();
    eta.textContent = trip.arrival;
    remaining.textContent = trip.remaining_time;
    length.textContent = trip.remaining_distance;
    show("guiding",maneuver,"",maneuver,trip);
    ahead.tick(fix, at.left, revision, screen);
    // Each turn is said once, as he nears it (or as guidance starts), through the engine's out-of-turn mouth.
    if(!told.has(at.step) && (at.turn <= 250 || !told.size)){
      told.add(at.step);
      Promise.resolve(ctx.action("announce", {trip:target.trip, step:at.step, route:revision, dev:screen,
        text:t("in",{distance:distance(at.turn,ctx.lang)},"In {distance}") + ", " + maneuver})).catch(() => {});
    }
  };
  async function start(){
    halt();
    resume.hidden = here.hidden = true;
    lastRequest = 0; retried = false;
    locate();
    const run = generation;
    try{
      const dev = await ctx.device();
      if(run !== generation) return;
      if(!live()) return pause();
      watcher = setInterval(() => { if(!view.isConnected) dispose(); else if(!live()) pause(); }, 1000);
      const stop = dev.watchLocation(fix => { if(run === generation) update(fix); });
      if(run === generation) release = stop;
      else stop();
    }catch(error){ if(run === generation) fixNeeded(); }
  }
  const driving = !target.mode || target.mode === "driving";
  const resume = button(t("resume",null,"Resume"), start);
  const here = button(t("here",null,"Guide here"), () => {   // his tap claims the trip here, by the same order
    Promise.resolve(ctx.action("navigate", {destination:`${target.lat},${target.lon}`, dev:screen})).catch(() => {}); start(); });
  resume.hidden = here.hidden = true;
  // The route's voice: his tap takes the same door as his words (`mute_guidance`), the label follows `muted`.
  const voice = button("🔊", () => Promise.resolve(ctx.action(panel.dataset.muted === "true" ? "unmute_guidance"
    : "mute_guidance", {})).catch(() => {}));
  voice.classList.add("mapvoice");
  const stop = button(t("stop",null,"Stop"), async () => {
    halt();
    // GPS is off locally. Only the matching trip's confirmed removal can report idle.
    stop.disabled = resume.hidden = here.hidden = true;
    show("unavailable", "…");
    let result;
    try{ result = await ctx.action("stop_navigation", {trip:target.trip}); }
    catch(error){ result = null; }
    if(closed) return;
    if(result?.ok) return stopped();
    stop.disabled = false;
    wait("unavailable",t("stop_failed", null, "Unable to end trip"));
  });
  const origin = target.origin?.name;
  if(!driving){
    show("links",target.name,
      [origin ? t("links_from",{name:origin},"Links from {name}") : "",t("external",null,"Open directions in a map service")]
        .filter(Boolean).join(" · "));
    routeLinks(panel,target);
    return dispose;
  }
  const options = document.createElement("details"), label = document.createElement("summary");
  label.textContent = t("options",null,"Other options");
  options.className = "mapoptions";
  options.append(label);
  routeLinks(options,target);
  panel.append(options);
  show("locating",t("locating",null,"Waiting for GPS"));
  // A shared map may be open on several screens: the one that asked takes its screen and guides; another offers a tap.
  Promise.resolve(typeof ctx.screen === "function" ? ctx.screen() : "").catch(() => "").then(me => {
    if(closed) return;
    screen = me || "";
    if(target.dev && me === target.dev){
      try{ if(typeof ctx.fullscreen === "function") ctx.fullscreen(true); }catch(_){ /* the host keeps its layout */ }
      setTimeout(() => { if(!closed) covered(); }, 400);   // whether it covers the screen is MEASURED, then reported
      return start();
    }
    here.hidden = false;
    show("elsewhere",target.name,target.dev ? t("elsewhere",null,"Guiding on the screen that asked") : "");
  });
  return dispose;
}

// The route, drawn once per whole drawing into the layer a glide slides, with what lies on it ahead.
export function overlay(layer, path, pixel, marks = []){
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns,"svg"), line = document.createElementNS(ns,"polyline");
  svg.setAttribute("class","maptrack");
  line.setAttribute("points", path.map(([lon,lat]) => pixel(lat,lon).join(",")).join(" "));
  const halo = line.cloneNode(false);
  halo.setAttribute("class","maphalo");
  svg.append(halo,line);
  for(const m of marks){
    const [x, y] = pixel(m.lat, m.lon), dot = document.createElementNS(ns,"circle"), tip = document.createElementNS(ns,"title");
    dot.setAttribute("class", "maphazard is-" + m.kind);
    dot.setAttribute("cx", x); dot.setAttribute("cy", y); dot.setAttribute("r", 8);
    tip.textContent = m.label || m.road;
    dot.append(tip);
    svg.append(dot);
  }
  layer.append(svg);
}

// His mark: made once, moved each frame. A filled, edged arrow on his course while moving, else on the road's
// (never the compass); with no course yet, a dot. `move(null)` hides it.
export function marker(view){
  const ns = "http://www.w3.org/2000/svg", el = (tag, attrs) => {
    const n = document.createElementNS(ns, tag);
    for(const k in attrs) n.setAttribute(k, attrs[k]);
    return n;
  };
  const svg = el("svg", {class: "maptrack mapmark"}), zone = el("circle", {class: "mapzone", r: 22});
  const dot = el("circle", {r: 8}), arrow = el("path", {class: "maparrow", d: "M0 -17L13 14L0 7L-13 14Z"});
  svg.append(zone, dot, arrow);
  view.append(svg);
  return (x, y, up) => {
    svg.style.display = x === null ? "none" : "";
    if(x === null) return;
    zone.setAttribute("cx", x); zone.setAttribute("cy", y);
    const heading = up !== null && up !== undefined;
    dot.setAttribute("display", heading ? "none" : "inline");
    arrow.setAttribute("display", heading ? "inline" : "none");
    if(heading) arrow.setAttribute("transform", `translate(${x} ${y}) rotate(${up})`);
    else{ dot.setAttribute("cx", x); dot.setAttribute("cy", y); }
  };
}
