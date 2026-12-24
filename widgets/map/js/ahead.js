// What is on the road ahead, on the screen that guides (V2-980-T5). The engine gives the list (`road_beat`, the heartbeat: at the
// start, every 3 min and after a reroute); the screen draws it and says each item once, from its own positions like
// the turns, through the out-of-turn mouth (`announce`, kind alert: his mute keeps alerts). Several items in one
// stretch are one warning. What the engine marks as not to be said (old, another kind, its way unknown) is only drawn.
const EVERY_MS = 180000, STOPPED_MS = 30000, STRETCH_M = 1000, STOP_GAP_MS = 15000, RUN_MS = 5000, RETRY_MS = 5000;
const NAMES = {stopped:"stopped vehicle", accident:"accident", obstacle:"obstacle on the road", congestion:"slow traffic",
  closure:"road closed", lane_closed:"lane closed", camera:"fixed speed camera on this road",
  camera_section:"average speed camera", works:"roadworks", weather:"bad weather", other:"incident"};

export function roadAhead(ctx, target, t, mark, lost){
  let items = [], asked = 0, revision = "", pending = false, stopped = false, run = null, along = null, told = false;
  const said = new Set();          // per trip: a reroute does not say again what was said
  const ask = async (fix, screen) => {
    pending = true; asked = Date.now();
    const sent = stopped;
    try{
      const got = await ctx.action("road_beat", {trip:target.trip, route:revision, dev:screen, stopped,
        at:{lat:fix.lat, lon:fix.lon}});
      if(got?.ok){ items = got.items || []; show(); told = sent; }
      else if(got?.error === "route_unknown") lost();       // an engine that no longer has this route: ask a new one
    }catch(_){ /* the next beat asks again */ }
    pending = false;
  };
  const name = k => t("ahead_" + k, null, NAMES[k] || k);
  const show = () => mark(items.map(x => ({...x, label:x.kind === "place" ? x.name
    : [name(x.kind), x.road, x.source].filter(Boolean).join(" · ")})));
  const far = (m, lang) => new Intl.NumberFormat(lang || "en", {style:"unit", unit:m >= 1000 ? "kilometer" : "meter",
    maximumFractionDigits:m >= 1000 ? 1 : 0}).format(m >= 1000 ? m/1000 : Math.round(m/10)*10);
  const words = (group, lang) => {
    if(group[0].inside){                      // he is already in it: said as such, never at the distance of its end
      const text = t("ahead_inside", {what:name(group[0].kind)}, "{what}: you're in it now");
      return text.charAt(0).toUpperCase() + text.slice(1);
    }
    const kinds = [...new Set(group.map(x => x.kind))];
    const what = kinds.map(name);
    const list = what.length > 1 ? what.slice(0, -1).join(", ") + t("ahead_and", null, " and ") + what.at(-1) : what[0];
    const text = t("ahead_at", {what:list, distance:far(group[0].gap, lang)}, "{what} in {distance}");
    const loose = group.some(x => x.way === "unconfirmed" && x.kind !== "camera");
    const said = text + (loose ? t("ahead_unconfirmed", null, ", on your road, its direction not confirmed") : "");
    return said.charAt(0).toUpperCase() + said.slice(1);
  };
  return {
    // The trip's end: the heartbeat's last beat, so his last position is not kept.
    end(screen){
      items = []; show();
      Promise.resolve(ctx.action("road_beat", {trip:target.trip, dev:screen, ended:true})).catch(() => {});
    },
    // Each guiding fix: `left` is the screen's own metres to the end, the measure the engine's items carry.
    tick(fix, left, route, screen){
      if(route !== revision){ revision = route; asked = 0; run = null; }   // a new route: its metres start again
      // He stopped (under 1 m/s) or moves again (over 2 m/s): a beat now, so «save where I am» has where he is. Moving
      // again always beats; a stop beats at most every 15 s after the last beat (stop-and-go): until then he counts as
      // moving, and a moving beat goes stale for `learn here` — the safe side. A browser that gives no speed: read off
      // his metres along the route over at least 5 s; until it can be read, unknown, and unknown is never stopped.
      if(!run || Date.now() - run.t >= RUN_MS){ along = run ? (run.left - left) / ((Date.now() - run.t) / 1000) : null; run = {left, t:Date.now()}; }
      const speed = Number.isFinite(fix.speed) ? fix.speed : along;
      if(speed === null ? stopped : stopped ? speed > 2 : speed < 1 && (!asked || Date.now() - asked > STOP_GAP_MS)){ stopped = !stopped; asked = 0; }
      // one beat at a time; a state the engine has not taken (its beat lost or refused) is sent again: the first at
      // once (a change sets `asked` to 0), then at most every 5 s, never on every fix
      const wait = stopped !== told ? RETRY_MS : stopped ? STOPPED_MS : EVERY_MS;
      if(!pending && (!asked || Date.now() - asked >= wait)) ask(fix, screen);
      const reach = Math.max(2000, (fix.speed || 0) * 60);        // about 2 km or a minute ahead, whichever is farther
      const kept = items.filter(x => (x.end ?? x.left) < left + 50);   // all of it passed: off the map
      if(kept.length !== items.length){ items = kept; show(); }
      for(const p of items.filter(x => x.kind === "place" && !said.has(x.id) && left - x.left > 0 && left - x.left <= x.reach)){
        said.add(p.id);                         // his place, about 3 km ahead: said alone, a statement; his mute keeps it quiet
        const text = t("ahead_place", {name:p.name, distance:far(left - p.left, ctx.lang)}, "In {distance}: {name}");
        Promise.resolve(ctx.action("announce", {trip:target.trip, route:"road", step:p.id, dev:screen, kind:"place",
          text:text.charAt(0).toUpperCase() + text.slice(1)})).catch(() => {});
      }
      const open = items.map(x => ({...x, gap:x.inside ? 0 : left - x.left}))
        .filter(x => x.kind !== "place" && x.said && !said.has(x.id) && (x.inside || x.gap > 0));
      if(!open.length || open[0].gap > reach) return;
      const group = open[0].inside ? [open[0]]                          // inside one: alone, said as inside
        : open.filter(x => !x.inside && x.gap - open[0].gap <= STRETCH_M);   // one stretch, one warning
      group.forEach(x => said.add(x.id));
      Promise.resolve(ctx.action("announce", {trip:target.trip, route:"road", step:group.map(x => x.id).join(" "),
        dev:screen, kind:"alert", text:words(group, ctx.lang)})).catch(() => {});
    },
  };
}
