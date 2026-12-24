export function injectStyles(){
  if(document.getElementById("hb-map-css"))return;
  const s=document.createElement("style"); s.id="hb-map-css"; s.textContent=`
  .hb-map{--edge:clamp(10px,2%,20px);--paper:var(--hb-bg,#1F242B);--ink:var(--hb-ink,#F2F4F7);
          --blue:var(--hb-c-blue,#4C9AFF);--muted:var(--hb-muted,#A7B0BE);--ground:var(--canvas,#16191E);
          --lift:var(--hb-shadow-2,0 6px 24px #12192455);--rule:var(--hb-line,#8884);
          position:relative;width:100%;height:100%;min-height:250px;container-type:inline-size;
          font:var(--fs-ui,1rem)/1.35 var(--sans,system-ui);color:var(--ink);isolation:isolate;overflow:hidden}
  .hb-map *{box-sizing:border-box}
  .hb-map [hidden]{display:none!important}
  .hb-map .mapglyph{display:block;width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:2;
          stroke-linejoin:round;stroke-linecap:round;flex:none}
  .hb-map :is(button,summary,select){cursor:pointer}
  .hb-map :is(button,summary,a,select):hover{filter:brightness(1.13)}
  .hb-map :is(button,summary,a,select):active{filter:brightness(.9)}
  .hb-map :focus-visible{outline:2px solid var(--blue);outline-offset:2px}
  .hb-map [aria-busy=true],.hb-map :disabled{opacity:.68}
  .hb-map :is(.mapguide,.maptools,.maparrival,.mapmaneuver,.mapresults){position:absolute;inset:var(--edge);
          pointer-events:none;z-index:4}
  .hb-map .maptools{z-index:5}
  .hb-map :is(.mapnav,.maptools select,.mapplanner>summary,.mapdrawer,.mapguide:not([data-phase=guiding]),
          .maparrival,.mapmaneuver,.mapresults,.mapnote,.mapstatus){border:1px solid var(--rule);
          border-radius:18px;background:var(--paper);color:var(--ink);box-shadow:var(--lift);pointer-events:auto}
  .hb-map :is(.mapnav,.mapfields,.mapactions,.maplinks){display:flex;align-items:center;gap:8px;min-width:0}
  .hb-map .mapnav{height:56px;padding:5px 5px 5px 14px;width:min(calc(100% - 64px),420px);border-radius:28px}
  .hb-map .mapnav>.mapglyph{color:var(--muted);width:20px}
  .hb-map .mapnav input.hb-input{flex:1;min-width:0;font:inherit;padding:0;border:none;background:none;box-shadow:none;
          height:44px;color:var(--ink)}
  .hb-map .mapnav input::placeholder{color:var(--muted)}
  .hb-map .mapnav button,.hb-map .mapplanner>summary{display:grid;place-items:center;flex:none;
          width:44px;height:44px;min-width:0;padding:0;border-radius:50%}
  .hb-map .mapnav button{background:var(--blue);color:var(--ground);border:0}
  .hb-map .mapplanner>summary{position:absolute;right:0;top:0;width:54px;height:54px;list-style:none}
  .hb-map .mapplanner>summary::-webkit-details-marker{display:none}
  .hb-map .mapplanner[open]>summary{color:var(--blue)}
  .hb-map .maptools select{width:auto;min-height:44px;font:600 .88rem var(--sans,system-ui);padding:0 12px;
          border-radius:24px;max-width:65%}
  .hb-map .mapnav+select{margin-top:8px}
  .hb-map .maptools:has(.mapnav) select{display:block}
  .hb-map .mapdrawer{position:absolute;inset:62px 0 0 auto;overflow:auto;width:min(100%,360px);
          padding:12px;overflow-wrap:anywhere;overscroll-behavior:contain}
  .hb-map .mapdrawer :is(input,button,summary){min-height:44px;min-width:0;padding:10px;font:inherit;color:inherit;
          border:1px solid var(--rule);border-radius:12px;background:var(--hb-bg-soft,#272D35);max-width:100%;
          overflow-wrap:anywhere;white-space:normal;height:auto}
  .hb-map .mapdrawer :is(details,article,form,small){margin:8px 0}
  .hb-map .mapdrawer input{flex:1 1 100%}
  .hb-map .mapdrawer small{display:block;color:var(--muted)}
  .hb-map .mapfields,.hb-map .maplinks{flex-wrap:wrap}
  .hb-map .mapsaved{padding:10px 0;border-top:1px solid var(--rule)}
  .hb-map .mapremove button{color:var(--hb-risk,#FF7384)}
  .hb-map .mapstatus:empty{display:none}
  .hb-map .mapstatus{position:sticky;top:0;display:block;padding:10px;width:fit-content}
  .hb-map .mapguide:not([data-phase=guiding]),.hb-map .mapresults{inset:auto auto 24px var(--edge);
          width:min(calc(100% - var(--edge)*2),420px);max-height:43%;overflow:auto;padding:14px;overflow-wrap:anywhere}
  .hb-map .mapguide:not([data-phase=guiding]) .mapmaneuver{position:static;background:none;border:0;box-shadow:none;
          font-size:1.16rem}
  .hb-map .mapguide:not([data-phase=guiding]) .mapmaneuver :is(span,b){display:none}
  .hb-map .mapoptions summary{padding:10px 0;min-height:44px;color:var(--muted);font-size:.875rem}
  .hb-map .mapguide>small{display:block;color:var(--muted);margin:5px 0 12px}
  .hb-map .mapguide label:not([hidden]){display:flex;align-items:center;gap:8px;min-height:44px;margin-bottom:8px;font-size:.88rem}
  .hb-map .mapguide button:disabled{opacity:.5}
  .hb-map .mapguide button,.hb-map .mapgo{border:none;border-radius:14px;min-height:44px;
          background:var(--hb-bg-soft,#272D35);color:var(--ink);padding:0 14px;font:600 .96rem var(--sans,system-ui)}
  .hb-map .mapactions button:first-child,.hb-map .mapgo{background:var(--blue);color:var(--ground);flex:1}
  .hb-map .maplinks{margin-top:10px;gap:2px 14px;border-top:1px solid var(--rule)}
  .hb-map .maplinks a{color:var(--hb-accent2,#1FC6FF);font-size:.87rem;line-height:44px;text-decoration:none}
  .hb-map .mapguide:not([data-phase=guiding]) .maparrival,.hb-map:not([data-phase=guiding]) :is(.mapcenter,.mapview-switch),
  .hb-map[data-phase=guiding] :is(.maptools,.mapguide>small,.maplinks,.mapactions,.mapoptions){display:none}
  .hb-map[data-phase=guiding] .mapmaneuver{inset:0 auto auto 0;width:min(100%,425px);max-height:28%;overflow:auto;
          display:grid;grid-template-columns:58px 1fr;align-items:center;column-gap:13px;
          padding:14px 16px;background:color-mix(in srgb,var(--paper) 91%,var(--hb-ok,#36D89C));
          border-radius:20px;font-variant-numeric:tabular-nums}
  .hb-map .mapguide[data-muted=true] .mapmaneuver::after{content:"🔇";position:absolute;right:10px;top:8px;font-size:18px}
  .hb-map .mapmaneuver span{grid-row:1/3;background:var(--hb-ok,#36D89C);color:var(--ground);
          border-radius:16px;display:grid;place-items:center;aspect-ratio:1}
  .hb-map .mapmaneuver .mapglyph{width:38px;height:38px;stroke-width:2.7}
  .hb-map .mapmaneuver b{font-size:clamp(1.7rem,8cqi,2.2rem);font-weight:750;line-height:1.12;letter-spacing:-.03em}
  .hb-map .mapmaneuver strong{overflow-wrap:anywhere;line-height:1.25;font-weight:600}
  .hb-map .maparrival{inset:auto auto 14px 0;width:min(100%,430px);display:flex;align-items:center;
          justify-content:space-between;gap:4px;padding:14px;font-variant-numeric:tabular-nums}
  .hb-map .maparrival :is(b,time){display:block;font-weight:700;font-size:clamp(1rem,5cqi,1.35rem)}
  .hb-map .maparrival time{color:var(--hb-ok,#36D89C)}
  .hb-map .maparrival small{display:block;font-size:.75rem;color:var(--muted)}
  .hb-map .maparrival button{background:var(--hb-risk,#FF7384);color:var(--ground);padding:0 10px}
  .hb-map:not([data-phase=guiding]):not([data-phase=idle]) .mapctl{top:33%}
  .hb-map:has(.mapresults) .mapctl{top:36%}
  .hb-map .maptrack .mapzone{stroke:none;fill:var(--blue);fill-opacity:.24}
  .hb-map .maptrack path{fill:var(--blue);stroke:var(--ground);stroke-width:2;stroke-linejoin:round}
  .hb-map .mapview{position:absolute;inset:0;overflow:hidden;border-radius:14px;
          background:var(--hb-bg-soft,#272D35);isolation:isolate}
  .hb-map .mapattr{position:absolute;left:4px;bottom:2px;font:11px/1.45 var(--sans,system-ui);color:#333;
          background:rgba(255,255,255,.9);padding:0 4px;border-radius:3px;z-index:3}
  .hb-map .mapnote{position:absolute;left:var(--edge);bottom:24px;width:min(calc(100% - 84px),330px);
          padding:12px;font-size:.88rem;line-height:1.45;pointer-events:none}
  .hb-map .mapctl{position:absolute;right:var(--edge);top:50%;transform:translateY(-50%);z-index:4;
          display:flex;flex-direction:column;gap:4px;filter:drop-shadow(0 3px 7px #0003)}
  .hb-map .mapctl button{width:44px;height:44px;border-radius:12px;border:1px solid var(--rule);
          background:var(--paper);color:var(--ink);font:600 1.3rem var(--sans,system-ui);display:grid;place-items:center;padding:0}
  .hb-map .mapctl .mapcenter{color:var(--blue);border-radius:50%;margin-bottom:8px}
  .hb-map .mapctl .mapview-switch{color:var(--blue)}
  .hb-map .mapctl button:nth-last-child(2){border-radius:15px 15px 5px 5px}
  .hb-map .mapctl button:last-child{border-radius:5px 5px 15px 15px}
  .hb-map.mapshort .mapctl{flex-direction:row;right:10px;top:42%}
  .hb-map.mapshort .mapctl button{border-radius:12px;margin:0}
  .hb-map.mapshort .mapnote{font-size:.79rem;max-height:29%;overflow:auto}
  .hb-map.mapshort .mapguide:not([data-phase=guiding]){display:flex;flex-wrap:wrap;gap:4px 12px;padding:10px 12px}
  .hb-map.mapshort .mapguide[data-phase=ready]:has(label){display:grid;grid-template-columns:1fr 1fr}
  .hb-map.mapshort .mapguide[data-phase=ready] label{grid-row:1/3;grid-column:2;margin:0}
  .hb-map.mapshort .mapguide[data-phase=ready] .mapoptions[open]{grid-column:1/-1}
  .hb-map.mapshort .mapguide>small{margin:0;flex-basis:100%}
  .hb-map.mapshort .mapactions{flex:1}
  .hb-map.mapshort .mapoptions[open]{flex-basis:100%}
  .hb-map.mapshort[data-phase=guiding] .mapmaneuver{padding:9px 14px;grid-template-columns:48px 1fr}
  .hb-map.mapshort .mapmaneuver b{font-size:1.55rem}
  @container (width >= 600px){
    .hb-map .maptools:has(.mapnav){display:flex;align-items:flex-start;gap:12px}
    .hb-map .mapnav{width:min(calc(100% - 214px),420px)}
    .hb-map .maptools select{max-width:140px}
    .hb-map .maptools>.mapstatus:not(:empty){position:absolute;top:68px}
  }
  @container (max-width:365px){
    .hb-map .maparrival{padding:10px 8px;gap:3px}
    .hb-map .maparrival small{font-size:.68rem}
    .hb-map .maparrival button{font-size:.82rem;padding:0 8px}
    .hb-map .mapnav{gap:4px;padding-left:9px}
  }
  .hb-map .maptrack{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:visible}
  .hb-map .maplayer{position:absolute;inset:0;will-change:transform}
  .hb-map .maphazard{fill:#E5484D;stroke:#fff;stroke-width:3}
  .hb-map .maphazard:is(.is-closure,.is-lane_closed){fill:#8E1B1F}
  .hb-map .maphazard.is-congestion{fill:#F76B15}
  .hb-map .maphazard:is(.is-camera,.is-camera_section){fill:#6E56CF}
  .hb-map .maphazard.is-place{fill:#30A46C}
  .hb-map .maphazard:is(.is-works,.is-weather,.is-other){fill:#B08A00}
  .hb-map .maptrack polyline{fill:none;stroke:var(--hb-c-blue,#4C9AFF);stroke-width:6;stroke-linejoin:round;stroke-linecap:round}
  .hb-map .maptrack .maphalo{stroke:var(--canvas,#16191E);stroke-width:10}
  .hb-map .maptrack circle{fill:var(--hb-c-blue,#4C9AFF);stroke:var(--canvas,#16191E);stroke-width:3}
  .hb-map .maptrack .maparrow{fill:#1546C2;stroke:#fff;stroke-width:3.5;stroke-linejoin:round;
          paint-order:stroke;filter:drop-shadow(0 1px 3px #0008)}
  .hb-map .maptitle{font-size:var(--fs-title,1rem);font-weight:600;line-height:var(--hb-lh-tight,1.35)}
  .hb-map .maptile{position:absolute;width:256px;height:256px;user-select:none;-webkit-user-drag:none;pointer-events:none}
  .hb-map .mappin{position:absolute;transform:translate(-50%,-100%);display:flex;flex-direction:column;
          align-items:center;cursor:pointer;z-index:2;background:none;border:none;padding:0;font:inherit}
  .hb-map .mappin b{display:flex;align-items:center;justify-content:center;min-width:26px;height:26px;
          border-radius:13px;background:var(--hb-accent,#AE90FF);color:var(--canvas,#16191E);font-size:.8rem;
          font-weight:700;box-shadow:0 1px 4px rgba(0,0,0,.45);border:2px solid #fff}
  .hb-map .mappin .mapglyph{width:17px;height:17px}
  .hb-map .mappin:disabled{opacity:1;cursor:default}
  .hb-map .mappin.is-on b{background:var(--hb-warn,#F2CE6B);transform:scale(1.2)}
  .hb-map .mappin i{width:2px;height:8px;background:#fff;box-shadow:0 1px 2px rgba(0,0,0,.4)}
  .hb-map .mappin:focus-visible b{box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-map .maplist{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:var(--sp-1,4px)}
  .hb-map .maprow{display:flex;gap:var(--sp-2,8px);align-items:baseline;text-align:left;cursor:pointer;
          font:inherit;color:inherit;background:transparent;border:1px solid transparent;
          border-radius:var(--hb-r-s,8px);padding:4px 8px}
  .hb-map .maprow:hover{background:var(--hb-hover,#3C434F)}
  .hb-map .maprow:focus-visible{outline:none;box-shadow:var(--hb-focus-ring,0 0 0 2px #AE90FF)}
  .hb-map .maprow.is-on{background:color-mix(in srgb,var(--hb-accent,#AE90FF) 18%,transparent);
          border-color:color-mix(in srgb,var(--hb-accent,#AE90FF) 55%,transparent)}
  .hb-map .maprow b{flex:none;font-size:var(--fs-caption,.86rem)}
  .hb-map .maprow span{font-size:var(--fs-caption,.86rem);font-weight:600}
  .hb-map .maprow small{display:block;font-size:var(--fs-micro,.8rem);color:var(--hb-muted,#A7B0BE);font-weight:400}
  .hb-map .mapempty{font-size:var(--fs-caption,.86rem);color:var(--hb-muted,#A7B0BE);padding:var(--sp-4,16px) 0}
  /* The base map is ALWAYS drawn (V2-877 #8: a sentence over black read as broken): empty, it is the world or his
     area, with the one request that fills it in a note over the top. One finger PANS the map — the view carries
     [data-hpan], so the phone deck leaves that swipe to it and still pages from the screen's edge (V2-124). */
  .hb-map .mapview{touch-action:none;cursor:grab}
  .hb-map .mapview.is-drag{cursor:grabbing}
  .hb-map .mapgo{width:100%;margin-top:8px}
  .zm-scroll .hb-map{min-height:100%}
  .zm-scroll .hb-map .maprow{min-height:44px;align-items:center}
  .zm-scroll .hb-map .mappin b{min-width:30px;height:30px;border-radius:15px}
  `; document.head.appendChild(s);
}
