// What is on the road ahead, on the screen that guides (V2-980-T5). The engine gives the list (`road_ahead`: at the
// start, every 3 min and after a reroute); the screen draws it and says each item once, from its own positions like
// the turns, through the out-of-turn mouth (`announce`, kind alert: his mute keeps alerts). Several items in one
// stretch are one warning. What the engine marks as not to be said (old, another kind, its way unknown) is only drawn.
const EVERY_MS = 180000, STRETCH_M = 1000;
const NAMES = {stopped:"stopped vehicle", accident:"accident", obstacle:"obstacle on the road", congestion:"slow traffic",
  closure:"road closed", lane_closed:"lane closed", camera:"fixed speed camera on this road",
  camera_section:"average speed camera", works:"roadworks", weather:"bad weather", other:"incident"};

export function roadAhead(ctx, target, t, mark, lost){
  let items = [], asked = 0, revision = "", pending = false;
  const said = new Set();          // per trip: a reroute does not say again what was said
  const ask = async (fix, screen) => {
    pending = true; asked = Date.now();
    try{
      const got = await ctx.action("road_ahead", {trip:target.trip, route:revision, dev:screen,
        at:{lat:fix.lat, lon:fix.lon}});
      if(got?.ok){ items = got.items || []; mark(items); }
      else if(got?.error === "route_unknown") lost();       // an engine that no longer has this route: ask a new one
    }catch(_){ /* the next beat asks again */ }
    pending = false;
  };
  const words = (group, lang) => {
    const kinds = [...new Set(group.map(x => x.kind))];
    const what = kinds.map(k => t("ahead_" + k, null, NAMES[k] || k));
    const list = what.length > 1 ? what.slice(0, -1).join(", ") + t("ahead_and", null, " and ") + what.at(-1) : what[0];
    const far = group[0].gap;
    const text = t("ahead_at", {what:list, distance:new Intl.NumberFormat(lang || "en", {style:"unit",
      unit:far >= 1000 ? "kilometer" : "meter", maximumFractionDigits:far >= 1000 ? 1 : 0})
      .format(far >= 1000 ? far/1000 : Math.round(far/10)*10)}, "{what} in {distance}");
    const loose = group.some(x => x.way === "unconfirmed" && x.kind !== "camera");
    const said = text + (loose ? t("ahead_unconfirmed", null, ", on your road, its direction not confirmed") : "");
    return said.charAt(0).toUpperCase() + said.slice(1);
  };
  return {
    // Each guiding fix: `left` is the screen's own metres to the end, the measure the engine's items carry.
    tick(fix, left, route, screen){
      if(route !== revision){ revision = route; asked = 0; }
      if(!pending && Date.now() - asked > EVERY_MS) ask(fix, screen);
      const reach = Math.max(2000, (fix.speed || 0) * 60);        // about 2 km or a minute ahead, whichever is farther
      const kept = items.filter(x => x.left < left + 50);          // passed: off the map
      if(kept.length !== items.length){ items = kept; mark(items); }
      const open = items.map(x => ({...x, gap:left - x.left})).filter(x => x.said && !said.has(x.id) && x.gap > 0);
      if(!open.length || open[0].gap > reach) return;
      const group = open.filter(x => x.gap - open[0].gap <= STRETCH_M);   // one stretch, one warning
      group.forEach(x => said.add(x.id));
      Promise.resolve(ctx.action("announce", {trip:target.trip, route:"road", step:group.map(x => x.id).join(" "),
        dev:screen, kind:"alert", text:words(group, ctx.lang)})).catch(() => {});
    },
  };
}
