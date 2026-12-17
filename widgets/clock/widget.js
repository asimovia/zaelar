// Clock widget: large centered digital clock. Browser-local time, refreshed every second.
// Data comes from the server but is used only as an initial fallback; the client renders the real clock.

function injectStyles(){
  if(document.getElementById("hb-clock-css"))return;
  const s=document.createElement("style"); s.id="hb-clock-css"; s.textContent=`
  /* No frame of our own (the chrome is the host's) and the clock fills its page, centred (V2-876 P-33). Figures in
     the house sans with tabular digits — a monospace face slashes the zero. */
  .hb-clock{font-family:var(--sans,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif);color:var(--hb-ink,#0d1622);
            width:100%;min-height:100%;box-sizing:border-box;padding:var(--sp-5,24px) var(--sp-4,16px);text-align:center;
            display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px}
  .hb-clock .time{font-family:inherit;font-size:72px;font-weight:600;
                  color:var(--hb-ink,#0d1622);letter-spacing:-.01em;line-height:1;font-variant-numeric:tabular-nums}
  .hb-clock .time .sec{color:var(--hb-accent2,#16B8A6);font-size:54px;margin-left:4px}
  .hb-clock .dow{font-size:15px;color:var(--hb-muted,#5b6b82);letter-spacing:.02em}
  .hb-clock .date{font-size:15px;color:var(--hb-muted,#3a4757);letter-spacing:.01em}.hb-clock .date::first-letter{text-transform:uppercase}
  .hb-clock .tz{font-size:13px;color:var(--hb-muted,#9aa7b8);margin-top:2px}
  @media(max-width:480px){.hb-clock .time{font-size:64px}.hb-clock .time .sec{font-size:44px}}
  `; document.head.appendChild(s);
}

export function destroy(el){
  clearInterval(el._clockTimer);
  el._clockTimer = null;
}

// The zone the clock shows: a valid IANA id the engine sent for him, else the device's. Unreadable → none.
function zoneOf(want){
  try{ if(want){ new Intl.DateTimeFormat("en", {timeZone: want}); return want; } }catch(_){}
  try{ return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; }catch(_){ return ""; }
}
// V2-613: this is a SYSTEM widget, so day/month names follow the operator's language — but a hand-built
// template of translated WORDS cannot also reorder "January 5, 2026" into "5 de enero de 2026" (English and
// Spanish put the day and month in different places, and other languages differ further still). `Intl` already
// solves the whole shape — order, connectors, capitalization — for any locale, from `ctx.lang` alone; no bundle
// keys needed for this widget at all.
export function render(el, data, ctx){
  injectStyles();
  destroy(el);

  el.className="hb-clock";
  el.textContent="";
  const time = document.createElement("div"); time.className="time";
  const hm = document.createElement("span"); hm.className="hm";
  const sec = document.createElement("span"); sec.className="sec";
  time.appendChild(hm); time.appendChild(sec);
  const dow = document.createElement("div"); dow.className="dow";
  const date = document.createElement("div"); date.className="date";
  const tz = document.createElement("div"); tz.className="tz";
  el.appendChild(time); el.appendChild(dow); el.appendChild(date); el.appendChild(tz);

  const timeZone = zoneOf(data && data.tz) || undefined;
  const local = options => new Intl.DateTimeFormat(ctx?.lang || "en", {timeZone, ...options});
  const hours = new Intl.DateTimeFormat("en-GB", {timeZone, hourCycle:"h23", hour:"2-digit",
                                                minute:"2-digit", second:"2-digit"});
  const weekday = local({weekday:"long"});
  const calendar = local({day:"numeric", month:"long", year:"numeric"});
  const name = local({timeZoneName:"long"});
  function tick(){
    const d = new Date();
    const [h,m,s] = hours.format(d).split(":");
    hm.textContent = h + ":" + m;
    sec.textContent = ":" + s;
    const day = weekday.format(d);
    dow.textContent = day.charAt(0).toUpperCase() + day.slice(1);
    date.textContent = calendar.format(d);
    tz.textContent = name.formatToParts(d).find(p => p.type === "timeZoneName")?.value || timeZone || "";
  }
  tick();
  el._clockTimer = setInterval(tick, 1000);
}
