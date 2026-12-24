// The driving view's camera, as plain numbers (V2-980-T4): which way is up, how close, and where his arrow stands
// between two fixes. No drawing here: the renderer that shows it (vector or the raster fallback) reads these.

const metres = 111320;
const MOVING_MS = 2.5;          // below ~9 km/h the GPS course wanders: the road's bearing says which way he goes
const GLIDE_MAX_MS = 1500;      // a glide never lasts longer than this, however late the next fix is
const JUMP_M = 250;             // a fix further than this from the arrow is a new place, not a movement: no glide

const wrap = deg => ((deg % 360) + 360) % 360;

// The bearing from a to b ([lon, lat] pairs), degrees clockwise from north.
export function bearing([lon1, lat1], [lon2, lat2]){
  const dx = (lon2 - lon1) * Math.cos((lat1 + lat2) / 2 * Math.PI / 180), dy = lat2 - lat1;
  return dx || dy ? wrap(Math.atan2(dx, dy) * 180 / Math.PI) : null;
}

// Which way is up: the GPS course while he moves, else the road's bearing at his projected point, else nothing
// (north stays up). Never the compass: the phone may lie in any position in the car.
export function course(fix, roadBearing){
  if(fix && fix.speed >= MOVING_MS && Number.isFinite(fix.heading)) return wrap(fix.heading);
  return Number.isFinite(roadBearing) ? wrap(roadBearing) : null;
}

// How close: wide on a fast road, close in town, and close again as a turn nears. His +/- is an offset on top.
export function zoomFor(speed, toTurn, offset = 0){
  const v = Math.max(5, Number(speed) || 0);                     // m/s; standing or slow reads as town speed
  let z = 17.5 - Math.log2(v / 5);                               // 18 km/h → 17.5 · 72 km/h → 15.5 · 144 km/h → 14.5
  if(Number.isFinite(toTurn) && toTurn < 300) z = Math.max(z, 17 - toTurn / 300);
  return Math.max(3, Math.min(18, Math.max(13.5, Math.min(17.5, z)) + offset));
}

// The whole zoom the raster draws, moved only once the driving zoom is past the next level's middle by a margin: a
// speed wavering around a half never flips it, and each flip repaints every tile.
export function steadyZoom(shown, target, margin = 0.25){
  if(!Number.isFinite(shown)) return Math.round(target);
  return Math.abs(target - shown) >= 0.5 + margin ? Math.round(target) : shown;
}

function apart(a, b){
  return Math.hypot((b.lon - a.lon) * metres * Math.cos(a.lat * Math.PI / 180), (b.lat - a.lat) * metres);
}

// The arrow glides from where it is drawn to each new fix over the time the fixes take to come, never jumping.
export function glider(){
  let from = null, to = null, started = 0, span = 0;
  const angle = (a, b, t) => a === null || b === null ? b : wrap(a + ((((b - a) % 360) + 540) % 360 - 180) * t);
  const at = now => {
    if(!to) return null;
    if(!from || !span) return {...to, done: true};
    const t = Math.max(0, Math.min(1, (now - started) / span)), e = t * (2 - t);   // eases out: no jolt on arrival
    return {lat: from.lat + (to.lat - from.lat) * e, lon: from.lon + (to.lon - from.lon) * e,
            course: angle(from.course, to.course, e), done: t >= 1};
  };
  return {
    // A new target: the pose drawn now is where the glide starts.
    fix(pose, now){
      const here = at(now);
      const gap = here ? apart(here, pose) : Infinity;    // the same place again (a redraw) is drawn at once
      span = gap > 0.5 && gap <= JUMP_M ? Math.min(GLIDE_MAX_MS, Math.max(0, now - (to?.at ?? now))) : 0;
      from = span ? here : null;
      to = {...pose, at: now};
      started = now;
    },
    at,
  };
}
