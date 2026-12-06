// Cycling — the stylesheet of the pages: one ride (map, figures, splits, segments crossed, GPS gaps), a segment
// (hero figures, map, best times beside the attempts), the editor (mark buttons beside an enormous map on a wide
// card, stacked on a phone), the ranking of a new segment, his bikes, and the tile map every one of them draws on.
// The phone is the base; the wider faces are container queries on the card (`hbcyc`), never the viewport.

export const PAGES_CSS = `
  .hb-cycling .cy-mapcard{padding:0;overflow:hidden}
  .hb-cycling .cy-mapbox{position:relative;width:100%;height:280px;overflow:hidden;border-radius:var(--cy-r);border:1px solid var(--cy-line);
    background:var(--cy-card);touch-action:none;cursor:grab}
  .hb-cycling .cy-mapcard .cy-mapbox{border:0;border-radius:0}
  .hb-cycling .cy-mapbox-seg{height:300px} .hb-cycling .cy-mapbox-ghost{height:240px}
  .hb-cycling .cy-tile{position:absolute;width:256px;height:256px;user-select:none;-webkit-user-drag:none;pointer-events:none}
  .hb-cycling .cy-ovl{position:absolute;left:0;top:0;pointer-events:none;z-index:1}
  .hb-cycling .cy-line{fill:none;stroke-linejoin:round;stroke-linecap:round}
  .hb-cycling .cy-route{stroke:var(--hb-c-orange,#FF8C42);stroke-width:4}
  .hb-cycling .cy-highlight{stroke:var(--hb-c-amber,#FFC53D);stroke-width:7}
  .hb-cycling .cy-seg{stroke:var(--hb-c-blue,#5B9BFF);stroke-width:5} .hb-cycling .cy-seg-in{stroke:var(--hb-c-orange,#FF8C42);stroke-width:5}
  .hb-cycling .cy-nearby{stroke:var(--hb-c-grey,#8B98AC);stroke-width:3;stroke-dasharray:4 3;opacity:.6}
  .hb-cycling .cy-dot{stroke:#fff;stroke-width:2.5}
  .hb-cycling .cy-me{fill:var(--hb-c-orange,#FF8C42)} .hb-cycling .cy-start{fill:var(--hb-c-green,#3DDC97)} .hb-cycling .cy-fin{fill:var(--hb-c-red,#FF6259)}
  .hb-cycling .cy-rv-ahead{fill:var(--hb-c-amber,#FFC53D)} .hb-cycling .cy-rv-behind{fill:var(--hb-c-green,#3DDC97)}
  .hb-cycling .cy-attr{position:absolute;right:4px;bottom:2px;font-size:10px;color:#333;background:rgba(255,255,255,.75);padding:0 4px;border-radius:3px;z-index:2}
  .hb-cycling .cy-mapctl{position:absolute;right:var(--cy-2);top:var(--cy-2);z-index:3;display:flex;flex-direction:column;gap:var(--cy-1)}
  .hb-cycling .cy-mapctl button{width:36px;height:36px;border-radius:var(--cy-rm);border:1px solid var(--cy-line);
    background:color-mix(in srgb,var(--cy-bg) 92%,transparent);color:var(--cy-ink);font:600 18px/1 var(--sans,system-ui);cursor:pointer;padding:0}

  .hb-cycling .cy-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:var(--cy-3) var(--cy-2)}
  .hb-cycling .cy-stat{min-width:0}
  .hb-cycling .cy-stat-val{font-size:1.5rem;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.5px;line-height:1.1;margin-top:2px;white-space:nowrap}
  .hb-cycling .cy-stat.is-accent .cy-stat-val{color:var(--cy-accent)}
  .hb-cycling .cy-spark{width:100%;height:60px;background:var(--cy-card2);border-radius:var(--cy-rs);margin-top:var(--cy-1)}
  .hb-cycling .cy-spark polyline{fill:none;stroke-width:2;stroke-linejoin:round}
  .hb-cycling .cy-spark-hr polyline{stroke:var(--cy-red)} .hb-cycling .cy-spark-elev polyline{stroke:var(--hb-c-teal,#2DD4BF)}
  .hb-cycling .cy-splits{display:flex;flex-direction:column;gap:var(--cy-2)}
  .hb-cycling .cy-split{display:grid;grid-template-columns:50px 70px minmax(0,1fr) auto auto;gap:var(--cy-2);align-items:center;padding:var(--cy-2) var(--cy-3);
    background:var(--cy-card2);border:1px solid var(--cy-line2);border-radius:var(--cy-rs);font-size:var(--fs-caption,.8125rem);font-variant-numeric:tabular-nums}
  .hb-cycling .cy-split-n{font-weight:700;color:var(--cy-muted);font-size:.75rem} .hb-cycling .cy-split-t{font-weight:800} .hb-cycling .cy-split-s{font-weight:600}
  .hb-cycling .cy-rsegs{display:flex;flex-direction:column;gap:var(--cy-2)}
  .hb-cycling .cy-rseg{display:block;width:100%;padding:var(--cy-2) var(--cy-3);background:var(--cy-card2);border:1px solid var(--cy-line2);border-radius:var(--cy-rm)}
  .hb-cycling .cy-rseg:hover{background:var(--cy-hover)}
  .hb-cycling .cy-rseg .cy-row-top{font-size:.875rem;align-items:center}
  .hb-cycling .cy-gaprow{display:flex;gap:var(--cy-2);margin-top:var(--cy-2)} .hb-cycling .cy-gaprow .cy-cta{flex:1}
  .hb-cycling .cy-card p{margin:0 0 var(--cy-2)}

  .hb-cycling .cy-hero{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--cy-2) var(--cy-3)}
  .hb-cycling .cy-hero-cell{text-align:center;padding:var(--cy-2) var(--cy-1);min-width:0}
  .hb-cycling .cy-hero-n{font-size:2.5rem;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-1.5px;line-height:1}
  .hb-cycling .cy-hero-n.is-accent{color:var(--cy-accent)}
  .hb-cycling .cy-hero-l{font-size:.75rem;color:var(--cy-muted);text-transform:uppercase;letter-spacing:1px;font-weight:700;margin-top:var(--cy-1)}
  .hb-cycling .cy-segcols{display:grid;grid-template-columns:minmax(0,1fr);gap:var(--cy-2) var(--cy-5)}
  .hb-cycling .cy-best{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:var(--cy-2)}
  .hb-cycling .cy-board{display:grid;grid-template-columns:28px auto minmax(0,1fr);align-items:center;gap:var(--cy-2);background:var(--cy-card);
    border:1px solid var(--cy-line);border-left:3px solid var(--cy-k,var(--cy-line));border-radius:var(--cy-rm);padding:var(--cy-2) var(--cy-3)}
  .hb-cycling .cy-board.is-gold{border-color:color-mix(in srgb,var(--cy-gold) 55%,transparent);border-left-color:var(--cy-k,var(--cy-gold));
    background:linear-gradient(135deg,color-mix(in srgb,var(--cy-gold) 12%,transparent),transparent),var(--cy-card)}
  .hb-cycling .cy-rank-n{font-weight:900;font-size:1.125rem;color:var(--cy-muted);text-align:center}
  .hb-cycling .cy-board.is-gold .cy-rank-n{color:var(--cy-gold)}
  .hb-cycling .cy-rank-t{font-size:1.375rem;font-weight:800;font-variant-numeric:tabular-nums;letter-spacing:-.5px}
  .hb-cycling .cy-att{display:block;width:100%;background:var(--cy-card);border:1px solid var(--cy-line);border-left:3px solid var(--cy-k,var(--cy-line));
    border-radius:var(--cy-rm);padding:var(--cy-2) var(--cy-3)}
  .hb-cycling .cy-att:hover{background:var(--cy-hover)}
  .hb-cycling .cy-att.is-pr{border-color:color-mix(in srgb,var(--cy-gold) 45%,transparent);border-left-color:var(--cy-k,var(--cy-gold))}
  .hb-cycling .cy-att-t{font-size:1.25rem;font-weight:800;font-variant-numeric:tabular-nums}
  .hb-cycling .cy-att-d{margin-left:auto}
  .hb-cycling .cy-kinds.cy-card{padding:var(--cy-3) var(--cy-4)}

  .hb-cycling .cy-status{flex:1;text-align:right;font-style:italic;font-size:var(--fs-caption,.8125rem);color:var(--cy-muted);display:none}
  .hb-cycling .cy-stage{display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr);gap:var(--cy-2);flex:1 1 auto;min-height:0}
  .hb-cycling .cy-side{display:flex;flex-direction:row;gap:var(--cy-2);min-width:0}
  .hb-cycling .cy-mark{flex:1;display:flex;flex-direction:row;align-items:center;gap:var(--cy-2);padding:var(--cy-2) var(--cy-3);border-radius:var(--cy-r);background:var(--cy-card);
    border:1px solid var(--cy-line);color:var(--cy-ink);font-weight:700;font-size:var(--fs-caption,.8125rem);position:relative;min-height:72px;cursor:pointer;
    transition:transform var(--cy-t),border-color var(--cy-t),background var(--cy-t)}
  .hb-cycling .cy-mark:active{transform:scale(.98)}
  .hb-cycling .cy-mark-ico{font-size:1.375rem;line-height:1} .hb-cycling .cy-mark-lbl{line-height:1.15;text-align:left}
  .hb-cycling .cy-mark-state{position:absolute;top:6px;right:8px;width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;
    font-size:.75rem;font-weight:800;color:var(--cy-dark)}
  .hb-cycling .cy-mark-a{--cy-m:var(--cy-ok)} .hb-cycling .cy-mark-b{--cy-m:var(--cy-risk)}
  .hb-cycling .cy-mark.is-done{background:color-mix(in srgb,var(--cy-m) 18%,transparent);border-color:color-mix(in srgb,var(--cy-m) 55%,transparent)}
  .hb-cycling .cy-mark.is-done .cy-mark-state{background:var(--cy-m)}
  .hb-cycling .cy-mark.is-on{background:color-mix(in srgb,var(--cy-m) 30%,transparent);border-color:var(--cy-m);box-shadow:0 0 0 2px color-mix(in srgb,var(--cy-m) 35%,transparent)}
  .hb-cycling .cy-sstats{display:flex;flex-direction:row;gap:var(--cy-2);flex:none}
  .hb-cycling .cy-sstat{background:var(--cy-card);border:1px solid var(--cy-line);border-radius:var(--cy-rm);padding:var(--cy-1) var(--cy-2);text-align:center}
  .hb-cycling .cy-sstat-v{font-weight:800;font-variant-numeric:tabular-nums;white-space:nowrap}
  .hb-cycling .cy-maphost{position:relative;border-radius:var(--cy-r);overflow:hidden;border:1px solid var(--cy-line);background:var(--cy-card);min-height:360px;display:flex}
  .hb-cycling .cy-maphost .cy-mapbox{flex:1;height:auto;min-height:360px;border:0;border-radius:0}
  .hb-cycling .cy-maphost.is-marking{border:2px solid color-mix(in srgb,var(--cy-gold) 60%,transparent);animation:cy-marking 1.6s ease-in-out infinite}
  .hb-cycling .cy-maphost.is-marking .cy-mapbox{cursor:crosshair}
  @keyframes cy-marking{50%{border-color:var(--cy-gold)}}
  .hb-cycling .cy-bottom{display:grid;grid-template-columns:minmax(0,1fr);gap:var(--cy-2)}
  .hb-cycling .cy-name-input{width:100%;padding:var(--cy-3) var(--cy-4);background:var(--cy-card);color:var(--cy-ink);border:1px solid var(--cy-line);border-radius:var(--cy-r);
    font-size:.9375rem}
  .hb-cycling .cy-bbtn{padding:var(--cy-3) var(--cy-5);border-radius:var(--cy-r);font-weight:700;font-size:.9375rem;min-height:48px;border:1px solid var(--cy-line);
    background:var(--cy-card);color:var(--cy-ink);cursor:pointer}
  .hb-cycling .cy-bbtn:hover{background:var(--cy-hover)} .hb-cycling .cy-bbtn:disabled{opacity:.5;cursor:not-allowed}
  .hb-cycling .cy-bbtn.is-primary{background:var(--cy-accent);color:var(--cy-dark);border-color:var(--cy-accent)}
  .hb-cycling .cy-bbtn.is-primary:hover{filter:brightness(1.08);background:var(--cy-accent)}

  .hb-cycling .cy-ranks{list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:var(--cy-2)}
  .hb-cycling .cy-rank{display:grid;grid-template-columns:28px auto minmax(0,1fr);gap:var(--cy-2);align-items:center;padding:var(--cy-2) var(--cy-3);background:var(--cy-card2);
    border:1px solid var(--cy-line2);border-left:3px solid var(--cy-k,var(--cy-line2));border-radius:var(--cy-r)}
  .hb-cycling .cy-rk-num{width:26px;height:26px;border-radius:50%;background:var(--cy-card);color:var(--cy-muted);display:inline-flex;align-items:center;justify-content:center;
    font-weight:800;font-size:.75rem;border:1px solid var(--cy-line)}
  .hb-cycling .cy-rank.is-pr{border-color:color-mix(in srgb,var(--cy-gold) 65%,transparent);border-left-color:var(--cy-k,var(--cy-gold));
    background:color-mix(in srgb,var(--cy-gold) 7%,var(--cy-card2))}
  .hb-cycling .cy-rank.is-pr .cy-rk-num{background:var(--cy-gold);color:var(--cy-dark);border-color:var(--cy-gold)}
  .hb-cycling .cy-rk-time{font-weight:800;font-size:1.1875rem;font-variant-numeric:tabular-nums;letter-spacing:-.5px;min-width:60px}
  .hb-cycling .cy-rank.is-pr .cy-rk-time{color:var(--cy-gold)}
  .hb-cycling .cy-rk-data{display:flex;flex-direction:column;gap:var(--cy-1);min-width:0}
  .hb-cycling .cy-rk-date{font-size:var(--fs-caption,.8125rem);color:var(--cy-muted)} .hb-cycling .cy-rk-date::first-letter{text-transform:uppercase}
  .hb-cycling .cy-rk-stats{display:flex;flex-wrap:wrap;gap:var(--cy-1) var(--cy-2);font-size:.75rem}
  .hb-cycling .cy-rk-stat{display:inline-flex;align-items:baseline;gap:var(--cy-1);white-space:nowrap}
  .hb-cycling .cy-rk-unit{color:var(--cy-muted);font-size:.75rem}

  .hb-cycling .cy-bike{display:flex;flex-direction:column;gap:var(--cy-2);border-left:3px solid var(--cy-k,transparent)}
  .hb-cycling .cy-addrow{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:var(--cy-2)}

  @container hbcyc (width >= 481px){
    .hb-cycling .cy-mapbox-ride{height:380px}
    .hb-cycling .cy-rank{grid-template-columns:32px auto minmax(0,1fr);gap:var(--cy-3);padding:var(--cy-3) var(--cy-4)}
    .hb-cycling .cy-rk-num{width:30px;height:30px;font-size:.875rem}
    .hb-cycling .cy-rk-time{font-size:1.375rem;min-width:70px}
    .hb-cycling .cy-rk-stats{gap:var(--cy-2) var(--cy-3);font-size:var(--fs-caption,.8125rem)}
    .hb-cycling .cy-stats{grid-template-columns:repeat(auto-fit,minmax(120px,1fr))}
  }
  @container hbcyc (width >= 720px){
    .hb-cycling .cy-hero{grid-template-columns:repeat(4,minmax(0,1fr))}
    .hb-cycling .cy-segcols{grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start}
  }
  @container hbcyc (width >= 761px){
    .hb-cycling .cy-status{display:block}
    .hb-cycling .cy-stage{grid-template-columns:160px minmax(0,1fr);grid-template-rows:none}
    .hb-cycling .cy-side{flex-direction:column}
    .hb-cycling .cy-mark{flex:none;flex-direction:column;justify-content:center;min-height:96px;padding:var(--cy-3) var(--cy-2)}
    .hb-cycling .cy-mark-lbl{text-align:center}
    .hb-cycling .cy-sstats{flex-direction:column} .hb-cycling .cy-sstat{padding:var(--cy-2)}
    .hb-cycling .cy-maphost,.hb-cycling .cy-maphost .cy-mapbox{min-height:400px}
    .hb-cycling .cy-bottom{grid-template-columns:minmax(0,1fr) auto auto}
    .hb-cycling .cy-bbtn{min-width:110px}
  }
  @container hbcyc (width >= 900px){
    .hb-cycling .cy-mapbox-ride{height:480px}
  }
`;
